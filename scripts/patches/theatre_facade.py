"""Patch: Stadsschouwburg (0344100000053440, Lucasbolwerk, Dudok 1941) facade, owner photo of comment #13.

Writes into the published data (public/data), idempotent: a second run changes nothing.

What it does:
  1. buildings_meta.json: nofacade = true for this building. The renderer (src/buildings.js) then skips the
     procedural house-window pass for its walls; the wall mesh itself stays.
  2. cell_2_-2_w.bin: wall triangles of the building get a yellow-brown brick colour (Dudok brick, not cream).
  3. cell_2_-2_w.bin: new triangles appended after the existing ones (the meta ranges stay valid):
     - long front, RIGHT half (the +tangent side of the building centre): tall narrow glazing strips;
     - LEFT half: no openings (blank brick, as in the photo);
     - short end (+tangent side): entrance door at the bottom, flat canopy over it, a few small windows above.
  4. manifest.json: the vertex count of cell 2_-2 (w) is updated.

Openings are placed by the wall coverage raster (building_edits.facade_windows), so stepped walls work.
Usage (from the repo root):
  python3 scripts/patches/theatre_facade.py --log review/theatre_facade/log.md
"""
import argparse, importlib.util, json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
DATA = os.path.join(ROOT, "public", "data")
TAIL = "0344100000053440"
CELL = "2_-2"

BRICK = np.array([0.70, 0.56, 0.36], np.float32)     # yellow-brown Dudok brick (was cream 0.612,0.565,0.565)
GLASS = np.array([0.16, 0.21, 0.27], np.float32)     # dark upper-floor glass (as building_edits.py)
DOOR = np.array([0.23, 0.30, 0.37], np.float32)      # entrance glazing
CANOPY = np.array([0.80, 0.74, 0.62], np.float32)    # pale stone canopy

PAN_W, PAN_H, PAN_PITCH, PAN_Y0 = 2.4, 14.0, 2.8, 8.0   # panoramic glazing, tall block, right half (y above base)
ROW_W, ROW_H, ROW_PITCH = 1.6, 1.6, 3.0                 # ground-floor row, left half
CAN_W, CAN_H, CAN_PITCH_S, CAN_PITCH_Y = 1.4, 1.6, 2.6, 3.0   # canal-side low wall: window grid (owner: more windows there)
ROOF = np.array([0.56, 0.38, 0.27], np.float32)     # brick-coloured flat roofs (was grey-lavender slate)
BAND = np.array([0.80, 0.75, 0.66], np.float32)     # pale stone horizontal bands
BAND_YS = (3.5, 6.5, 11.5)                           # band heights above base (m)
END_W, END_H = 3.4, 3.0                               # entrance
CANOPY_D, CANOPY_HALF, CANOPY_T = 1.6, 2.3, 0.3       # canopy depth, half width, thickness

_spec = importlib.util.spec_from_file_location("building_edits", os.path.join(HERE, "building_edits.py"))
BE = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(BE)                          # facade_windows (coverage raster) and write helpers


def load_meta(path):
    return json.load(open(path, encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=DATA)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    data = os.path.realpath(a.data_dir)
    meta_p = os.path.join(data, "buildings_meta.json")
    meta = load_meta(meta_p)
    hits = [b for b in meta if b["id"].endswith(TAIL)]
    if len(hits) != 1:
        raise SystemExit(f"{TAIL}: {len(hits)} matches")
    b = hits[0]
    log = [f"# Stadsschouwburg {TAIL}, theatre_facade.py", ""]

    W = np.fromfile(os.path.join(data, f"cell_{CELL}_w.bin"), dtype="<f4").reshape(-1, 3, 9)
    tris = W[b["w0"]: b["w0"] + b["wn"]]
    if np.allclose(tris[0, 0, 6:9], BRICK, atol=1e-4) and b.get("nofacade") is True:
        print("already applied, nothing to do")
        return

    # long front = facade direction with the most wall length (same rule as theatre_blind.py)
    lens = {}
    for t in tris:
        n = t[0, 3:6].astype(float)
        if abs(n[1]) > 0.25:
            continue
        k = (round(n[0], 1), round(n[2], 1))
        lens[k] = lens.get(k, 0.0) + np.linalg.norm(t[1, [0, 2]] - t[0, [0, 2]]) + np.linalg.norm(t[2, [0, 2]] - t[0, [0, 2]])
    k0 = max(lens, key=lens.get)
    n2 = np.array(k0, float); n2 /= np.linalg.norm(n2)
    tang = np.array([-n2[1], n2[0]])
    nrm3 = np.array([n2[0], 0.0, n2[1]])      # mesh normal of the long front (outward, as the mesh has it)
    tdir3 = np.array([tang[0], 0.0, tang[1]])
    s_all = np.concatenate([t[:, [0, 2]].astype(float) @ tang for t in tris])
    s_min, s_max = float(s_all.min()), float(s_all.max())
    s_mid = (s_min + s_max) / 2

    base, top = float(b["base"]), float(b["top"])

    def pick_front_right(nn, cen):
        return abs(float(nn @ nrm3)) > 0.9 and float(cen @ tang) > s_mid

    def pick_front_left(nn, cen):
        return abs(float(nn @ nrm3)) > 0.9 and float(cen @ tang) < s_mid

    def pick_end_plus(nn, cen):
        return abs(float(nn @ nrm3)) < 0.3 and float(nn @ tdir3) > 0.9 and float(cen @ tang) > s_mid

    # the + end: its triangles facing +tang, with their s and depth coordinates
    end_tris = [t for t in tris if abs(t[0, 3:6].astype(float) @ nrm3) < 0.3 and float(t[0, 3:6].astype(float) @ tdir3) > 0.9]
    end_pts = np.concatenate([t[:, [0, 2]] for t in end_tris]).astype(float) if end_tris else np.zeros((0, 2))
    if len(end_pts) == 0:
        raise SystemExit("no end wall found")
    s_end = float(max(end_pts @ tang))
    v_lo, v_hi = float(min(end_pts @ n2)), float(max(end_pts @ n2))
    v_c = (v_lo + v_hi) / 2

    add = []
    # 1. tall narrow strips, right half of the long front (blank left half: nothing added)
    add.append(BE.facade_windows(tris, pick_front_right, PAN_W, PAN_H, PAN_PITCH, None, GLASS,
                                 base + PAN_Y0, top - 2.0))
    # 1b. left half: one small row of windows along the whole ground floor
    add.append(BE.facade_windows(tris, pick_front_left, ROW_W, ROW_H, ROW_PITCH, None, GLASS,
                                 base, base + 4.0))
    # 1c. canal-facing low walls (outward normal toward the water, checked against water.bin): the low wing's
    #     east-facing wall (normal ~ (1, 0)) and the lower front between centre and wing (normal ~ (0.42, 0.91)).
    #     Not the entrance end (normal ~ (0.9, -0.43)) and not the tall block. Ground row + upper floors.
    def pick_canal_wing(nn, cen):
        return float(nn[0]) > 0.95 and cen[0] < 530.0

    def pick_canal_front(nn, cen):
        return float(nn[0] * 0.42 + nn[2] * 0.91) > 0.95 and cen[0] < 548.0

    # owner (v5): on the low wing only the ground floor; the lower front keeps the upper rows too
    add.append(BE.facade_windows(tris, pick_canal_wing, CAN_W, CAN_H, CAN_PITCH_S, None, GLASS, base, base + 4.0))
    add.append(BE.facade_windows(tris, pick_canal_front, CAN_W, CAN_H, CAN_PITCH_S, None, GLASS, base, base + 4.0))
    add.append(BE.facade_windows(tris, pick_canal_front, CAN_W, CAN_H, CAN_PITCH_S, CAN_PITCH_Y, GLASS, base + 2.5, base + 10.0))
    n_canal = sum(len(x) // 2 for x in add[-3:])
    # 2. entrance on the short end, low, centred
    add.append(BE.facade_windows(tris, pick_end_plus, END_W, END_H, 0.5, None, DOOR,
                                 base, base + 6.5, only_centre=True))             # row sits at base + 0.3
    # 3. a few small windows above the entrance on the short end
    add.append(BE.facade_windows(tris, pick_end_plus, 1.0, 1.4, 6.0, None, GLASS,
                                 base + 6.0, base + 9.0))
    # 4. flat canopy over the entrance (box on the end wall, outward from s_end)
    def world(u, v, y):   # absolute plane coordinates: u along the front (s), v along the normal, y up
        return np.array([tang[0] * u + n2[0] * v, y, tang[1] * u + n2[1] * v], float)

    def quad(pts, col, hint):
        p = [np.asarray(q, float) for q in pts]
        nn = np.cross(p[1] - p[0], p[2] - p[0])
        if np.dot(nn, hint) < 0:
            p = p[::-1]; nn = -nn
        nn = nn / np.linalg.norm(nn)
        rows = []
        for tri_ in ((p[0], p[1], p[2]), (p[0], p[2], p[3])):
            rows.append(np.array([[*q, *nn, *col] for q in tri_], np.float32))
        return np.stack(rows)

    def box(u0, u1, v0, v1, y0, y1, col):
        c = world((u0 + u1) / 2, (v0 + v1) / 2, (y0 + y1) / 2)
        faces = [
            [(u0, v0, y0), (u0, v1, y0), (u0, v1, y1), (u0, v0, y1)],
            [(u1, v0, y0), (u1, v0, y1), (u1, v1, y1), (u1, v1, y0)],
            [(u0, v0, y0), (u0, v0, y1), (u1, v0, y1), (u1, v0, y0)],
            [(u0, v1, y0), (u1, v1, y0), (u1, v1, y1), (u0, v1, y1)],
            [(u0, v0, y1), (u0, v1, y1), (u1, v1, y1), (u1, v0, y1)],
            [(u0, v0, y0), (u1, v0, y0), (u1, v1, y0), (u0, v1, y0)],
        ]
        out = []
        for f in faces:
            pts = [world(*q) for q in f]
            hint = np.mean(pts, axis=0) - c
            out.append(quad(pts, col, hint))
        return np.concatenate(out)

    add.append(box(s_end + 0.05, s_end + CANOPY_D, v_c - CANOPY_HALF, v_c + CANOPY_HALF,
                   base + 0.3 + END_H, base + 0.3 + END_H + CANOPY_T, CANOPY))   # door top = base + 0.3 + END_H
    # 5. horizontal bands on the right half of the long front, proud of the wall
    d_front = float(np.mean(np.concatenate([t[:, [0, 2]].astype(float) for t in tris
                                            if abs(float(t[0, 3:6].astype(float) @ nrm3)) > 0.9]) @ n2))
    for yb in BAND_YS:
        add.append(box(s_mid, s_max - 0.2, d_front - 0.05, d_front + 0.25, base + yb, base + yb + 0.3, BAND))

    n_strip, n_row = (len(x) // 2 for x in add[:2])
    n_door, n_above, n_canopy = (len(x) // 2 for x in add[5:8])   # quads = 2 triangles each; canopy = box of 6 faces
    n_bands = len(add) - 8
    add = [x.reshape(-1, 3, 9).astype(np.float32) for x in add]
    new = np.concatenate(add)

    # recolour the existing wall triangles of this building (in place, same ranges)
    W[b["w0"]: b["w0"] + b["wn"], :, 6:9] = BRICK
    # new triangles go right after this building's wall range, so they belong to it: the matte exemption
    # (buildings.js KEEP_BUILDING_IDS, splitKeepRanges) and the nofacade pass cover them too.
    # The later buildings of this cell move by len(new) triangles.
    e = b["w0"] + b["wn"]
    W2 = np.concatenate([W[:e], new, W[e:]]) if len(new) else W
    # brick flat roofs: recolour the roof triangles of this building (cell _r, same ranges)
    R = BE.read_cell(data, data, CELL, "r")
    R[b["r0"]: b["r0"] + b["rn"], :, 6:9] = ROOF
    R.reshape(-1, 9).astype("<f4").tofile(os.path.join(data, f"cell_{CELL}_r.bin"))
    for m in meta:
        if m is not b and m.get("cell") == CELL and m["w0"] >= e:
            m["w0"] += len(new)
    b["wn"] += len(new)
    cell_p = os.path.join(data, f"cell_{CELL}_w.bin")
    W2.reshape(-1, 9).astype("<f4").tofile(cell_p)
    verts = os.path.getsize(cell_p) // 36

    mani_p = os.path.join(data, "manifest.json")
    mani = json.load(open(mani_p, encoding="utf-8"))
    mani["cells"][CELL]["w"] = verts
    json.dump(mani, open(mani_p, "w", encoding="utf-8"), ensure_ascii=False, separators=(", ", ": "))

    b["nofacade"] = True
    json.dump(meta, open(meta_p, "w", encoding="utf-8"), ensure_ascii=False)

    log += [
        f"- long front normal (x, z) = ({n2[0]:.2f}, {n2[1]:.2f}), outward; right half = +tangent side",
        f"- procedural house windows off (nofacade); walls recoloured to {tuple(np.round(BRICK, 2))}",
        f"- panoramic glazing, right half, tall block: {n_strip} quads ({PAN_W} x {PAN_H} m)",
        f"- ground-floor row, left half: {n_row} quads ({ROW_W} x {ROW_H} m)",
        f"- canal-facing low walls (wing normal (1,0), front normal (0.42,0.91)): {n_canal} quads ({CAN_W} x {CAN_H} m, pitch {CAN_PITCH_S} x {CAN_PITCH_Y} m)",
        f"- entrance on short end: {n_door} quads (door {END_W} x {END_H} m) + canopy ({n_canopy} quads)",
        f"- windows above entrance: {n_above} quads",
        f"- horizontal bands: {n_bands} (heights above base {list(BAND_YS)} m), right half of the long front",
        f"- flat roofs of this building recoloured to brick {tuple(float(v) for v in ROOF)}",
        f"- new triangles {len(new)}, cell {CELL} w vertices now {verts}",
    ]
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
