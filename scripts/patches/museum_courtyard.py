"""Patch: the courtyard of the Centraal / Nijntje museum block becomes lawn (owner note 2026-12-09:
"the courtyard is lawn with trees and paths, not paving").

The courtyard is the BGT onbegroeidterreindeel (bare land) polygon that holds the point (395, 520) scene,
i.e. RD (137075, 455160). BGT has several overlapping copies of it, so the copies are unioned; the part under
the museum buildings is cut away (buildings stand on the lawn, the lawn must not show through them).
The lawn is the same surface as in courtyard_green.py: 27-float rows in green.bin, LAWN_Y = 3.01, begroeid colour.
Trees: Tilia, same species as courtyard_green.py, four trees inside the lawn, clear of the buildings.

Idempotent: always rebuilds from --base (the frozen green.bin and trees.json). Writes only green.bin and
trees.json into --out-dir. Never public/data. Uses the same BGT copy as courtyard_green.py (shared-raw/bgt).

Usage (from the repo root):
  python3 scripts/patches/museum_courtyard.py --base public/data --out _sample/museum/data_museum \
      --log review/museum/courtyard_log.md
"""
import argparse, json, os, sys
import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union, nearest_points
import shapely

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from courtyard_green import load_bgt_to_scene, lawn_triangles, lawn_rows, seed_for, GROUND_Z  # noqa: E402
from museum_edits import footprint_parts  # noqa: E402

COURT_XZ = (395.0, 520.0)           # a point inside the museum courtyard (scene x, z)
BOX = (340.0, 470.0, 445.0, 600.0)  # look only at BGT polygons near the block
SPECIES = {"sp": "Tilia", "nl": "Hollandse linde", "pj": 2026, "s": 1.04, "h": 9.44, "r": 1.82, "form": "round"}
TREES = [(378.0, 500.0), (366.0, 530.0), (410.0, 508.0), (384.0, 486.0)]   # candidates, moved to the nearest free spot


def cell_footprints(src_dir, box):
    """Footprints of the buildings near the courtyard (all cells touching the box), for the cut."""
    meta = json.load(open(os.path.join(src_dir, "buildings_meta.json"), encoding="utf-8"))
    polys = []
    x0, z0, x1, z1 = box
    for b in meta:
        if b["maxx"] < x0 or b["minx"] > x1 or b["maxz"] < z0 or b["minz"] > z1:
            continue
        R = np.fromfile(os.path.join(src_dir, f"cell_{b['cell']}_r.bin"), "<f4").reshape(-1, 3, 9)
        R = R[b["r0"]: b["r0"] + b["rn"]]
        polys += footprint_parts(R)
    return unary_union(polys) if polys else Polygon()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="public/data", help="dir with the frozen green.bin, trees.json and cells")
    ap.add_argument("--out", required=True)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    base = os.path.realpath(a.base)
    out = os.path.realpath(a.out)
    if out.endswith(os.path.join("public", "data")):
        raise SystemExit("refusing to write into public/data; use a sample dir")
    os.makedirs(out, exist_ok=True)

    onb = load_bgt_to_scene("onbegroeidterreindeel")
    pt = Point(*COURT_XZ)
    hits = [g for g in onb if g.distance(pt) < 0.5 and g.bounds[0] >= BOX[0] - 5 and g.bounds[2] <= BOX[2] + 5]
    if not hits:
        raise SystemExit("no BGT bare-land polygon at the courtyard point")
    court = unary_union([g.buffer(0) for g in hits]).buffer(0.02).buffer(-0.02)
    if court.geom_type == "MultiPolygon":
        court = max(court.geoms, key=lambda g: g.area)
    bld = cell_footprints(base, BOX)
    lawn = court.difference(bld.buffer(0.3)) if not bld.is_empty else court
    if lawn.geom_type == "MultiPolygon":
        lawn = max(lawn.geoms, key=lambda g: g.area)
    tris = lawn_triangles(lawn)
    # earcut does not fix orientation: make every lawn triangle front-facing from above (normal +y), as in process.py
    e1 = tris[:, 1] - tris[:, 0]; e2 = tris[:, 2] - tris[:, 0]      # (n, 2) in x, z
    ny = e1[:, 1] * e2[:, 0] - e1[:, 0] * e2[:, 1]                     # y component of the 3D cross product
    tris = np.where((ny < 0)[:, None, None], tris[:, [0, 2, 1]], tris)
    rows = lawn_rows(tris)

    green = np.fromfile(os.path.join(base, "green.bin"), dtype=np.float32).reshape(-1, 27)
    green = np.vstack([green, np.array(rows, np.float32).reshape(-1, 27)])
    green.astype(np.float32).tofile(os.path.join(out, "green.bin"))

    # trees: four Tilia on the lawn, clear of buildings by 3 m and of each other by 8 m
    trees = json.load(open(os.path.join(base, "trees.json")))
    placed = []
    inside = lawn.buffer(-3.0)
    free = inside.difference(bld.buffer(3.0)) if not bld.is_empty else inside
    for (x, z) in TREES:
        p = Point(x, z)
        if free.is_empty:
            break
        if not free.contains(p):
            p = nearest_points(free, p)[0]
        if any(np.hypot(p.x - q[0], p.y - q[1]) < 8.0 for q in placed):
            continue
        placed.append((float(p.x), float(p.y)))
    new_trees = [{"x": round(x, 2), "z": round(z, 2), "sp": SPECIES["sp"], "nl": SPECIES["nl"], "pj": SPECIES["pj"],
                  "s": SPECIES["s"], "h": SPECIES["h"], "r": SPECIES["r"], "form": SPECIES["form"],
                  "seed": seed_for(round(x, 1), round(z, 1)), "y": GROUND_Z} for x, z in placed]
    json.dump(trees + new_trees, open(os.path.join(out, "trees.json"), "w"), ensure_ascii=False)

    log = ["# Courtyard of the museum block: lawn and trees", "",
           f"- BGT onbegroeidterreindeel: {len(hits)} copies, merged; courtyard area {court.area:.0f} m2",
           f"- minus buildings (3 m setback): lawn {lawn.area:.0f} m2, {len(tris)} triangles, {len(rows)} rows in green.bin",
           f"- trees (Tilia, as in courtyard_green): {len(new_trees)} pcs. " + ", ".join(f"({x:.1f}, {z:.1f})" for x, z in placed)]
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
