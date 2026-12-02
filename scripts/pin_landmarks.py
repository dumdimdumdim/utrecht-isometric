"""Round 2 (item 5): simple add-on models for landmarks the 3DBAG mesh flattens, appended to the
roof bin of their cell (after every building range). Shapes are approximations to be checked
against photos:
- Sterrenwacht Sonnenborgh: three telescope domes on the observatory roof
- Sint-Willibrordkerk: slate spire on the tower top
- Nicolaikerk: pyramid spires on the two tower tops (the LoD1.3 tower is flat)
- watertoren Lauwerhof: low conical roof with a small lantern
- Stadskraan (treadwheel crane, 2023 reconstruction): timber crane house with conical roof and jib
Run after pin_houses.py."""
import json, math, numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union
D = 'public/data'
m = json.load(open(f'{D}/buildings_meta.json')); byid = {b['id']: b for b in m}
SLATE = (0.565, 0.565, 0.533); COPPER = (0.53, 0.68, 0.62); WHITE = (0.93, 0.92, 0.88); TIMBER = (0.45, 0.33, 0.24); BRICK = (0.659, 0.424, 0.329)
add = {}
def tri(cell, a, b, c, col):
    n = np.cross(np.subtract(b, a), np.subtract(c, a)); l = np.linalg.norm(n) or 1; n = n / l
    add.setdefault(cell, []).append([*a, *n, *col, *b, *n, *col, *c, *n, *col])
def cone(cell, cx, cz, y0, r, h, col, seg=16, y_top=None):
    top = (cx, y_top if y_top is not None else y0 + h, cz)
    for i in range(seg):
        a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        tri(cell, (cx + r * math.cos(a0), y0, cz + r * math.sin(a0)), top, (cx + r * math.cos(a1), y0, cz + r * math.sin(a1)), col)
def dome(cell, cx, cz, y0, r, col, seg=16, rings=5):
    for k in range(rings):
        p0, p1 = math.pi / 2 * k / rings, math.pi / 2 * (k + 1) / rings
        for i in range(seg):
            a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
            P = lambda p, a: (cx + r * math.cos(p) * math.cos(a), y0 + r * math.sin(p), cz + r * math.cos(p) * math.sin(a))
            tri(cell, P(p0, a0), P(p1, a0), P(p1, a1), col); tri(cell, P(p0, a0), P(p1, a1), P(p0, a1), col)
def cylinder(cell, cx, cz, y0, y1, r, col, seg=16):
    for i in range(seg):
        a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        A = (cx + r * math.cos(a0), y0, cz + r * math.sin(a0)); B = (cx + r * math.cos(a1), y0, cz + r * math.sin(a1))
        tri(cell, A, (A[0], y1, A[2]), (B[0], y1, B[2]), col); tri(cell, A, (B[0], y1, B[2]), B, col)
def box(cell, x0, x1, y0, y1, z0, z1, col):
    V = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (1, 5, 7, 3), (0, 2, 6, 4)):
        a, b, c, d = (V[i] for i in f); tri(cell, a, b, c, col); tri(cell, a, c, d, col)
def roof_tris(b):
    A = np.fromfile(f"{D}/cell_{b['cell']}_r.bin", dtype=np.float32).reshape(-1, 27)[b['r0']:b['r0'] + b['rn']]
    return A
def nearest_building(x, z):
    return min(m, key=lambda b: (b['cx'] - x) ** 2 + (b['cz'] - z) ** 2 if b['minx'] - 5 <= x <= b['maxx'] + 5 and b['minz'] - 5 <= z <= b['maxz'] + 5 else 1e12)
def towers(b, k=1, minsep=8.0):
    """top points of the k highest roof spots (tower tops) of a building"""
    R = roof_tris(b); c = (R[:, 0:3] + R[:, 9:12] + R[:, 18:21]) / 3; order = np.argsort(-c[:, 1]); tops = []
    for i in order:
        p = c[i]
        if all(math.hypot(p[0] - q[0], p[2] - q[2]) > minsep for q in tops): tops.append(p)
        if len(tops) == k: break
    out = []
    for p in tops:   # size of the flat top around that point
        near = [t for t, cc in zip(R, c) if abs(cc[1] - p[1]) < 0.6 and math.hypot(cc[0] - p[0], cc[2] - p[2]) < 6]
        pts = np.array([[t[j], t[j + 2]] for t in near for j in (0, 9, 18)])
        r = max(1.2, min(4.0, 0.5 * max(np.ptp(pts[:, 0]), np.ptp(pts[:, 1])))) if len(pts) else 2.0
        out.append((float(p[0]), float(p[1]), float(p[2]), r))
    return out
rep = {}
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from ground_lookup import ground_at
_wa = np.fromfile(f'{D}/water.bin', dtype=np.float32).reshape(-1, 27)
_wc = (_wa[:, 0:3] + _wa[:, 9:12] + _wa[:, 18:21]) / 3
def toward_water(x, z):
    i = int(np.argmin((_wc[:, 0] - x) ** 2 + (_wc[:, 2] - z) ** 2)); d = np.array([_wc[i, 0] - x, _wc[i, 2] - z]); return d / (np.linalg.norm(d) or 1)
def prism(cell, cx, cz, y0, y1, r0, r1, col, n=8, rot=0.0):
    for i in range(n):
        a0, a1 = rot + 2 * math.pi * i / n, rot + 2 * math.pi * (i + 1) / n
        A0 = (cx + r0 * math.cos(a0), y0, cz + r0 * math.sin(a0)); B0 = (cx + r0 * math.cos(a1), y0, cz + r0 * math.sin(a1))
        A1 = (cx + r1 * math.cos(a0), y1, cz + r1 * math.sin(a0)); B1 = (cx + r1 * math.cos(a1), y1, cz + r1 * math.sin(a1))
        tri(cell, A0, A1, B1, col); tri(cell, A0, B1, B0, col)
def ogee(cell, cx, cz, y0, r, h, col, n=8, rings=6):
    """bell / ogee cap: swells out, then pulls into a point"""
    prof = [(r * (1.0 - (k / rings) ** 1.6) * (1.0 + 0.25 * math.sin(math.pi * k / rings)), y0 + h * k / rings) for k in range(rings + 1)]
    for (ra, ya), (rb, yb) in zip(prof[:-1], prof[1:]): prism(cell, cx, cz, ya, yb, ra, max(rb, 0.02), col, n)
def open_lantern(cell, cx, cz, y0, r, h, col, n=8):
    """ring of white posts with dark openings: posts as thin prisms on the octagon corners"""
    for i in range(n):
        a = 2 * math.pi * i / n; px, pz = cx + r * math.cos(a), cz + r * math.sin(a)
        prism(cell, px, pz, y0, y0 + h, 0.22, 0.22, col, 4)
    prism(cell, cx, cz, y0, y0 + h, r * 0.55, r * 0.55, (0.20, 0.20, 0.22), n)          # dark interior (bells)
    prism(cell, cx, cz, y0 + h - 0.35, y0 + h, r + 0.15, r + 0.15, col, n)               # entablature
BRICKD = (0.50, 0.30, 0.24); STEEL = (0.78, 0.80, 0.82); DARKCAP = (0.33, 0.35, 0.38); OAK = (0.40, 0.33, 0.27)

# Sint-Willibrordkerk (photo: tall slender slate fleche over the crossing)
bb = nearest_building(115.4, -366.6); (tx, ty, tz, r) = towers(bb, 1)[0]
prism(bb['cell'], tx, tz, ty - 1.0, ty + 3.0, 1.6, 1.4, SLATE, 8); prism(bb['cell'], tx, tz, ty + 3.0, ty + 4.0, 1.4, 1.4, WHITE, 8)
cone(bb['cell'], tx, tz, ty + 4.0, 1.4, 14.0, SLATE, seg=8)
rep['Willibrordkerk'] = 'crossing fleche 18 m (corner turrets not placed: positions unknown)'

# Nicolaikerk (photos: south tower = white balustrade, open white octagonal belfry, grey ogee cap; second tower low pyramid)
bb = byid['NL.IMBAG.Pand.0344100000014155']; T2 = sorted(towers(bb, 2), key=lambda t: -t[1])
(tx, ty, tz, r) = T2[0]; rr = min(r, 2.6)
prism(bb['cell'], tx, tz, ty, ty + 0.9, rr + 0.3, rr + 0.3, WHITE, 8)            # balustrade
prism(bb['cell'], tx, tz, ty + 0.9, ty + 2.4, rr * 0.9, rr * 0.9, DARKCAP, 8)      # clock stage
open_lantern(bb['cell'], tx, tz, ty + 2.4, rr * 0.8, 4.2, WHITE)
ogee(bb['cell'], tx, tz, ty + 6.6, rr * 0.95, 4.2, DARKCAP)
if len(T2) > 1:
    (tx, ty, tz, r) = T2[1]; cone(bb['cell'], tx, tz, ty, min(r, 3.0) * 1.3, 5.0, SLATE, seg=4)
rep['Nicolaikerk'] = 'white open belfry + ogee cap on the high tower, pyramid on the second tower'

# Sonnenborgh (owner photo, round 4): grey metal hemispherical domes on short round turrets that sit ON the
# roofs of the low observatory wings: three small domes (about 4.5 m across) on the low wing, one larger
# dome (about 7 m across) on the second wing. Domes grey metal, turrets light plaster.
METAL = (0.62, 0.64, 0.66); PLASTER = (0.86, 0.84, 0.80)
def roof_y_at(b, x, z):
    R = roof_tris(b); best = None
    for t in R:
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = t[0:3], t[9:12], t[18:21]
        d = (z1 - z2) * (x0 - x2) + (x2 - x1) * (z0 - z2)
        if abs(d) < 1e-9: continue
        l0 = ((z1 - z2) * (x - x2) + (x2 - x1) * (z - z2)) / d; l1 = ((z2 - z0) * (x - x2) + (x0 - x2) * (z - z2)) / d; l2 = 1 - l0 - l1
        if min(l0, l1, l2) >= -1e-6:
            y = l0 * y0 + l1 * y1 + l2 * y2; best = y if best is None else max(best, y)
    return best if best is not None else float(R[:, [1, 10, 19]].max())
low = byid['NL.IMBAG.Pand.0344100000000893']; wing = byid['NL.IMBAG.Pand.0344100000070122']
def footprint_axis(b):
    R = roof_tris(b); pts = np.c_[R[:, [0, 9, 18]].ravel(), R[:, [2, 11, 20]].ravel()]; mu = pts.mean(0)
    u, s_, vt = np.linalg.svd(pts - mu, full_matrices=False); ax = vt[0]; span = np.ptp((pts - mu) @ ax); return mu, ax, span
mu, ax, span = footprint_axis(low)
for k in (-0.3, 0.0, 0.3):
    cx, cz = mu + ax * span * k; ry = roof_y_at(low, cx, cz)
    prism(low['cell'], cx, cz, ry - 0.6, ry + 1.4, 2.4, 2.4, PLASTER, 16); dome(low['cell'], cx, cz, ry + 1.4, 2.25, METAL)
mu2, ax2, span2 = footprint_axis(wing); ry = roof_y_at(wing, mu2[0], mu2[1])
prism(wing['cell'], mu2[0], mu2[1], ry - 0.6, ry + 1.8, 3.7, 3.7, PLASTER, 20); dome(wing['cell'], mu2[0], mu2[1], ry + 1.8, 3.5, METAL, seg=20)
rep['Sonnenborgh'] = '3 small grey metal domes on turrets on the low wing + 1 larger dome on the second wing'

# watertoren Lauwerhof (owner photo, round 4): flat dark round roof with a thin plain cornice, no battlements
b = nearest_building(-85.5, -735.0); R = roof_tris(b)
pts = np.c_[R[:, [0, 9, 18]].ravel(), R[:, [2, 11, 20]].ravel()]; cx, cz = float(pts[:, 0].mean()), float(pts[:, 1].mean())
rad = 0.5 * max(np.ptp(pts[:, 0]), np.ptp(pts[:, 1])); topy = float(R[:, [1, 10, 19]].max())
CORNICE = (0.80, 0.62, 0.52); ROOFDARK = (0.20, 0.20, 0.22)
prism(b['cell'], cx, cz, topy - 0.5, topy + 0.25, rad * 1.03, rad * 1.03, CORNICE, 32)           # thin plain cornice
for i in range(32):                                                                                 # flat dark roof disc
    a0, a1 = 2 * math.pi * i / 32, 2 * math.pi * (i + 1) / 32
    tri(b['cell'], (cx, topy + 0.26, cz), (cx + rad * 1.02 * math.cos(a1), topy + 0.26, cz + rad * 1.02 * math.sin(a1)), (cx + rad * 1.02 * math.cos(a0), topy + 0.26, cz + rad * 1.02 * math.sin(a0)), ROOFDARK)
rep['watertoren'] = 'thin plain cornice + flat dark roof disc'

# Stadskraan (owner photo, round 4): weathered light grey-brown octagonal timber housing tapering upward (7.5 m),
# small square window, dark ogee cap with a finial, straight 8 m jib from the top diagonally over the canal,
# on a wooden deck at the water edge
cx, cz = -422.0, -853.5; y0 = 1.3; cell = nearest_building(cx, cz)['cell']
w = -toward_water(cx, cz)   # the nearest water centroid lies on the land side here; the open canal is the other way
WEATHER = (0.66, 0.61, 0.54); DECK = (0.48, 0.40, 0.33)
side = np.array([-w[1], w[0]]); dc = np.array([cx, cz]) + w * 1.0
P4 = [dc + w * u + side * v for u, v in ((-4.5, -4.5), (4.5, -4.5), (4.5, 4.5), (-4.5, 4.5))]
for (p, q) in ((0, 1), (1, 2), (2, 3), (3, 0)):                                                    # deck: top + edges
    a, b2 = P4[p], P4[q]
    tri(cell, (a[0], y0 - 0.4, a[1]), (b2[0], y0 - 0.4, b2[1]), (b2[0], y0, b2[1]), DECK); tri(cell, (a[0], y0 - 0.4, a[1]), (b2[0], y0, b2[1]), (a[0], y0, a[1]), DECK)
tri(cell, (P4[0][0], y0, P4[0][1]), (P4[2][0], y0, P4[2][1]), (P4[1][0], y0, P4[1][1]), DECK); tri(cell, (P4[0][0], y0, P4[0][1]), (P4[3][0], y0, P4[3][1]), (P4[2][0], y0, P4[2][1]), DECK)
tri(cell, (P4[0][0], y0, P4[0][1]), (P4[1][0], y0, P4[1][1]), (P4[2][0], y0, P4[2][1]), DECK); tri(cell, (P4[0][0], y0, P4[0][1]), (P4[2][0], y0, P4[2][1]), (P4[3][0], y0, P4[3][1]), DECK)
prism(cell, cx, cz, y0, y0 + 7.5, 3.4, 2.7, WEATHER, 8, rot=math.pi / 8)
wx, wz = cx + w[0] * 3.08, cz + w[1] * 3.08                                                         # small square window, water side
box(cell, wx - 0.45, wx + 0.45, y0 + 3.6, y0 + 4.5, wz - 0.45, wz + 0.45, (0.18, 0.17, 0.16))
ogee(cell, cx, cz, y0 + 7.5, 3.0, 3.4, DARKCAP)
prism(cell, cx, cz, y0 + 10.6, y0 + 11.8, 0.18, 0.05, DARKCAP, 6)                                  # finial
L = 8.0; ang = math.radians(35); x0, z0, yj = cx + w[0] * 2.4, cz + w[1] * 2.4, y0 + 7.2
x1, z1, y1 = x0 + w[0] * L * math.cos(ang), z0 + w[1] * L * math.cos(ang), yj + L * math.sin(ang)
nx, nz = -w[1] * 0.22, w[0] * 0.22
for sgn in (1, -1):
    A = (x0 + nx * sgn, yj, z0 + nz * sgn); B = (x1 + nx * sgn, y1, z1 + nz * sgn)
    tri(cell, A, B, (B[0], B[1] + 0.4, B[2]), WEATHER); tri(cell, A, (B[0], B[1] + 0.4, B[2]), (A[0], A[1] + 0.4, A[2]), WEATHER)
    tri(cell, A, (B[0], B[1] + 0.4, B[2]), B, WEATHER); tri(cell, A, (A[0], A[1] + 0.4, A[2]), (B[0], B[1] + 0.4, B[2]), WEATHER)
rep['Stadskraan'] = 'weathered timber octagon 7.5 m on a 9x9 m wooden deck, window, ogee cap + finial, 8 m jib at 35 deg'
for cell, tris in add.items():
    f = f'{D}/cell_{cell}_r.bin'; A = np.fromfile(f, dtype=np.float32).reshape(-1, 27)
    np.vstack([A, np.array(tris, np.float32)]).tofile(f)
man = json.load(open(f'{D}/manifest.json'))
import os
for key in man['cells']:
    for s_ in ('w', 'r'): man['cells'][key][s_] = os.path.getsize(f'{D}/cell_{key}_{s_}.bin') // 36
json.dump(man, open(f'{D}/manifest.json', 'w'))
print(rep, 'triangles', sum(len(v) for v in add.values()))
