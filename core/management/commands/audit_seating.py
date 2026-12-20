"""Run: python manage.py audit_seating   (re-seeds the DB, then checks every wedding rule and the late-RSVP flow)"""
from django.core.management.base import BaseCommand

class Command(BaseCommand):
    help = 'Audit the seating plan against the wedding rules (400 guests, uncles apart, wheelchairs, grandparents, late RSVPs)'
    def handle(self, *a, **k):
        import json, time, random
        from django.core.management import call_command
        from django.test import Client
        from collections import Counter
        from core.models import Guest, Party, Table, Assignment, Constraint
        from core.views import run_solver, family_pairs

        def check(tag):
            A = {a.guest_id: a for a in Assignment.objects.select_related('guest', 'table', 'guest__party')}
            G = list(Guest.objects.select_related('party')); T = {t.id: t for t in Table.objects.all()}
            seat = lambda g: 2 if g.needs_wheelchair else 1
            used = Counter(); bad = []
            for gid, a in A.items(): used[a.table_id] += seat(a.guest)
            over = [T[t].name for t, u in used.items() if u > T[t].capacity]
            wc_bad = [a.guest.name for a in A.values() if a.guest.needs_wheelchair and not a.table.wheelchair_friendly]
            pairs = [(c.guest_a_id, c.guest_b_id) for c in Constraint.objects.filter(type='separate')] + [(c['a'], c['b']) for c in family_pairs()]
            sep_bad = sum(1 for a, b in pairs if a in A and b in A and A[a].table_id == A[b].table_id)
            unseated = sum(1 for g in G if g.id not in A)
            gps = [g for g in G if g.is_grandparent and g.id in A]
            gp_cool = sum(1 for g in gps if A[g.id].table.zone == 'draughty')
            elders = [g for g in G if (g.is_grandparent or g.age_group == 'senior') and g.id in A]
            el_warm = sum(1 for g in elders if A[g.id].table.zone == 'warm')
            warm_seats = sum(t.capacity for t in T.values() if t.zone == 'warm'); warm_used = sum(used[t.id] for t in T.values() if t.zone == 'warm')
            pref = [g for g in G if g.party.zone_pref in ('warm',) and g.id in A and not (g.is_grandparent or g.age_group=='senior')]
            split = 0
            for p in Party.objects.all():
                if len({A[g.id].table_id for g in p.guests.all() if g.id in A}) > 1: split += 1
            uncles = {g.name: A[g.id].table.name for g in G if g.name.startswith('Uncle') and g.id in A}
            print(f"[{tag}] guests={len(G)} unseated={unseated} OVER_CAP={over} WC_BAD={wc_bad} SEP_VIOL={sep_bad} uncles={uncles}")
            print(f"      grandparents={len(gps)} in_cool={gp_cool} | elders={len(elders)} in_warm={el_warm} | warm seats used {warm_used}/{warm_seats} | families split={split}/{Party.objects.count()}")
            return {gid: a.table_id for gid, a in A.items()}

        def reset(n=400):
            call_command('seed', verbosity=0)
            return n

        reset(); print('guests after seed:', Guest.objects.count())
        t = time.time(); run_solver('full'); print('full solve %.2fs' % (time.time() - t))
        base = check('full solve')

        c = Client(); post = lambda u, d: c.post(u, json.dumps(d), content_type='application/json').json()
        raj = Party.objects.get(name='Raj Family').id
        late = [
         dict(name='Late Wheelchair', is_late=True, zone_pref='warm', guests=[dict(name='LW1', needs_wheelchair=True), dict(name='LW2'), dict(name='LW3')]),
         dict(name='Late Grandparents', is_late=True, zone_pref='warm', guests=[dict(name='LG1', is_grandparent=True, age_group='senior'), dict(name='LG2', is_grandparent=True, age_group='senior'), dict(name='LG3')]),
         dict(name='Late Keepaway', is_late=True, avoid_party_ids=[raj], guests=[dict(name='LK1'), dict(name='LK2'), dict(name='LK3'), dict(name='LK4')]),
        ]
        for L in late: post('/api/rsvp/', L)
        after = check('after 3 late RSVPs')
        moved = sum(1 for g, t in base.items() if after.get(g) != t); print('      existing guests moved:', moved)

        # stress: keep adding late wheelchair / big families until something breaks
        rnd = random.Random(3); worst = 0
        for i in range(14):
            k = rnd.choice([4, 5, 6]); wc = i % 3 == 0
            gs = [dict(name=f'S{i}_{j}', needs_wheelchair=(wc and j == 0), is_grandparent=(i % 4 == 0 and j == 0), age_group='senior' if (i % 4 == 0 and j == 0) else 'adult') for j in range(k)]
            before = {a.guest_id: a.table_id for a in Assignment.objects.all()}
            post('/api/rsvp/', dict(name=f'Stress {i}', is_late=True, zone_pref='warm', guests=gs))
            now = {a.guest_id: a.table_id for a in Assignment.objects.all()}
            mv = sum(1 for g, t in before.items() if now.get(g) != t); worst = max(worst, mv)
            uns = Guest.objects.count() - len(now)
            if mv or uns: print(f'      stress {i}: party of {k}{" +wheelchair" if wc else ""} -> moved {mv}, unseated {uns}')
        print('      worst moves in one late RSVP:', worst)
        check('after stress')