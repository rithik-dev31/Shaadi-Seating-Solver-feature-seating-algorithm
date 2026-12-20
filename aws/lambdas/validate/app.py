"""Step 1 of the workflow: check the payload before spending compute on it.

Input : {mode, guests, tables, constraints, existing, pinned}
Output: {valid, errors, warnings}
"""
GUEST_KEYS = ('id', 'party_id', 'name', 'age_group', 'is_grandparent', 'needs_wheelchair', 'is_late', 'rsvp')
TABLE_KEYS = ('id', 'capacity', 'zone', 'wheelchair_friendly')


def handler(event, _context=None):
    errors, warnings = [], []
    if event.get('mode') not in ('full', 'late'):
        errors.append("mode must be 'full' or 'late'")
    guests, tables = event.get('guests') or [], event.get('tables') or []
    cons = event.get('constraints') or []
    if not guests:
        errors.append('no guests to seat')
    if not tables:
        errors.append('no tables to seat guests at')
    for i, g in enumerate(guests):
        miss = [k for k in GUEST_KEYS if k not in g]
        if miss:
            errors.append(f'guest #{i} is missing {miss}')
    for i, t in enumerate(tables):
        miss = [k for k in TABLE_KEYS if k not in t]
        if miss:
            errors.append(f'table #{i} is missing {miss}')
    if errors:  # the checks below need well-formed rows
        return {'valid': False, 'errors': errors, 'warnings': warnings}

    gids, tids = {g['id'] for g in guests}, {t['id'] for t in tables}
    if len(gids) != len(guests):
        errors.append('duplicate guest ids')
    if len(tids) != len(tables):
        errors.append('duplicate table ids')
    for c in cons:
        if c.get('type') not in ('separate', 'together') or c.get('a') not in gids or c.get('b') not in gids:
            errors.append(f'bad constraint {c}')
    for name in ('existing', 'pinned'):
        for pair in event.get(name) or []:
            if len(pair) != 2 or pair[0] not in gids or pair[1] not in tids:
                errors.append(f'{name} has an unknown guest or table: {pair}')
    need = sum(2 if g['needs_wheelchair'] else 1 for g in guests)
    have = sum(t['capacity'] for t in tables)
    if need > have:
        warnings.append(f'{need} seats needed but only {have} exist; some guests will stay unseated')
    if any(g['needs_wheelchair'] for g in guests) and not any(t['wheelchair_friendly'] for t in tables):
        warnings.append('wheelchair guests present but no table is wheelchair friendly')
    return {'valid': not errors, 'errors': errors, 'warnings': warnings}
