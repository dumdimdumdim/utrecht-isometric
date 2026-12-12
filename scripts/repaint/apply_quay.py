#!/usr/bin/env python3
"""Paste the quay NB3 results into public/tiles_painted_ring inside the owner-marked masks (soft 10 px edge).
Usage: python3 scripts/repaint/apply_quay.py"""
import json, os, sys
import numpy as np
from PIL import Image, ImageFilter
Q = "_work/nb/west-outline/nb3_v2/quay"; R = "public/tiles_painted_ring"; T = 512; changed = {}; claimed = {}
SRC = sys.argv[1] if len(sys.argv) > 1 else R  # base tiles (backup dir to redo from scratch)
for w in json.load(open(Q + "/index.json")):
    o = f"{Q}/out/{w['name']}.png"
    if not os.path.exists(o): continue
    nb = np.asarray(Image.open(o).convert("RGB").resize((4 * T, 4 * T), Image.LANCZOS)).astype(float)
    m = Image.open(f"{Q}/big/{w['name']}_mask.png").convert("L").filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(5))
    k = np.asarray(m) / 255.
    for j in range(4):
        for i in range(4):
            t = (w["tx0"] + i, w["ty0"] + j); kk = k[j*T:(j+1)*T, i*T:(i+1)*T]
            if kk.max() == 0 or not os.path.exists(f"{R}/5/{t[0]}_{t[1]}.webp"): continue
            a = changed.get(t); a = np.asarray(Image.open(f"{SRC}/5/{t[0]}_{t[1]}.webp").convert("RGBA")).copy() if a is None else a
            cl = claimed.setdefault(t, np.zeros((T, T))); kk = np.clip(kk - cl, 0, 1); cl += kk  # a pixel is painted once, by the first window
            a[..., :3] = (a[..., :3] * (1 - kk[..., None]) + nb[j*T:(j+1)*T, i*T:(i+1)*T] * kk[..., None]).astype(np.uint8); changed[t] = a
for t, a in changed.items(): Image.fromarray(a, "RGBA").save(f"{R}/5/{t[0]}_{t[1]}.webp", quality=85, method=4)
for lv in range(4, -1, -1):
    kf = 2 ** (5 - lv); sub = T // kf
    for ax, ay in {(x // kf, y // kf) for x, y in changed}:
        p = f"{R}/{lv}/{ax}_{ay}.webp"; base = Image.open(p).convert("RGBA")
        for c in changed:
            if (c[0] // kf, c[1] // kf) == (ax, ay):
                base.paste(Image.open(f"{R}/5/{c[0]}_{c[1]}.webp").convert("RGBA").resize((sub, sub), Image.LANCZOS), ((c[0] % kf) * sub, (c[1] % kf) * sub))
        base.save(p, quality=85, method=4)
print("tiles updated", len(changed))
