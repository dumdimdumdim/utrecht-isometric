"""Boat route traced on the PAINTED map: water mask from painted L4 tiles (teal colour),
cheapest path between two canal points that keeps to the middle of the water and
crosses non-water (bridge decks) only where it must. Pixels go back to world on the
water plane (y = WATER_Y), so the route projects exactly onto the painted canal.
Writes the 'boat' route into public/routes.json (other routes kept) and a check plot.
Usage: python3 scripts/build_boat_route_painted.py                       (Oudegracht sample -> route 'boat')
       python3 scripts/build_boat_route_painted.py ID AX AY BX BY        (L4 px endpoints -> route ID)"""
import sys
import json, os, math
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

L, T, DS = 4, 512, 2                     # level, tile px, downsample for the graph
WATER_Y = 0.5
# Sample stretch: Oudegracht from below the Stadhuisbrug down past Maartensbrug and
# the next bridges (L4 level pixels; snapped to the nearest water pixel).
A, B = (8192 + 700, 3584 + 395), (8192 + 540, 3584 + 1730)
BOX = (8192, 3584, 8192 + 1536, 3584 + 2048)
RID = 'boat'
WPS = [A, B]
if len(sys.argv) > 5:                    # ID x1 y1 x2 y2 [x3 y3 ...]: waypoints, traced pairwise
    RID = sys.argv[1]; v = [int(x) for x in sys.argv[2:]]
    WPS = [(v[i], v[i + 1]) for i in range(0, len(v) - 1, 2)]

m = json.load(open('public/tiles_painted/manifest.json')); f = m['frame']
k = 2 ** L; W, H, s = f['W0'] * k, f['H0'] * k, f['s0'] * k
C, R, U, D = (np.array(f[n]) for n in ('C', 'right', 'up', 'd'))

def to_world(px, py):
    P0 = C + R * ((px - W / 2) / s) + U * ((H / 2 - py) / s)
    return P0 + D * ((WATER_Y - P0[1]) / D[1])

def trace(A, B, BOX=None):
    if BOX is None:
        M = 400
        BOX = ((min(A[0], B[0]) - M) // 512 * 512, (min(A[1], B[1]) - M) // 512 * 512,
               (max(A[0], B[0]) + M) // 512 * 512 + 512, (max(A[1], B[1]) + M) // 512 * 512 + 512)
    x0, y0, x1, y1 = BOX
    img = Image.new('RGB', (x1 - x0, y1 - y0), 'white')
    for ty in range(y0 // T, y1 // T):
        for tx in range(x0 // T, x1 // T):
            fn = f'public/tiles_painted/{L}/{tx}_{ty}.webp'
            if os.path.exists(fn): img.paste(Image.open(fn).convert('RGB'), (tx * T - x0, ty * T - y0))
    a = np.asarray(img).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    water = (g > r + 12) & (b > r + 5) & (b > g - 45)
    water = ndimage.binary_opening(water, iterations=2)
    water = ndimage.binary_closing(water, iterations=3)
    wd = water[::DS, ::DS]
    dist = ndimage.distance_transform_edt(wd)
    cost = np.where(wd, 1 + 30.0 / (1 + dist) ** 1.5, 60.0)
    h, w = wd.shape
    idx = np.arange(h * w).reshape(h, w)
    rows, cols, vals = [], [], []
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        ys = slice(0, h - dy); xs = slice(max(0, -dx), w - max(0, dx))
        ys2 = slice(dy, h); xs2 = slice(max(0, dx), w - max(0, -dx) if dx < 0 else w)
        i1 = idx[ys, xs]; i2 = idx[ys2, xs2]
        c = (cost[ys, xs] + cost[ys2, xs2]) / 2 * math.hypot(dx, dy)
        rows += [i1.ravel(), i2.ravel()]; cols += [i2.ravel(), i1.ravel()]; vals += [c.ravel(), c.ravel()]
    G = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(h * w, h * w)).tocsr()
    def snap(p):
        yy, xx = np.nonzero(wd); q = ((p[0] - x0) / DS, (p[1] - y0) / DS)
        j = np.argmin((xx - q[0]) ** 2 + (yy - q[1]) ** 2); return int(yy[j]), int(xx[j])
    sa, sb = snap(A), snap(B)
    _, pred = dijkstra(G, indices=idx[sa], return_predecessors=True)
    path = []; n = idx[sb]
    while n != idx[sa] and n >= 0: path.append(n); n = pred[n]
    path.append(idx[sa]); path.reverse()
    pp = np.array([((n % w) * DS + x0 + DS / 2, (n // w) * DS + y0 + DS / 2) for n in path], float)
    share = float(np.mean([wd[n // w, n % w] for n in path]))
    return pp, share, img, BOX

parts = []
for i in range(len(WPS) - 1):
    pp_i, sh, img, BOX = trace(WPS[i], WPS[i + 1], BOX if len(WPS) == 2 and RID == 'boat' and len(sys.argv) <= 5 else None)
    print(f'  segment {i}: {WPS[i]} -> {WPS[i + 1]} water {sh:.2f}')
    parts.append(pp_i if not parts else pp_i[1:])
pp = np.concatenate(parts)
# smooth (moving average) and resample every ~3 m
for _ in range(3):
    pp[1:-1] = (pp[:-2] + 2 * pp[1:-1] + pp[2:]) / 4
wp = np.array([to_world(*p) for p in pp])
seg = np.r_[0, np.cumsum(np.hypot(np.diff(wp[:, 0]), np.diff(wp[:, 2])))]
pts = [wp[np.searchsorted(seg, t, side='left').clip(0, len(wp) - 1)] for t in np.arange(0, seg[-1], 3.0)] + [wp[-1]]
pts = [[round(float(p[0]), 3), WATER_Y, round(float(p[2]), 3)] for p in pts]
doc = json.load(open('public/routes.json'))
src_note = 'painted water mask (scripts/build_boat_route_painted.py)'
hit = [rt for rt in doc['routes'] if rt['id'] == RID]
if hit: hit[0]['points'] = pts; hit[0]['source'] = src_note
else: doc['routes'].append({'id': RID, 'surface': 'water', 'speed': 2, 'height': 1.2, 'points': pts, 'source': src_note})
json.dump(doc, open('public/routes.json', 'w'))
# plot over the L2 overview (L4 px / 4), with the waypoints
ov = Image.open('_work/boats_shots/overview_L2.png').convert('RGB'); dr = ImageDraw.Draw(ov)
dr.line([(p[0] / 4, p[1] / 4) for p in pp], fill=(255, 0, 0), width=3)
for q in WPS: dr.ellipse([q[0] / 4 - 5, q[1] / 4 - 5, q[0] / 4 + 5, q[1] / 4 + 5], outline=(255, 255, 0), width=2)
xs, ys = pp[:, 0] / 4, pp[:, 1] / 4
ov.crop((int(xs.min()) - 60, int(ys.min()) - 60, int(xs.max()) + 60, int(ys.max()) + 60)).save(f'_work/boats_shots/route_{RID}_ov.png')
print('boat route', RID, len(pts), 'points', round(seg[-1]), 'm')
