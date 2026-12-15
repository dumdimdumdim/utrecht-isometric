"""Patch: lawn in the Oude Hortus courtyard (comment #19), on top of the botanical garden patch.

The courtyard is the BGT erf in scripts/patches/oude_hortus_erf.geojson. Its street-level paving (y = 3.0)
becomes lawn: the triangles whose centroid lies in the erf and whose height is y = 3.0 and whose colour is
the paving colour (0.93, 0.89, 0.80) are recoloured to the greenery colour (0.66, 0.75, 0.56).

The garden paths and beds from oude_hortus_garden.py sit at y = 3.02, so they are not selected and keep
their colours. Positions never change (XY and heights are untouched), and no tree is added here: the trees of
oude_hortus_erf.py are not part of this patch. green.bin and trees.json are not touched.

Idempotent: a triangle that is already lawn is no longer paving, so a re-run changes nothing.
terrain.bin is written as IDX1 (same format as the base), into --out-dir. Never writes public/data.

Usage (from the repo root):
  python3 scripts/patches/oude_hortus_lawn.py --src-dir public/data --out-dir <dir> --log <md>
"""
import argparse, json, os, sys
import numpy as np
import shapely
from shapely.geometry import shape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import index_layers as IL

PAVING = np.array([0.93, 0.89, 0.80], np.float32)
GRASS = np.array([0.66, 0.75, 0.56], np.float32)
STREET_Y = 3.0
ERF = os.path.join(HERE, "oude_hortus_erf.geojson")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    src = os.path.realpath(a.src_dir)
    out = os.path.realpath(a.out_dir)
    if out == os.path.realpath(os.path.join(ROOT, "public", "data")) or out == src:
        raise SystemExit("refusing to write into public/data or onto the source; use --out-dir")
    os.makedirs(out, exist_ok=True)

    erf = shape(json.load(open(ERF, encoding="utf-8"))["geometry"])
    shapely.prepare(erf)
    raw = open(os.path.join(src, "terrain.bin"), "rb").read()
    T = IL.decode(raw).copy() if raw[:4] == b"IDX1" else np.frombuffer(raw, np.float32).reshape(-1, 3, 9).copy()

    c = T[:, :, [0, 2]].mean(1)
    inside = shapely.contains_xy(erf, c[:, 0], c[:, 1])
    street = np.all(np.isclose(T[:, :, 1], STREET_Y, atol=1e-3), axis=1)
    paving = inside & street & np.all(np.isclose(T[:, 0, 6:9], PAVING, atol=0.006), axis=1)
    n = int(paving.sum())
    log = ["# Lawn in the Oude Hortus courtyard (comment #19), patch oude_hortus_lawn.py", ""]
    if n:
        T[paving, :, 6:9] = GRASS
        buf, _ = IL.encode(T)
        open(os.path.join(out, "terrain.bin"), "wb").write(buf)
    else:
        log.append("- nothing to recolour (already lawn or no paving found); terrain.bin not written")
    log.append(f"- terrain: triangles in erf {int(inside.sum())}, at street level y = {STREET_Y} paving → lawn: {n}")
    log.append("- paths and flower beds (y = 3.02) unchanged; trees and green.bin not touched")
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
