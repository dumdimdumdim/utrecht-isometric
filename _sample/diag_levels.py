import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union
def load(n): return np.fromfile(f"public/data/{n}.bin", dtype=np.float32).reshape(-1, 3, 9)
def polys(a):
    out = []
    for t in a:
        p = Polygon(t[:, [0, 2]].astype(float))
        if p.area > 1e-6: out.append(p)
    return out
W = unary_union(polys(load("water"))).buffer(0)
print("water area", round(W.area), "bounds", [round(v) for v in W.bounds])
for n in ["terrain", "green", "streets"]:
    a = load(n); cy = a[:, :, 1].mean(1)
    cen = a[:, :, [0, 2]].mean(1)
    # distance of tri centroid to water
    from shapely.geometry import Point
    import shapely
    d = shapely.distance(W, shapely.points(cen[:, 0], cen[:, 1]))
    for lo, hi in [(0.4, 0.6), (0.6, 1.0), (1.0, 2.0), (2.0, 2.9), (2.9, 3.1), (3.1, 9)]:
        m = (cy >= lo) & (cy < hi)
        if m.sum() == 0: continue
        print(f"{n:8s} y[{lo},{hi}) tris {m.sum():6d}  dist-to-water median {np.median(d[m]):6.2f} m  p10 {np.percentile(d[m],10):6.2f}  p90 {np.percentile(d[m],90):6.2f}")
