import json, sys, glob, os, numpy as np
from shapely.geometry import shape, Polygon, LineString, Point
from shapely.ops import unary_union
from shapely import STRtree
R = sys.argv[1]; RAWBGT = sys.argv[2]
OX, OY = 136680.0, 455680.0
def tris(path, up_only=True):
    a = np.fromfile(path, dtype=np.float32).reshape(-1, 27)
    if up_only: a = a[a[:, 4] > 0.5]
    P = np.stack([a[:, [0, 9, 18]] + OX, OY - a[:, [2, 11, 20]]], axis=-1)
    return P
def polys(P):
    out = []
    for t in P:
        p = Polygon(t)
        if p.area > 1e-4: out.append(p)
    return out
water = unary_union(polys(tris(f'{R}/public/data/water.bin'))).buffer(0.01).buffer(-0.01)
comps = sorted(getattr(water, 'geoms', [water]), key=lambda g: -g.area)
print('build water components', len(comps), 'areas top', [round(c.area) for c in comps[:8]])
bnd = shape(json.load(open(f'{R}/data/processed/boundary.geojson'))['geometry'])
bgt = [shape(f['geometry']) for f in json.load(open(f'{RAWBGT}/waterdeel.geojson'))['features']
       if f['properties'].get('eind_registratie') is None and f['properties'].get('relatieve_hoogteligging', 0) == 0]
bgtw = unary_union([g.buffer(0) for g in bgt])
roofP = []
for p in glob.glob(f'{R}/public/data/cell_*_r.bin'): roofP.append(tris(p))
roofP = np.concatenate(roofP); roofs = polys(roofP); tree = STRtree(roofs)
print('roof tris', len(roofs))
wg = json.load(open(f'{R}/data/raw/watergevels.geojson'))['features']
wb, bb = water.boundary, bgtw.boundary
rows = []
for f in wg:
    L = LineString(f['geometry']['coordinates'])
    n = max(2, int(L.length) + 1)
    pts = [L.interpolate(i / (n - 1), normalized=True) for i in range(n)]
    dW = np.array([p.distance(wb) for p in pts]); dB = np.array([p.distance(bb) for p in pts])
    inW = np.array([water.contains(p) for p in pts])
    dR = np.array([roofs[tree.nearest(p)].distance(p) for p in pts])
    c = L.centroid
    comp = int(np.argmin([g.distance(c) for g in comps]))
    rows.append(dict(id=f['properties']['ID'], x=round(c.x), y=round(c.y), len=round(L.length, 1),
        inside_model=bnd.intersects(L), comp=comp,
        dW_mean=round(float(dW.mean()), 2), dW_max=round(float(dW.max()), 2), in_water_frac=round(float(inW.mean()), 2),
        dBGT_mean=round(float(dB.mean()), 2), dRoof_mean=round(float(dR.mean()), 2), dRoof_max=round(float(dR.max()), 2)))
json.dump(rows, open(sys.argv[3], 'w'), indent=1)
json.dump({'water': water.__geo_interface__, 'bgt': bgtw.__geo_interface__}, open(sys.argv[3] + '.geom.json', 'w'))
for r in rows: print(r)
