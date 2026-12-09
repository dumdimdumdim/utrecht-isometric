"""Patch: lower the wharf (верфь) at the water edge near comments #40-42 to 0.0 m NAP.

Owner choice (card 2026-12-08 20:22 UTC): "Опустить воду/верфь", werf down to 0.0 m NAP,
about 3 m drop to the quay (3.0 m stays). XY is not changed; only the y of vertices.

Rule: terrain.bin vertices within RADIUS of a point with y <= 0.9 m get y = 0.0.
Idempotent: a second run finds the same vertices already at 0.0 and changes nothing more.
Writes only terrain.bin into --out (never public/data). Log lines go to --log.

Usage:
  python3 scripts/patches/quay_werf_lower.py --src public/data/terrain.bin \
      --out _sample/river-fix/data_quay/terrain.bin --log _sample/river-fix/review/quay_werf_log.md
"""
import argparse, json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN = os.path.realpath(os.path.join(HERE, "..", "..", "public", "data"))
RADIUS = 15.0
Y_MAX = 0.9
Y_TARGET = 0.0
# scene x,z of comments #40, #41, #42 (from the preview composite; see review/quay_height_check.md)
POINTS = [(498.0, 409.0), (371.0, 140.0), (309.0, 41.0)]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(HERE, "..", "..", "public", "data", "terrain.bin"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    out = os.path.realpath(a.out)
    if out == os.path.join(FROZEN, "terrain.bin") or out.startswith(FROZEN + os.sep):
        raise SystemExit("refusing to write inside public/data (frozen base)")
    T = np.fromfile(a.src, dtype=np.float32).reshape(-1, 27).copy()
    V = T.reshape(-1, 3, 9)                       # triangle, corner, field
    xz = V[:, :, [0, 2]]
    touch = np.zeros(V.shape[:2], bool)
    for px, pz in POINTS:
        touch |= np.hypot(xz[:, :, 0] - px, xz[:, :, 1] - pz) < RADIUS
    sel = touch & (V[:, :, 1] <= Y_MAX) & (V[:, :, 1] != Y_TARGET)
    n = int(sel.sum())
    before = V[:, :, 1][sel].copy() if n else np.array([])
    V[:, :, 1][sel] = Y_TARGET
    os.makedirs(os.path.dirname(out), exist_ok=True)
    T.tofile(out)
    lines = [f"- lowered {n} vertices (y {before.min():.2f}..{before.max():.2f} -> {Y_TARGET}) within {RADIUS} m of "
             f"scene {POINTS}; XY unchanged" if n else "- nothing to lower (already applied)"]
    if a.log:
        os.makedirs(os.path.dirname(a.log), exist_ok=True)
        with open(a.log, "w", encoding="utf-8") as f:
            f.write("# Лог: верфь у #40–42 опущена до 0.0 м NAP\n\n" + "\n".join(lines) + "\n")
    print(lines[0], "->", out)

if __name__ == "__main__":
    main()
