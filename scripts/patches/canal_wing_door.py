"""Patch v2: the canal-side wing (0344100000081866) gets a blank wall with one glass door.

Owner's note (chat, earlier): on the canal side the wall is blank, with one glass door opposite the stair.
Coordinator decision (2026-12-09): the three rows of windows from canal_wing_windows.py are removed,
and a single glass door is baked on the south (canal) facade, ground floor, centred on the widest
south-facing wall. The generic facade pass stays off (meta.nofacade = true), so the wall stays blank.

Removes the 490 window triangles appended by canal_wing_windows.py (identified by the cell tail and
their glass colour), then appends the door. Writes straight into public/data. Idempotent: meta marker
'canal_wing_door'. Only cell_1_2_w.bin, buildings_meta.json (this record), manifest.json (cell 1_2 w count).

Usage:
  python3 scripts/patches/canal_wing_door.py            # apply
  python3 scripts/patches/canal_wing_door.py --dry-run  # report only
"""
import argparse, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
DATA = os.path.join(ROOT, "public", "data")
sys.path.insert(0, HERE)
from building_edits import quad, find  # noqa: E402

TAIL = "0344100000081866"
CELL = "1_2"
MARK = "canal_wing_door_v4"
OLD_DOOR_MARK = "canal_wing_door"
N_OLD_DOOR_TRIS = 2
OLD_MARK = "canal_wing_patch"
N_OLD_WINDOW_TRIS = 490
GLASS_WIN = np.array([0.16, 0.21, 0.27], np.float32)
GLASS_DOOR = np.array([0.10, 0.13, 0.17], np.float32)
DOOR_W, DOOR_H, DOOR_OFF = 2.0, 2.6, 0.08


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    meta_p = os.path.join(DATA, "buildings_meta.json")
    meta = json.load(open(meta_p, encoding="utf-8"))
    b = find(meta, TAIL)
    if MARK in b:
        print("already applied (meta marker present)")
        return

    w_p = os.path.join(DATA, f"cell_{CELL}_w.bin")
    W = np.fromfile(w_p, np.float32).reshape(-1, 3, 9).copy()
    # remove the v1 windows (glass colour, last 490 tris) if they are at the end of the cell
    if len(W) >= N_OLD_WINDOW_TRIS and np.allclose(W[-N_OLD_WINDOW_TRIS:, 0, 6:9], GLASS_WIN, atol=1e-3):
        W = W[:-N_OLD_WINDOW_TRIS]
        removed = N_OLD_WINDOW_TRIS
    else:
        removed = 0
    wall = W[b["w0"]: b["w0"] + b["wn"]]
    # canal face = the long wall plane (normal in the horizontal plane, facing +z) with most triangles
    groups = {}
    for t in wall:
        nx, ny, nz = t[0, 3:6]
        if abs(ny) > 0.25:
            continue
        groups.setdefault((round(float(nx), 1), round(float(nz), 1)), []).append(t)
    big = [(k, v) for k, v in groups.items() if len(v) >= 20]
    if not big:
        raise SystemExit("no long wall plane on the wing")
    # canal face = long plane whose median distance to BGT water is smallest (Singel side)
    from shapely.geometry import Point, shape
    from shapely.ops import unary_union
    wg = json.load(open("/Users/Kos/projects/utrecht isometric map/shared-raw/bgt/waterdeel.geojson", encoding="utf-8"))
    water = unary_union([shape(f["geometry"]) for f in wg["features"] if f.get("geometry")])
    def med_water(v):
        pts = np.concatenate([x[:, [0, 2]] for x in v])
        return float(np.median([water.distance(Point(px + 136680, 455680 - pz)) for px, pz in pts]))
    (nx, nz), tris = min(big, key=lambda kv: med_water(kv[1]))
    N = np.array([nx, 0.0, nz]); N /= np.linalg.norm(N)
    t_dir = np.array([N[2], 0.0, -N[0]])   # horizontal direction along the wall
    P = np.concatenate([x[:, :3] for x in tris]).astype(float)
    d = float((P @ N).max())
    sv = P @ t_dir
    sc = (sv.min() + sv.max()) / 2
    base = b["base"]
    def at(s_, y_):
        return s_ * t_dir + (d + DOOR_OFF) * N + np.array([0.0, y_, 0.0])
    door = quad(at(sc - DOOR_W / 2, base), at(sc + DOOR_W / 2, base),
                at(sc + DOOR_W / 2, base + DOOR_H), at(sc - DOOR_W / 2, base + DOOR_H),
                N, GLASS_DOOR)
    xc, zf = float(at(sc, base)[0]), float(at(sc, base)[2])
    W = np.concatenate([W, door]).astype(np.float32)
    summary = {"removed_window_tris": removed, "canal_face_normal": [round(float(N[0]),2), round(float(N[2]),2)], "face_tris": int(len(tris)),
               "door_centre_xz": [round(xc, 2), round(zf, 2)], "door_wide_m": DOOR_W, "door_high_m": DOOR_H,
               "w_tris_after": int(len(W))}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if a.dry_run:
        return

    W.reshape(-1, 9).astype("<f4").tofile(w_p)
    man_p = os.path.join(DATA, "manifest.json")
    man = json.load(open(man_p, encoding="utf-8"))
    man["cells"][CELL]["w"] = os.path.getsize(w_p) // 36
    json.dump(man, open(man_p, "w", encoding="utf-8"), ensure_ascii=False)
    for k in (OLD_MARK, OLD_DOOR_MARK, "canal_wing_door_v3"):
        b.pop(k, None)
    b[MARK] = "v4: blank canal wall, one glass door on the face nearest BGT water"
    json.dump(meta, open(meta_p, "w", encoding="utf-8"), ensure_ascii=False)
    print("applied to public/data")


if __name__ == "__main__":
    main()
