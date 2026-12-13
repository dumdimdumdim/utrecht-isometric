#!/usr/bin/env python3
"""Ring L5 seam without ghosting: the new centre replaces the backup only inside the 41 windows AND where the old
painted centre had paint. Buildings are never cross-faded: a building (id from ids_nowin) is wholly new when most of its
pixels in the tile are inside that area, otherwise wholly old. The feather (128 px) is used only on ground pixels (id 0).
Usage: ring_blend_ids.py <backup_ring_dir> <new_painted_L5_dir> <out_L5_dir> <changed_list.txt> <pre_batch_L5_dir> <ids_dir>"""
import json, os, sys
import numpy as np
from PIL import Image
backup, newp, out, lst, pre, idsd = sys.argv[1:7]
W = json.load(open("repaint/sources/windows.json"))["windows"]
F = 128; T = 512
names = [os.path.basename(p) for p in open(lst).read().split()]
os.makedirs(out, exist_ok=True)
stats = {"tiles": 0, "no_ids": 0}
for f in names:
    tx, ty = map(int, f[:-5].split("_"))
    X = tx * T + np.arange(T, dtype=np.float32)[None, :]
    Y = ty * T + np.arange(T, dtype=np.float32)[:, None]
    ramp_all = np.zeros((T, T), np.float32)
    for w in W:
        x0, y0 = w["x0"], w["y0"]
        if x0 > tx * T + T or x0 + 2048 < tx * T or y0 > ty * T + T or y0 + 2048 < ty * T: continue
        rx = np.clip((np.minimum(X - x0, x0 + 2047 - X) + 0.5) / F, 0, 1)
        ry = np.clip((np.minimum(Y - y0, y0 + 2047 - Y) + 0.5) / F, 0, 1)
        ramp_all = np.maximum(ramp_all, rx * ry)
    pp = os.path.join(pre, f)
    pre_a = (np.asarray(Image.open(pp).convert("RGBA")).astype(np.float32)[..., 3] / 255.0) if os.path.exists(pp) else np.zeros((T, T), np.float32)
    area = ramp_all * pre_a                       # soft: 0..1 where the new centre may apply
    ip = os.path.join(idsd, f"L5_{tx}_{ty}_id.png")
    if os.path.exists(ip):
        a = np.asarray(Image.open(ip).convert("RGB")).astype(np.int64)
        ids = a[..., 0] + a[..., 1] * 256 + a[..., 2] * 65536
        hard = (area > 0.5).astype(np.float32)
        # per building: share of its pixels in the new area (this tile)
        u, inv = np.unique(ids, return_inverse=True)
        inv = inv.reshape(ids.shape)
        tot = np.bincount(inv.ravel(), minlength=len(u)).astype(np.float32)
        inside = np.bincount(inv.ravel(), weights=hard.ravel(), minlength=len(u)).astype(np.float32)
        new_building = (inside / np.maximum(tot, 1)) >= 0.5
        bld = new_building[inv]
        alpha = np.where(ids == 0, area, np.where(bld, 1.0, 0.0)).astype(np.float32)
        alpha[(ids != 0) & bld & (pre_a < 0.5)] = 0.0   # a new building must have had paint before
    else:
        alpha = area; stats["no_ids"] += 1
    stats["tiles"] += 1
    old = np.asarray(Image.open(os.path.join(backup, "5", f)).convert("RGBA")).astype(np.float32)
    new = np.asarray(Image.open(os.path.join(newp, f)).convert("RGBA")).astype(np.float32)
    res = old * (1 - alpha[..., None]) + new * alpha[..., None]
    Image.fromarray(np.clip(res + 0.5, 0, 255).astype(np.uint8), "RGBA").save(os.path.join(out, f), quality=90, method=4)
print("blended", stats)
