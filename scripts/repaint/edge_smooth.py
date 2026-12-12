#!/usr/bin/env python3
"""Final edge of the ring copy: street cut + smooth organic outline, buildings never sliced.

Keep area K (sheet px) =
  tile present (painted or ring)  AND  east of the street line (xcut, also cuts painted tiles)
  AND, on ring tiles only, a smoothed outline: gaussian blur of the low-res keep grid,
  thresholded with low-frequency noise, so tile-grid stairs and corners become wavy curves.
Buildings (ID pass) crossing the edge of K: kept whole if >= KEEP of their pixels are inside
(they stick out past the edge), else removed whole; on ring tiles the hole is filled from the
no-building render, on painted tiles the inside part stays as painted. Pieces outside K that are
not attached to the map are dropped.

Usage:
  python3 scripts/repaint/edge_smooth.py <W> list   -> W/edge_need_ids.json (painted tiles to export IDs for)
  python3 scripts/repaint/edge_smooth.py <W> run    -> writes tiles into public/tiles_painted_ring, rebuilds L4..L0
Inputs: W/sheet/sheet.json + sheet_rgba.png (uncut ring sheet), W/sheet/sheet_cut_xcut.json,
public/tiles_painted (originals for painted tiles), W/ids, W/nobuild.
"""
import json, os, sys
from collections import defaultdict
import numpy as np
from PIL import Image
from scipy import ndimage

Image.MAX_IMAGE_PIXELS = None
W, mode = sys.argv[1], sys.argv[2]
T, LR = 512, 32                      # low-res cell = 16 L5 px, 32 cells per tile
KEEP, SIGMA, THR, NOISE = 0.5, 20.0, 0.64, 0.26
SRC, DST = "public/tiles_painted", "public/tiles_painted_ring"
SD = os.path.join(W, "sheet")
meta = json.load(open(os.path.join(SD, "sheet.json")))
tx0, ty0, cols, rows = meta["tx0"], meta["ty0"], meta["cols"], meta["rows"]
ring = set(map(tuple, meta["ring"]))
man = json.load(open(os.path.join(SRC, "manifest.json")))
painted = {t for t in map(tuple, man["levels"][5]["tiles"])
           if tx0 <= t[0] < tx0 + cols and ty0 <= t[1] < ty0 + rows} - ring
tiles = ring | painted
xcut = np.array(json.load(open(os.path.join(SD, "sheet_cut_xcut.json")))["xcut"], float)
Hs, Ws = rows * T, cols * T
# the straight extensions of the street line (above its north end, below its south end) get a wobble
const = np.r_[False, np.abs(np.diff(xcut)) < 1e-6]
run = ndimage.binary_opening(const, iterations=300)
wob = ndimage.gaussian_filter1d(np.random.default_rng(3).standard_normal(len(xcut)), 120)
xcut = xcut + run * wob / np.abs(wob).max() * 260
s = T // LR  # 16

# ---- low-res keep field
lx = (np.arange(cols * LR) + 0.5) * s
ly = (np.arange(rows * LR) + 0.5) * s
G = np.zeros((rows * LR, cols * LR), bool)   # cells with content (alpha), not just tile presence
_sheet0 = Image.open(os.path.join(SD, "sheet_rgba.png")).getchannel("A")
ALPHA = {}
for (tx, ty) in tiles:
    if (tx, ty) in ring:
        a = _sheet0.crop(((tx - tx0) * T, (ty - ty0) * T, (tx - tx0 + 1) * T, (ty - ty0 + 1) * T))
    else:
        a = Image.open(f"{SRC}/5/{tx}_{ty}.webp").convert("RGBA").getchannel("A")
    ALPHA[(tx, ty)] = np.asarray(a)
    small = np.asarray(a.resize((LR, LR), Image.BOX)) > 127
    G[(ty - ty0) * LR:(ty - ty0 + 1) * LR, (tx - tx0) * LR:(tx - tx0 + 1) * LR] = small
del _sheet0
street_lr = lx[None, :] >= xcut[ly.astype(int)][:, None]
M = G & street_lr
F = ndimage.gaussian_filter(M.astype(float), SIGMA)
rng = np.random.default_rng(7)
N = ndimage.gaussian_filter(rng.standard_normal(M.shape), 9)
N = N / np.abs(N).max() * NOISE
# blur threshold rounds outer corners; distance to void rounds inner corners
D = ndimage.distance_transform_edt(M)
Fth = np.minimum((F - (THR + N)) * 40, D - (6 + N * 30))   # >0 = keep


def up(a, tx, ty):
    """bilinear upsample of a low-res field to one tile (512x512)."""
    oy, ox = (ty - ty0) * LR, (tx - tx0) * LR
    pad = np.pad(a, 1, mode="edge")
    sub = pad[oy:oy + LR + 2, ox:ox + LR + 2]
    z = ndimage.zoom(sub, s, order=1)   # (LR+2)*16
    return z[s:s + T, s:s + T]


xx = np.arange(T)[None, :]

# painted tiles whose paint reaches a side that faces void: hard tile edge -> smooth it too
hard = set()
for (tx, ty) in painted:
    a = ALPHA[(tx, ty)]
    cy, cx = (ty - ty0) * LR, (tx - tx0) * LR
    # side strip of this tile, and the neighbouring cells just outside it (low-res G)
    checks = [(a[:4, :], G[cy - 1, cx:cx + LR] if cy > 0 else np.zeros(LR, bool)),
              (a[-4:, :], G[cy + LR, cx:cx + LR] if cy + LR < G.shape[0] else np.zeros(LR, bool)),
              (a[:, :4], G[cy:cy + LR, cx - 1] if cx > 0 else np.zeros(LR, bool)),
              (a[:, -4:], G[cy:cy + LR, cx + LR] if cx + LR < G.shape[1] else np.zeros(LR, bool))]
    for strip, nb in checks:
        if (strip > 0).mean() > 0.3 and nb.mean() < 0.5:
            hard.add((tx, ty)); break
print("painted tiles with hard void edges", len(hard))


def keep_mask(tx, ty):
    ox, oy = (tx - tx0) * T, (ty - ty0) * T
    k = (xx + ox) >= xcut[oy:oy + T][:, None]
    if (tx, ty) in ring or (tx, ty) in hard:
        k &= up(Fth, tx, ty) > 0
    return k


def tile_ids(tx, ty):
    p = os.path.join(W, "ids", f"L5_{tx}_{ty}_id.png")
    if not os.path.exists(p):
        return None
    a = np.asarray(Image.open(p).convert("RGB")).astype(np.int64)
    return a[..., 0] * 65536 + a[..., 1] * 256 + a[..., 2]


K = {t: keep_mask(*t) for t in tiles}
edge = [t for t in tiles if not K[t].all()]
if mode == "list":
    need = sorted(t for t in edge if t in painted and K[t].any()
                  and not os.path.exists(os.path.join(W, "ids", f"L5_{t[0]}_{t[1]}_id.png")))
    json.dump([list(t) for t in need], open(os.path.join(W, "edge_need_ids.json"), "w"))
    print("edge tiles", len(edge), "painted needing ids", len(need))
    sys.exit()

sheet = Image.open(os.path.join(SD, "sheet_rgba.png")).convert("RGBA")


def src_tile(tx, ty):
    if (tx, ty) in ring:
        ox, oy = (tx - tx0) * T, (ty - ty0) * T
        return np.asarray(sheet.crop((ox, oy, ox + T, oy + T))).copy()
    return np.asarray(Image.open(f"{SRC}/5/{tx}_{ty}.webp").convert("RGBA")).copy()


# pass 1: building shares over the edge tiles
cnt = defaultdict(lambda: [0, 0])
IDS = {}
for t in edge:
    ids = tile_ids(*t)
    if ids is None:
        continue
    IDS[t] = ids
    for v, e in ((ids[K[t]], 0), (ids[~K[t]], 1)):
        u, c = np.unique(v[v > 0], return_counts=True)
        for i, n in zip(u.tolist(), c.tolist()):
            cnt[i][e] += n
# a building that runs into a side with no tile beyond would end in a straight tile edge: never keep it
cut_by_grid = set()
for t, ids in IDS.items():
    tx, ty = t
    for (dx, dy), strip in (((0, -1), ids[:2]), ((0, 1), ids[-2:]), ((-1, 0), ids[:, :2]), ((1, 0), ids[:, -2:])):
        if (tx + dx, ty + dy) not in tiles:
            cut_by_grid.update(np.unique(strip[strip > 0]).tolist())
keep_ids = np.array(sorted(i for i, (a, b) in cnt.items() if a / (a + b) >= KEEP and i not in cut_by_grid))
print("buildings ending at a tile edge (not kept)", len(cut_by_grid))
cross = [i for i, (a, b) in cnt.items() if a and b]
print("edge tiles", len(edge), "crossing buildings", len(cross),
      "kept whole", int(np.isin(cross, keep_ids).sum()))

# pass 2: compose edge tiles into a sheet-sized canvas (only edge tiles change)
out = np.zeros((Hs, Ws, 4), np.uint8)
VIS_OUT = np.zeros((Hs, Ws), bool)   # visible pixels outside K (protrusions)
INK = np.zeros((Hs, Ws), bool)       # visible pixels inside K
for t in tiles:
    tx, ty = t
    ox, oy = (tx - tx0) * T, (ty - ty0) * T
    if t not in K or K[t].all():
        INK[oy:oy + T, ox:ox + T] = True
        continue
    src = src_tile(tx, ty)
    k = K[t]
    res = src.copy()
    ids = IDS.get(t)
    if ids is not None:
        is_b = ids > 0
        kept = is_b & np.isin(ids, keep_ids)
        gone = is_b & ~kept
        if t in ring:
            fill = gone & k
            if fill.any():
                nb = np.asarray(Image.open(os.path.join(W, "nobuild", f"L5_{tx}_{ty}_nobuild.png")).convert("RGBA"))
                res[fill] = nb[fill]
        grow = ndimage.binary_dilation(kept, iterations=2)
        vis = k | grow
    else:
        vis = k
    res[~vis, 3] = 0
    out[oy:oy + T, ox:ox + T] = res
    VIS_OUT[oy:oy + T, ox:ox + T] = vis & ~k & (res[..., 3] > 0)
    INK[oy:oy + T, ox:ox + T] = k & (res[..., 3] > 0)

# drop floating pieces outside K
lab, n = ndimage.label(VIS_OUT)
if n:
    touch = ndimage.binary_dilation(INK) & VIS_OUT
    good = np.unique(lab[touch])
    drop = (lab > 0) & ~np.isin(lab, good)
    out[drop, 3] = 0
    print("outside pieces", n, "dropped px", int(drop.sum()))

touched = set()
for t in edge:
    tx, ty = t
    ox, oy = (tx - tx0) * T, (ty - ty0) * T
    Image.fromarray(out[oy:oy + T, ox:ox + T], "RGBA").save(f"{DST}/5/{tx}_{ty}.webp", quality=85, method=4)
    touched.add(t)
# ring tiles fully inside: restore uncut source (an earlier cut may have trimmed them)
for t in ring - set(edge):
    tx, ty = t
    Image.fromarray(src_tile(tx, ty), "RGBA").save(f"{DST}/5/{tx}_{ty}.webp", quality=85, method=4)
    touched.add(t)
# painted tiles fully inside: original painted tile
for t in painted - set(edge):
    tx, ty = t
    d = f"{DST}/5/{tx}_{ty}.webp"
    if open(d, "rb").read() != open(f"{SRC}/5/{tx}_{ty}.webp", "rb").read():
        open(d, "wb").write(open(f"{SRC}/5/{tx}_{ty}.webp", "rb").read())
        touched.add(t)
for L in range(4, -1, -1):
    k = 2 ** (5 - L)
    sub = T // k
    for (ax, ay) in {(tx // k, ty // k) for (tx, ty) in touched}:
        p = f"{DST}/{L}/{ax}_{ay}.webp"
        base = Image.open(p).convert("RGBA") if os.path.exists(p) else Image.new("RGBA", (T, T), (0, 0, 0, 0))
        for dy in range(k):
            for dx in range(k):
                c = (ax * k + dx, ay * k + dy)
                if c in touched:
                    small = Image.open(f"{DST}/5/{c[0]}_{c[1]}.webp").convert("RGBA").resize((sub, sub), Image.LANCZOS)
                    base.paste(small, (dx * sub, dy * sub))
        base.save(p, quality=85, method=4)
# preview of the whole region at 1/16
prev = Image.new("RGBA", (Ws // 16, Hs // 16), (240, 236, 226, 255))
for (tx, ty) in tiles:
    im = Image.open(f"{DST}/5/{tx}_{ty}.webp").convert("RGBA").resize((32, 32), Image.LANCZOS)
    prev.alpha_composite(im, ((tx - tx0) * 32, (ty - ty0) * 32))
prev.convert("RGB").save(os.path.join(SD, "edge_preview.png"))
print("written", len(touched), "L5 tiles; preview", os.path.join(SD, "edge_preview.png"))
