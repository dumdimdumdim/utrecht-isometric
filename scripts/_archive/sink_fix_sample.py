"""Sample: seat buildings on local ground in two blocks (Wolvenplein, Lauwerhof).
New base = median ground height (streets/green/terrain triangle centroids) inside the building bbox + 3 m.
Walls: bottom vertices (y == old base) move to the new base; roofs and top are kept.
Updates public/data/buildings_meta.json (base, h) for the selected buildings only."""
import json, math, sys
import numpy as np
D = 'public/data'
CENTRES = [(413.0, -897.0), (-79.0, -729.0)]
R = 150.0
MARGIN = 3.0
meta = json.load(open(f'{D}/buildings_meta.json'))
sel = [b for b in meta if any(math.hypot(b['cx'] - x, b['cz'] - z) <= R for x, z in CENTRES)]
print('selected buildings', len(sel))
# ground triangles (scene coords) from the baked surfaces
pts = []
for n in ('terrain', 'streets', 'green'):
    a = np.fromfile(f'{D}/{n}.bin', dtype=np.float32).reshape(-1, 3, 9)
    pts.append(np.column_stack([a[:, :, 0].mean(1), a[:, :, 2].mean(1), a[:, :, 1].mean(1)]))
P = np.vstack(pts)
changed = []
big = []
MAXD = 1.0
cell_edits = {}
for b in sel:
    x0, x1 = b['minx'] - MARGIN, b['maxx'] + MARGIN
    z0, z1 = b['minz'] - MARGIN, b['maxz'] + MARGIN
    m = (P[:, 0] >= x0) & (P[:, 0] <= x1) & (P[:, 1] >= z0) & (P[:, 1] <= z1)
    if m.sum() < 3:
        continue
    newb = float(np.median(P[m, 2]))
    newb = max(0.5, min(newb, b['top'] - 2.0))
    old = b['base']
    if abs(newb - old) < 0.05:
        continue
    if abs(newb - old) > MAXD:
        big.append((b['id'], old, round(newb, 2)))
        continue
    cell_edits.setdefault(b['cell'], []).append((b, old, newb))
    b['base'] = round(newb, 2)
    b['h'] = round(b['top'] - newb, 2)
    changed.append((b['id'], old, round(newb, 2)))
# wall bins: move bottom vertices
for ck, items in cell_edits.items():
    path = f'{D}/cell_{ck}_w.bin'
    a = np.fromfile(path, dtype=np.float32).reshape(-1, 3, 9)
    for b, old, newb in items:
        sl = a[b['w0']: b['w0'] + b['wn']]
        for k in range(3):
            y = sl[:, :, 1] if False else sl[:, k, 1]
        ys = sl[:, :, 1]
        low = np.abs(ys - old) < 0.05
        ys[low] = newb
        sl[:, :, 1] = ys
        a[b['w0']: b['w0'] + b['wn']] = sl
    a.tofile(path)
    print('walls edited', path, len(items))
json.dump(meta, open(f'{D}/buildings_meta.json', 'w'), separators=(',', ':'))
print('changed', len(changed), 'skipped large', len(big))
for c in big[:15]: print('large', c)
for c in changed[:20]:
    print(c)
d = [round(new - old, 2) for _, old, new in changed]
if d: print('delta min/median/max', min(d), float(np.median(d)), max(d))
