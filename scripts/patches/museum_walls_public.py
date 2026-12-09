"""Patch: Centraal Museum walls on top of museum_roofs_v2 (fix of the 2026-12-09 publish).

The 2026-12-09 publish took the museum roofs v2 and nofacade, but not the brick walls and tall windows of
museum_edits.py, so the museum walls were blank. It also treated 0344100000065575 as part of the museum,
but BAG puts Lange Nieuwstraat 119 / 119A (1969, care + housing) in that pand: a modern flat-roof block.

This patch, on the current public data:
  029906 Centraal Museum, 154560 Nijntje Museum: walls recoloured brick + tall dark windows (as museum_edits.py).
  158922 glass cube (2023): glass walls + flat glass roof (as museum_edits.py).
  065575 Lange Nieuwstraat 119/119A: museum roof v2 removed, its own roof from before the museum patches
         (git 75ac9b3) put back, nofacade dropped so the generic windows come back. Walls untouched.
Manifest w/r counts of cell 1_2 are rewritten from the file sizes.

Usage: python3 scripts/patches/museum_walls_public.py --src-dir public/data --out-dir <dir> --old-roof <75ac9b3 cell_1_2_r.bin> --old-meta <75ac9b3 buildings_meta.json>
Run once (not idempotent). Writes only into --out-dir.
"""
import argparse, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from museum_edits import BRICK, GLASS_DARK, GLASS_CUBE, GLASS_CUBE_ROOF, footprint_parts, hip_roof, wall_windows  # noqa: E402

KEY = "1_2"
MUSEUM = ["0344100000029906", "0344100000154560"]
CUBE = "0344100000158922"
LNW = "0344100000065575"


def find(meta, tail):
    b = [x for x in meta if x["id"].endswith(tail)]
    assert len(b) == 1, (tail, len(b))
    return b[0]


def collapse(R, b):
    R[b["r0"]: b["r0"] + b["rn"], 1] = R[b["r0"]: b["r0"] + b["rn"], 0]
    R[b["r0"]: b["r0"] + b["rn"], 2] = R[b["r0"]: b["r0"] + b["rn"], 0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--old-roof", required=True)
    ap.add_argument("--old-meta", required=True)
    a = ap.parse_args()
    src, out = os.path.realpath(a.src_dir), os.path.realpath(a.out_dir)
    if out == os.path.realpath(os.path.join(HERE, "..", "..", "public", "data")):
        raise SystemExit("refusing to write into public/data")
    os.makedirs(out, exist_ok=True)
    meta = json.load(open(os.path.join(src, "buildings_meta.json"), encoding="utf-8"))
    man = json.load(open(os.path.join(src, "manifest.json"), encoding="utf-8"))
    R = np.fromfile(os.path.join(src, f"cell_{KEY}_r.bin"), "<f4").reshape(-1, 3, 9).copy()
    W = np.fromfile(os.path.join(src, f"cell_{KEY}_w.bin"), "<f4").reshape(-1, 3, 9).copy()
    add = []
    for tail in MUSEUM + [CUBE]:
        b = find(meta, tail)
        wt = W[b["w0"]: b["w0"] + b["wn"]]
        eave = float(wt[:, :, 1].max())
        horiz = np.abs(wt[:, 0, 4]) < 0.25
        if tail == CUBE:
            wt[horiz, :, 6:9] = GLASS_CUBE
            old = R[b["r0"]: b["r0"] + b["rn"]].copy()
            new = np.concatenate([hip_roof(p, eave, GLASS_CUBE_ROOF, slope=0.0) for p in footprint_parts(old)])
            collapse(R, b)
            b["r0"], b["rn"] = len(R), len(new)
            R = np.concatenate([R, new.astype(np.float32).reshape(-1, 3, 9)])
            print(f"{tail[-6:]}: glass walls, flat glass roof {len(new)} tris")
        else:
            wt[horiz, :, 6:9] = BRICK
            win = wall_windows(wt, b["base"] + 0.8, eave - 0.8, 1.3, 3.2, 3.6, 4.6, GLASS_DARK)
            add.append(win)
            print(f"{tail[-6:]}: brick walls, windows +{len(win)} tris")
    # Lange Nieuwstraat 119/119A: own roof back, generic windows back
    b = find(meta, LNW)
    om = find(json.load(open(a.old_meta, encoding="utf-8")), LNW)
    OR = np.fromfile(a.old_roof, "<f4").reshape(-1, 3, 9)
    old = OR[om["r0"]: om["r0"] + om["rn"]]
    collapse(R, b)
    b["r0"], b["rn"] = len(R), len(old)
    R = np.concatenate([R, old])
    b.pop("nofacade", None)
    print(f"{LNW[-6:]}: own roof back ({len(old)} tris), nofacade dropped")
    W = np.concatenate([W] + [x for x in add if len(x)])
    for kind, T in (("w", W), ("r", R)):
        p = os.path.join(out, f"cell_{KEY}_{kind}.bin")
        T.reshape(-1, 9).astype("<f4").tofile(p)
        man["cells"][KEY][kind] = os.path.getsize(p) // 36
    json.dump(meta, open(os.path.join(out, "buildings_meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(man, open(os.path.join(out, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
