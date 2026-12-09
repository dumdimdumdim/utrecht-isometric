"""Oude Hortus garden plan (owner-approved 2026-12-09): a cross of paths, four flower beds, lawn.

Works on the courtyard erf (BGT onbegroeidterreindeel, scripts/patches/oude_hortus_erf.geojson), which is
flat at y = 3.0 (street level) in terrain.bin. The lawn is the paving→grass recolour made by oude_hortus_erf.py.
This script adds, on top of the terrain at y = 3.02 (2 cm above the lawn):
  * a cross of two paths, width 2.5 m, through the courtyard centre, paving colour;
  * four flower beds, one per quadrant between the paths, earth colour (mulch under planting).
Triangles are emitted counter-clockwise seen from above (normal +y), so they are not back-face culled.

Idempotent: the input terrain must not already contain these triangles (checked by colour count).
Writes only into --out-dir. Input may be plain or IDX1; output is IDX1 (37 MB) as in main.

Usage:
  python3 scripts/patches/oude_hortus_garden.py --src-dir public/data --out-dir _sample/river-fix/data_garden \
      --log _sample/river-fix/review/oude_hortus_garden_log.md
"""
import argparse, json, os, sys
import numpy as np
import shapely
import mapbox_earcut as earcut
from shapely.geometry import shape, box, Polygon
from shapely import affinity

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import index_layers as IL

PAVING = np.array([0.93, 0.89, 0.80], np.float32)
PATH = (0.93, 0.89, 0.80)          # same paving colour as the courtyard, so the paths read as paved
BED = (0.42, 0.34, 0.26)           # earth / mulch in the beds
Y = 3.02
PATH_W = 2.5
BED_INSET = 1.2                    # beds start this far from the paths
ERF = os.path.join(HERE, "oude_hortus_erf.geojson")


def ccw(ring):
    """Force counter-clockwise (seen from +y) order of a 2D ring given as (N,2) in x,z."""
    a = np.asarray(ring, float)
    area = 0.5 * np.sum(a[:, 0] * np.roll(a[:, 1], -1) - np.roll(a[:, 0], -1) * a[:, 1])
    return a if area > 0 else a[::-1]


def polys_to_rows(geom, col):
    """Shapely (Multi)Polygon -> rows (T,3,9) of flat triangles at Y with up normals and colour col."""
    geoms = geom.geoms if hasattr(geom, "geoms") else [geom]
    rows = []
    for g in geoms:
        if g.is_empty or g.geom_type != "Polygon":
            continue
        rings = [ccw(g.exterior.coords)] + [ccw(r.coords)[::-1] for r in g.interiors]   # holes clockwise
        flat = np.concatenate(rings)
        ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
        idx = np.array(earcut.triangulate_float64(flat, ends), dtype=np.int64).reshape(-1, 3)
        for t in idx:
            pts = flat[t]
            # ensure CCW from above: cross product z-component in (x,z) must be positive
            cr = (pts[1, 0] - pts[0, 0]) * (pts[2, 1] - pts[0, 1]) - (pts[1, 1] - pts[0, 1]) * (pts[2, 0] - pts[0, 0])
            if cr < 0:
                pts = pts[[0, 2, 1]]
            tri = np.zeros((3, 9), np.float32)
            for k in range(3):
                tri[k, 0] = pts[k, 0]; tri[k, 1] = Y; tri[k, 2] = pts[k, 1]
                tri[k, 3:6] = (0, 1, 0); tri[k, 6:9] = col
            rows.append(tri)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    src = os.path.realpath(a.src_dir); out = os.path.realpath(a.out_dir)
    if out == os.path.realpath(os.path.join(ROOT, "public", "data")):
        raise SystemExit("refusing to write into public/data; use --out-dir")
    os.makedirs(out, exist_ok=True)

    raw = open(os.path.join(src, "terrain.bin"), "rb").read()
    T = IL.decode(raw).copy() if raw[:4] == b"IDX1" else np.frombuffer(raw, np.float32).reshape(-1, 3, 9).copy()
    if np.any(np.all(np.isclose(T[:, 0, 6:9], np.array(BED, np.float32), atol=1e-4), axis=1)):
        raise SystemExit("garden triangles already present in terrain; nothing written")

    erf = shape(json.load(open(ERF, encoding="utf-8"))["geometry"])
    cx, cz = erf.centroid.x, erf.centroid.y
    # the cross follows the courtyard's own axes (its minimum rotated rectangle)
    mrr = np.array(erf.minimum_rotated_rectangle.exterior.coords)
    e1 = mrr[1] - mrr[0]
    ang = np.degrees(np.arctan2(e1[1], e1[0]))
    inner = erf.buffer(-0.6)
    L = 200.0
    h_path = affinity.rotate(box(cx - L, cz - PATH_W / 2, cx + L, cz + PATH_W / 2), ang, origin=(cx, cz))
    v_path = affinity.rotate(box(cx - PATH_W / 2, cz - L, cx + PATH_W / 2, cz + L), ang, origin=(cx, cz))
    paths = inner.intersection(h_path.union(v_path))
    # four beds, one in each quadrant between the paths: rectangles in the cross frame, then rotated
    beds = []
    for su in (-1, 1):
        for sv in (-1, 1):
            u0, u1 = sorted([su * (PATH_W / 2 + BED_INSET), su * (PATH_W / 2 + BED_INSET + 10.0)])
            v0, v1 = sorted([sv * (PATH_W / 2 + BED_INSET), sv * (PATH_W / 2 + BED_INSET + 9.0)])
            beds.append(box(cx + u0, cz + v0, cx + u1, cz + v1))
    beds = [affinity.rotate(b, ang, origin=(cx, cz)) for b in beds]
    bed_geom = inner.intersection(shapely.unary_union(beds)).difference(paths.buffer(0.01))
    rows = polys_to_rows(paths, PATH) + polys_to_rows(bed_geom, BED)
    add = np.stack(rows).astype(np.float32) if rows else np.zeros((0, 3, 9), np.float32)
    T2 = np.concatenate([T, add])
    buf, _ = IL.encode(T2)
    open(os.path.join(out, "terrain.bin"), "wb").write(buf)

    log = ["# Ботанический сад Oude Hortus: дорожки крестом, клумбы, газон (владелец одобрил 2026-12-09)", ""]
    log.append(f"- куртьярд: центр ({cx:.2f}, {cz:.2f}), ось креста {ang:.1f}°, площадь {erf.area:.0f} м²")
    log.append(f"- дорожки: {paths.area:.0f} м² ({len(polys_to_rows(paths, PATH))} треугольников), ширина {PATH_W} м")
    log.append(f"- клумбы: {bed_geom.area:.0f} м² в четырёх квадрантах ({len(polys_to_rows(bed_geom, BED))} треугольников)")
    log.append(f"- terrain: добавлено {len(add)} треугольников на y = {Y}; газон не меняется; IDX1 {len(buf) / 1e6:.1f} МБ")
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
