"""Step 2: run the pure-Python seating engine (solver/engine.py is copied in at build time).

Guest/table ids travel as [guest_id, table_id] pairs because JSON object keys are always strings.
"""
from solver.engine import solve, resolve


def handler(event, _context=None):
    mode = event['mode']
    existing = {int(g): int(t) for g, t in event.get('existing') or []}
    pinned = {int(g): int(t) for g, t in event.get('pinned') or []}
    args = (event['guests'], event['tables'], event.get('constraints') or [])
    res = resolve(*args, existing, pinned) if mode == 'late' else solve(*args, pinned)
    plan = res['assignments']
    return {
        'mode': mode,
        'assignments': sorted([g, t] for g, t in plan.items()),
        'warnings': res['warnings'],
        'unseated': res['unseated'],
        'unseated_count': len(res['unseated']),
        'moves': sum(1 for g, t in plan.items() if g in existing and existing[g] != t),
    }
