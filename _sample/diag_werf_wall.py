import json, numpy as np, shapely
from shapely.affinity import affine_transform
from shapely.geometry import shape, box, LineString
from shapely.ops import unary_union
OX, OY = 136680.0, 455680.0
g = json.load(open("data/processed/werf.geojson"))["geometry"]
werf_all = affine_transform(shape(g), [1, 0, 0, -1, -OX, OY])
parts = sorted(werf_all.geoms, key=lambda p: -p.area)
WERF_BOX = box(*parts[0].buffer(40).bounds)
SAMPLE = unary_union([box(263, -1047, 563, -747), WERF_BOX])
def load(n): return np.fromfile(f"_sample/walls/data/{n}.bin", dtype=np.float32).reshape(-1, 3, 9)
w = load("water")
from shapely.geometry import Polygon
W = unary_union([Polygon(t[:, [0, 2]].astype(float)) for t in w if Polygon(t[:, [0, 2]]).area > 1e-6]).buffer(0)
lines = []
for p in werf_all.geoms:
    lines += [LineString(r.coords) for r in [p.exterior, *p.interiors]]
inbox = [l for l in lines if l.intersects(SAMPLE)]
d = [l.distance(W) for l in inbox]
print("werf rings total", len(lines), "in sample", len(inbox))
print("distance to water (m): min %.2f median %.2f max %.2f" % (min(d), np.median(d), max(d)))
print("fraction of ring length > 0.3 m from water:", round(sum(l.length for l, dd in zip(inbox, d) if dd > 0.3) / max(1e-9, sum(l.length for l in inbox)), 3))
