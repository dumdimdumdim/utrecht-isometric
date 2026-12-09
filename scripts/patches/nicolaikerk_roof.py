"""Patch: Nicolaikerk (0344100000014155) pitched roof back.

The baseline data (2026-12-02) has the nave roof as one flat plate (11 height levels, 217 tris).
Before that baseline the same building had its pitched roof (402 tris, 348 height levels, r0 186 in the
cell of commit 933a38d). That roof is stored here as nicolaikerk_roof.bin (float32, 402 x 3 x 9), taken from 933a38d.

Effect: the flat roof triangles are collapsed to zero area (invisible), the pitched roof is appended to the
roof cell and the building's r0/rn point at it. Walls and the other buildings are untouched.

Usage:
  python3 scripts/patches/nicolaikerk_roof.py --src-dir <dir with meta + cell_1_2_r.bin> --out-dir <dir>
Refuses to write public/data. Writes buildings_meta.json and cell_1_2_r.bin into --out-dir.
"""
import argparse, json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TAIL = "0344100000014155"
ROOF = os.path.join(HERE, "nicolaikerk_roof.bin")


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
    b = [x for x in meta if x["id"].endswith(TAIL)]
    assert len(b) == 1, len(b)
    b = b[0]
    R = np.fromfile(os.path.join(src, "cell_1_2_r.bin"), np.float32).reshape(-1, 3, 9).copy()
    R[b["r0"]: b["r0"] + b["rn"], 1] = R[b["r0"]: b["r0"] + b["rn"], 0]
    R[b["r0"]: b["r0"] + b["rn"], 2] = R[b["r0"]: b["r0"] + b["rn"], 0]
    new = np.fromfile(ROOF, np.float32).reshape(-1, 3, 9)
    start = len(R)
    R = np.concatenate([R, new]).astype(np.float32)
    b["r0"], b["rn"] = start, len(new)
    R.reshape(-1, 9).astype("<f4").tofile(os.path.join(out, "cell_1_2_r.bin"))
    json.dump(meta, open(os.path.join(out, "buildings_meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"nicolaikerk: roof r0 {start} rn {len(new)}; cell r tris {len(R)}")


if __name__ == "__main__":
    main()
