"""Patch: Nicolaikerk (0344100000014155) walls back to 3DBAG LoD2.2, so the pitched roof sits on them.

Cause of the sunk roof: the baseline (2026-12-02) has this church in LoD1.3: one flat block level at 18.5 m for
nave and aisles. The pitched roof (scripts/patches/nicolaikerk_roof.bin, applied by nicolaikerk_roof.py --roof bin)
is LoD2.2: three parallel ridges at 19-20 m with eaves and valleys at 15 m. So 3.5 m of LoD1.3 wall stood above the
eaves and hid the roof. The LoD2.2 walls of the same building (588 tris, commit 933a38d, same XY) end exactly at
that roof, gables included. They are stored as nicolaikerk_walls.bin.

Effect: the current wall triangles of the church are collapsed to zero area, the LoD2.2 walls are appended to
cell_1_2_w.bin (wall colour of the current walls), w0/wn point at them, manifest counts updated. Roof untouched
(must already be the pitched bin roof). Windows are generated from the walls at load time (src/geo.js).
Idempotent: if the wall range already equals the bin, nothing changes. Never writes public/data.

Usage: python3 scripts/patches/nicolaikerk_walls.py --src-dir <data dir> --out-dir <dir>
Writes cell_1_2_w.bin, buildings_meta.json, manifest.json into --out-dir.
"""
import argparse, json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TAIL = "0344100000014155"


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
    b = [x for x in meta if x["id"].endswith(TAIL)]
    assert len(b) == 1
    b = b[0]
    W = np.fromfile(os.path.join(src, "cell_1_2_w.bin"), "<f4").reshape(-1, 3, 9).copy()
    new = np.fromfile(os.path.join(HERE, "nicolaikerk_walls.bin"), "<f4").reshape(-1, 3, 9).copy()
    cur = W[b["w0"]: b["w0"] + b["wn"]]
    if len(cur) == len(new) and np.allclose(cur[:, :, :6], new[:, :, :6]):
        print("nicolaikerk walls: already LoD2.2, nothing changed")
        return
    col = cur[:, 0, 6:9].mean(0) if len(cur) else new[:, 0, 6:9].mean(0)
    new[:, :, 6:9] = col
    W[b["w0"]: b["w0"] + b["wn"], 1] = W[b["w0"]: b["w0"] + b["wn"], 0]
    W[b["w0"]: b["w0"] + b["wn"], 2] = W[b["w0"]: b["w0"] + b["wn"], 0]
    start = len(W)
    W = np.concatenate([W, new]).astype("<f4")
    b["w0"], b["wn"] = start, len(new)
    man["cells"]["1_2"]["w"] = len(W) * 3
    W.reshape(-1, 9).tofile(os.path.join(out, "cell_1_2_w.bin"))
    json.dump(meta, open(os.path.join(out, "buildings_meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(man, open(os.path.join(out, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"nicolaikerk walls: w0 {start} wn {len(new)}; cell w tris {len(W)}")


if __name__ == "__main__":
    main()
