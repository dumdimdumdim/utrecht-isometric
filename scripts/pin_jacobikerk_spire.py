"""Jacobikerk (Jacobskerkhof 22): raise the tower spire to 63 m (owner's figure).

The 3DBAG LoD2.2 roof of Pand 0344100000027479 ends at the tower top (y ~ 44.7 m).
This adds a slate octagonal spire from that top to 63.0 m on the tower centre.
Run with DATA_DIR pointing at a COPY of public/data (default public/data is never
touched without the owner's yes). Idempotent: a second run finds the spire and stops.
Run from the repo root:  DATA_DIR=/path/to/copy python3 scripts/pin_jacobikerk_spire.py
"""
import json, math, os
import numpy as np

D = os.environ.get('DATA_DIR', 'public/data')
PAND = 'NL.IMBAG.Pand.0344100000027479'
SPIRE_TOP = 63.0
SLATE = (0.565, 0.565, 0.533)
SEG = 8
RADIUS = 4.0

meta = json.load(open(f'{D}/buildings_meta.json'))
b = next(x for x in meta if x['id'] == PAND)
cell, r0, rn = b['cell'], b['r0'], b['rn']
f = f'{D}/cell_{cell}_r.bin'
A = np.fromfile(f, dtype=np.float32).reshape(-1, 27)
R = A[r0:r0 + rn]
c = (R[:, 0:3] + R[:, 9:12] + R[:, 18:21]) / 3
y0 = float(c[:, 1].max())
VY = A[:, [1, 10, 19]]                      # y of the three vertices of each triangle
already = bool(np.any(np.abs(VY - SPIRE_TOP) < 0.01))
if already or y0 >= SPIRE_TOP - 0.5:
    print('spire already present (roof top', round(y0, 2), '), nothing to do')
    raise SystemExit(0)
top_pts = c[c[:, 1] > y0 - 0.5]
cx, cz = float(top_pts[:, 0].mean()), float(top_pts[:, 2].mean())

tris = []
def tri(a, bb, cc, col):
    n = np.cross(np.subtract(bb, a), np.subtract(cc, a)); l = np.linalg.norm(n) or 1; n = n / l
    tris.append([*a, *n, *col, *bb, *n, *col, *cc, *n, *col])
apex = (cx, SPIRE_TOP, cz)
for i in range(SEG):
    a0, a1 = 2 * math.pi * i / SEG, 2 * math.pi * (i + 1) / SEG
    p0 = (cx + RADIUS * math.cos(a0), y0, cz + RADIUS * math.sin(a0))
    p1 = (cx + RADIUS * math.cos(a1), y0, cz + RADIUS * math.sin(a1))
    tri(p0, apex, p1, SLATE)

A = np.vstack([A, np.array(tris, np.float32)])
A.tofile(f)

man = json.load(open(f'{D}/manifest.json'))
for key in man['cells']:
    for s_ in ('w', 'r'):
        man['cells'][key][s_] = os.path.getsize(f'{D}/cell_{key}_{s_}.bin') // 36
json.dump(man, open(f'{D}/manifest.json', 'w'))
print('Jacobikerk spire: tower top', round(y0, 2), 'm, centre', round(cx, 1), round(cz, 1), '-> apex', SPIRE_TOP, 'm; triangles', len(tris))
