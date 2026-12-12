#!/usr/bin/env python3
"""Paste the NB3 rails result (rails/out1.png) into public/tiles_painted_ring inside rails/mask.png (blur 12), alpha kept. Rebuilds L4..L0."""
import os, sys, numpy as np
from PIL import Image, ImageFilter
O = "_work/nb/west-outline/rails"; R = "public/tiles_painted_ring"; T = 512; TX, TY = 34, 27
src = np.asarray(Image.open(f"{O}/{sys.argv[1] if len(sys.argv) > 1 else 'out1.png'}").convert("RGB").resize((4096, 2304), Image.LANCZOS)).astype(float)
k = np.asarray(Image.open(f"{O}/mask.png").filter(ImageFilter.GaussianBlur(12))).astype(float) / 255
ch = set()
for ty in range(TY, TY + 5):
    for tx in range(TX, TX + 8):
        p = f"{R}/5/{tx}_{ty}.webp"; ox, oy = (tx - TX) * T, (ty - TY) * T; y1 = min(T, 2304 - oy)
        if not os.path.exists(p) or y1 <= 0: continue
        kk = k[oy:oy + y1, ox:ox + T][..., None]
        if kk.max() == 0: continue
        a = np.asarray(Image.open(p).convert("RGBA")).copy()
        a[:y1, :, :3] = (a[:y1, :, :3] * (1 - kk) + src[oy:oy + y1, ox:ox + T] * kk).astype(np.uint8)
        Image.fromarray(a, "RGBA").save(p, quality=85, method=4, exact=True); ch.add((tx, ty))
for lv in range(4, -1, -1):
    f = 2 ** (5 - lv); sub = T // f
    for ax, ay in {(x // f, y // f) for x, y in ch}:
        p = f"{R}/{lv}/{ax}_{ay}.webp"; base = Image.open(p).convert("RGBA")
        for c in ch:
            if (c[0] // f, c[1] // f) == (ax, ay):
                base.paste(Image.open(f"{R}/5/{c[0]}_{c[1]}.webp").convert("RGBA").resize((sub, sub), Image.LANCZOS), ((c[0] % f) * sub, (c[1] % f) * sub))
        base.save(p, quality=85, method=4)
print("tiles", len(ch))
