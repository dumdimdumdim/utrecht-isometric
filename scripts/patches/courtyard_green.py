"""Patch: greenery for the courtyards the owner marked on the preview ("more greenery and trees",
"trees inside the courtyard", 2026-12-08).

For each selected comment:
  * finds the BGT onbegroeidterreindeel polygon (bare paved courtyard) that holds the comment point;
  * adds a lawn surface over that polygon to green.bin (same 27-float triangle rows, colour as BGT begroeid);
  * adds one tree per point listed in trees_add_comments.json (same species, same rule as before:
    skipped if a tree of that species is within 0.5 m, and skipped if the point is outside the lawn).

Idempotent: always rebuilds from --base (the frozen published copies), so a re-run gives the same bytes.
Writes only green.bin and trees.json into --out. Never touches terrain.bin.

Usage (from the repo root):
  python3 scripts/patches/courtyard_green.py --base <dir with green.bin, trees.json> \
      --out public/data --comments 16,17,18 --log review/courtyard_green/log.md
"""
import argparse, hashlib, json, os, sys
import numpy as np
import mapbox_earcut as earcut
from shapely import affinity
from shapely.geometry import Point, shape
from shapely.strtree import STRtree

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
BGT = os.path.abspath(os.path.join(REPO, "..", "shared-raw", "bgt"))
CFG = os.path.join(HERE, "trees_add_comments.json")
OX, OZ = 136680.0, 455680.0          # RD origin, same as scripts/process.py
GROUND_Z = 3.0                       # process.py GROUND_Z
LAWN_Y = GROUND_Z + 0.01             # as the BGT begroeid surface in process.py
LAWN_RGB = (0.659, 0.753, 0.565)     # BGT begroeid colour in process.py


def seed_for(x, z):
    return int(hashlib.md5(f"{x:.1f},{z:.1f}".encode()).hexdigest()[:8], 16) & 0x7FFFFFFF


def load_bgt_to_scene(name):
    g = json.load(open(os.path.join(BGT, name + ".geojson")))
    out = []
    for f in g["features"]:
        try:
            s = shape(f["geometry"])
            if not s.is_valid:
                s = s.buffer(0)
            # RD (x, y) -> scene (x - OX, -(y - OY)); affine [a,b,d,e,xoff,yoff]
            out.append(affinity.affine_transform(s, [1, 0, 0, -1, -OX, OZ]))
        except Exception:
            pass
    return out


def lawn_triangles(poly):
    """Triangulate a shapely polygon (scene x,z) with holes -> list of 3 (x,z) tuples."""
    ext = np.asarray(poly.exterior.coords)[:-1, :2].astype(np.float64)
    rings = [ext]
    for h in poly.interiors:
        rings.append(np.asarray(h.coords)[:-1, :2].astype(np.float64))
    flat = np.vstack(rings)
    ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    idx = np.array(earcut.triangulate_float64(flat, ends), dtype=np.int64).reshape(-1, 3)
    return flat[idx]  # (n, 3, 2)


def lawn_rows(tris):
    rows = []
    nx, ny, nz = 0.0, 1.0, 0.0
    for t in tris:
        # Winding: the renderer front face is the one whose cross product points up (+Y).
        # Matches the BGT begroeid rows (99.6% of up-facing rows have cross_y > 0).
        (ax, az), (bx, bz), (cx, cz) = t
        if (bz - az) * (cx - ax) - (bx - ax) * (cz - az) < 0:
            (bx, bz), (cx, cz) = (cx, cz), (bx, bz)
        verts = [(float(x), LAWN_Y, float(z)) for x, z in ((ax, az), (bx, bz), (cx, cz))]
        rows.append([v for p in verts for v in (*p, nx, ny, nz, *LAWN_RGB)])
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="dir holding the frozen green.bin and trees.json")
    ap.add_argument("--out", required=True, help="dir to write green.bin and trees.json into")
    ap.add_argument("--comments", required=True, help="comma-separated comment ids from trees_add_comments.json")
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    ids = {int(c) for c in a.comments.split(",") if c.strip()}

    cfg = json.load(open(CFG))
    sp = cfg["species"]
    points = [p for p in cfg["points"] if p["comment"] in ids]
    missing = ids - {p["comment"] for p in points}

    onb = load_bgt_to_scene("onbegroeidterreindeel")
    tree_idx = STRtree(onb)
    log = [f"# Courtyard greening, patch courtyard_green.py (comments {sorted(ids)})", ""]
    if missing:
        log.append(f"- no tree point in trees_add_comments.json for: {sorted(missing)}")

    lawn_all, trees_add = [], []
    for p in points:
        x, z = float(p["x"]), float(p["z"])
        pt = Point(x, z)
        hits = [onb[i] for i in tree_idx.query(pt.buffer(1.0)) if onb[i].distance(pt) < 0.5]
        if not hits:
            log.append(f"- #{p['comment']} ({x}, {z}): no BGT onbegroeidterreindeel at the point, skipped")
            continue
        poly = max(hits, key=lambda g: g.area)
        tris = lawn_triangles(poly)
        lawn_all.extend(lawn_rows(tris))
        if not poly.buffer(0.01).contains(pt):
            log.append(f"- #{p['comment']} ({x}, {z}): point not inside its courtyard polygon, no tree")
            continue
        trees_add.append({"x": x, "z": z, "sp": sp["sp"], "nl": sp["nl"], "pj": sp["pj"], "s": sp["s"],
                          "h": sp["h"], "r": sp["r"], "form": sp["form"], "seed": seed_for(x, z), "y": GROUND_Z,
                          "comment": p["comment"]})
        log.append(f"- #{p['comment']} ({x}, {z}): courtyard {poly.area:.0f} m2, lawn {len(tris)} tris, "
                   f"tree {sp['sp']} h={sp['h']} r={sp['r']}")

    # green.bin: frozen base + lawn rows
    base_green = np.fromfile(os.path.join(a.base, "green.bin"), dtype=np.float32).reshape(-1, 27)
    green = np.vstack([base_green, np.array(lawn_all, np.float32).reshape(-1, 27)]) if lawn_all else base_green
    os.makedirs(a.out, exist_ok=True)
    green.astype(np.float32).tofile(os.path.join(a.out, "green.bin"))

    # trees.json: frozen base + trees that do not already stand there
    base_trees = json.load(open(os.path.join(a.base, "trees.json")))
    T = np.array([[t["x"], t["z"]] for t in base_trees if t.get("sp") == sp["sp"]]) if base_trees else np.zeros((0, 2))
    added = []
    for t in trees_add:
        if len(T) and np.hypot(T[:, 0] - t["x"], T[:, 1] - t["z"]).min() < 0.5:
            log.append(f"  - tree #{t['comment']} skipped: {sp['sp']} already within 0.5 m")
            continue
        t = {k: v for k, v in t.items() if k != "comment"}
        added.append(t)
    res = base_trees + added
    json.dump(res, open(os.path.join(a.out, "trees.json"), "w"), ensure_ascii=False)

    log.append("")
    log.append(f"lawn triangles added: {len(lawn_all)} | trees added: {len(added)}")
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
