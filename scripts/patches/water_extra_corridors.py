"""Patch: remove the corridor-only water (EXTRA_WATER) from the frozen water base.

Idempotent: a second run removes nothing more (triangles that do not overlap the
mask in area are copied byte-for-byte). Only water.bin is written; no other file.

Usage:
  python3 scripts/patches/water_extra_corridors.py --src public/data/water.bin --out <dir>/water.bin

--out must not be inside public/data (the frozen base is never overwritten here).
Heights: new triangles take y from the original triangle's plane (barycentric),
normal and colour are copied from the source triangle.
"""
import argparse, json, os
import numpy as np
from shapely.geometry import Polygon, shape
from shapely.ops import unary_union, triangulate
from shapely import prepared

HERE = os.path.dirname(os.path.abspath(__file__))
MASK = os.path.join(HERE, "water_extra_mask.geojson")
FROZEN = os.path.realpath(os.path.join(HERE, "..", "..", "public", "data"))

def tri_poly(t):
    return Polygon([(float(t[0]), float(t[2])), (float(t[9]), float(t[11])), (float(t[18]), float(t[20]))])

def y_at(t, x, z):
    # plane through the three vertices (x, y, z) -> y at (x, z)
    x0, y0, z0 = t[0], t[1], t[2]; x1, y1, z1 = t[9], t[10], t[11]; x2, y2, z2 = t[18], t[19], t[20]
    det = (z1 - z2) * (x0 - x2) + (x2 - x1) * (z0 - z2)
    if abs(det) < 1e-12:
        return float((y0 + y1 + y2) / 3)
    l0 = ((z1 - z2) * (x - x2) + (x2 - x1) * (z - z2)) / det
    l1 = ((z2 - z0) * (x - x2) + (x0 - x2) * (z - z2)) / det
    l2 = 1 - l0 - l1
    return float(l0 * y0 + l1 * y1 + l2 * y2)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(HERE, "..", "..", "public", "data", "water.bin"))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = os.path.realpath(a.out)
    if out == os.path.join(FROZEN, "water.bin") or out.startswith(FROZEN + os.sep):
        raise SystemExit("refusing to write inside public/data (frozen base)")
    mask = unary_union([shape(f["geometry"]) for f in json.load(open(MASK))["features"]]).buffer(0)
    pm = prepared.prep(mask)
    src = np.fromfile(a.src, dtype=np.float32).reshape(-1, 27)
    rows = []
    kept = changed = 0
    for t in src:
        P = tri_poly(t)
        if not pm.intersects(P):
            rows.append(t); kept += 1; continue
        inter = P.intersection(mask)
        if inter.area < 1.0:  # sub-m2 overlaps are triangulation noise on earlier cut edges
            rows.append(t); kept += 1; continue
        rest = P.difference(mask).buffer(0)
        changed += 1
        if rest.is_empty or rest.area < 1e-6:
            continue
        polys = list(rest.geoms) if hasattr(rest, "geoms") else [rest]
        for poly in polys:
            if poly.area < 1e-6: continue
            for tri in triangulate(poly):
                if not poly.buffer(1e-6).contains(tri.centroid):
                    continue
                pts = list(tri.exterior.coords)[:3]
                nt = np.zeros(27, dtype=np.float32)
                for k, (x, z) in enumerate(pts):
                    o = 9 * k
                    nt[o] = x; nt[o + 1] = y_at(t, x, z); nt[o + 2] = z
                    nt[o + 3:o + 6] = t[3:6]; nt[o + 6:o + 9] = t[6:9]
                rows.append(nt)
    res = np.array(rows, dtype=np.float32).reshape(-1, 27)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    res.tofile(out)
    print("src tris %d | untouched %d | clipped %d | out tris %d -> %s" % (len(src), kept, changed, len(res), out))

if __name__ == "__main__":
    main()
