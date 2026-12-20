import json, logging
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from .models import Table, Party, Guest, Constraint, Assignment
from solver.cloud import run as run_engine  # local solver, or AWS Step Functions when configured
from solver.hall import assign_zones, features

def apply_zones():
    """Cool / neutral / warm is decided by the hall layout (windows, coolers, door), not typed in by hand."""
    ts = list(Table.objects.all()); z = assign_zones([dict(id=t.id, x=t.x, y=t.y) for t in ts])
    for t in ts: t.zone = z[t.id]
    Table.objects.bulk_update(ts, ['zone'])

def booking(r): return render(r, 'booking.html')
def admin_page(r): return render(r, 'admin.html')
def view3d(r): return render(r, 'view3d.html')
def body(r): return json.loads(r.body or '{}')
def gdict(g): return dict(id=g.id, party_id=g.party_id, name=g.name, age_group=g.age_group, is_grandparent=g.is_grandparent, needs_wheelchair=g.needs_wheelchair, is_late=g.party.is_late, zone_pref=g.party.zone_pref, rsvp=g.party.rsvp_time.timestamp())
def tdict(t): return dict(id=t.id, name=t.name, capacity=t.capacity, zone=t.zone, wheelchair_friendly=t.wheelchair_friendly, x=t.x, y=t.y)

@csrf_exempt
def rsvp(r):
    d = body(r)
    if not str(d.get('name', '')).strip() or not d.get('guests'):
        return JsonResponse({'error': 'Family name and at least one guest are required'}, status=400)
    pref = d.get('zone_pref') if d.get('zone_pref') in ('warm', 'neutral', 'draughty', 'any') else 'any'
    with transaction.atomic():
        p = Party.objects.create(name=d['name'], size=len(d['guests']), is_late=bool(d.get('is_late')), zone_pref=pref)
        for g in d['guests']:
            Guest.objects.create(party=p, name=g['name'], age_group=g.get('age_group', 'adult'), is_grandparent=bool(g.get('is_grandparent')), needs_wheelchair=bool(g.get('needs_wheelchair')))
        ids = [int(i) for i in d.get('avoid_party_ids', []) if str(i).isdigit()]
        p.avoid_parties.set(Party.objects.filter(id__in=ids).exclude(id=p.id))  # whole-family "keep away"
    # Seat the family right away. Once anyone is seated only newcomers are added ('late' mode).
    try:
        run_solver('late' if Assignment.objects.exclude(guest__party=p).exists() else 'full')
    except Exception:
        logging.exception('Seating failed for party %s; RSVP kept', p.id)
    return JsonResponse({'party_id': p.id})

def families(r):
    return JsonResponse({'families': [dict(id=p.id, name=p.name, size=p.size) for p in Party.objects.order_by('name', 'id')]})

def family_pairs():
    """Turn family-level 'keep away' choices into guest-level separate rules for the solver."""
    gp = {}
    for gid, pid in Guest.objects.values_list('id', 'party_id'): gp.setdefault(pid, []).append(gid)
    return [dict(a=x, b=y, type='separate') for a, b in Party.avoid_parties.through.objects.values_list('from_party_id', 'to_party_id')
            for x in gp.get(a, []) for y in gp.get(b, [])]

def assign_seats():
    """Give every seated guest a seat number. Existing numbers are kept; wheelchair users take two seats."""
    by = {}
    for a in Assignment.objects.select_related('guest', 'table').order_by('table_id', 'guest__party_id', 'guest_id'): by.setdefault(a.table_id, []).append(a)
    ups = []
    for lst in by.values():
        cap = lst[0].table.capacity; taken = set(); todo = []
        for a in lst:
            span = set(range(a.seat, a.seat + (2 if a.guest.needs_wheelchair else 1))) if a.seat else None
            if span and max(span) <= cap and not span & taken: taken |= span
            else: a.seat = None; todo.append(a)
        for a in todo:
            size = 2 if a.guest.needs_wheelchair else 1
            for st in range(1, cap + 1):
                span = set(range(st, st + size))
                if max(span) <= cap and not span & taken: a.seat = st; taken |= span; break
            else:
                free = [x for x in range(1, cap + 1) if x not in taken]
                a.seat = free[0] if free else None
                if free: taken.add(free[0])
            ups.append(a)
    Assignment.objects.bulk_update(ups, ['seat'])

def party_payload(pid):
    p = Party.objects.filter(id=pid).first()
    a = Assignment.objects.filter(guest__party_id=pid).select_related('guest', 'table').order_by('table_id', 'seat', 'guest_id')
    return {'family': p.name if p else '', 'accepted': bool(p and p.accepted), 'zone_pref': p.zone_pref if p else 'any',
            'seats': [{'guest': x.guest.name, 'guest_id': x.guest_id, 'table': x.table.name, 'table_id': x.table_id, 'zone': x.table.zone, 'seat': x.seat} for x in a]}

def party(r, pid): return JsonResponse(party_payload(pid))

def table_options(p):
    """Tables that can take the WHOLE family right now, best first (hard rules enforced)."""
    gs = list(p.guests.all()); need = sum(2 if g.needs_wheelchair else 1 for g in gs)
    mine = {g.id for g in gs}; skip = {int(x) for x in p.rejected.split(',') if x}
    bad_p = set(p.avoid_parties.values_list('id', flat=True)) | set(Party.objects.filter(avoid_parties=p).values_list('id', flat=True))
    bad_g = {c.guest_b_id if c.guest_a_id in mine else c.guest_a_id for c in Constraint.objects.filter(type='separate') if c.guest_a_id in mine or c.guest_b_id in mine}
    occ = {}
    for a in Assignment.objects.exclude(guest__party=p).select_related('guest'): occ.setdefault(a.table_id, []).append(a.guest)
    out = []
    for t in Table.objects.all():
        o = occ.get(t.id, []); used = sum(2 if g.needs_wheelchair else 1 for g in o)
        if t.id in skip or used + need > t.capacity: continue
        if any(g.needs_wheelchair for g in gs) and not t.wheelchair_friendly: continue
        if any(g.party_id in bad_p or g.id in bad_g for g in o): continue
        sc = 0.05 * used
        for g in gs:
            if p.zone_pref == t.zone: sc += 4
            if t.zone == 'draughty' and g.is_grandparent: sc -= 10
            if t.zone == 'warm': sc += 3 if g.is_grandparent or g.age_group == 'senior' else 1
        out.append((sc, t))
    return [t for _, t in sorted(out, key=lambda x: -x[0])]

@csrf_exempt
@transaction.atomic
def accept(r, pid):
    p = Party.objects.get(id=pid); p.accepted = True; p.save(update_fields=['accepted'])
    Assignment.objects.filter(guest__party=p).update(locked=True)  # solver will never move them now
    return JsonResponse(party_payload(pid))

@csrf_exempt
@transaction.atomic
def next_option(r, pid):
    p = Party.objects.get(id=pid)
    if p.accepted: return JsonResponse(dict(party_payload(pid), no_more=True))
    cur = set(Assignment.objects.filter(guest__party=p).values_list('table_id', flat=True))
    p.rejected = ','.join(sorted({*p.rejected.split(','), *map(str, cur)} - {''})); opts = table_options(p)
    if not opts:  # nothing else fits: keep current seats and do not burn the declined list
        return JsonResponse(dict(party_payload(pid), no_more=True))
    p.save(update_fields=['rejected'])
    Assignment.objects.filter(guest__party=p).delete()
    Assignment.objects.bulk_create([Assignment(guest=g, table=opts[0]) for g in p.guests.all()])
    assign_seats()
    return JsonResponse(dict(party_payload(pid), no_more=len(opts) < 2))

@csrf_exempt
def tables(r):
    if r.method == 'POST':
        d = body(r)
        Table.objects.create(name=d['name'], capacity=int(d.get('capacity', 10)), zone=d.get('zone', 'neutral'), wheelchair_friendly=bool(d.get('wheelchair_friendly')), x=int(d.get('x', 0)), y=int(d.get('y', 0)))
        apply_zones()
    return JsonResponse({'tables': [tdict(t) for t in Table.objects.all()]})

@csrf_exempt
def constraints(r):
    err = None
    if r.method == 'POST':
        d = body(r)
        a = Guest.objects.filter(name__icontains=d['a']).first(); b = Guest.objects.filter(name__icontains=d['b']).first()
        if a and b: Constraint.objects.create(guest_a=a, guest_b=b, type=d.get('type', 'separate'))
        else: err = 'Guest not found'
    return JsonResponse({'error': err, 'constraints': [{'a': c.guest_a.name, 'b': c.guest_b.name, 'type': c.type} for c in Constraint.objects.select_related('guest_a', 'guest_b')]})

def state(warn=None, moves=None):
    asg = {a.guest_id: a for a in Assignment.objects.all()}
    tabs = [dict(tdict(t), guests=[], used=0) for t in Table.objects.all()]
    idx = {t['id']: t for t in tabs}; un = []
    for g in Guest.objects.select_related('party'):
        a = asg.get(g.id)
        d = dict(id=g.id, name=g.name, wheelchair=g.needs_wheelchair, grandparent=g.is_grandparent, late=g.party.is_late, locked=bool(a and a.locked), seat=a.seat if a else None)
        if a:
            t = idx[a.table_id]; t['guests'].append(d); t['used'] += 2 if g.needs_wheelchair else 1
        else: un.append(d)
    return JsonResponse({'tables': tabs, 'unseated': un, 'warnings': warn or [], 'moves': moves, 'hall': features([dict(x=t['x'], y=t['y']) for t in tabs]),
        'stats': {'guests': Guest.objects.count(), 'late': Guest.objects.filter(party__is_late=True).count(), 'unseated': len(un), 'wheelchair': Guest.objects.filter(needs_wheelchair=True).count()}})

def assignments(r): return state()

@transaction.atomic
def run_solver(mode):
    """Run the solver and save the result. Returns (solver result, number of guests that moved)."""
    apply_zones()
    gs = [gdict(g) for g in Guest.objects.select_related('party')]; ts = [tdict(t) for t in Table.objects.all()]
    cs = [dict(a=c.guest_a_id, b=c.guest_b_id, type=c.type) for c in Constraint.objects.all()] + family_pairs()
    old = {a.guest_id: a.table_id for a in Assignment.objects.all()}
    old_seat = {a.guest_id: a.seat for a in Assignment.objects.all()}
    pinned = {a.guest_id: a.table_id for a in Assignment.objects.filter(locked=True)}
    res = run_engine(mode, gs, ts, cs, old, pinned)
    plan = res['assignments']
    Assignment.objects.filter(locked=False).delete()
    Assignment.objects.bulk_create([Assignment(guest_id=g, table_id=t, seat=old_seat.get(g) if old.get(g) == t else None) for g, t in plan.items() if g not in pinned])
    assign_seats()
    moves = sum(1 for g, t in plan.items() if g in old and old[g] != t)
    return res, moves

@csrf_exempt
def solve_view(r):
    res, moves = run_solver(body(r).get('mode', 'full'))
    return state(res['warnings'], moves)

def move_problem(g, t):
    """Why moving guest g to table t would break a hard rule (None if it is fine)."""
    occ = list(Assignment.objects.filter(table=t).exclude(guest=g).select_related('guest'))
    seats = lambda x: 2 if x.needs_wheelchair else 1
    if g.needs_wheelchair and not t.wheelchair_friendly: return f'{g.name} uses a wheelchair and {t.name} is not wheelchair accessible.'
    if sum(seats(a.guest) for a in occ) + seats(g) > t.capacity: return f'{t.name} does not have enough free seats.'
    ids = {a.guest_id for a in occ}
    for c in Constraint.objects.filter(type='separate').select_related('guest_a', 'guest_b'):
        if g.id in (c.guest_a_id, c.guest_b_id):
            o = c.guest_b if c.guest_a_id == g.id else c.guest_a
            if o.id in ids: return f'{g.name} must be kept apart from {o.name}, who sits at {t.name}.'
    bad = set(g.party.avoid_parties.values_list('id', flat=True)) | set(Party.objects.filter(avoid_parties=g.party).values_list('id', flat=True))
    if any(a.guest.party_id in bad for a in occ): return f'{g.party.name} asked to keep away from a family seated at {t.name}.'

@csrf_exempt
def swap(r):
    d = body(r); g = Guest.objects.select_related('party').get(id=d['guest_id']); tb = Table.objects.get(id=d['table_id'])
    old = Assignment.objects.filter(guest=g).values_list('table_id', flat=True).first()
    if not d.get('force') and old != tb.id:  # the host can still override after a warning
        why = move_problem(g, tb)
        if why: return JsonResponse({'error': why}, status=409)
    Assignment.objects.update_or_create(guest_id=g.id, defaults=dict(table_id=tb.id, locked=bool(d.get('locked', True)), **({} if old == tb.id else {'seat': None})))
    assign_seats()
    t = Table.objects.get(id=d['table_id'])
    used = sum(2 if a.guest.needs_wheelchair else 1 for a in t.assignment_set.select_related('guest'))
    return state([f'{t.name} is over capacity'] if used > t.capacity else [])