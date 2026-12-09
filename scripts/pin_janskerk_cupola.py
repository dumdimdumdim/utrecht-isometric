"""Janskerk (Janskerkhof 26): white octagonal belfry with a dome on the choir ridge.

Photo (east end): a small white belfry with a domed cap and weathervane on the ridge
of the choir. Pand 0344100000078584 (3DBAG LoD2.2, nave + choir, 3DBAG roof max
x ~ 162-166 m at the east end, ridge y ~ 26-30 m). The belfry stands on the choir
ridge there: octagonal drum, hemispherical white dome, small finial.
Copy-only: run with DATA_DIR pointing at a copy of public/data. Idempotent via a marker.
Run from the repo root:  DATA_DIR=/path/to/copy python3 scripts/pin_janskerk_cupola.py
"""
import json, math, os
import numpy as np

D = os.environ.get('DATA_DIR', 'public/data')
PAND = 'NL.IMBAG.Pand.0344100000078584'
CX, CZ = 162.8, -480.7        # choir ridge point at the east end (local metres, same frame as the scene)
WHITE = (0.93, 0.92, 0.88)
DARK = (0.33, 0.35, 0.38)
MARK = os.path.join(D, 'janskerk_cupola.json')

if os.path.exists(MARK):
    print('janskerk cupola already applied:', json.load(open(MARK)))
    raise SystemExit(0)

meta = json.load(open(f'{D}/buildings_meta.json'))
b = next(x for x in meta if x['id'] == PAND)
f = f'{D}/cell_{b["cell"]}_r.bin'
A = np.fromfile(f, dtype=np.float32).reshape(-1, 27)
R = A[b['r0']:b['r0'] + b['rn']].reshape(-1, 3, 9)
c = R[:, :, [0, 1, 2]].mean(1)
near = c[np.hypot(c[:, 0] - CX, c[:, 2] - CZ) < 4.0]
Y0 = float(near[:, 1].max()) if len(near) else 29.9

new = []
def tri(a, b_, c_, col):
    n = np.cross(b_ - a, c_ - a); l = np.linalg.norm(n) or 1; n = n / l
    new.append([*a, *n, *col, *b_, *n, *col, *c_, *n, *col])

SEG = 8
def ring(r, y, i):
    a = 2 * math.pi * i / SEG
    return np.array([CX + r * math.cos(a), y, CZ + r * math.sin(a)])
# drum 2.6 m tall, radius 1.4
R_DRUM, H_DRUM = 1.4, 2.6
for i in range(SEG):
    a0, a1 = i, (i + 1) % SEG
    p0, p1 = ring(R_DRUM, Y0, a0), ring(R_DRUM, Y0, a1)
    q0, q1 = ring(R_DRUM, Y0 + H_DRUM, a0), ring(R_DRUM, Y0 + H_DRUM, a1)
    tri(p0, p1, q1, WHITE); tri(p0, q1, q0, WHITE)
# dome: hemisphere on the drum top, 4 rings
Yd = Y0 + H_DRUM
for k in range(4):
    p0, p1 = math.pi / 2 * k / 4, math.pi / 2 * (k + 1) / 4
    P = lambda p, i: np.array([CX + R_DRUM * math.cos(p) * math.cos(2 * math.pi * i / SEG), Yd + R_DRUM * 1.2 * math.sin(p), CZ + R_DRUM * math.cos(p) * math.sin(2 * math.pi * i / SEG)])
    for i in range(SEG):
        tri(P(p0, i), P(p1, i), P(p1, (i + 1) % SEG), WHITE)
        tri(P(p0, i), P(p1, (i + 1) % SEG), P(p0, (i + 1) % SEG), WHITE)
# finial: thin dark pole from dome top
top = Yd + R_DRUM * 1.2
for i in range(4):
    a0, a1 = 2 * math.pi * i / 4, 2 * math.pi * (i + 1) / 4
    tri(np.array([CX, top, CZ]), np.array([CX + 0.12 * math.cos(a0), top + 1.5, CZ + 0.12 * math.sin(a0)]), np.array([CX + 0.12 * math.cos(a1), top + 1.5, CZ + 0.12 * math.sin(a1)]), DARK)

if new:
    A = np.vstack([A, np.array(new, np.float32)])
    A.tofile(f)

man = json.load(open(f'{D}/manifest.json'))
for key in man['cells']:
    for s_ in ('w', 'r'):
        man['cells'][key][s_] = os.path.getsize(f'{D}/cell_{key}_{s_}.bin') // 36
json.dump(man, open(f'{D}/manifest.json', 'w'))
info = {'pand': PAND, 'ridge_y': round(Y0, 2), 'at': [CX, CZ], 'top_m': round(top + 1.5, 2), 'triangles': len(new)}
json.dump(info, open(MARK, 'w'))
print('janskerk cupola', info)
