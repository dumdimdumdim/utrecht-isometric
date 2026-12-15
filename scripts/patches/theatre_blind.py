"""Patch: blind (solid, windowless) left half of the Stadsschouwburg front (0344100000053440), owner choice 2026-12-09.

Writes a copy of buildings_meta.json with a `blind` list for this building only. The renderer
(src/facades.js) drops procedural openings that sit within BLIND_GAP of a blind segment whose normal
matches, so the blank left half of the long front shows as a plain wall as in the owner's photo.

Segment: the long front face (the facade direction with the most wall length), from its left end to the
centre of the building along the front tangent. Two entries are written, one per normal sign, because the
renderer checks the dot product of normals with a positive sign.
Idempotent: if the building already has `blind`, nothing changes. Writes only to --out-dir (never public/data).

Usage:
  python3 scripts/patches/theatre_blind.py --src-dir public/data --out-dir _sample/river-fix/data_bld \
      --log _sample/river-fix/review/building_steps/theatre_blind_log.md
"""
import argparse, json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
FROZEN = os.path.realpath(os.path.join(ROOT, "public", "data"))
TAIL = "0344100000053440"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", default=FROZEN)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    src, out = os.path.realpath(a.src_dir), os.path.realpath(a.out_dir)
    if out == FROZEN or out.startswith(FROZEN + os.sep) or out == src:
        raise SystemExit("refusing to write into public/data or onto the source")
    os.makedirs(out, exist_ok=True)
    dst = os.path.join(out, "buildings_meta.json")
    meta = json.load(open(dst if os.path.exists(dst) else os.path.join(src, "buildings_meta.json"), encoding="utf-8"))
    idx = [i for i, b in enumerate(meta) if b["id"].endswith(TAIL)]
    if len(idx) != 1:
        raise SystemExit(f"{TAIL}: {len(idx)} matches")
    b = meta[idx[0]]
    log = [f"# Blind left half of Stadsschouwburg ({TAIL}), theatre_blind.py", ""]
    if b.get("blind") and os.environ.get("THEATRE_BLIND_REDO") is None:
        log.append("- already blind, nothing changed")
        print("\n".join(log))
        return

    W = np.fromfile(os.path.join(src, f"cell_{b['cell']}_w.bin"), dtype="<f4").reshape(-1, 3, 9)
    tris = W[b["w0"]: b["w0"] + b["wn"]]
    # long front = facade direction with the most wall length (same rule as building_edits.py, step 3)
    lens = {}
    for t in tris:
        n = t[0, 3:6].astype(float)
        if abs(n[1]) > 0.25:
            continue
        k = (round(n[0], 1), round(n[2], 1))
        lens[k] = lens.get(k, 0.0) + np.linalg.norm(t[1, [0, 2]] - t[0, [0, 2]]) + np.linalg.norm(t[2, [0, 2]] - t[0, [0, 2]])
    k0 = max(lens, key=lens.get)
    n = np.array([k0[0], k0[1]], float); n /= np.linalg.norm(n)           # horizontal normal (x, z)
    tang = np.array([-n[1], n[0]])                                          # along the front
    P = []
    for t in tris:
        nn = t[0, 3:6].astype(float)
        if abs(nn[1]) > 0.25:
            continue
        if float(np.array([nn[0], nn[2]]) @ n) > 0.99:     # one plane: normals within ~8 degrees
            P.append(t[:, [0, 2]])
    P = np.concatenate(P).astype(float)

    d = float(P.mean(0) @ n)                                                # offset of the front plane (log only)
    s = P @ tang
    ctr = np.array([b["cx"], b["cz"]])
    s_c = float(ctr @ tang)
    # endpoints are real wall vertices (the facade is stepped, so a plane projection can float off the wall)
    p1 = P[int(np.argmin(s))]
    p2 = P[int(np.argmin(np.abs(s - s_c)))]
    blind = [[float(p1[0]), float(p1[1]), float(p2[0]), float(p2[1]), float(n[0]), float(n[1])],
             [float(p1[0]), float(p1[1]), float(p2[0]), float(p2[1]), float(-n[0]), float(-n[1])]]
    b["blind"] = blind
    json.dump(meta, open(dst, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    log.append(f"- front normal (x, z) = ({n[0]:.2f}, {n[1]:.2f}), offset d = {d:.2f}")
    log.append(f"- blind segment (x, z): ({p1[0]:.2f}, {p1[1]:.2f}) → ({p2[0]:.2f}, {p2[1]:.2f}), from the left edge to the centre of the building")
    log.append("- written to buildings_meta.json (copy in _sample/river-fix/data_bld), public/data untouched")
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
