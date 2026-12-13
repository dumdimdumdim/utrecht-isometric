#!/usr/bin/env python3
"""Ring L5 seam, one pass for the whole boundary.
1) Decide per building (id from ids_nowin, global across all changed tiles): NEW when most of its pixels lie inside the
   41 window rectangles AND the old painted centre had paint there, else OLD. Buildings are never cross-faded.
2) Per tile: alpha = decision for building pixels (0 or 1); feather (128 px window ramp x old paint) only on ground (id 0).
3) Tiles outside the changed set stay as the backup.
Usage: ring_blend_global.py <backup_L5_dir> <new_painted_L5_dir> <out_L5_dir> <changed_list.txt> <pre_batch_L5_dir> <ids_dir>"""
import json, os, sys
import numpy as np
from PIL import Image
backup, newp, out, lst, pre, idsd = sys.argv[1:7]
W = json.load(open("repaint/sources/windows.json"))["windows"]
F = 128; T = 512
names = [os.path.basename(p) for p in open(lst).read().split()]
os.makedirs(out, exist_ok=True)

def tile_arrays(f):
    tx, ty = map(int, f[:-5].split("_"))
    X = tx * T + np.arange(T, dtype=np.float32)[None, :]
    Y = ty * T + np.arange(T, dtype=np.float32)[:, None]
    ramp = np.zeros((T, T), np.float32)
    for w in W:
        x0, y0 = w["x0"], w["y0"]
        if x0 > tx * T + T or x0 + 2048 < tx * T or y0 > ty * T + T or y0 + 2048 < ty * T: continue
        rx = np.clip((np.minimum(X - x0, x0 + 2047 - X) + 0.5) / F, 0, 1)
        ry = np.clip((np.minimum(Y - y0, y0 + 2047 - Y) + 0.5) / F, 0, 1)
        ramp = np.maximum(ramp, rx * ry)
    pp = os.path.join(pre, f)
    if os.path.exists(pp):
        pr = np.asarray(Image.open(pp).convert("RGBA")).astype(np.float32)
        sat = pr[..., :3].max(2) - pr[..., :3].min(2)
        # the old painted base holds grey 3D-model colour (not paint) at some tile edges: that is not "old centre paint"
        pre_a = (pr[..., 3] / 255.0) * (sat >= 18)
    else:
        pre_a = np.zeros((T, T), np.float32)
    ip = os.path.join(idsd, f"L5_{tx}_{ty}_id.png")
    ids = None
    if os.path.exists(ip):
        a = np.asarray(Image.open(ip).convert("RGB")).astype(np.int64)
        ids = a[..., 0] + a[..., 1] * 256 + a[..., 2] * 65536
    return ramp, pre_a, ids

# pass 1: global per-building decision (bincount per tile, summed over all changed tiles)
tot, ins, pas = {}, {}, {}
for f in names:
    ramp, pre_a, ids = tile_arrays(f)
    if ids is None: continue
    u, inv = np.unique(ids.ravel(), return_inverse=True)
    inside = ((ramp * pre_a) > 0.5).ravel().astype(np.float32)
    cnt = np.bincount(inv, minlength=len(u)).astype(np.float64)
    cin = np.bincount(inv, weights=inside, minlength=len(u))
    cpa = np.bincount(inv, weights=pre_a.ravel(), minlength=len(u))
    for k, c, ci, cp in zip(u, cnt, cin, cpa):
        if k == 0: continue
        k = int(k)
        tot[k] = tot.get(k, 0.0) + c; ins[k] = ins.get(k, 0.0) + ci; pas[k] = pas.get(k, 0.0) + cp
new_b = {k for k in tot if ins[k] / tot[k] >= 0.5 and pas[k] / tot[k] >= 0.5}
print("buildings", len(tot), "new", len(new_b), "old", len(tot) - len(new_b), flush=True)

# pass 2: write tiles
stats = {"tiles": 0, "no_ids": 0}
for f in names:
    ramp, pre_a, ids = tile_arrays(f)
    area = ramp * pre_a
    if ids is not None:
        use_new = np.isin(ids, np.fromiter(new_b, dtype=np.int64)) if new_b else np.zeros(ids.shape, bool)
        # new centre only inside the old painted centre region (pre_a >= 0.5); outside it the backup stays
        inside_old = (pre_a >= 0.5)
        alpha = np.where(ids == 0, area, np.where(use_new & inside_old, 1.0, 0.0)).astype(np.float32)
        # blank cream ground from the new render (no texture) is not a painting: keep the old ground there
        nw = np.asarray(Image.open(os.path.join(newp, f)).convert("RGB")).astype(np.int32)
        sat_n = nw.max(2) - nw.min(2)
        blank = (nw.min(2) >= 200) & (sat_n >= 6) & (sat_n <= 60) & (ids == 0)
        alpha[blank] = 0.0
    else:
        alpha = area; stats["no_ids"] += 1
    stats["tiles"] += 1
    old = np.asarray(Image.open(os.path.join(backup, f)).convert("RGBA")).astype(np.float32)
    new = np.asarray(Image.open(os.path.join(newp, f)).convert("RGBA")).astype(np.float32)
    res = old * (1 - alpha[..., None]) + new * alpha[..., None]
    Image.fromarray(np.clip(res + 0.5, 0, 255).astype(np.uint8), "RGBA").save(os.path.join(out, f), quality=90, method=4)
print("written", stats)
