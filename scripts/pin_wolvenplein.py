"""Round 2 add-on (same pattern as pin_landmarks.py): former prison Gevangenis Wolvenplein
(Wolvenplein 27, 1856). The cell blocks are already in the model as one 3DBAG pand
(NL.IMBAG.Pand.0344100000073654, LoD2.2, h 17.6 m), so the complex itself is kept as is:
- its facades are recoloured to the brick tone of the palette (they came out grey/cream);
- the enclosing brick wall is added from OSM barrier=wall ways (data/raw/osm_wolvenplein.json)
  as a 0.6 m thick, 5.5 m high wall with a coping, appended to the roof bin of its cell;
- review pin 957df59b is moved onto the complex centre.
The courtyards between the wings stay open (nothing is filled).
Idempotent only on a fresh cell bin: run once after process.py / pin_landmarks.py."""
import json, math, os, sys
import numpy as np
D = 'public/data'
PAND = 'NL.IMBAG.Pand.0344100000073654'
WALL_WAYS = (265297045, 265297046)      # the two barrier=wall ways that belong to the prison
OX, OY = 136680.0, 455680.0
GROUND, WALL_H, WALL_T, BURY = 3.0, 5.5, 0.6, 1.0
BRICK = (0.659, 0.424, 0.329)           # palette walls[0]
FACADE = (0.612, 0.408, 0.314)          # palette walls[1] (darker brick for the cell blocks)
COPING = (0.565, 0.565, 0.533)          # slate/stone grey of the palette


def wgs2rd(lat, lon):  # Schreutelkamp & Strang van Hees (~1 m)
    dp = 0.36 * (lat - 52.15517440); dl = 0.36 * (lon - 5.38720621)
    R = [(0, 1, 190094.945), (1, 1, -11832.228), (2, 1, -114.221), (0, 3, -32.391), (1, 0, -0.705), (3, 1, -2.340), (1, 3, -0.608), (0, 2, -0.008), (2, 3, 0.148)]
    S = [(1, 0, 309056.544), (0, 2, 3638.893), (2, 0, 73.077), (1, 2, -157.984), (3, 0, 59.788), (0, 1, 0.433), (2, 2, -6.439), (1, 1, -0.032), (0, 4, 0.092), (1, 4, -0.054)]
    return (155000 + sum(c * dp ** p * dl ** q for p, q, c in R), 463000 + sum(c * dp ** p * dl ** q for p, q, c in S))


m = json.load(open(f'{D}/buildings_meta.json')); b = next(x for x in m if x['id'] == PAND)
cell = b['cell']; tris = []


def tri(a, bb, c, col):
    n = np.cross(np.subtract(bb, a), np.subtract(c, a)); n = n / (np.linalg.norm(n) or 1)
    tris.append([*a, *n, *col, *bb, *n, *col, *c, *n, *col])


def quad(a, bb, c, d, col): tri(a, bb, c, col); tri(a, c, d, col)


def slab(p, q, y0, y1, t, col, ext=0.0):
    """oriented box along segment p->q (scene x,z), thickness t, extended by ext at both ends"""
    dx, dz = q[0] - p[0], q[1] - p[1]; L = math.hypot(dx, dz); ux, uz = dx / L, dz / L; nx, nz = -uz * t / 2, ux * t / 2
    p = (p[0] - ux * ext, p[1] - uz * ext); q = (q[0] + ux * ext, q[1] + uz * ext)
    A, B, C, Dd = (p[0] + nx, p[1] + nz), (q[0] + nx, q[1] + nz), (q[0] - nx, q[1] - nz), (p[0] - nx, p[1] - nz)
    lo = lambda P: (P[0], y0, P[1]); hi = lambda P: (P[0], y1, P[1])
    for P, Q in ((A, B), (B, C), (C, Dd), (Dd, A)):   # sides, outward winding
        quad(lo(P), lo(Q), hi(Q), hi(P), col)
    quad(hi(A), hi(B), hi(C), hi(Dd), col)              # top
    return L


osm = json.load(open('data/raw/osm_wolvenplein.json'))
ways = {e['id']: e for e in osm['elements'] if e['type'] == 'way'}
wall_len = 0.0; wall_pts = []
for wid in WALL_WAYS:
    pts = [wgs2rd(g['lat'], g['lon']) for g in ways[wid]['geometry']]
    pts = [(x - OX, -(y - OY)) for x, y in pts]; wall_pts += pts
    for p, q in zip(pts, pts[1:]):
        wall_len += slab(p, q, GROUND - BURY, GROUND + WALL_H, WALL_T, BRICK, ext=WALL_T / 2)
        slab(p, q, GROUND + WALL_H, GROUND + WALL_H + 0.25, WALL_T + 0.2, COPING, ext=WALL_T / 2 + 0.1)   # coping

# recolour the facades of the cell blocks to brick (wall bin range of the pand)
fw = f'{D}/cell_{cell}_w.bin'; W = np.fromfile(fw, dtype=np.float32).reshape(-1, 27)
for k in (6, 15, 24): W[b['w0']:b['w0'] + b['wn'], k:k + 3] = FACADE
W.tofile(fw)
fr = f'{D}/cell_{cell}_r.bin'; R = np.fromfile(fr, dtype=np.float32).reshape(-1, 27)
np.vstack([R, np.array(tris, np.float32)]).tofile(fr)
man = json.load(open(f'{D}/manifest.json'))
for s_ in ('w', 'r'): man['cells'][cell][s_] = os.path.getsize(f'{D}/cell_{cell}_{s_}.bin') // 36
json.dump(man, open(f'{D}/manifest.json', 'w'))

# complex centre = area-weighted centroid of the pand's roof footprint (plan projection)
RR = R[b['r0']:b['r0'] + b['rn']]
a = RR[:, [0, 2]]; bq = RR[:, [9, 11]]; c = RR[:, [18, 20]]
area = np.abs((bq[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (bq[:, 1] - a[:, 1])) / 2
cen = ((a + bq + c) / 3 * area[:, None]).sum(0) / area.sum(); cx, cz = float(cen[0]), float(cen[1])

# move review pin 957df59b onto the complex
pf = 'data/processed/pin_review.json'; P = json.load(open(pf))
for p in P['pins']:
    if p['id'] == '957df59b':
        p['scene_orig'] = p['scene']; p['scene'] = [round(cx, 1), round(GROUND + WALL_H, 2), round(cz, 1)]
        p['rd'] = [round(cx + OX, 1), round(OY - cz, 1)]
        p['note'] = 'moved onto Gevangenis Wolvenplein (owner confirmed); prison + OSM enclosing wall built'
json.dump(P, open(pf, 'w'), ensure_ascii=False, indent=1)

own = (402.36, -901.39)   # owner point 52°05'49.9"N 5°07'32.6"E
print(json.dumps({'cell': cell, 'wall_ways': WALL_WAYS, 'wall_len_m': round(wall_len, 1), 'tris_added': len(tris),
                  'facade_tris_recoloured': b['wn'], 'complex_centre': [round(cx, 1), round(cz, 1)],
                  'centre_to_owner_m': round(math.hypot(cx - own[0], cz - own[1]), 1),
                  'old_pin_to_owner_m': round(math.hypot(421.4 - own[0], -890.0 - own[1]), 1)}))
