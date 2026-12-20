import unittest
from solver.engine import solve, resolve

def G(i, party=1, age='adult', gp=False, wc=False, late=False, rsvp=0):
    return dict(id=i, party_id=party, name=f'G{i}', age_group=age, is_grandparent=gp, needs_wheelchair=wc, is_late=late, rsvp=rsvp)
def T(i, cap=4, zone='neutral', wc=True):
    return dict(id=i, name=f'T{i}', capacity=cap, zone=zone, wheelchair_friendly=wc, x=i, y=0)
def count(plan, t): return sum(1 for v in plan.values() if v == t)

class HardRules(unittest.TestCase):
    def test_capacity_never_exceeded(self):
        r = solve([G(i, party=i) for i in range(1, 10)], [T(1), T(2)], [])
        self.assertEqual(len(r['unseated']), 1)
        self.assertLessEqual(count(r['assignments'], 1), 4); self.assertLessEqual(count(r['assignments'], 2), 4)
    def test_separate_pair_apart(self):
        a = solve([G(1), G(2)], [T(1), T(2)], [dict(a=1, b=2, type='separate')])['assignments']
        self.assertNotEqual(a[1], a[2])
    def test_separate_impossible_warns(self):
        r = solve([G(1), G(2)], [T(1)], [dict(a=1, b=2, type='separate')])
        self.assertEqual(len(r['unseated']), 1); self.assertTrue(r['warnings'])
    def test_wheelchair_only_on_accessible(self):
        a = solve([G(1, wc=True)], [T(1, wc=False), T(2, wc=True)], [])['assignments']
        self.assertEqual(a[1], 2)
    def test_wheelchair_counts_two_seats(self):
        r = solve([G(1, party=1, wc=True), G(2, party=2), G(3, party=3)], [T(1, cap=3)], [])
        self.assertEqual(len(r['unseated']), 1)  # 2 + 1 = 3 seats, third guest does not fit

class SoftRules(unittest.TestCase):
    def test_grandparent_avoids_draught(self):
        a = solve([G(1, gp=True, age='senior')], [T(1, zone='draughty'), T(2, zone='neutral')], [])['assignments']
        self.assertEqual(a[1], 2)
    def test_family_sits_together(self):
        a = solve([G(i, party=1) for i in range(1, 5)], [T(1), T(2), T(3)], [])['assignments']
        self.assertEqual(len(set(a.values())), 1)
    def test_together_request_honoured(self):
        a = solve([G(1, party=1), G(2, party=2)], [T(1), T(2)], [dict(a=1, b=2, type='together')])['assignments']
        self.assertEqual(a[1], a[2])
    def test_warm_table_goes_to_elders(self):
        gs = [G(1, party=1, age='senior', rsvp=9), G(2, party=1, age='senior', rsvp=9), G(3, party=2, rsvp=0), G(4, party=2, rsvp=0)]
        a = solve(gs, [T(1, cap=2, zone='warm'), T(2, cap=10)], [])['assignments']
        self.assertEqual((a[1], a[2]), (1, 1))
    def test_locked_guest_stays(self):
        a = solve([G(1), G(2)], [T(1), T(2)], [], locked={1: 2})['assignments']
        self.assertEqual(a[1], 2)

class LateRSVP(unittest.TestCase):
    def test_existing_guests_do_not_move(self):
        gs = [G(i, party=i) for i in range(1, 7)]; ts = [T(1, cap=6), T(2, cap=6)]
        old = solve(gs, ts, [])['assignments']
        new = gs + [G(7, party=7, late=True, rsvp=99)]
        r = resolve(new, ts, [], old)
        self.assertEqual(r['unseated'], [])
        self.assertTrue(all(r['assignments'][g] == t for g, t in old.items()))
    def test_reshuffles_only_when_stuck(self):
        gs = [G(1, party=1), G(2, party=2, wc=True, late=True)]
        ts = [T(1, cap=2, wc=True), T(2, cap=2, wc=False)]
        r = resolve(gs, ts, [], {1: 1})
        self.assertEqual(r['unseated'], []); self.assertEqual(r['assignments'][2], 1)
        self.assertTrue(any('reshuffle' in w for w in r['warnings']))

class SmartLateRSVP(unittest.TestCase):
    def test_family_kept_together_when_a_table_fits(self):
        a = solve([G(i, party=1) for i in range(1, 6)] + [G(9, party=2)], [T(1, cap=6), T(2, cap=6)], [])['assignments']
        self.assertEqual(len({a[i] for i in range(1, 6)}), 1)
    def test_late_wheelchair_moves_only_one_guest(self):
        gs = [G(i, party=i) for i in range(1, 5)]; ts = [T(1, cap=4, wc=True), T(2, cap=4, wc=False)]
        old = {1: 1, 2: 1, 3: 1, 4: 1}  # accessible table is full of regular guests
        new = gs + [G(9, party=9, wc=True, late=True)]
        r = resolve(new, ts, [], old)
        self.assertEqual(r['unseated'], []); self.assertEqual(r['assignments'][9], 1)
        self.assertLessEqual(sum(1 for g, t in old.items() if r['assignments'][g] != t), 2)
    def test_full_hall_does_not_shuffle_everyone(self):
        gs = [G(i, party=i) for i in range(1, 5)] + [G(9, party=9, late=True)]
        old = {1: 1, 2: 1, 3: 2, 4: 2}; r = resolve(gs, [T(1, cap=2), T(2, cap=2)], [], old)
        self.assertEqual(r['unseated'], [9]); self.assertTrue(all(r['assignments'][g] == t for g, t in old.items()))
    def test_locked_guest_never_evicted(self):
        gs = [G(1, party=1), G(9, party=9, wc=True, late=True)]; ts = [T(1, cap=2, wc=True), T(2, cap=2, wc=False)]
        r = resolve(gs, ts, [], {1: 1}, pinned={1: 1})
        self.assertEqual(r['unseated'], [9]); self.assertEqual(r['assignments'][1], 1)

if __name__ == '__main__': unittest.main()