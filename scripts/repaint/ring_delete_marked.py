#!/usr/bin/env python3
"""Apply the owner's pink marks (screenshots located on the map by feature matching) to the ring copy.

Scribble marks: delete the marked buildings whole. Protrusion tiles (buildings only): connected pieces
under the scribble go. Ring tiles: the building ids under the scribble, and the ids at the tile edge
next to deleted protrusion pieces, go; their pixels are filled from the no-building render.
Line marks: everything west of the line (within the line's rows) goes; buildings crossing the line
stay whole if most of them is east of it, else they go whole (no-building fill).

Usage: python3 scripts/repaint/ring_delete_marked.py <W> <marks.json>
marks.json: [{"shot": "s1", "label": 1, "kind": "scribble"|"line"}, ...]; W/v2/del/<shot>_lab.npy and
<shot>_pink_global.npy from the locating step. Rebuilds L4..L0 parents of the changed tiles.
"""
import json, os, sys
from collections import defaultdict
import numpy as np
from PIL import Image
from scipy import ndimage

W, marks_f = sys.argv[1], sys.argv[2]
T = 512
DST = "public/tiles_painted_ring"
V = os.path.join(W, "v2", "del")
P = set(map(tuple, json.load(open("public/tiles_painted/manifest.json"))["levels"][5]["tiles"]))
R = set(map(tuple, json.load(open(os.path.join(W, "v2", "ring_list_v2.json")))))
man = json.load(open(os.path.join(DST, "manifest.json")))
ALL = set(map(tuple, man["levels"][5]["tiles"]))
PROT = ALL - P - R
marks = json.load(open(marks_f))

scrib = []          # global (x, y) points
lines = []          # list of arrays (x, y)
for m in marks:
    lab = np.load(os.path.join(V, f"{m['shot']}_lab.npy"))
    g = np.load(os.path.join(V, f"{m['shot']}_pink_global.npy"))   # gx, gy, sx, sy
    sel = lab[g[:, 3].astype(int), g[:, 2].astype(int)] == m["label"]
    pts = g[sel, :2]
    (scrib.append(pts) if m["kind"] == "scribble" else lines.append(pts))
scrib = np.concatenate(scrib) if scrib else np.zeros((0, 2))


def line_fn(pts):
    """x of the line per global row y (median per row, interpolated, smoothed) over its row range."""
    ys = np.round(pts[:, 1]).astype(int)
    y0, y1 = ys.min(), ys.max()
    xs = np.full(y1 - y0 + 1, np.nan)
    for y in range(y0, y1 + 1):
        v = pts[ys == y, 0]
        if len(v):
            xs[y - y0] = np.median(v)
    ok = ~np.isnan(xs)
    xs = np.interp(np.arange(len(xs)), np.nonzero(ok)[0], xs[ok])
    xs = ndimage.uniform_filter1d(xs, 41)
    return y0, xs


LF = [line_fn(p) for p in lines]


def tile_rgba(t):
    return np.asarray(Image.open(f"{DST}/5/{t[0]}_{t[1]}.webp").convert("RGBA")).copy()


def ids_of(t):
    a = np.asarray(Image.open(os.path.join(W, "ids", f"L5_{t[0]}_{t[1]}_id.png")).convert("RGB")).astype(np.int64)
    return a[..., 0] * 65536 + a[..., 1] * 256 + a[..., 2]


def west_mask(t):
    """pixels of tile t west of any line (inside the line's rows)."""
    m = np.zeros((T, T), bool)
    gy = t[1] * T + np.arange(T)
    gx = t[0] * T + np.arange(T)
    for y0, xs in LF:
        r = gy - y0
        ok = (r >= 0) & (r < len(xs))
        if ok.any():
            xl = np.where(ok, xs[np.clip(r, 0, len(xs) - 1)], -1e9)
            m |= gx[None, :] < xl[:, None]
    return m


def scrib_mask(t, grow=6):
    m = np.zeros((T, T), bool)
    if len(scrib):
        lx = np.round(scrib[:, 0] - t[0] * T).astype(int)
        ly = np.round(scrib[:, 1] - t[1] * T).astype(int)
        ok = (lx >= 0) & (lx < T) & (ly >= 0) & (ly < T)
        m[ly[ok], lx[ok]] = True
    return ndimage.binary_dilation(m, iterations=grow) if m.any() else m


# area of interest: tiles touched by marks (+1 ring)
pts = np.concatenate([scrib] + lines) if lines or len(scrib) else np.zeros((0, 2))
tx0, ty0 = int(pts[:, 0].min() // T) - 2, int(pts[:, 1].min() // T) - 2
tx1, ty1 = int(pts[:, 0].max() // T) + 2, int(pts[:, 1].max() // T) + 2
AOI = [(x, y) for x in range(tx0, tx1 + 1) for y in range(ty0, ty1 + 1) if (x, y) in R or (x, y) in PROT]

# --- protrusion pieces: global alpha over the AOI, components under scribbles or west of lines
Wd, Hd = (tx1 - tx0 + 1) * T, (ty1 - ty0 + 1) * T
alpha = np.zeros((Hd, Wd), bool)
smask = np.zeros((Hd, Wd), bool)
wmask = np.zeros((Hd, Wd), bool)
tiles = {}
for t in AOI:
    a = tile_rgba(t)
    tiles[t] = a
    ox, oy = (t[0] - tx0) * T, (t[1] - ty0) * T
    smask[oy:oy + T, ox:ox + T] = scrib_mask(t)
    wmask[oy:oy + T, ox:ox + T] = west_mask(t)
    if t in PROT:
        alpha[oy:oy + T, ox:ox + T] = a[..., 3] > 0
lab, n = ndimage.label(alpha, structure=np.ones((3, 3)))
gone_lab = set(np.unique(lab[smask & (lab > 0)]).tolist())
# a protrusion piece mostly west of a line goes too
cnt_w = ndimage.sum(wmask, lab, index=np.arange(1, n + 1))
cnt_a = ndimage.sum(np.ones_like(alpha), lab, index=np.arange(1, n + 1))
for l in range(1, n + 1):
    if cnt_a[l - 1] and cnt_w[l - 1] / cnt_a[l - 1] > 0.5:
        gone_lab.add(l)
gone_lab.discard(0)
gone_prot = np.isin(lab, list(gone_lab))
print("protrusion pieces", n, "deleted", len(gone_lab))

# --- ring tiles: ids to delete
del_ids = set()
cnt = defaultdict(lambda: [0, 0])
IDS = {}
for t in AOI:
    if t not in R:
        continue
    ids = ids_of(t)
    IDS[t] = ids
    ox, oy = (t[0] - tx0) * T, (t[1] - ty0) * T
    sm = smask[oy:oy + T, ox:ox + T]
    del_ids |= set(np.unique(ids[sm & (ids > 0)]).tolist())
    # ids at the tile edge next to deleted protrusion pixels
    gp = np.pad(gone_prot, 1)[oy:oy + T + 2, ox:ox + T + 2]
    near = np.zeros((T, T), bool)
    near[0, :] |= gp[0, 1:-1]; near[-1, :] |= gp[-1, 1:-1]; near[:, 0] |= gp[1:-1, 0]; near[:, -1] |= gp[1:-1, -1]
    near = ndimage.binary_dilation(near, iterations=3)
    del_ids |= set(np.unique(ids[near & (ids > 0)]).tolist())
    wm = wmask[oy:oy + T, ox:ox + T]
    for v, e in ((ids[~wm], 0), (ids[wm], 1)):
        u, c = np.unique(v[v > 0], return_counts=True)
        for i, k in zip(u.tolist(), c.tolist()):
            cnt[i][e] += k
cross_gone = {i for i, (e, w) in cnt.items() if w and w >= e}
cross_keep = {i for i, (e, w) in cnt.items() if w and w < e} - del_ids
del_ids |= cross_gone
print("ring building ids deleted", len(del_ids), "kept whole across a line", len(cross_keep))

changed = set()
for t in AOI:
    a = tiles[t]
    ox, oy = (t[0] - tx0) * T, (t[1] - ty0) * T
    before = a.copy()
    if t in PROT:
        a[gone_prot[oy:oy + T, ox:ox + T], 3] = 0
        a[wmask[oy:oy + T, ox:ox + T], 3] = 0
    else:
        ids = IDS[t]
        kill = np.isin(ids, list(del_ids)) & (ids > 0)
        if kill.any():
            nb = np.asarray(Image.open(os.path.join(W, "nobuild", f"L5_{t[0]}_{t[1]}_nobuild.png")).convert("RGBA"))
            a[kill] = nb[kill]
        wm = wmask[oy:oy + T, ox:ox + T]
        keepb = np.isin(ids, list(cross_keep)) & (ids > 0)
        keepb = ndimage.binary_dilation(keepb, iterations=2)
        a[wm & ~keepb, 3] = 0
    if not np.array_equal(a, before):
        Image.fromarray(a, "RGBA").save(f"{DST}/5/{t[0]}_{t[1]}.webp", quality=85, method=4)
        changed.add(t)
for L in range(4, -1, -1):
    k = 2 ** (5 - L); sub = T // k
    for (ax, ay) in {(x // k, y // k) for (x, y) in changed}:
        p = f"{DST}/{L}/{ax}_{ay}.webp"
        base = Image.open(p).convert("RGBA") if os.path.exists(p) else Image.new("RGBA", (T, T), (0, 0, 0, 0))
        for dy in range(k):
            for dx in range(k):
                c = (ax * k + dx, ay * k + dy)
                if c in changed:
                    base.paste(Image.open(f"{DST}/5/{c[0]}_{c[1]}.webp").convert("RGBA").resize((sub, sub), Image.LANCZOS), (dx * sub, dy * sub))
        base.save(p, quality=85, method=4)
print("changed L5 tiles", len(changed))
