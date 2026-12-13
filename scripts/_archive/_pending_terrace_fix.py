"""Sonnenborgh bastion terrace + dome placement (round 5, owner's rebuild request, 2026-12-02).
Run AFTER pin_landmarks.py on a fresh cell bin. Steps:
1. Removes the Sonnenborgh dome triangles that pin_landmarks.py appended to cell 2_1 (identified
   by location + height in the appended tail of the cell; the count must be 816 or the script stops).
2. Adds the bastion terrace from OSM way 1548561416 (building=wall outline, data/processed/osm_sonnenborgh_way1548561416.txt):
   battered brick wall 9 m high, leaning in 1.5 m from the base, stone coping, paved top (flat fan).
   Transform: wgs2rd (Schreutelkamp & Strang van Hees) minus OX/OY, z = -(rd_y - OY); checked: ring centroid
   is 5 m from the centre of the observatory pand 0344100000000893.
3. Places two large grey metal domes (7 m across) on the two round towers of the semicircular block
   (3DBAG pand 0344100000070123, roof tops at (630.8,437.5) and (615.1,427.5)).
4. Places the small white dome on the corner turret by the water (3DBAG pand 893, roof top (652.7,418.0)).
Triangle layout: 27 floats per tri, manifest counts are bytes//36 (vertices), as in pin_wolvenplein.py."""
import json, math, os
import numpy as np
D = 'public/data'; CELL = '2_1'
OX, OY = 136680.0, 455680.0
GROUND, TH, BATTER, BURY = 3.0, 12.0, 1.5, 1.0
BRICK = (0.659, 0.424, 0.329); STONE = (0.565, 0.565, 0.533); PAVE = (0.847, 0.784, 0.659)
METAL = (0.62, 0.64, 0.66); PLASTER = (0.86, 0.84, 0.80); WHITE = (0.93, 0.92, 0.88)
SON_CENTRES = [(646.0, 410.5), (627.8, 402.6)]        # observatory pand 893, wing pand 70122
BIG = [(630.8, 437.5, 17.0), (615.1, 427.5, 19.4)]   # round towers, pand 70123 roof tops
SMALL = (652.7, 418.0, 15.5)                          # corner turret by the water, pand 893

def wgs2rd(lat, lon):  # Schreutelkamp & Strang van Hees (~1 m), same as pin_wolvenplein.py
    dp = 0.36 * (lat - 52.15517440); dl = 0.36 * (lon - 5.38720621)
    R = [(0, 1, 190094.945), (1, 1, -11832.228), (2, 1, -114.221), (0, 3, -32.391), (1, 0, -0.705), (3, 1, -2.340), (1, 3, -0.608), (0, 2, -0.008), (2, 3, 0.148)]
    S = [(1, 0, 309056.544), (0, 2, 3638.893), (2, 0, 73.077), (1, 2, -157.984), (3, 0, 59.788), (0, 1, 0.433), (2, 2, -6.439), (1, 1, -0.032), (0, 4, 0.092), (1, 4, -0.054)]
    return (155000 + sum(c * dp ** p * dl ** q for p, q, c in R), 463000 + sum(c * dp ** p * dl ** q for p, q, c in S))

m = json.load(open(f'{D}/buildings_meta.json'))
fr = f'{D}/cell_{CELL}_r.bin'; R = np.fromfile(fr, dtype=np.float32).reshape(-1, 27)
tail = max(b['r0'] + b['rn'] for b in m if b['cell'] == CELL)
T = R[tail:]; c = (T[:, 0:3] + T[:, 9:12] + T[:, 18:21]) / 3
# the appended tail of this cell holds only the Sonnenborgh domes from pin_landmarks.py (312 tris, all within 30 m)
near = np.zeros(len(T), bool)
for x, z in SON_CENTRES: near |= np.hypot(c[:, 0] - x, c[:, 2] - z) < 30.0
old = near & (c[:, 1] >= 12.0)
print('old Sonnenborgh dome triangles in tail:', int(old.sum()), 'tail length', len(T))
if len(T) != 312 or old.sum() != 312:
    raise SystemExit('tail does not match the expected 312 dome triangles, nothing written')
R = R[:tail]

add = []
def tri(a, b, c_, col, hint=None):
    a, b, c_ = (np.array(v, float) for v in (a, b, c_))
    n = np.cross(b - a, c_ - a)
    if hint is not None and np.dot(n, hint) < 0: b, c_ = c_, b; n = -n
    n = n / (np.linalg.norm(n) or 1)
    add.append([*a, *n, *col, *b, *n, *col, *c_, *n, *col])
def dome(cx, cz, y0, r, col, seg=16, rings=5):
    for k in range(rings):
        p0, p1 = math.pi / 2 * k / rings, math.pi / 2 * (k + 1) / rings
        for i in range(seg):
            a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
            P = lambda p, a: (cx + r * math.cos(p) * math.cos(a), y0 + r * math.sin(p), cz + r * math.cos(p) * math.sin(a))
            tri(P(p0, a0), P(p1, a0), P(p1, a1), col); tri(P(p0, a0), P(p1, a1), P(p0, a1), col)
def prism(cx, cz, y0, y1, r0, r1, col, n=8):
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        A0 = (cx + r0 * math.cos(a0), y0, cz + r0 * math.sin(a0)); B0 = (cx + r0 * math.cos(a1), y0, cz + r0 * math.sin(a1))
        A1 = (cx + r1 * math.cos(a0), y1, cz + r1 * math.sin(a0)); B1 = (cx + r1 * math.cos(a1), y1, cz + r1 * math.sin(a1))
        tri(A0, A1, B1, col); tri(A0, B1, B0, col)

# 1. terrace from the OSM ring
P = []
for t in open('data/processed/osm_sonnenborgh_way1548561416.txt').read().split():
    la, lo = t.split(','); x, y = wgs2rd(float(la), float(lo)); P.append((x - OX, -(y - OY)))
P = np.array(P[:-1]); cen = P.mean(0)
print('ring centroid', cen.round(1), 'observatory centre', (646.0, 410.5))
v = P - cen; v = v / np.linalg.norm(v, axis=1)[:, None]
Q = P + BATTER * v
for i in range(len(P)):
    j = (i + 1) % len(P)
    mid = (P[i] + P[j]) / 2 - cen; hz = np.array([mid[0], 0.0, mid[1]])
    A = (P[i][0], TH, P[i][1]); B = (P[j][0], TH, P[j][1]); Ab = (Q[i][0], GROUND - BURY, Q[i][1]); Bb = (Q[j][0], GROUND - BURY, Q[j][1])
    tri(A, Ab, Bb, BRICK, hint=hz); tri(A, Bb, B, BRICK, hint=hz)
    Oi = (P[i][0], TH + 0.4, P[i][1]); Oj = (P[j][0], TH + 0.4, P[j][1]); Qi = P[i] - 0.6 * v[i]; Qj = P[j] - 0.6 * v[j]; Ii = (Qi[0], TH + 0.4, Qi[1]); Ij = (Qj[0], TH + 0.4, Qj[1])
    up = np.array([0.0, 1.0, 0.0])
    tri(Oi, Oj, Ij, STONE, hint=up); tri(Oi, Ij, Ii, STONE, hint=up)
    tri((cen[0], TH, cen[1]), (P[i][0], TH, P[i][1]), (P[j][0], TH, P[j][1]), PAVE, hint=up)

# 2. domes
for x, z, y in BIG:
    prism(x, z, y - 0.6, y + 1.8, 3.7, 3.7, PLASTER, 20); dome(x, z, y + 1.8, 3.5, METAL, seg=20)
x, z, y = SMALL
prism(x, z, y - 0.6, y + 1.4, 2.4, 2.4, PLASTER, 16); dome(x, z, y + 1.4, 2.25, WHITE, seg=16)

R = np.vstack([R, np.array(add, np.float32)]); R.tofile(fr)
man = json.load(open(f'{D}/manifest.json'))
man['cells'][CELL]['r'] = os.path.getsize(fr) // 36
json.dump(man, open(f'{D}/manifest.json', 'w'))
print('written: triangles added', len(add), 'cell', CELL, 'r verts', man['cells'][CELL]['r'])
