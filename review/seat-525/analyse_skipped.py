"""Read-only: find the buildings skipped by seat_buildings.py (|delta| > 1 m) and group them."""
import json, math, sys
from collections import defaultdict, Counter
import numpy as np

D = 'public/data'
MARGIN, G = 3.0, 10.0
meta = json.load(open(f'{D}/buildings_meta.json'))

pts, src = [], []
for k, n in enumerate(('terrain', 'streets', 'green')):
    t = np.fromfile(f'{D}/{n}.bin', dtype=np.float32).reshape(-1, 3, 9)
    c = np.column_stack([t[:, :, 0].mean(1), t[:, :, 2].mean(1), t[:, :, 1].mean(1)])
    pts.append(c); src.append(np.full(len(c), k))
P = np.vstack(pts); S = np.concatenate(src)
grid = defaultdict(list)
for i, (x, z) in enumerate(P[:, :2]):
    grid[(int(math.floor(x / G)), int(math.floor(z / G)))].append(i)
grid = {k: np.array(v) for k, v in grid.items()}

rows = []
for i, b in enumerate(meta):
    x0, x1 = b['minx'] - MARGIN, b['maxx'] + MARGIN
    z0, z1 = b['minz'] - MARGIN, b['maxz'] + MARGIN
    idx = [grid[(gx, gz)] for gx in range(int(math.floor(x0 / G)), int(math.floor(x1 / G)) + 1)
           for gz in range(int(math.floor(z0 / G)), int(math.floor(z1 / G)) + 1) if (gx, gz) in grid]
    if not idx:
        g = None; n = 0; p10 = p90 = None; comp = {}
    else:
        idx = np.concatenate(idx); q = P[idx]; s = S[idx]
        m = (q[:, 0] >= x0) & (q[:, 0] <= x1) & (q[:, 1] >= z0) & (q[:, 1] <= z1)
        n = int(m.sum())
        if n < 3:
            g = None; p10 = p90 = None; comp = {}
        else:
            hz = q[m, 2]; g = float(np.median(hz))
            p10, p90 = float(np.percentile(hz, 10)), float(np.percentile(hz, 90))
            comp = dict(Counter(s[m].tolist()))
    delta = None if g is None else max(0.5, min(g, b['top'] - 2.0)) - b['base']
    rows.append(dict(i=i, id=b['id'], cell=b['cell'], base=b['base'], top=b['top'], h=b['h'],
                     floors=b['floors'], roof=b['roof'], jaar=b['jaar'],
                     w=round(b['maxx'] - b['minx'], 1), d=round(b['maxz'] - b['minz'], 1),
                     ground=None if g is None else round(g, 2), n=n,
                     spread=None if p10 is None else round(p90 - p10, 2),
                     comp=comp, delta=None if delta is None else round(delta, 2),
                     cx=b['cx'], cz=b['cz']))

big = [r for r in rows if r['delta'] is not None and abs(r['delta']) > 1.0]
nog = [r for r in rows if r['ground'] is None]
print('total', len(rows), 'skipped(>1m)', len(big), 'no ground', len(nog))
print('sign', Counter('+' if r['delta'] > 0 else '-' for r in big))
print('ground-source mix', Counter(tuple(sorted(r['comp'].keys())) for r in big).most_common(6))
sp = sorted(r['spread'] for r in big if r['spread'] is not None)
print('spread p10/p50/p90', np.percentile(sp, [10, 50, 90]).round(2))
print('delta quantiles', np.percentile([r['delta'] for r in big], [0, 10, 50, 90, 100]).round(2))
print('cells', Counter(r['cell'] for r in big).most_common(12))
print('h quantiles', np.percentile([r['h'] for r in big], [10, 50, 90]).round(1))
print('roof', Counter(r['roof'] for r in big))
json.dump(rows, open('review/seat-525/rows.json', 'w'))
json.dump([r['i'] for r in big], open('review/seat-525/skipped_idx.json', 'w'))
