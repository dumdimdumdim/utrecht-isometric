"""Sonnenborgh observatory: one common plinth, raised buildings, telescope domes (owner annotations, Dec 2026).
- Plinth = union of the two BGT 'erf' polygons (cd8b6d58, 9fcf2004), the convex footprints of the observatory
  buildings (893 brick block, 70122 white block, 70123 blue wing) and a 1 m margin, closed so there is no hole.
  Brick side walls from the local ground up to 3 m above the median ground under the plinth; light beige top.
  Ground is only read (data/ground.bin is owned by the bank thread).
- Buildings overlapping the plinth by > 5 m2 are raised 3 m once (buildings_meta 'fort_raise').
- Telescope domes come from the 3DBAG roof mesh of building 893: connected roof parts whose top is above 18.5 m
  are the three telescope roofs. Two of them keep their current hemisphere (north and front). The middle one
  loses its pitched roof (its triangles are zeroed) and gets a hemisphere on its own footprint, sized to it.
  The parameters are stored in buildings_meta ('domes') so re-running gives the same result.
Step order: raise buildings (once) -> pitched middle roof removed (once) -> truncate roof bin to the building range
-> append plinth -> append domes. Run from the repo root: python3 scripts/pin_sonnenborgh_fort.py"""
import json, math, os, numpy as np
from collections import defaultdict
from shapely.geometry import Polygon, Point, box, MultiPoint
from shapely.ops import triangulate, unary_union
D = 'public/data'; CELL = '2_1'; RAISE = 3.0; PLINTH_H = 3.0
BRICK = (0.62, 0.34, 0.26); TOP = (0.85, 0.82, 0.72); METAL = (0.62, 0.64, 0.66)
OBS = ['0000000893', '0000070122', '0000070123']          # observatory buildings (by id suffix)
PLINTHS = ['scripts/data/sonnenborgh_plinth_outline.json', 'scripts/data/sonnenborgh_plinth_west.json']
m = json.load(open(f'{D}/buildings_meta.json'))
byid = {b['id'][-10:]: b for b in m}
f = f'{D}/cell_{CELL}_r.bin'; fw = f'{D}/cell_{CELL}_w.bin'
R = np.fromfile(f, dtype=np.float32).reshape(-1, 27); Wd = np.fromfile(fw, dtype=np.float32).reshape(-1, 27)
def hull_of(b, tris):
    pts = np.vstack([tris[:, [0, 2]], tris[:, [9, 11]], tris[:, [18, 20]]])
    return MultiPoint([tuple(p) for p in pts]).convex_hull
# 0. footprints of the observatory buildings (from their walls, before raising)
foot = {k: hull_of(byid[k], Wd[byid[k]['w0']:byid[k]['w0'] + byid[k]['wn']]) for k in OBS}
# 1. raise buildings on the plinth, once
polys = [Polygon(json.load(open(p))).buffer(0) for p in PLINTHS] + [foot[k] for k in OBS]
U = unary_union(polys).buffer(1.0).buffer(8).buffer(-8)
U = max(U.geoms, key=lambda g: g.area) if U.geom_type == 'MultiPolygon' else U
P = Polygon(U.exterior.coords)
for k in OBS:
    assert P.buffer(0.01).contains(foot[k]), f'footprint {k} not inside the plinth'
for b in m:
    if b['cell'] != CELL or b.get('fort_raise'): continue
    if P.intersection(box(b['minx'], b['minz'], b['maxx'], b['maxz'])).area > 5:
        R[b['r0']:b['r0'] + b['rn'], [1, 10, 19]] += RAISE
        Wd[b['w0']:b['w0'] + b['wn'], [1, 10, 19]] += RAISE
        b['base'] += RAISE; b['top'] += RAISE; b['fort_raise'] = RAISE
        print('raised', b['id'][-10:])
Wd.tofile(fw)
# 2. telescope roofs of 893 from the mesh (once; parameters stored in meta)
b893 = byid['0000000893']
if 'domes' not in b893:
    rr = R[b893['r0']:b893['r0'] + b893['rn']]
    V = [rr[:, 0:3], rr[:, 9:12], rr[:, 18:21]]
    parent = list(range(len(rr)))
    def find(i):
        while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
        return i
    seen = defaultdict(list)
    for i in range(len(rr)):
        for v in range(3): seen[tuple(np.round(V[v][i], 3))].append(i)
    for ids in seen.values():
        for j in ids[1:]: parent[find(j)] = find(ids[0])
    comps = defaultdict(list)
    for i in range(len(rr)): comps[find(i)].append(i)
    base_roof = float(np.median(np.concatenate([v[:, 1] for v in V])[np.concatenate([v[:, 1] for v in V]) < 16.5]))
    bumps = []
    for c, ids in comps.items():
        top = max(V[v][ids][:, 1].max() for v in range(3))
        if top < 18.5: continue                                   # only the pitched telescope roofs
        tris = rr[ids]; h = hull_of(b893, tris); cx, cz = h.centroid.x, h.centroid.y
        bumps.append({'rows': [b893['r0'] + i for i in ids], 'cx': cx, 'cz': cz, 'r': math.sqrt(h.area / math.pi), 'top': top})
    bumps.sort(key=lambda d: d['cz'])                             # north (small z) first
    assert len(bumps) == 3, f'expected 3 telescope roofs, found {len(bumps)}'
    domes = []
    for i, d in enumerate(bumps):
        if i == 1:                                                # middle one: remove pitched roof, hemisphere on footprint
            for rw in d['rows']: R[rw] = 0.0
            domes.append({'cx': d['cx'], 'cz': d['cz'], 'r': d['r'], 'y': base_roof, 'pitch_removed': True})
        else:                                                     # the two approved hemispheres stay where they are
            domes.append({'cx': d['cx'], 'cz': d['cz'], 'r': {0: 3.5, 2: 2.5}[i], 'y': None, 'pitch_removed': False})   # approved sizes
    for i, dm in enumerate(domes):
        if dm['y'] is None: dm['y'] = None
    b893['domes'] = domes
    print('telescope roofs', [(round(d['cx'], 1), round(d['cz'], 1), round(d['r'], 2), round(d['top'], 2)) for d in bumps])
# 3. rebuild the tail: truncate to the building range, then plinth + domes
bmax = max(b['r0'] + b['rn'] for b in m if b['cell'] == CELL)
R = R[:bmax]
g = json.load(open(f'{D}/ground.json')); G = np.fromfile(f'{D}/ground.bin', dtype=np.float32).reshape(g['nz'], g['nx'])
def ground(x, z):
    ix = min(max(int(round((x - g['x0']) / g['cell'])), 0), g['nx'] - 1); iz = min(max(int(round((z - g['z0']) / g['cell'])), 0), g['nz'] - 1)
    return float(G[iz, ix])
rows = []
def tri(a, b, c, col, up=None):
    n = np.cross(np.subtract(b, a), np.subtract(c, a)); l = np.linalg.norm(n) or 1; n = n / l
    if up is not None and np.dot(n, up) < 0:
        b, c = c, b; n = -n
    rows.append([*a, *n, *col, *b, *n, *col, *c, *n, *col])
gvals = [ground(x, z) for x in np.arange(P.bounds[0], P.bounds[2], 1.0) for z in np.arange(P.bounds[1], P.bounds[3], 1.0) if P.contains(Point(x, z))]
TOPY = max(float(np.median(gvals)) + PLINTH_H, max(byid[k]['base'] for k in OBS) + 0.3)   # top never below a building base
for t in triangulate(P):
    if P.contains(t.centroid):
        (x0, z0), (x1, z1), (x2, z2) = list(t.exterior.coords)[:3]
        tri((x0, TOPY, z0), (x1, TOPY, z1), (x2, TOPY, z2), TOP, up=np.array([0, 1, 0.0]))
ring = list(P.exterior.coords)
for (x0, z0), (x1, z1) in zip(ring[:-1], ring[1:]):
    L = math.hypot(x1 - x0, z1 - z0)
    if L < 0.05: continue
    nx, nz = (z1 - z0) / L, -(x1 - x0) / L
    if P.contains(Point((x0 + x1) / 2 + nx * 0.3, (z0 + z1) / 2 + nz * 0.3)): nx, nz = -nx, -nz
    n = np.array([nx, 0, nz])
    a = (x0, ground(x0, z0) - 0.5, z0); bq = (x1, ground(x1, z1) - 0.5, z1)
    at = (x0, TOPY, z0); bt = (x1, TOPY, z1)
    for p, q, r in ((a, bq, bt), (a, bt, at)):
        nn = np.cross(np.subtract(q, p), np.subtract(r, p))
        if np.dot(nn, n) < 0: q, r = r, q
        tri(p, q, r, BRICK, up=n)
print('plinth top', round(TOPY, 2), 'area', round(P.area), 'ground samples', len(gvals))
def dome(cx, cz, y0, r, col, seg=20, rings=6):
    Pp = lambda p, a: (cx + r * math.cos(p) * math.cos(a), y0 + r * math.sin(p), cz + r * math.cos(p) * math.sin(a))
    for k in range(rings):
        p0, p1 = math.pi / 2 * k / rings, math.pi / 2 * (k + 1) / rings
        for i in range(seg):
            a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
            tri(Pp(p0, a0), Pp(p1, a0), Pp(p1, a1), col); tri(Pp(p0, a0), Pp(p1, a1), Pp(p0, a1), col)
def roof_y(x, z):
    best = None
    for t in R:
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = t[0:3], t[9:12], t[18:21]
        d = (z1 - z2) * (x0 - x2) + (x2 - x1) * (z0 - z2)
        if abs(d) < 1e-9: continue
        l0 = ((z1 - z2) * (x - x2) + (x2 - x1) * (z - z2)) / d; l1 = ((z2 - z0) * (x - x2) + (x0 - x2) * (z - z2)) / d; l2 = 1 - l0 - l1
        if min(l0, l1, l2) >= -1e-6:
            y = l0 * y0 + l1 * y1 + l2 * y2; best = y if best is None else max(best, y)
    return best
for dm in b893['domes']:
    y = dm['y'] if dm['pitch_removed'] else roof_y(dm['cx'], dm['cz']) - 0.3
    dome(dm['cx'], dm['cz'], y, dm['r'], METAL)
    if dm['pitch_removed']:                                       # roof-coloured disc closes the hole left by the removed pitch
        for k in range(24):
            a0, a1 = 2 * math.pi * k / 24, 2 * math.pi * (k + 1) / 24
            C = (dm['cx'], y, dm['cz'])
            tri(C, (dm['cx'] + dm['r'] * math.cos(a1), y, dm['cz'] + dm['r'] * math.sin(a1)), (dm['cx'] + dm['r'] * math.cos(a0), y, dm['cz'] + dm['r'] * math.sin(a0)), (0.6, 0.6, 0.62), up=np.array([0, 1, 0.0]))
    print('dome', round(dm['cx'], 2), round(dm['cz'], 2), 'r', round(dm['r'], 2), 'base', round(y, 2))
A = np.vstack([R, np.array(rows, np.float32)])
A.astype(np.float32).tofile(f)
json.dump(m, open(f'{D}/buildings_meta.json', 'w'))
man = json.load(open(f'{D}/manifest.json'))
for key in man['cells']:
    for s_ in ('w', 'r'): man['cells'][key][s_] = os.path.getsize(f'{D}/cell_{key}_{s_}.bin') // 36
json.dump(man, open(f'{D}/manifest.json', 'w'))
print('roof rows', len(A), 'tris added', len(rows))
