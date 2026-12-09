"""Patch: more trees on the courtyard lawns of courtyard_green.py (owner: "больше зелени и деревьев").

For each comment point of trees_add_comments.json in --comments: the same BGT onbegroeidterreindeel polygon
as courtyard_green.py, shrunk by 3 m (clear of walls), gets trees on a staggered 10 m grid, at most 10 per
courtyard; a tree within 5 m of an existing tree is skipped. Species and size rule as courtyard_green.py.
Reads and writes only trees.json. Same input gives the same output.

Usage (repo root): python3 scripts/patches/courtyard_trees_more.py --trees public/data/trees.json --comments 16,17,...
"""
import argparse, json, os, sys
import numpy as np
from shapely.geometry import Point
from shapely.strtree import STRtree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from courtyard_green import load_bgt_to_scene, seed_for, GROUND_Z, CFG  # noqa: E402

STEP, INSET, CAP, CLEAR = 10.0, 3.0, 10, 5.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trees", required=True)
    ap.add_argument("--comments", required=True)
    a = ap.parse_args()
    ids = {int(c) for c in a.comments.split(",")}
    cfg = json.load(open(CFG)); sp = cfg["species"]
    onb = load_bgt_to_scene("onbegroeidterreindeel"); idx = STRtree(onb)
    trees = json.load(open(a.trees))
    XY = [(t["x"], t["z"]) for t in trees]
    added = 0
    for p in cfg["points"]:
        if p["comment"] not in ids:
            continue
        pt = Point(p["x"], p["z"])
        hits = [onb[i] for i in idx.query(pt.buffer(1.0)) if onb[i].distance(pt) < 0.5]
        if not hits:
            continue
        inner = max(hits, key=lambda g: g.area).buffer(-INSET)
        if inner.is_empty:
            continue
        x0, z0, x1, z1 = inner.bounds
        n = 0
        for j, z in enumerate(np.arange(z0 + STEP / 2, z1, STEP)):
            for x in np.arange(x0 + STEP / 2 + (STEP / 2 if j % 2 else 0), x1, STEP):
                if n >= CAP or not inner.contains(Point(x, z)):
                    continue
                A = np.array(XY) if XY else np.zeros((0, 2))
                if len(A) and np.hypot(A[:, 0] - x, A[:, 1] - z).min() < CLEAR:
                    continue
                x, z = round(float(x), 2), round(float(z), 2)
                s = 0.8 + 0.4 * ((seed_for(x, z) % 1000) / 1000.0)
                trees.append({"x": x, "z": z, "sp": sp["sp"], "nl": sp["nl"], "pj": sp["pj"], "s": round(sp["s"] * s, 3),
                              "h": round(sp["h"] * s, 2), "r": round(sp["r"] * s, 2), "form": sp["form"],
                              "seed": seed_for(x, z), "y": GROUND_Z})
                XY.append((x, z)); n += 1
        added += n
        print(f"#{p['comment']}: +{n} trees")
    json.dump(trees, open(a.trees, "w"))
    print("trees added:", added)


if __name__ == "__main__":
    main()
