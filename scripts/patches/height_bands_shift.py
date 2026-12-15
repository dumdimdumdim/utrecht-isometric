"""Patch: shift the low height bands down by one constant (owner, 2026-12-08 20:44 UTC).

Owner's idea: everything that sat on the low levels goes down by the same amount, the walls and the
street stay where they are, so the walls between the bands get taller. Only Z changes (y in the file,
y-up); XY never changes.

Base values (public/data, measured before this patch; see review/height_bands_base.md):
  water      y 0.50 (23 895 vertices)
  terrain    y 0.50 (86 182: canal bed and water edge), y 0.80..0.88 (about 130 000: wharf, werf, banks)
  streets    y 0.80 (3 648: werf paths), y 3.00 (838 067: street level)
  green      y 0.80..0.94 (about 76 000 at 0.80), y 3.00 (239 586)
  quay/street top 2.95..3.00; houses are not in these files (buildings_meta.json, not changed).

Rule: every vertex of terrain.bin, water.bin, streets.bin, green.bin with y in [LOW_MIN, LOW_MAX]
is moved down by DELTA. Vertices at 2.9 and above (street, quay, walls) stay. Bridges and buildings
are not touched.

Idempotence: the patch is a function of the frozen base. It always reads --src-dir (default
public/data, read only) and writes --out-dir, so running it again gives the same bytes. It must not
be run on its own output (the guard below refuses that).

Usage:
  python3 scripts/patches/height_bands_shift.py --out-dir _sample/river-fix/data_shift \
      --log _sample/river-fix/review/height_bands_log.md
"""
import argparse, json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
FROZEN = os.path.realpath(os.path.join(ROOT, "public", "data"))
FILES = ["terrain.bin", "water.bin", "streets.bin", "green.bin"]
DELTA = 0.30
LOW_MIN = 0.40
LOW_MAX = 0.95
STAMP = "height_bands_shift.stamp"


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
    if os.path.exists(os.path.join(src, STAMP)):
        raise SystemExit("source is already a shifted output; run this on the frozen base")
    os.makedirs(out, exist_ok=True)
    lines = ["# Log: shift of low bands down by Δ (patch height_bands_shift.py)", "",
             f"Δ = {DELTA} m; band [{LOW_MIN}, {LOW_MAX}] m is shifted down; walls and street (≥ 2.9) are untouched; XY unchanged.", ""]
    for name in FILES:
        V = np.fromfile(os.path.join(src, name), dtype=np.float32).reshape(-1, 3, 9).copy()
        y = V[:, :, 1]
        sel = (y >= LOW_MIN) & (y <= LOW_MAX)
        n = int(sel.sum())
        if n:
            lo, hi = float(y[sel].min()), float(y[sel].max())
            y[sel] = y[sel] - DELTA
            lines.append(f"- {name}: {n} vertices, y {lo:.2f}..{hi:.2f} → −{DELTA}")
        else:
            lines.append(f"- {name}: no vertices in band")
        V.tofile(os.path.join(out, name))
    open(os.path.join(out, STAMP), "w").write("shifted from base, DELTA=%s\n" % DELTA)
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
