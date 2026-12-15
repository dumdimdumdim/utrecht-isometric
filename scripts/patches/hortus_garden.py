"""Patch: botanical garden in the Oude Hortus courtyard (owner comment #19, "there is a botanical garden here at all").

The courtyard is the BGT erf in scripts/patches/oude_hortus_erf.geojson (already lawn in terrain.bin).
The glass house (3DBAG pand 0344100000115439) is kept clear: its outline is oude_hortus_orangery_fp.json.

Added, all as triangles in green.bin (terrain.bin is not touched, its XY never changes):
  1. two crossing gravel paths (light brick colour), 2.2 m wide, through the middle of the erf;
  2. up to MAX_BEDS flower beds (dark soil frame, coloured planting inside), off the paths and the glass house;
  3. box shrubs (Buxus) on a loose grid at the edge of the planting, off the beds, paths and glass house.

Idempotent: always rebuilt from --base (a frozen copy of green.bin and trees.json), so a re-run gives the same bytes.
Writes only green.bin and trees.json into --out. Never writes public/data.

Usage (from the repo root):
  python3 scripts/patches/hortus_garden.py --base <dir with green.bin, trees.json> --out <dir> --log <md>
"""
import argparse, hashlib, json, os
import numpy as np
import mapbox_earcut as earcut
from shapely.geometry import LineString, Polygon, box, shape
from shapely.ops import unary_union
import shapely

HERE = os.path.dirname(os.path.abspath(__file__))
GROUND_Z = 3.0
Y_PATH, Y_BED, Y_FLOWER = GROUND_Z + 0.02, GROUND_Z + 0.03, GROUND_Z + 0.04
PATH_RGB = (0.78, 0.66, 0.55)
SOIL_RGB = (0.36, 0.28, 0.22)
FLOWER_RGB = [(0.85, 0.42, 0.58), (0.93, 0.80, 0.30), (0.56, 0.42, 0.72)]
PATH_W = 2.2
BED_W, BED_H, BED_STEP = 6.0, 4.0, 9.0
MAX_BEDS = 6
SHRUB_STEP = 5.0
MAX_SHRUBS = 16
SHRUBS_SPECIES = [
    {"sp": "Buxus sempervirens", "nl": "Buxus", "pj": 2026, "s": 1.0, "h": 1.2, "r": 0.9, "form": "round"},
    {"sp": "Lavandula angustifolia", "nl": "Lavendel", "pj": 2026, "s": 1.0, "h": 0.9, "r": 0.7, "form": "round"},
]


def seed_for(x, z):
    return int(hashlib.md5(f"{x:.2f},{z:.2f}".encode()).hexdigest()[:8], 16) & 0x7FFFFFFF


def orient_up(a, b, c):
    """Return (a, b, c) with the front face pointing +Y (cross_y > 0), as the BGT rows do."""
    if (b[1] - a[1]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[1] - a[1]) < 0:
        b, c = c, b
    return a, b, c


def rows_from_poly(poly, y, rgb):
    """Shapely polygon (scene x,z) -> 27-float triangle rows at height y, normal +Y."""
    rows = []
    if poly.is_empty:
        return rows
    polys = poly.geoms if hasattr(poly, "geoms") else [poly]
    for p in polys:
        if p.geom_type != "Polygon" or p.area < 0.05:
            continue
        ext = np.asarray(p.exterior.coords)[:-1, :2].astype(np.float64)
        rings = [ext] + [np.asarray(h.coords)[:-1, :2].astype(np.float64) for h in p.interiors]
        flat = np.vstack(rings)
        ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
        idx = np.array(earcut.triangulate_float64(flat, ends), dtype=np.int64).reshape(-1, 3)
        for t in flat[idx]:
            a, b, c = orient_up(*[tuple(v) for v in t])
            verts = [(float(x), y, float(z)) for x, z in (a, b, c)]
            rows.append([v for pt in verts for v in (*pt, 0.0, 1.0, 0.0, *rgb)])
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="dir with the frozen green.bin and trees.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()

    erf = shape(json.load(open(os.path.join(HERE, "oude_hortus_erf.geojson"), encoding="utf-8"))["geometry"])
    fp = Polygon(json.load(open(os.path.join(HERE, "oude_hortus_orangery_fp.json")))["ring"])
    house = fp.buffer(2.0)
    minx, miny, maxx, maxy = erf.bounds
    cx, cz = (minx + maxx) / 2, (miny + maxy) / 2
    inner = erf.buffer(-1.5).difference(house)

    # 1. paths: one north-south and one east-west through the middle, off the glass house
    p_ns = LineString([(cx, miny - 5), (cx, maxy + 5)]).buffer(PATH_W / 2, cap_style=2)
    p_ew = LineString([(minx - 5, cz), (maxx + 5, cz)]).buffer(PATH_W / 2, cap_style=2)
    paths = unary_union([p_ns, p_ew]).intersection(inner)

    # 2. beds: a grid over the courtyard, keep the ones that clear the paths and the glass house
    beds = []
    for gx in np.arange(minx + 3, maxx - 3, BED_STEP):
        for gz in np.arange(miny + 3, maxy - 3, BED_STEP):
            r = box(gx, gz, gx + BED_W, gz + BED_H)
            if not erf.buffer(-2.0).contains(r):
                continue
            if r.intersects(house) or r.buffer(1.0).intersects(paths):
                continue
            beds.append(r)
            if len(beds) >= MAX_BEDS:
                break
        if len(beds) >= MAX_BEDS:
            break

    rows = []
    rows += rows_from_poly(paths, Y_PATH, PATH_RGB)
    for i, r in enumerate(beds):
        rows += rows_from_poly(r, Y_BED, SOIL_RGB)
        flower = r.buffer(-0.7)
        rows += rows_from_poly(flower, Y_FLOWER, FLOWER_RGB[i % len(FLOWER_RGB)])

    # 3. shrubs: loose grid at the edge of the planting, off beds, paths and the glass house
    bed_u = unary_union(beds).buffer(1.0) if beds else None
    keep_out = unary_union([p for p in [house.buffer(1.5), paths.buffer(1.2), bed_u] if p is not None])
    base_trees = json.load(open(os.path.join(a.base, "trees.json"), encoding="utf-8"))
    T = np.array([[t["x"], t["z"]] for t in base_trees]) if base_trees else np.zeros((0, 2))
    shrubs = []
    for gx in np.arange(minx + 2.5, maxx - 2.5, SHRUB_STEP):
        for gz in np.arange(miny + 2.5, maxy - 2.5, SHRUB_STEP):
            if len(shrubs) >= MAX_SHRUBS:
                break
            p = shapely.points(gx, gz)
            if not erf.buffer(-2.0).contains(p) or keep_out.contains(p):
                continue
            if len(T) and np.hypot(T[:, 0] - gx, T[:, 1] - gz).min() < 2.5:
                continue
            shrubs.append((round(float(gx), 2), round(float(gz), 2)))

    added = []
    for i, (x, z) in enumerate(shrubs):
        sp = SHRUBS_SPECIES[i % len(SHRUBS_SPECIES)]
        t = {"x": x, "z": z, "sp": sp["sp"], "nl": sp["nl"], "pj": sp["pj"], "s": sp["s"],
             "h": sp["h"], "r": sp["r"], "form": sp["form"], "seed": seed_for(x, z), "y": GROUND_Z}
        added.append(t)

    base_green = np.fromfile(os.path.join(a.base, "green.bin"), dtype=np.float32).reshape(-1, 27)
    new_rows = np.array(rows, np.float32).reshape(-1, 27) if rows else np.zeros((0, 27), np.float32)
    os.makedirs(a.out, exist_ok=True)
    np.vstack([base_green, new_rows]).astype(np.float32).tofile(os.path.join(a.out, "green.bin"))
    json.dump(base_trees + added, open(os.path.join(a.out, "trees.json"), "w"), ensure_ascii=False)

    log = ["# Log: botanical garden in the Oude Hortus courtyard (patch hortus_garden.py)", ""]
    log.append(f"- paths: {paths.area:.0f} m2 (two crossing, width {PATH_W} m)")
    log.append(f"- flower beds: {len(beds)} pcs., {BED_W:.0f}x{BED_H:.0f} m each, flower colours: pink, yellow, purple")
    log.append(f"- shrubs: {len(added)} pcs., Buxus and Lavandula in equal numbers (grid {SHRUB_STEP:.0f} m, outside beds, paths and greenhouse)")
    log.append(f"- new triangles in green.bin: {len(rows)}; XY of existing objects unchanged")
    log.append("- greenhouse (pand 0344100000115439) not touched, its outline is taken from 3DBAG")
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
