#!/usr/bin/env python3
"""Put the finished outside-Singel windows into public/tiles_painted_ring: outside px = tent blend of the windows,
soft 12 px edge to the old paint at the Singel; alpha (owner trims / deletions) kept. Rebuilds L4..L0.
Usage: python3 scripts/repaint/apply_outside.py"""
import os, sys
import numpy as np
from PIL import Image, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outside_lib as L
T = L.T; changed = []
for tx, ty in map(tuple, L.grid["tiles"]):
    rgb, ws = L.blended(tx, ty)
    if rgb is None: continue
    a = L.ring_rgba(tx, ty).copy(); m = (~L.inside(tx, ty)) & (ws > 0.05)
    if not m.any(): continue
    k = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(6))) / 255.; k = k[..., None]
    a[..., :3] = (a[..., :3] * (1 - k) + rgb * k).astype(np.uint8)
    Image.fromarray(a, "RGBA").save(f"{L.RING}/5/{tx}_{ty}.webp", quality=85, method=4); changed.append((tx, ty))
for lv in range(4, -1, -1):
    k = 2 ** (5 - lv); sub = T // k
    for ax, ay in {(x // k, y // k) for x, y in changed}:
        p = f"{L.RING}/{lv}/{ax}_{ay}.webp"; base = Image.open(p).convert("RGBA")
        for c in changed:
            if (c[0] // k, c[1] // k) == (ax, ay):
                base.paste(Image.open(f"{L.RING}/5/{c[0]}_{c[1]}.webp").convert("RGBA").resize((sub, sub), Image.LANCZOS), ((c[0] % k) * sub, (c[1] % k) * sub))
        base.save(p, quality=85, method=4)
print("tiles updated", len(changed))
