"""Patch: Hoog Catharijne / Vredenburgpassage facades (comments #1-3 of the owner's comments audit).

Writes into the published data (public/data), idempotent: a second run changes nothing.

For the three buildings below:
  1. buildings_meta.json: nofacade = true (no generic house-window grid on these walls; the wall mesh stays).
  2. cell w.bin: appended triangles (owner -1, so the facade pass does not touch them):
     - ground floor: a continuous shopfront glazing band (building_edits.wall_windows, SHOP colour);
     - upper floors: large mall/office windows, 3.0 m wide, 2.4 m tall, one per 4.0 m, rows every 3.6 m
       (no small house grid).
  3. manifest.json: the vertex count of each changed cell is updated.

Usage (repo root):
  python3 scripts/patches/mall_facades.py --log review/mall_facades/log.md
"""
import argparse, importlib.util, json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
DATA = os.path.join(ROOT, "public", "data")
TAILS = ["0344100000139916", "0344100000142375", "0344100000011708"]
LARGE_WW, LARGE_WH, LARGE_PS, LARGE_PY = 3.0, 2.4, 4.0, 3.6

_spec = importlib.util.spec_from_file_location("building_edits", os.path.join(HERE, "building_edits.py"))
BE = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(BE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=DATA)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    data = os.path.realpath(a.data_dir)
    meta_p = os.path.join(data, "buildings_meta.json")
    meta = json.load(open(meta_p, encoding="utf-8"))
    mani_p = os.path.join(data, "manifest.json")
    mani = json.load(open(mani_p, encoding="utf-8"))
    log = ["# Hoog Catharijne / Vredenburgpassage facades, mall_facades.py", ""]

    done = True
    cells_touched = set()
    for tail in TAILS:
        hits = [b for b in meta if b["id"].endswith(tail)]
        if len(hits) != 1:
            raise SystemExit(f"{tail}: {len(hits)} matches")
        b = hits[0]
        if b.get("nofacade") is not True:
            done = False
    if done:
        print("already applied, nothing to do")
        return

    for tail in TAILS:
        b = [x for x in meta if x["id"].endswith(tail)][0]
        key = b["cell"]
        W = BE.read_cell(data, data, key, "w")
        tris = W[b["w0"]: b["w0"] + b["wn"]]
        shop = BE.wall_windows(tris, b["base"], b["base"] + 4.0, 2.6, 3.2, 3.0, None, BE.SHOP)
        large = BE.wall_windows(tris, b["base"] + 4.0, b["top"] - 1.0, LARGE_WW, LARGE_WH, LARGE_PS, LARGE_PY, BE.GLASS)
        add = [x for x in (shop, large) if len(x)]
        new = np.concatenate(add) if add else np.zeros((0, 3, 9), np.float32)
        W2 = np.concatenate([W, new]) if len(new) else W
        mani["cells"][key]["w"] = BE.write_cell(data, key, "w", W2)
        cells_touched.add(key)
        b["nofacade"] = True
        log.append(f"- {tail} ({key}): shop windows {len(shop)} tris, large windows {len(large)} tris; "
                   f"walls {b['wn']} tris without the regular window grid")

    json.dump(meta, open(meta_p, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(mani, open(mani_p, "w", encoding="utf-8"), ensure_ascii=False, separators=(", ", ": "))
    log.append(f"- changed cells: {', '.join(sorted(cells_touched))}; public/data, XY unchanged")
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
