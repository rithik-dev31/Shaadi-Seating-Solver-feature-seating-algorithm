"""Pure-Python seating solver (no Django). Plain dicts in, plain dicts out -> Lambda-ready."""
import random

def seats(g): return 2 if g['needs_wheelchair'] else 1
def elder(g): return g['is_grandparent'] or g['age_group'] == 'senior'

def _ok(t, m, sep):  # HARD rules
    if sum(seats(g) for g in m) > t['capacity']: return False
    if not t['wheelchair_friendly'] and any(g['needs_wheelchair'] for g in m): return False
    ids = {g['id'] for g in m}
    return not any(a in ids and b in ids for a, b in sep)

def _score(plan, G, T, tog):  # SOFT rules
    s = 0; by = {}
    for gid, tid in plan.items():
        g = G[gid]; z = T[tid]['zone']; by.setdefault(tid, []).append(g)
        if z == 'draughty' and g['is_grandparent']: s -= 10
        if z == 'warm': s += 3 if elder(g) else (0 if g['is_late'] else 1)
        if g.get('zone_pref', 'any') == z: s += 4  # family asked for this kind of table
    for m in by.values():
        for i, a in enumerate(m):
            for b in m[i + 1:]:
                if a['party_id'] == b['party_id']: s += 2
    return s + 5 * sum(1 for a, b in tog if a in plan and b in plan and plan[a] == plan[b])

def solve(guests, tables, constraints, locked=None, iters=2500, seed=1):
    rnd = random.Random(seed)
    G = {g['id']: g for g in guests}; T = {t['id']: t for t in tables}
    sep = [(c['a'], c['b']) for c in constraints if c['type'] == 'separate']
    tog = [(c['a'], c['b']) for c in constraints if c['type'] == 'together']
    tset = set(tog) | {(b, a) for a, b in tog}
    plan = {g: t for g, t in (locked or {}).items() if g in G and t in T}
    lock = set(plan); at = {t: [] for t in T}
    for g, t in plan.items(): at[t].append(G[g])
    pk = {}
    for g in guests:
        k = pk.setdefault(g['party_id'], [1, g['is_late'], g['rsvp']])
        if elder(g): k[0] = 0
    todo = sorted((g for g in guests if g['id'] not in plan),
                  key=lambda g: (*pk[g['party_id']], g['party_id'], -g['needs_wheelchair']))
    unseated = []

    def qs(g, tid, t, extra=()):  # quick score of seating g at table tid (extra = family already placed there)
        occ = at[tid] + list(extra); used = sum(seats(o) for o in occ); wc_t = t['wheelchair_friendly'] and not g['needs_wheelchair']
        sc = 0.05 * used - (0.5 if wc_t else 0) - (2 if wc_t and t['capacity'] > 4 and t['capacity'] - used - 1 < 2 else 0)  # keep 2 seats free on accessible tables for late wheelchair guests
        if t['zone'] == 'draughty' and g['is_grandparent']: sc -= 10
        if t['zone'] == 'warm': sc += 3 if elder(g) else (0 if g['is_late'] else 1)
        if g.get('zone_pref', 'any') == t['zone']: sc += 4
        return sc + 2 * sum(o['party_id'] == g['party_id'] for o in occ) + 5 * sum((o['id'], g['id']) in tset for o in occ)

    fam = {}
    for g in todo: fam.setdefault(g['party_id'], []).append(g)  # keeps the elders-first / early-RSVP order
    for members in fam.values():  # 1) greedy: whole family to one table when one fits, else guest by guest
        best, bs = None, -1e9
        for tid, t in T.items():
            if not _ok(t, at[tid] + members, sep): continue
            sc = sum(qs(m, tid, t, members[:i]) for i, m in enumerate(members))
            if sc > bs: best, bs = tid, sc
        if best is not None:
            for m in members: plan[m['id']] = best; at[best].append(m)
            continue
        for g in members:
            best, bs = None, -1e9
            for tid, t in T.items():
                if not _ok(t, at[tid] + [g], sep): continue
                sc = qs(g, tid, t)
                if sc > bs: best, bs = tid, sc
            if best is None: unseated.append(g['id'])
            else: plan[g['id']] = best; at[best].append(g)
    cur = _score(plan, G, T, tog)
    free = [g for g in plan if g not in lock]
    for _ in range(iters if len(free) > 1 else 0):  # 2) local search: swap pairs if score improves
        a, b = rnd.sample(free, 2); ta, tb = plan[a], plan[b]
        if ta == tb: continue
        ma = [g for g in at[ta] if g['id'] != a] + [G[b]]
        mb = [g for g in at[tb] if g['id'] != b] + [G[a]]
        if not (_ok(T[ta], ma, sep) and _ok(T[tb], mb, sep)): continue
        plan[a], plan[b] = tb, ta
        s = _score(plan, G, T, tog)
        if s > cur: cur = s; at[ta], at[tb] = ma, mb
        else: plan[a], plan[b] = ta, tb
    w = [f"Could not seat {G[i]['name']}" for i in unseated]
    w += [f"{G[g]['name']} (grandparent) is on a draughty table" for g, t in plan.items() if G[g]['is_grandparent'] and T[t]['zone'] == 'draughty']
    return {'assignments': plan, 'warnings': w, 'unseated': unseated}

def _repair(gid, plan, G, T, sep, lock):
    """Seat one stuck guest by moving as FEW existing guests as possible (1 or 2) to tables that have room.
    Returns the list of moved guest ids, or None if no small fix exists. Locked/accepted guests never move."""
    g = G[gid]; at = {t: [] for t in T}
    for x, t in plan.items(): at[t].append(G[x])
    bad = set(sep) | {(b, a) for a, b in sep}; used = lambda m: sum(seats(o) for o in m)
    def zs(o, t):  # how happy guest o is at table t
        z = T[t]['zone']; v = -10 if z == 'draughty' and o['is_grandparent'] else 0
        v += (3 if elder(o) else 1) if z == 'warm' else 0
        return v + 4 * (o.get('zone_pref', 'any') == z) + 2 * sum(x['party_id'] == o['party_id'] for x in at[t])
    def home(o, tid, taken):  # best other table with room for o
        best = None
        for d, td in T.items():
            if d == tid or not _ok(td, at[d] + taken.get(d, []) + [o], sep): continue
            v = zs(o, d)
            if best is None or v > best[0]: best = (v, d)
        return best
    top = None
    for tid, t in T.items():
        if (g['needs_wheelchair'] and not t['wheelchair_friendly']) or any((o['id'], gid) in bad for o in at[tid]): continue
        need = used(at[tid]) + seats(g) - t['capacity']
        if need <= 0: continue
        cand = sorted((o for o in at[tid] if o['id'] not in lock), key=lambda o: (elder(o), o['needs_wheelchair'], sum(x['party_id'] == o['party_id'] for x in at[tid])))[:14]
        opts = [(o,) for o in cand if seats(o) >= need] or [(a, b) for i, a in enumerate(cand) for b in cand[i + 1:] if seats(a) + seats(b) >= need]
        for opt in opts:
            taken, moves, cost, ok = {}, [], 100 * len(opt) - zs(g, tid), True
            for o in opt:
                h = home(o, tid, taken)
                if h is None: ok = False; break
                taken.setdefault(h[1], []).append(o); moves.append((o['id'], h[1]))
                cost += 2 * sum(x['party_id'] == o['party_id'] and x not in opt for x in at[tid]) + (3 if elder(o) and t['zone'] == 'warm' else 0) - h[0]
            if ok and (top is None or cost < top[0]): top = (cost, tid, moves)
    if top is None: return None
    for o, d in top[2]: plan[o] = d
    plan[gid] = top[1]
    return [o for o, _ in top[2]]

def resolve(guests, tables, constraints, existing, pinned=None):
    """Late RSVP: keep every existing seat, place newcomers, and if stuck move the fewest guests possible.
    A full reshuffle is the last resort and is only used if it actually seats more people."""
    r = solve(guests, tables, constraints, existing, iters=0)
    if not r['unseated']: return r
    G = {g['id']: g for g in guests}; T = {t['id']: t for t in tables}
    sep = [(c['a'], c['b']) for c in constraints if c['type'] == 'separate']
    plan, left, moved = dict(r['assignments']), [], []
    for gid in r['unseated']:
        mv = _repair(gid, plan, G, T, sep, set(pinned or {}))
        if mv is None: left.append(gid)
        else: moved += mv
    w = [x for x in r['warnings'] if not x.startswith('Could not seat')]
    r = {'assignments': plan, 'unseated': left, 'warnings': w + [f"Could not seat {G[i]['name']}" for i in left]}
    if moved: r['warnings'].append(f'Late party needed a small reshuffle: {len(moved)} existing guest(s) moved to make room')
    if left and sum(seats(g) for g in guests) <= sum(t['capacity'] for t in tables):  # seats exist but are fragmented
        alt = solve(guests, tables, constraints, pinned or {})
        if len(alt['unseated']) < len(left):
            alt['warnings'].append('Late party needed a full reshuffle of existing guests'); return alt
    elif left: r['warnings'].append('The hall is full: add tables or seats to fit everyone')
    return r