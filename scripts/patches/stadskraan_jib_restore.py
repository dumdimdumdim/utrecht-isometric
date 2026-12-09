"""Patch: put the Stadskraan crane jib back (owner, 2026-12-08 20:56 UTC: "стрелу на кран добавляй, вот фото").

Owner photo: grey timber octagonal housing with a dark cone cap, a dark curved boom coming out from under
the cap over the water, a cable down to a hook with a net. Old rule "no jib" is cancelled.

Pin (scripts/pin_landmarks.py) puts the housing at (-422.0, -853.5), deck at y0 = 1.3 m, housing top at
y0 + 7.5 = 8.8 m. The jib direction is the one pin_landmarks.py used: away from the nearest water centroid.
The housing triangles live in cell -3_-2 (cell_-3_-2_r.bin, the cell that holds them, found by position).
scripts/patch_stadskraan_jib.py had removed the older jib (its triangles are degenerated, kept as zeros).

Adds oriented boxes (boom segments, cable, hook) in JIB colour (0.21, 0.19, 0.18). XY of existing
geometry is not changed. Writes only into --out-dir: cell_-3_-2_r.bin with the new triangles and a
manifest.json copy with the new vertex counts (same rule as pin_landmarks.py: size // 36).

Idempotent: if JIB-coloured triangles already exist in the source cell, nothing is added.
Writes never into public/data.

Usage:
  python3 scripts/patches/stadskraan_jib_restore.py --src-dir public/data \
      --out-dir _sample/river-fix/data_jib --log _sample/river-fix/review/stadskraan_jib_log.md
"""
import argparse, json, math, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
FROZEN = os.path.realpath(os.path.join(ROOT, "public", "data"))
CX, CZ = -422.0, -853.5
Y0 = 1.3
TOP = Y0 + 7.5           # housing top (pin_landmarks.py)
CELL = "-3_-2"
JIB = np.array([0.21, 0.19, 0.18], np.float32)
BOOM_LEN = 9.0
BOOM_STEP = 1.5
BOOM_W = 0.22            # half width
BOOM_T = 0.25            # half thickness


def tri(out, a, b, c, col):
    a, b, c = (np.asarray(p, np.float32) for p in (a, b, c))
    n = np.cross(b - a, c - a)
    nl = np.linalg.norm(n)
    n = n / nl if nl > 1e-9 else np.array([0, 1, 0], np.float32)
    for p in (a, b, c):
        out.append([p[0], p[1], p[2], n[0], n[1], n[2], col[0], col[1], col[2]])


def oriented_box(out, c, ax, ay, az, hx, hy, hz, col):
    """box centred at c, axes ax, ay, az (unit), half sizes hx, hy, hz"""
    c = np.asarray(c, float)
    P = {}
    for i, (sx, sy, sz) in enumerate([(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
                                       (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]):
        P[i] = c + ax * sx * hx + ay * sy * hy + az * sz * hz
    faces = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (0, 3, 7, 4)]
    for f in faces:
        tri(out, P[f[0]], P[f[1]], P[f[2]], col)
        tri(out, P[f[0]], P[f[2]], P[f[3]], col)


def water_dir():
    """unit vector from the housing toward the nearest water centroid, as pin_landmarks.py (toward_water)"""
    W = np.fromfile(os.path.join(FROZEN, "water.bin"), dtype=np.float32).reshape(-1, 3, 9)
    c = W[:, :, [0, 2]].mean(1)
    i = int(np.argmin(np.hypot(c[:, 0] - CX, c[:, 1] - CZ)))
    v = c[i] - np.array([CX, CZ])
    return v / np.linalg.norm(v)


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
    fname = f"cell_{CELL}_r.bin"
    A = np.fromfile(os.path.join(src, fname), dtype=np.float32).reshape(-1, 27)
    T = A.reshape(-1, 3, 9)
    has = np.all(np.abs(T[:, :, 6:9] - JIB) < 1e-3, axis=(1, 2))
    log = ["# Лог: стрела крана Stadskraan (патч stadskraan_jib_restore.py)", ""]
    if has.any():
        log.append(f"- уже есть {int(has.sum())} JIB-треугольников в {fname}: ничего не добавлено (идемпотентность)")
        A.tofile(os.path.join(out, fname))
    else:
        w = -water_dir()                       # open canal side, as pin_landmarks.py
        side = np.array([-w[1], w[0]])
        ctr = np.array([CX, CZ])
        new = []
        # boom: segments from under the cap out over the water, sloping gently down
        n = int(round(BOOM_LEN / BOOM_STEP))
        for k in range(n):
            u0, u1 = k * BOOM_STEP, (k + 1) * BOOM_STEP
            y0 = TOP + 0.25 - 0.10 * u0
            y1 = TOP + 0.25 - 0.10 * u1
            mid = ctr + w * (u0 + u1) / 2.0
            ym = (y0 + y1) / 2.0
            length = (u1 - u0) / 2.0 + 0.02
            oriented_box(new, (mid[0], ym, mid[1]), np.array([w[0], 0, w[1]]), np.array([0, 1.0, 0]),
                         np.array([side[0], 0, side[1]]), length, BOOM_T, BOOM_W, JIB)
        # cable from the boom end down to the hook, and the hook block
        end = ctr + w * BOOM_LEN
        yb = TOP + 0.25 - 0.10 * BOOM_LEN
        oriented_box(new, (end[0], (yb + 4.6) / 2.0, end[1]), np.array([1, 0, 0]), np.array([0, 1, 0]),
                     np.array([0, 0, 1]), 0.03, (yb - 4.6) / 2.0, 0.03, JIB)
        oriented_box(new, (end[0], 4.4, end[1]), np.array([1, 0, 0]), np.array([0, 1, 0]),
                     np.array([0, 0, 1]), 0.25, 0.25, 0.25, JIB)
        N = np.array(new, np.float32).reshape(-1, 27)
        B = np.vstack([A, N])
        B.tofile(os.path.join(out, fname))
        log.append(f"- {fname}: добавлено {len(N)} треугольников стрелы (отрезков {n}, трос, крюк), цвет JIB, "
                   f"направление стрелы w = ({w[0]:.3f}, {w[1]:.3f}), длина {BOOM_LEN} м, верх дома {TOP} м")
    # manifest copy with the new vertex counts, same rule as pin_landmarks.py
    man = json.load(open(os.path.join(src, "manifest.json"), encoding="utf-8"))
    for s_ in ("w", "r"):
        man["cells"][CELL][s_] = os.path.getsize(os.path.join(out, f"cell_{CELL}_{s_}.bin")) // 36 \
            if os.path.exists(os.path.join(out, f"cell_{CELL}_{s_}.bin")) else \
            os.path.getsize(os.path.join(src, f"cell_{CELL}_{s_}.bin")) // 36
    json.dump(man, open(os.path.join(out, "manifest.json"), "w", encoding="utf-8"))
    # the walls cell (w) is not changed: copy it unchanged so the out-dir is complete for the preview
    wsrc = os.path.join(src, f"cell_{CELL}_w.bin")
    wdst = os.path.join(out, f"cell_{CELL}_w.bin")
    if not os.path.exists(wdst):
        np.fromfile(wsrc, dtype=np.float32).tofile(wdst)
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
