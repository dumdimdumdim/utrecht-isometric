"""Patch: Oude Hortus courtyard (comment #19, "there is a botanical garden here at all", "trees inside the courtyard").

Owner comments #19 (tree and garden) ; identified in review/buildings_identified.md (commit 43751f8):
the courtyard is BGT onbegroeidterreindeel G0344.7efe1508fee74282bb0dde669ce2e190 (erf), stored in
scripts/patches/oude_hortus_erf.geojson (scene x,z).

Changes (XY of existing geometry never changes):
  1. terrain.bin: triangles whose centroid lies in the erf and whose colour is the paving colour
     (0.93, 0.89, 0.80) become grass (0.66, 0.75, 0.56), the colour used by the greenery layer.
  2. trees.json: a few lime trees (same species record as trees_add_comments.py) on a grid inside the
     erf, 3 m inset, 8 m spacing, at most MAX_TREES. A tree closer than 0.5 m to an existing one is skipped.

Idempotent: a grass triangle is no longer paving; a tree already in place is skipped.
Writes only into --out-dir (never public/data). Log goes to --log.

Usage:
  python3 scripts/patches/oude_hortus_erf.py --src-dir public/data --out-dir _sample/river-fix/data_hortus \
      --log _sample/river-fix/review/oude_hortus_log.md
"""
import argparse, hashlib, json, os
import numpy as np
import shapely
from shapely.geometry import shape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
FROZEN = os.path.realpath(os.path.join(ROOT, "public", "data"))
PAVING = np.array([0.93, 0.89, 0.80], np.float32)
GRASS = np.array([0.66, 0.75, 0.56], np.float32)
TREE = {"sp": "Tilia", "nl": "Hollandse linde", "pj": 2026, "s": 1.04, "h": 9.44, "r": 1.82, "form": "round", "y": 3.0}
MAX_TREES = 6
SPACING = 8.0
INSET = 3.0


def seed_for(x, z):
    return int(hashlib.md5(f"{x:.2f},{z:.2f}".encode()).hexdigest()[:8], 16) & 0x7FFFFFFF


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", default=FROZEN)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    src = os.path.realpath(a.src_dir)
    out = os.path.realpath(a.out_dir)
    if out == FROZEN or out.startswith(FROZEN + os.sep) or out == src:
        raise SystemExit("refusing to write into the frozen base (public/data) or onto the source")
    os.makedirs(out, exist_ok=True)
    erf = shape(json.load(open(os.path.join(HERE, "oude_hortus_erf.geojson"), encoding="utf-8"))["geometry"])
    shapely.prepare(erf)
    log = ["# Log: Oude Hortus courtyard (comment #19), patch oude_hortus_erf.py", ""]

    T = np.fromfile(os.path.join(src, "terrain.bin"), dtype=np.float32).reshape(-1, 3, 9).copy()
    c = T[:, :, [0, 2]].mean(1)
    inside = shapely.contains_xy(erf, c[:, 0], c[:, 1])
    paving = inside & np.all(np.isclose(T[:, 0, 6:9], PAVING, atol=0.006), axis=1)
    n = int(paving.sum())
    if n:
        T[paving, :, 6:9] = GRASS
    T.tofile(os.path.join(out, "terrain.bin"))
    log.append(f"- terrain: in erf {int(inside.sum())} triangles, paving → lawn: {n} (XY unchanged)")

    # Base list: the out-dir copy if an earlier run wrote one, else the source. A grid spot that already
    # holds a tree (< 0.5 m) is skipped, so a re-run adds nothing (idempotent).
    tree_path = os.path.join(out, "trees.json")
    trees = json.load(open(tree_path if os.path.exists(tree_path) else os.path.join(src, "trees.json"), encoding="utf-8"))
    existing = np.array([[t["x"], t["z"]] for t in trees]) if trees else np.zeros((0, 2))
    minx, miny, maxx, maxy = erf.bounds
    added = []
    # The first MAX_TREES grid spots inside the erf are this patch's trees. A spot that already holds a tree
    # is skipped, so the count stays MAX_TREES over any number of runs (idempotent).
    planned = []
    for gx in np.arange(minx + INSET, maxx - INSET + 0.01, SPACING):
        for gz in np.arange(miny + INSET, maxy - INSET + 0.01, SPACING):
            if len(planned) >= MAX_TREES:
                break
            if erf.buffer(-INSET).contains(shapely.points(gx, gz)):
                planned.append((gx, gz))
    for gx, gz in planned:
        if len(existing) and np.hypot(existing[:, 0] - gx, existing[:, 1] - gz).min() < 0.5:
            log.append(f"- skip ({gx:.1f}, {gz:.1f}): tree already present")
            continue
        x, z = round(float(gx), 2), round(float(gz), 2)
        added.append({"x": x, "z": z, "sp": TREE["sp"], "nl": TREE["nl"], "pj": TREE["pj"], "s": TREE["s"],
                      "h": TREE["h"], "r": TREE["r"], "form": TREE["form"], "seed": seed_for(x, z), "y": TREE["y"]})
    res = trees + added
    json.dump(res, open(os.path.join(out, "trees.json"), "w", encoding="utf-8"), ensure_ascii=False)
    log.append(f"- trees: {len(added)} Tilia added to erf (grid {SPACING} m, setback {INSET} m): "
               + ", ".join(f"({t['x']}, {t['z']})" for t in added))
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
