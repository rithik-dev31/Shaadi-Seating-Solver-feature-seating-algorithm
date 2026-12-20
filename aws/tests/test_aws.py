"""Run: python -m unittest aws.tests.test_aws -v   (no AWS account needed)"""
import importlib.util, json, pathlib, unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]


def load(rel):
    spec = importlib.util.spec_from_file_location(rel.replace('/', '_'), ROOT / rel)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


validate = load('aws/lambdas/validate/app.py').handler
solve_fn = load('aws/lambdas/solve/app.py').handler


def G(i, party=None, wc=False): return dict(id=i, party_id=party or i, name=f'G{i}', age_group='adult', is_grandparent=False, needs_wheelchair=wc, is_late=False, rsvp=float(i))
def T(i, cap=4, wc=False): return dict(id=i, name=f'T{i}', capacity=cap, zone='neutral', wheelchair_friendly=wc, x=i, y=0)
def ev(mode='full', guests=None, tables=None, **kw): return dict(mode=mode, guests=guests or [G(1), G(2)], tables=tables or [T(1), T(2)], constraints=[], existing=[], pinned=[], **kw)


class Lambdas(unittest.TestCase):
    def test_valid(self): self.assertTrue(validate(ev())['valid'])
    def test_bad_mode(self): self.assertFalse(validate(ev(mode='x'))['valid'])
    def test_missing_keys(self): self.assertFalse(validate(ev(guests=[{'id': 1}]))['valid'])
    def test_unknown_constraint_guest(self):
        e = ev(); e['constraints'] = [dict(a=1, b=99, type='separate')]; self.assertFalse(validate(e)['valid'])
    def test_capacity_warning(self):
        self.assertTrue(validate(ev(guests=[G(i) for i in range(1, 6)], tables=[T(1, cap=2)]))['warnings'])

    def test_solve_full_and_json_roundtrip(self):
        out = json.loads(json.dumps(solve_fn(ev())))
        self.assertEqual(out['unseated_count'], 0); self.assertEqual({g for g, _ in out['assignments']}, {1, 2})

    def test_solve_late_keeps_existing(self):
        e = ev('late', guests=[G(1), G(2), G(3)], tables=[T(1, cap=2), T(2, cap=2)]); e['existing'] = [[1, 1], [2, 2]]
        out = solve_fn(e); plan = dict(map(tuple, out['assignments']))
        self.assertEqual((plan[1], plan[2]), (1, 2)); self.assertEqual(out['moves'], 0)

    def test_solve_respects_pins(self):
        e = ev(); e['pinned'] = [[1, 2]]
        self.assertEqual(dict(map(tuple, solve_fn(e)['assignments']))[1], 2)


class Workflow(unittest.TestCase):
    """Walks the real ASL file with the real Lambda code (a mini Step Functions interpreter)."""
    def run_sm(self, event):
        asl = json.loads((ROOT / 'aws/statemachine.asl.json').read_text())
        fns = {'${ValidateFunctionArn}': validate, '${SolveFunctionArn}': solve_fn}
        name, st, sns = asl['StartAt'], dict(event), []
        while True:
            s = asl['States'][name]; t = s['Type']
            if t == 'Task' and s['Resource'] in fns:
                p = {k[:-2]: st[v[2:]] for k, v in s['Parameters'].items()} if 'Parameters' in s else st
                st[s['ResultPath'][2:]] = fns[s['Resource']](p)
            elif t == 'Task': sns.append(s['Parameters']['Subject'])  # sns:publish
            elif t == 'Choice':
                nxt = s['Default']
                for c in s['Choices']:
                    v = st
                    for k in c['Variable'][2:].split('.'): v = v[k]
                    if v == c.get('BooleanEquals', c.get('NumericEquals')): nxt = c['Next']; break
                name = nxt; continue
            elif t == 'Fail': return 'FAILED', s['Error'], sns
            if s.get('End'): return 'SUCCEEDED', st, sns
            name = s['Next']

    def test_happy_path(self):
        status, st, sns = self.run_sm(ev())
        self.assertEqual((status, sns), ('SUCCEEDED', ['Seating plan updated']))

    def test_invalid_input_fails(self):
        self.assertEqual(self.run_sm(ev(mode='x'))[:2], ('FAILED', 'InvalidSeatingInput'))

    def test_unseated_notifies_attention(self):
        status, st, sns = self.run_sm(ev(guests=[G(i) for i in range(1, 6)], tables=[T(1, cap=2)]))
        self.assertEqual(sns, ['Seating needs attention']); self.assertGreater(st['result']['unseated_count'], 0)

    def test_asl_references_are_consistent(self):
        asl = json.loads((ROOT / 'aws/statemachine.asl.json').read_text()); names = set(asl['States'])
        self.assertIn(asl['StartAt'], names)
        for s in asl['States'].values():
            for n in [s.get('Next'), s.get('Default')] + [c['Next'] for c in s.get('Choices', [])]:
                if n: self.assertIn(n, names)


class CloudRunner(unittest.TestCase):
    def test_remote_path_parses_step_functions_output(self):
        from solver import cloud
        out = solve_fn(ev())
        fake = mock.Mock(); fake.client.return_value.start_sync_execution.return_value = dict(status='SUCCEEDED', output=json.dumps(dict(result=out)))
        with mock.patch.dict('os.environ', {'SOLVER_STATE_MACHINE_ARN': 'arn:x'}), mock.patch.dict('sys.modules', {'boto3': fake}):
            r = cloud.run('full', ev()['guests'], ev()['tables'], [], {}, {})
        self.assertEqual(set(r['assignments']), {1, 2}); self.assertTrue(all(isinstance(k, int) for k in r['assignments']))

    def test_falls_back_to_local_when_aws_fails(self):
        from solver import cloud
        fake = mock.Mock(); fake.client.return_value.start_sync_execution.side_effect = RuntimeError('boom')
        with mock.patch.dict('os.environ', {'SOLVER_STATE_MACHINE_ARN': 'arn:x'}), mock.patch.dict('sys.modules', {'boto3': fake}):
            self.assertEqual(cloud.run('full', ev()['guests'], ev()['tables'], [], {}, {})['unseated'], [])


if __name__ == '__main__':
    unittest.main()
