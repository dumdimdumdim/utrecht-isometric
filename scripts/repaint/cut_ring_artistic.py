#!/usr/bin/env python3
"""Street-line cut of the ring sheet, building-aware ("artistic" edge like the painted south edge).

Ground, roads, water and trees are cut at the street line (xcut per sheet row, from
cut_ring_by_streets.py). Buildings are never sliced: a building whose visible pixels lie mostly on
the keep side (east of the line) stays whole and may stick out past the line; a building mostly
beyond the line is removed whole, and its pixels on the keep side are filled from the render with
the building layer hidden (ground/roads behind it).

Usage: python3 scripts/repaint/cut_ring_artistic.py <W> <sheet_dir> <keep_share>
  W         _work/nb/west-outline   (ids/, nobuild/)
  sheet_dir W/sheet                 (sheet.json, sheet_rgba.png = uncut ring sheet, sheet_cut_xcut.json)
  keep_share  share of a building's pixels east of the line needed to keep it (e.g. 0.5)
Writes <sheet_dir>/sheet_art.png (same size as sheet_rgba.png).
"""
import json, os, sys
from collections import defaultdict
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
W, SD, share = sys.argv[1], sys.argv[2], float(sys.argv[3])
T = 512
meta = json.load(open(os.path.join(SD, "sheet.json")))
xcut = np.array(json.load(open(os.path.join(SD, "sheet_cut_xcut.json")))["xcut"])
sheet = Image.open(os.path.join(SD, "sheet_rgba.png")).convert("RGBA")
tx0, ty0 = meta["tx0"], meta["ty0"]
ring = [tuple(t) for t in meta["ring"]]
xx = np.arange(T)[None, :]


def tile_ids(tx, ty):
    a = np.asarray(Image.open(os.path.join(W, "ids", f"L5_{tx}_{ty}_id.png")).convert("RGB")).astype(np.int64)
    return a[..., 0] * 65536 + a[..., 1] * 256 + a[..., 2]


def east_mask(tx, ty):
    ox, oy = (tx - tx0) * T, (ty - ty0) * T
    return (xx + ox) >= xcut[oy:oy + T][:, None]


# pass 1: per building, pixels east / west of the line
cnt = defaultdict(lambda: [0, 0])
for (tx, ty) in ring:
    ids = tile_ids(tx, ty)
    east = east_mask(tx, ty)
    for v, e in ((ids[east], 0), (ids[~east], 1)):
        u, c = np.unique(v[v > 0], return_counts=True)
        for i, k in zip(u.tolist(), c.tolist()):
            cnt[i][e] += k
keep = {i for i, (e, w) in cnt.items() if e / (e + w) >= share}
crossing = {i for i, (e, w) in cnt.items() if e and w}
print("buildings seen", len(cnt), "crossing the line", len(crossing),
      "kept whole across", len(crossing & keep), "removed whole", len(crossing - keep))

# pass 2: compose
out = Image.new("RGBA", sheet.size, (0, 0, 0, 0))
for (tx, ty) in ring:
    ox, oy = (tx - tx0) * T, (ty - ty0) * T
    src = np.asarray(sheet.crop((ox, oy, ox + T, oy + T))).copy()
    ids = tile_ids(tx, ty)
    east = east_mask(tx, ty)
    is_b = ids > 0
    kept_b = is_b & np.isin(ids, list(keep))
    gone_b = is_b & ~kept_b
    res = src.copy()
    # removed buildings on the keep side -> ground behind them
    fill = gone_b & east
    if fill.any():
        nb = np.asarray(Image.open(os.path.join(W, "nobuild", f"L5_{tx}_{ty}_nobuild.png")).convert("RGBA"))
        res[fill] = nb[fill]
    # grow kept buildings by 2 px so their ink outline survives past the line
    grow = kept_b.copy()
    for _ in range(2):
        g = grow.copy()
        g[1:, :] |= grow[:-1, :]; g[:-1, :] |= grow[1:, :]
        g[:, 1:] |= grow[:, :-1]; g[:, :-1] |= grow[:, 1:]
        grow = g
    visible = (east & ~gone_b) | grow | fill
    res[~visible, 3] = 0
    out.paste(Image.fromarray(res, "RGBA"), (ox, oy))
# drop pieces beyond the line that are not attached to the map (kept buildings seen through gaps
# left by removed ones would otherwise float as shards)
from scipy import ndimage
a = np.asarray(out).copy()
H, Wd = a.shape[:2]
xs = np.arange(Wd)[None, :]
west = xs < xcut[:H, None]
vis = a[..., 3] > 0
lab, n = ndimage.label(vis & west)
if n:
    # a west component survives if it touches a visible east pixel (4-neighbour)
    eastvis = vis & ~west
    touch = np.zeros_like(vis)
    touch[:, :-1] |= eastvis[:, 1:]; touch[:, 1:] |= eastvis[:, :-1]
    touch[:-1, :] |= eastvis[1:, :]; touch[1:, :] |= eastvis[:-1, :]
    good = np.unique(lab[touch & (lab > 0)])
    drop = (lab > 0) & ~np.isin(lab, good)
    a[drop, 3] = 0
    print("west pieces", n, "attached", len(good), "dropped px", int(drop.sum()))
out = Image.fromarray(a, "RGBA")
out.save(os.path.join(SD, "sheet_art.png"))
print("saved", os.path.join(SD, "sheet_art.png"))
