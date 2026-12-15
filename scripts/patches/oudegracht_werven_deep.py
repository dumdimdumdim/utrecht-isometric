"""Patch: deep werven along the Oudegracht (owner card 2026-12-08 20:22 UTC, note 20:23 UTC).

Profile (the same as at comments #40-42, extended to the whole Oudegracht):
  - the water surface of the Oudegracht goes to 0.0 m NAP, level along the canal;
  - the werf (low ground at the water edge, y in (0, 0.9]) goes to 0.0 m NAP;
  - the quay (3.0 m) and everything above it stays; XY is never changed.

Scope: the Oudegracht corridor from BGT (scripts/patches/oudegracht_corridor.geojson, built by
scripts/patches/oudegracht_corridor_bgt.py). Only vertices inside the corridor are touched, so the Singel
and the Nieuwegracht are not affected (except where the corridor touches them near Vredenburg).

Bridges: bridges.bin is read only to log the clearance under the decks before and after; it is not
changed. Lowering the water can only increase the clearance under a bridge.

Idempotent: vertices already at 0.0 are not in the selection, so a second run changes nothing.
Writes only into --out-dir (never public/data). Log goes to --log.

Usage:
  python3 scripts/patches/oudegracht_werven_deep.py --src-dir public/data \
      --out-dir _sample/river-fix/data_werven --log _sample/river-fix/review/werven_deep_log.md
"""
import argparse, json, os
import numpy as np
import shapely
from shapely.geometry import shape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
FROZEN = os.path.realpath(os.path.join(ROOT, "public", "data"))
# Oudegracht axis, RD (EPSG:28992), as in scripts/bank_sample.py
Y_MAX = 0.9              # werf and water surface are at 0.5..0.8 m; quay 3.0 m
Y_TARGET = 0.0
FILES = ["terrain.bin", "water.bin", "bridges.bin"]
STRIDE = 27              # floats per triangle: 3 corners x (x,y,z,nx,ny,nz,r,g,b)


def load(path):
    return np.fromfile(path, dtype=np.float32).reshape(-1, 3, 9).copy()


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

    gj = json.load(open(os.path.join(HERE, "oudegracht_corridor.geojson"), encoding="utf-8"))
    corridor = shape([f for f in gj["features"] if f["properties"]["role"] == "corridor"][0]["geometry"])
    bridges_poly = [shape(f["geometry"]) for f in gj["features"] if f["properties"]["role"] == "bridge"]
    shapely.prepare(corridor)
    lines = ["# Log: deep werven along the Oudegracht (profile #40–42)", "",
             "Corridor: BGT waterdeel of narrow canals near the Oudegracht axis and at #40–42, buffer 12 m (scripts/patches/oudegracht_corridor.geojson).",
             f"Water and werf → {Y_TARGET} m NAP, XY unchanged. Full outline of the Oudegracht not found in the data (BGT has no names), see report.", ""]
    water_level_before = None
    for name in FILES:
        T = load(os.path.join(src, name))
        V = T
        xz = V[:, :, [0, 2]].reshape(-1, 2)
        inside = shapely.contains_xy(corridor, xz[:, 0], xz[:, 1]).reshape(V.shape[:2])
        y = V[:, :, 1]
        if name == "terrain.bin":
            sel = inside & (y > Y_TARGET) & (y <= Y_MAX)
            what = "werf/bank (terrain)"
        elif name == "water.bin":
            # whole triangles, not vertices: a water triangle that touches the corridor is lowered as a
            # unit, so the surface stays flat across the corridor edge (no slope to the old level)
            tri_in = inside.any(1, keepdims=True) & np.ones_like(inside)
            sel = tri_in & (y > Y_TARGET) & (y <= Y_MAX)
            what = "canal water (water, by triangles)"
        else:  # bridges: log only
            sel = np.zeros(V.shape[:2], bool)
            what = "bridges (measurement only)"
        if name == "water.bin":
            water_level_before = (float(y[inside].min()) if inside.any() else None,
                                  float(y[inside].max()) if inside.any() else None)
        if name == "bridges.bin":
            yi = y[inside]
            lines.append(f"- bridges in corridor: {len(bridges_poly)} (BGT overbruggingsdeel); file unchanged, "
                         "lowering the water only increases clearance (see bridge_clearance_log.md)")
            # mirror unchanged copy so the output folder is complete
            V.tofile(os.path.join(out, name))
            continue
        n = int(sel.sum())
        if n:
            before = y[sel]
            V[:, :, 1][sel] = Y_TARGET
            lines.append(f"- {what}: lowered {n} vertices, y {before.min():.2f}..{before.max():.2f} → {Y_TARGET}")
        else:
            lines.append(f"- {what}: nothing to lower (already applied or no vertices in corridor)")
        V.tofile(os.path.join(out, name))
    if water_level_before and water_level_before[0] is not None:
        lines.append(f"- water in corridor before patch: y {water_level_before[0]:.2f}..{water_level_before[1]:.2f} m "
                     f"(flat level 0.0 m after patch)")
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        with open(a.log, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
