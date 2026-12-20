"""Hall layout logic (pure Python). Decides which tables are cool or warm from where the
windows, air coolers and the open entrance door are, instead of tagging tables by hand.
Distances are in table-grid cells (neighbouring tables are 1 cell apart)."""
import math

WALL = 1.3    # side walls sit this many cells outside the outer tables
DOOR = 1.8    # entrance wall sits this many cells below the last row
COOL_D, WARM_D = 1.6, 3.1   # distance to nearest cool source: below = cool, above = warm

def features(tables):
    """Where the windows, coolers and door are. Sides are -1 (left wall) and +1 (right wall)."""
    if not tables: return dict(windows=[], coolers=[], door=None, bounds=None)
    xs = [t['x'] for t in tables]; ys = [t['y'] for t in tables]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys); rows = y1 - y0
    wy, y = [], y0 + 0.5
    while y <= y1 + 0.5: wy.append(y); y += 2
    cy = [y0 + rows * 0.25, y0 + rows * 0.75] if rows else [y0]
    return dict(windows=[[s, y] for s in (-1, 1) for y in wy], coolers=[[s, y] for s in (-1, 1) for y in cy],
                door=[(x0 + x1) / 2, y1 + DOOR], bounds=[x0, x1, y0, y1])

def cool_distance(t, f):
    x0, x1 = f['bounds'][0], f['bounds'][1]
    wx = lambda s: x0 - WALL if s < 0 else x1 + WALL
    d = min(math.hypot(t['x'] - wx(s), t['y'] - y) for s, y in f['windows'])          # open windows
    d = min(d, 0.9 * min(math.hypot(t['x'] - (wx(s) + (0.6 if s < 0 else -0.6)), t['y'] - y) for s, y in f['coolers']))  # coolers blow further
    return min(d, 1.3 * math.hypot(t['x'] - f['door'][0], t['y'] - f['door'][1]))      # open door

def assign_zones(tables):
    """{table_id: 'draughty' | 'neutral' | 'warm'}. 'draughty' is the cool zone."""
    f = features(tables)
    if not tables: return {}
    out = {}
    for t in tables:
        d = cool_distance(t, f)
        out[t['id']] = 'draughty' if d <= COOL_D else 'warm' if d >= WARM_D else 'neutral'
    return out