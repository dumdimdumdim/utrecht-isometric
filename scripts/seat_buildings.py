"""Build step: seat buildings on the ground they stand on, computed from the baked terrain.

For each building (default: the two sample blocks, --all for the whole city):
  new base = median height of the ground surfaces (terrain, streets, green; triangle centroids)
             inside the building bbox + 3 m, clamped to [0.5, top - 2];
  wall bottom vertices sitting on the previous base (|y - base| < 0.05) move to the new base;
  roofs and top are kept; meta base/h are updated.
Changes above 1 m are not applied (listed as skipped). Idempotent: a second run on the same data
changes nothing. Run after terrain.bin / streets.bin / green.bin are baked (scripts/process.py,
scripts/water.py); the facade openings (scripts/facades.js, src/facades.js) read base at runtime,
so the ground-floor sill (0.95 m above base) follows automatically.

Usage: python3 scripts/seat_buildings.py [--all] [--ids=FILE] [--maxd=METRES]
  --ids=FILE   only buildings whose index (position in buildings_meta.json) is listed in FILE (JSON list)
  --maxd=M     largest change applied (default 1.0 m); larger changes are listed as skipped
  --pct=P      ground percentile used as base (default 50 = median; sloped plots may use a low value)
"""
import json
import math
import os
import sys
from collections import defaultdict
import numpy as np

D = os.environ.get('DATA_DIR', 'public/data')   # build dir when run by the build chain
CENTRES = [(413.0, -897.0), (-79.0, -729.0)]   # sample blocks
R = 150.0
MARGIN = 3.0
ALL = '--all' in sys.argv
STAT = next((float(a.split('=', 1)[1]) for a in sys.argv if a.startswith('--pct=')), 50.0)  # ground percentile
IDS_FILE = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--ids=')), None)
MAXD = next((float(a.split('=', 1)[1]) for a in sys.argv if a.startswith('--maxd=')), 1.0)

meta = json.load(open(f'{D}/buildings_meta.json'))
if IDS_FILE:
    sel = json.load(open(IDS_FILE))
elif ALL:
    sel = list(range(len(meta)))
else:
    sel = [i for i, b in enumerate(meta)
           if any(math.hypot(b['cx'] - x, b['cz'] - z) <= R for x, z in CENTRES)]
print('buildings selected', len(sel), '(all)' if ALL else '(two sample blocks)')

# ground: centroids of terrain, streets, green triangles
pts = []
for n in ('terrain', 'streets', 'green'):
    t = np.fromfile(f'{D}/{n}.bin', dtype=np.float32).reshape(-1, 3, 9)
    pts.append(np.column_stack([t[:, :, 0].mean(1), t[:, :, 2].mean(1), t[:, :, 1].mean(1)]))
P = np.vstack(pts)
G = 10.0
grid = defaultdict(list)
for i, (x, z) in enumerate(P[:, :2]):
    grid[(int(math.floor(x / G)), int(math.floor(z / G)))].append(i)
grid = {k: np.array(v) for k, v in grid.items()}

def ground_median(b):
    x0, x1 = b['minx'] - MARGIN, b['maxx'] + MARGIN
    z0, z1 = b['minz'] - MARGIN, b['maxz'] + MARGIN
    gx0, gx1 = int(math.floor(x0 / G)), int(math.floor(x1 / G))
    gz0, gz1 = int(math.floor(z0 / G)), int(math.floor(z1 / G))
    idx = [grid[(gx, gz)] for gx in range(gx0, gx1 + 1) for gz in range(gz0, gz1 + 1) if (gx, gz) in grid]
    if not idx:
        return None
    idx = np.concatenate(idx)
    q = P[idx]
    m = (q[:, 0] >= x0) & (q[:, 0] <= x1) & (q[:, 1] >= z0) & (q[:, 1] <= z1)
    if m.sum() < 3:
        return None
    return float(np.percentile(q[m, 2], STAT))

edits = defaultdict(list)     # cell -> [(b, old, new)]
changed = skipped_large = 0
for i in sel:
    b = meta[i]
    g = ground_median(b)
    if g is None:
        continue
    new = max(0.5, min(g, b['top'] - 2.0))
    old = b['base']
    d = new - old
    if abs(d) < 0.05:
        continue
    if abs(d) > MAXD:
        skipped_large += 1
        continue
    edits[b['cell']].append((b, old, new))
    b['base'] = round(new, 2)
    b['h'] = round(b['top'] - new, 2)
    changed += 1

for ck, items in edits.items():
    path = f'{D}/cell_{ck}_w.bin'
    a = np.fromfile(path, dtype=np.float32).reshape(-1, 3, 9)
    for b, old, new in items:
        sl = a[b['w0']: b['w0'] + b['wn']]
        ys = sl[:, :, 1]
        ys[np.abs(ys - old) < 0.05] = new
        sl[:, :, 1] = ys
        a[b['w0']: b['w0'] + b['wn']] = sl
    a.tofile(path)
    print('walls seated', path, len(items))

json.dump(meta, open(f'{D}/buildings_meta.json', 'w'), separators=(',', ':'))
print('base changed', changed, 'skipped (>1 m)', skipped_large)
