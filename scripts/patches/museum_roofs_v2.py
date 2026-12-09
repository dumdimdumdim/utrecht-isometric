"""Patch: Centraal Museum roofs v2 (fixes the roofs that hang above the walls after museum_edits.py).

Cause: museum_edits.py started every new roof at the highest wall of its footprint part. For the two LoD2.2
buildings (0344100000154560 Nijntje strip, 0344100000065575 courtyard wing) the highest wall is a gable peak or a
stair tower, so the eave sat at ridge height (19.5 / 28.5 m) and the roof floated over the lower walls. For
0344100000029906 (LoD1.3) a 13.7 m2 bit at 21.6 m lifted the whole 19.5 m wing roof by 2.1 m.

v2, per building (roof range replaced: current roof collapsed to zero area, new roof appended, r0/rn moved):
  all three       their own 3DBAG roof (museum_roof3dbag_<id>.bin, from before ef8a6f0), which ends exactly on their
                  walls: sloped 3DBAG faces are kept, every flat level polygon gets a hipped roof that starts at that
                  level (= top of the walls under it); levels under 30 m2 stay flat; dormers on levels over 300 m2.
                  All slate. The cone museum_edits.py put on the half-round bay of 065575 is dropped (it floated above it).
Meta: r0/rn moved and nofacade=true (the generic small-window grid doubled the baked tall windows).
Walls, baked windows and the other buildings are untouched. Never writes public/data.

Usage: python3 scripts/patches/museum_roofs_v2.py --src-dir <data dir> --out-dir <dir>
Writes cell_1_2_r.bin, buildings_meta.json, manifest.json into --out-dir (other files: none).
"""
import argparse, json, os, sys
import numpy as np
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import museum_edits as m  # noqa: E402

LOD22 = ["0344100000154560", "0344100000065575"]
LOD13 = ["0344100000029906"]


def orig(tail):
    return np.fromfile(os.path.join(HERE, f"museum_roof3dbag_{tail[-6:]}.bin"), "<f4").reshape(-1, 3, 9).copy()


def hip2(poly, top, slope=m.SLOPE, hmax=m.HMAX):
    """Hipped roof, height = top + min(slope * distance to the eave, hmax), with clean ridges: the triangulation
    points are the eave (every 0.5 m) plus the Voronoi vertices of the eave inside the polygon (= its medial axis,
    where the ridges and hips are), so every slope is one plane from eave to ridge (no saw teeth from a grid)."""
    import shapely
    from scipy.spatial import Delaunay, Voronoi
    poly = poly.simplify(0.3)
    ext = poly.exterior
    L = ext.length
    k = max(12, int(L / 0.5))
    bpts = np.array([ext.interpolate(i * L / k).coords[0] for i in range(k)])
    V = Voronoi(bpts).vertices
    inner = poly.buffer(-0.3)
    V = V[shapely.contains_xy(inner, V[:, 0], V[:, 1])] if not inner.is_empty else np.zeros((0, 2))
    # thin the medial points (Voronoi gives one every few cm along a ridge)
    if len(V):
        q = np.round(V / 0.4).astype(np.int64)
        _, ui = np.unique(q, axis=0, return_index=True)
        V = V[np.sort(ui)]
    pts = np.concatenate([bpts, V]) if len(V) else bpts
    d = shapely.distance(ext, shapely.points(pts))
    h = top + np.minimum(slope * d, hmax)
    P3 = np.stack([pts[:, 0], h, pts[:, 1]], 1)
    tr = Delaunay(pts).simplices
    cen = pts[tr].mean(1)
    keep = shapely.contains_xy(poly.buffer(0.05), cen[:, 0], cen[:, 1])
    m.col_cur[0] = m.SLATE
    res = [t for t in (m.face(P3[a], P3[b], P3[c], (0, 1, 0)) for a, b, c in tr[keep]) if t is not None]
    return np.array(res, np.float32).reshape(-1, 3, 9)


def hip_levels(o):
    """Flat 3DBAG roof levels get a hipped roof that starts at the level; sloped 3DBAG faces are kept (slate)."""
    flat = np.ptp(o[:, :, 1], 1) < 0.05
    keep = o[~flat].copy()
    keep[:, :, 6:9] = m.SLATE
    out = [keep]
    o = o[flat]
    ys = np.round(o[:, :, 1].mean(1), 1)
    for y in sorted(set(ys)):
        u = unary_union([Polygon(t[:, [0, 2]]).buffer(0) for t in o[ys == y]]).buffer(0.05).buffer(-0.05)
        for p in (list(u.geoms) if isinstance(u, MultiPolygon) else [u]):
            if p.is_empty or p.area < 1.0:
                continue
            if p.area < 30.0:
                out.append(m.hip_roof(p, y, m.SLATE, slope=0.0))
            else:
                out.append(hip2(p, y))
                if p.area > 300.0:
                    out.append(m.dormers(p, y))
    return np.concatenate([x for x in out if len(x)]).reshape(-1, 3, 9)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args()
    src, out = os.path.realpath(a.src_dir), os.path.realpath(a.out_dir)
    if out == os.path.realpath(os.path.join(HERE, "..", "..", "public", "data")):
        raise SystemExit("refusing to write into public/data")
    os.makedirs(out, exist_ok=True)
    meta = json.load(open(os.path.join(src, "buildings_meta.json"), encoding="utf-8"))
    man = json.load(open(os.path.join(src, "manifest.json"), encoding="utf-8"))
    R = np.fromfile(os.path.join(src, "cell_1_2_r.bin"), "<f4").reshape(-1, 3, 9).copy()
    for tail in LOD22 + LOD13:
        b = m.find(meta, tail)
        cur = R[b["r0"]: b["r0"] + b["rn"]].copy()
        o = orig(tail)
        new = hip_levels(o)
        # the conical roof museum_edits.py put on the half-round bay of 065575 is dropped: its circle fit was 7.6 m
        # and it floated 3-14 m above the bay, which has its own 3DBAG roof (now hipped like the rest)
        R[b["r0"]: b["r0"] + b["rn"], 1] = R[b["r0"]: b["r0"] + b["rn"], 0]
        R[b["r0"]: b["r0"] + b["rn"], 2] = R[b["r0"]: b["r0"] + b["rn"], 0]
        start = len(R)
        R = np.concatenate([R, new.astype("<f4")])
        print(f"{tail[-6:]}: roof {b['rn']} -> {len(new)} tris, r0 {start}")
        b["r0"], b["rn"] = start, len(new)
        # only the tall dark windows baked by museum_edits.py: no generic window grid on top of them (owner: extra windows)
        b["nofacade"] = True
    man["cells"]["1_2"]["r"] = len(R) * 3
    R.astype("<f4").reshape(-1, 9).tofile(os.path.join(out, "cell_1_2_r.bin"))
    json.dump(meta, open(os.path.join(out, "buildings_meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(man, open(os.path.join(out, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
