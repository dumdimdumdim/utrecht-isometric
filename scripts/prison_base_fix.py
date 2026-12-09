"""One-building fix: prison Wolvenplein (NL.IMBAG.Pand.0344100000073654).
Its wall bottom sits on one flat base (the local ground median), but the ground under it varies
1.0-3.3 m (street side high, canal side low). This moves only its bottom wall vertices to the local
ground height (median of ground triangle centroids within 4 m of each vertex), clamped to
[base-1.5, base+1.5]. Roofs, top and the other buildings are not touched; base in meta is kept."""
import json, os
import numpy as np
from collections import defaultdict
D = os.environ.get('DATA_DIR', 'public/data')   # build dir when run by prison_patches.py
BID = 'NL.IMBAG.Pand.0344100000073654'
meta = json.load(open(f'{D}/buildings_meta.json'))
b = next(x for x in meta if x['id'] == BID)
if b.get('base_fix'):   # already applied: the selection below would move the fixed vertices again
    print('base_fix already applied, skip'); raise SystemExit(0)
P = []
for n in ('terrain', 'streets', 'green'):
    t = np.fromfile(f'{D}/{n}.bin', dtype=np.float32).reshape(-1, 3, 9)
    P.append(np.column_stack([t[:, :, 0].mean(1), t[:, :, 2].mean(1), t[:, :, 1].mean(1)]))
P = np.vstack(P)
G = 4.0
grid = defaultdict(list)
for x, z, y in P:
    grid[(int(np.floor(x / G)), int(np.floor(z / G)))].append(y)
path = f'{D}/cell_{b["cell"]}_w.bin'
a = np.fromfile(path, dtype=np.float32).reshape(-1, 3, 9)
sl = a[b['w0']: b['w0'] + b['wn']]
moved = []
for t in range(sl.shape[0]):
    for k in range(3):
        if abs(sl[t, k, 1] - b['base']) > 0.05:
            continue
        x, z = float(sl[t, k, 0]), float(sl[t, k, 2])
        ys = []
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                ys += grid.get((int(np.floor(x / G)) + dx, int(np.floor(z / G)) + dz), [])
        if not ys:
            continue
        g = float(np.median(ys))
        g = min(max(g, b['base'] - 1.5), b['base'] + 1.5)
        moved.append(g)
        sl[t, k, 1] = g
a[b['w0']: b['w0'] + b['wn']] = sl
a.tofile(path)
b['base_fix'] = True   # marker, read by the guard above
json.dump(meta, open(f'{D}/buildings_meta.json', 'w'), separators=(',', ':'))
print('moved vertices', len(moved), 'range', round(min(moved), 2) if moved else None, round(max(moved), 2) if moved else None)
