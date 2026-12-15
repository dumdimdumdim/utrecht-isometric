"""Patch: Bibliotheek Neude 11 (pand 0344100000040699, former post office), owner feedback 2026-12-09.

Owner (screenshot with yellow outline, thread message 2026-12-09 10:18 UTC):
  1. The facade has two tall storeys of tall vertical windows, not five rows of small generic windows.
     -> the building leaves the generic facade-window pass (meta.nofacade = true) and gets two rows of
        custom tall windows, appended to cell_-1_-2_w.bin.
  2. The 'glass lantern' (dark box on the roof, step 5 of building_edits.py) is wrong and is NOT applied.
     Owner's second note (2026-12-09 11:07): do not draw a new roof, only repaint the existing roof
     polygons inside the yellow line. The roof triangles of this building whose centre lies in the
     rectangle around the courtyard get the pale blue-grey glass colour; geometry is not changed.

Writes straight into public/data (the map), as the owner asked. Idempotent: if the building's meta
already carries 'neude_patch', nothing is changed. Only cell_-1_-2_w.bin, cell_-1_-2_r.bin,
buildings_meta.json (this building's record) and manifest.json (cell counts) are touched.
Renderer: vertex colours only, so 'translucent' is approximated by a pale blue-grey colour, no alpha.

Usage:
  python3 scripts/patches/library_neude.py            # apply
  python3 scripts/patches/library_neude.py --dry-run  # report only
"""
import argparse, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
DATA = os.path.join(ROOT, "public", "data")
sys.path.insert(0, HERE)
from building_edits import wall_windows, find  # noqa: E402  (same helpers as the other patches)

TAIL = "0344100000040699"
CELL = "-1_-2"
MARK = "neude_patch"

GLASS_WIN = np.array([0.16, 0.21, 0.27], np.float32)     # dark window glass, as the other window layers
GLASS_ROOF = np.array([0.70, 0.78, 0.84], np.float32)    # pale blue-grey glass roof

# Owner outline, approximated: rectangle around the courtyard middle (centre = pand bbox centre)
ROOF_RECT_HALF = (11.0, 10.0)   # half sizes in x and z, metres
WIN_W, WIN_H, WIN_PITCH, WIN_DEPTH = 2.0, 7.4, 3.2, 0.12
WALL_TOP = 21.5                 # the lower block (two storeys) tops out at y 20.1-22.4; the windows stay inside it


def quad_up(a, b, c, d, col):
    """Two triangles of a horizontal quad, winding chosen so the geometric normal points up (+y)."""
    n = np.array([0, 1, 0], np.float32)
    pts = [np.array(p, np.float32) for p in (a, b, c, d)]
    out = []
    for tri_pts in ((pts[0], pts[1], pts[2]), (pts[0], pts[2], pts[3])):
        p0, p1, p2 = tri_pts
        g = np.cross(p1 - p0, p2 - p0)
        if g[1] < 0:
            p1, p2 = p2, p1
        out.append(np.array([[*p0, *n, *col], [*p1, *n, *col], [*p2, *n, *col]], np.float32))
    return np.stack(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    meta_p = os.path.join(DATA, "buildings_meta.json")
    meta = json.load(open(meta_p, encoding="utf-8"))
    b = find(meta, TAIL)
    if MARK in b:
        print(f"already applied ({MARK} in meta), nothing changed")
        return

    w_p = os.path.join(DATA, f"cell_{CELL}_w.bin")
    r_p = os.path.join(DATA, f"cell_{CELL}_r.bin")
    W = np.fromfile(w_p, np.float32).reshape(-1, 3, 9).copy()
    R = np.fromfile(r_p, np.float32).reshape(-1, 3, 9).copy()
    w_base, r_base = len(W), len(R)

    # ---- 1. roof: same triangles, new colour only (owner 2026-12-09: no new roof, repaint the polygons inside the yellow line)
    r_lo, r_hi = b["r0"], b["r0"] + b["rn"]
    outline = json.load(open(os.path.join(HERE, "library_neude_outline.json"), encoding="utf-8"))
    rel = outline["roof_rel_indices"]          # triangles of this pand's roof range, from the owner's yellow line
    if not all(0 <= k < b["rn"] for k in rel):
        raise SystemExit("outline indices fall outside the building's roof range")
    painted = len(rel)
    idx = np.array(rel, np.int64) + r_lo
    R[idx, :, 6:9] = GLASS_ROOF

    # ---- 2. walls: two rows of tall windows on the facade (generic windows are off for this building)
    base, top = b["base"], b["top"]
    wall_tris = W[b["w0"]: b["w0"] + b["wn"]]
    row1 = wall_windows(wall_tris, base + 0.8, WALL_TOP, WIN_W, WIN_H, WIN_PITCH, None, GLASS_WIN, WIN_DEPTH)
    row2 = wall_windows(wall_tris, base + 9.6, WALL_TOP, WIN_W, WIN_H, WIN_PITCH, None, GLASS_WIN, WIN_DEPTH)
    add_w = np.concatenate([x for x in (row1, row2) if len(x)]) if (len(row1) or len(row2)) else np.zeros((0, 3, 9), np.float32)
    W = np.concatenate([W, add_w]).astype(np.float32)

    summary = {
        "roof_triangles_in_building": int(r_hi - r_lo),
        "roof_triangles_repainted_glass": painted,
        "window_tris_row1": int(len(row1)),
        "window_tris_row2": int(len(row2)),
        "w_tris_before": int(w_base), "r_tris_before": int(r_base),
        "w_tris_after": int(len(W)), "r_tris_after": int(len(R)),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if a.dry_run:
        return

    # ---- write cell files, manifest counts, meta record, patch record
    W.reshape(-1, 9).astype("<f4").tofile(w_p)
    R.reshape(-1, 9).astype("<f4").tofile(r_p)

    man_p = os.path.join(DATA, "manifest.json")
    man = json.load(open(man_p, encoding="utf-8"))
    man["cells"][CELL]["w"] = os.path.getsize(w_p) // 36
    man["cells"][CELL]["r"] = os.path.getsize(r_p) // 36
    json.dump(man, open(man_p, "w", encoding="utf-8"), ensure_ascii=False)

    b["nofacade"] = True
    b[MARK] = "v3: 2 rows of tall windows; roof triangles inside the owner outline (library_neude_outline.json) repainted glass"
    json.dump(meta, open(meta_p, "w", encoding="utf-8"), ensure_ascii=False)
    print("applied to public/data")


if __name__ == "__main__":
    main()
