"""Stadhuis Utrecht (Stadhuisbrug 1, BAG point 136667.4 / 455963.8 RD): classical canal facade.

Pand 0344100000016958 (3DBAG LoD2.2) has a flat-topped canal front. The Oudegracht
facade is the ground edge nearest the BAG point that faces the water (found from the
wall bottom edges). This adds, on that facade only: a stone triangular pediment and
four round columns in front of the centre bay. Copy-only: run with DATA_DIR pointing
at a copy of public/data. Idempotent via a marker file in DATA_DIR.
Run from the repo root:  DATA_DIR=/path/to/copy python3 scripts/pin_stadhuis_facade.py
"""
import json, math, os
import numpy as np

D = os.environ.get('DATA_DIR', 'public/data')
PAND = 'NL.IMBAG.Pand.0344100000016958'
BAG_POINT = np.array([-12.6, -283.8])     # Stadhuisbrug 1, RD minus origin (136680, 455680)
WATER_POINT = np.array([-20.0, -278.4])   # nearest Oudegracht water centroid
STONE = (0.80, 0.76, 0.66)
COLUMN = (0.86, 0.83, 0.74)
MARK = os.path.join(D, 'stadhuis_facade.json')

if os.path.exists(MARK):
    print('stadhuis facade already applied:', json.load(open(MARK)))
    raise SystemExit(0)

meta = json.load(open(f'{D}/buildings_meta.json'))
b = next(x for x in meta if x['id'] == PAND)
cell = b['cell']
f = f'{D}/cell_{cell}_w.bin'
A = np.fromfile(f, dtype=np.float32).reshape(-1, 27)
Wt = A[b['w0']:b['w0'] + b['wn']].reshape(-1, 3, 9)
ground = b['base']

# ground edges (both ends on the bottom ring) -> pick the one nearest the BAG point on the water side
edges = []
for t in Wt:
    for i in range(3):
        p, q = t[i][[0, 2]], t[(i + 1) % 3][[0, 2]]
        if abs(t[i][1] - ground) < 0.05 and abs(t[(i + 1) % 3][1] - ground) < 0.05 and np.hypot(*(p - q)) > 0.5:
            edges.append((p.copy(), q.copy()))
# chain the edges that lie along one facade: those within 1.5 m of the nearest edge with the same direction
def dist_pt_seg(x, p, q):
    v = q - p; t = np.clip(np.dot(x - p, v) / np.dot(v, v), 0, 1)
    return np.linalg.norm(x - (p + t * v))
best = min(edges, key=lambda e: dist_pt_seg(BAG_POINT, *e))
d0 = (best[1] - best[0]) / np.linalg.norm(best[1] - best[0])
mid0 = (best[0] + best[1]) / 2
nrm0 = np.array([-d0[1], d0[0]])
chain = []
for e in edges:
    de = (e[1] - e[0]) / np.linalg.norm(e[1] - e[0])
    m_ = (e[0] + e[1]) / 2
    if abs(np.dot(de, d0)) > 0.97 and abs(np.dot(m_ - mid0, nrm0)) < 1.0 and abs(np.dot(m_ - mid0, d0)) < 30:
        chain.append(e)
pts = np.array([e[0] for e in chain] + [e[1] for e in chain])
origin = pts.mean(0)
# principal axis of the facade line
u, s, vt = np.linalg.svd(pts - origin)
axis = vt[0]
if np.dot(axis, d0) < 0:
    axis = -axis
normal = np.array([axis[1], -axis[0]])
if np.dot(normal, WATER_POINT - origin) < 0:
    normal = -normal
lo = float(np.min((pts - origin) @ axis)); hi = float(np.max((pts - origin) @ axis))
L = hi - lo
# eave height along this facade: wall top near the facade line (lower than the ridge)
near = []
for t in Wt:
    for v in t:
        if abs(((v[[0, 2]] - origin) @ normal)) < 1.5:
            near.append(v[1])
eave = float(np.percentile(near, 90)) if near else b['top'] - 6

def P(s_along, h, off):
    return np.array([origin[0] + axis[0] * s_along + normal[0] * off, h, origin[1] + axis[1] * s_along + normal[1] * off])

new = []
def tri(a, bb, cc, col):
    n = np.cross(bb - a, cc - a); l = np.linalg.norm(n) or 1; n = n / l
    new.append([*a, *n, *col, *bb, *n, *col, *cc, *n, *col])

# pediment: flat triangle on the facade plane, centre bay (middle 50 % of the facade), 3 m high
ps = [lo + 0.25 * L, lo + 0.5 * L, lo + 0.75 * L]
off = 0.25
base_l, base_r, apex = P(ps[0], eave, off), P(ps[2], eave, off), P(ps[1], eave + 3.0, off)
tri(base_l, base_r, apex, STONE)
tri(base_l + np.array([0, 0.3, 0]), apex + np.array([0, 0.3, 0]), base_r + np.array([0, 0.3, 0]), STONE)
# four round columns in front of the centre bay
SEG = 12
for t_ in (0.36, 0.45, 0.55, 0.64):
    s_ = lo + t_ * L
    c = P(s_, ground, 1.3)
    ctop = P(s_, eave, 1.3)
    r = 0.5
    for i in range(SEG):
        a0, a1 = 2 * math.pi * i / SEG, 2 * math.pi * (i + 1) / SEG
        def ring(a, y):
            return np.array([c[0] + r * math.cos(a) * axis[0] + r * math.sin(a) * normal[0], y,
                             c[2] + r * math.cos(a) * axis[1] + r * math.sin(a) * normal[1]])
        A0, A1 = ring(a0, ground), ring(a1, ground)
        B0, B1 = ring(a0, eave), ring(a1, eave)
        tri(A0, B0, B1, COLUMN); tri(A0, B1, A1, COLUMN)

if new:
    A = np.vstack([A, np.array(new, np.float32)])
    A.tofile(f)

man = json.load(open(f'{D}/manifest.json'))
for key in man['cells']:
    for s_ in ('w', 'r'):
        man['cells'][key][s_] = os.path.getsize(f'{D}/cell_{key}_{s_}.bin') // 36
json.dump(man, open(f'{D}/manifest.json', 'w'))
info = {'pand': PAND, 'facade_len_m': round(L, 2), 'eave_y': round(eave, 2), 'normal': [round(float(x), 3) for x in normal], 'triangles': len(new)}
json.dump(info, open(MARK, 'w'))
print('stadhuis facade', info)
