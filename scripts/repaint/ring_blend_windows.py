#!/usr/bin/env python3
"""Ring L5: the re-rendered centre only inside the 41 window rectangles (feathered 128 px); everything else from the
backup ring set. Changed tiles = L5 tiles touched by the centre batch (git diff 4859278^..4049d8e under public/tiles_painted/5).
Usage: python3 scripts/repaint/ring_blend_windows.py <backup_ring_dir> <new_painted_L5_dir> <out_ring_L5_dir> <changed_list.txt> [pre_batch_tiles_painted_L5_dir]"""
import json, os, sys
import numpy as np
from PIL import Image
backup, newp, out, lst = sys.argv[1:5]
PRE = sys.argv[5] if len(sys.argv) > 5 else None  # pre-batch tiles_painted/5: the new centre applies only where the old painted centre had paint
W = json.load(open("repaint/sources/windows.json"))["windows"]
F = 128; T = 512
names = [os.path.basename(p) for p in open(lst).read().split()]
os.makedirs(out, exist_ok=True)
for f in names:
    tx, ty = map(int, f[:-5].split("_"))
    X = tx * T + np.arange(T, dtype=np.float32)[None, :]
    Y = ty * T + np.arange(T, dtype=np.float32)[:, None]
    a = np.zeros((T, T), np.float32)
    for w in W:
        x0, y0 = w["x0"], w["y0"]
        if x0 > tx * T + T or x0 + 2048 < tx * T or y0 > ty * T + T or y0 + 2048 < ty * T: continue
        rx = np.clip((np.minimum(X - x0, x0 + 2047 - X) + 0.5) / F, 0, 1)
        ry = np.clip((np.minimum(Y - y0, y0 + 2047 - Y) + 0.5) / F, 0, 1)
        a = np.maximum(a, rx * ry)
    if PRE is not None:
        pp = os.path.join(PRE, f)
        if os.path.exists(pp):
            pa = np.asarray(Image.open(pp).convert("RGBA")).astype(np.float32)[..., 3] / 255.0
        else:
            pa = np.zeros((T, T), np.float32)
        a = a * pa
    old = np.asarray(Image.open(os.path.join(backup, "5", f)).convert("RGBA")).astype(np.float32)
    new = np.asarray(Image.open(os.path.join(newp, f)).convert("RGBA")).astype(np.float32)
    res = old * (1 - a[..., None]) + new * a[..., None]
    Image.fromarray(np.clip(res + 0.5, 0, 255).astype(np.uint8), "RGBA").save(os.path.join(out, f), quality=90, method=4)
print("blended", len(names), "tiles")
