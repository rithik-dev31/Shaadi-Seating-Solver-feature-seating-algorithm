"""Run the solver locally, or on AWS Step Functions when SOLVER_STATE_MACHINE_ARN is set.

Django keeps SQLite as the source of truth; only the compute moves. Django sends the guests, tables
and rules to an Express state machine (validate -> solve -> score check -> notify), waits for the
plan and writes it back to SQLite itself.
"""
import json, logging, os
from .engine import solve, resolve

log = logging.getLogger(__name__)


class RemoteSolverError(Exception):
    pass


def _local(mode, guests, tables, cons, existing, pinned):
    return resolve(guests, tables, cons, existing, pinned) if mode == 'late' else solve(guests, tables, cons, pinned)


def _remote(arn, mode, guests, tables, cons, existing, pinned):
    import boto3  # only needed (pip install -r requirements-aws.txt) when running against AWS
    payload = dict(mode=mode, guests=guests, tables=tables, constraints=cons,
                   existing=[[g, t] for g, t in existing.items()], pinned=[[g, t] for g, t in pinned.items()])
    r = boto3.client('stepfunctions').start_sync_execution(stateMachineArn=arn, input=json.dumps(payload))
    if r['status'] != 'SUCCEEDED':
        raise RemoteSolverError(f"{r['status']}: {r.get('error', '')} {r.get('cause', '')}")
    out = json.loads(r['output'])['result']
    return dict(assignments={int(g): int(t) for g, t in out['assignments']}, warnings=out['warnings'], unseated=out['unseated'])


def run(mode, guests, tables, cons, existing, pinned):
    arn = os.environ.get('SOLVER_STATE_MACHINE_ARN')
    if not arn:
        return _local(mode, guests, tables, cons, existing, pinned)
    try:
        return _remote(arn, mode, guests, tables, cons, existing, pinned)
    except Exception:
        if os.environ.get('SOLVER_FALLBACK_LOCAL', '1') != '1':
            raise
        log.exception('AWS solver failed; falling back to the local solver')
        return _local(mode, guests, tables, cons, existing, pinned)
