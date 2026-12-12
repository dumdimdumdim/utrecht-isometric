#!/usr/bin/env python3
"""Painted tiles inside the NB3 ring windows still carry faded model render ('ghost' underpaint from the
first painted composite): pixels that equal paper + a*(model - paper). Replace those pixels with the NB3
result of the window, keep the tile's alpha. Rebuilds L4..L0.
Usage: python3 scripts/repaint/apply_nb3_v2_ghost.py <W>"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage
W = sys.argv[1]; D = os.path.join(W, "nb3_v2"); DST = "public/tiles_painted_ring"; T = 512
P = set(map(tuple, json.load(open("public/tiles_painted/manifest.json"))["levels"][5]["tiles"]))
paper = np.array([246, 243, 234.])
changed = {}
for w in json.load(open(os.path.join(D, "index.json"))):
    name = w["file"][:-4]
    nb = np.asarray(Image.open(os.path.join(D, os.environ.get("NB_OUT", "out"), f"{name}_nb3.png")).convert("RGB").resize((4 * T, 4 * T), Image.LANCZOS))
    for j in range(4):
        for i in range(4):
            t = (w["tx0"] + i, w["ty0"] + j)
            if t not in P or list(t) in w["tiles"] or t in changed:
                continue
            src = np.asarray(Image.open(f"public/tiles_painted/5/{t[0]}_{t[1]}.webp").convert("RGBA")).copy()
            a = src[..., :3].astype(float)
            m = np.asarray(Image.open(os.path.join(W, "tiles", f"L5_{t[0]}_{t[1]}_color.webp")).convert("RGB")).astype(float)
            d = m - paper
            al = np.clip(((a - paper) * d).sum(-1) / ((d * d).sum(-1) + 1e-6), 0, 1)
            res = np.abs(paper + al[..., None] * d - a).max(-1)
            g = (res < 12) & (al > 0.2) & ((d * d).sum(-1) > 300) & (src[..., 3] > 0)
            g = ndimage.binary_closing(ndimage.binary_opening(g, iterations=2), iterations=4)
            g = ndimage.binary_dilation(g, iterations=2) & (src[..., 3] > 0)
            if g.mean() < 0.01:
                continue
            src[g, :3] = nb[j * T:(j + 1) * T, i * T:(i + 1) * T][g]
            changed[t] = src
for t, a in changed.items():
    Image.fromarray(a, "RGBA").save(f"{DST}/5/{t[0]}_{t[1]}.webp", quality=85, method=4)
for L in range(4, -1, -1):
    k = 2 ** (5 - L); sub = T // k
    for (ax, ay) in {(x // k, y // k) for (x, y) in changed}:
        p = f"{DST}/{L}/{ax}_{ay}.webp"
        base = Image.open(p).convert("RGBA")
        for c in changed:
            if (c[0] // k, c[1] // k) == (ax, ay):
                base.paste(Image.open(f"{DST}/5/{c[0]}_{c[1]}.webp").convert("RGBA").resize((sub, sub), Image.LANCZOS), ((c[0] % k) * sub, (c[1] % k) * sub))
        base.save(p, quality=85, method=4)
print("painted tiles with ghost replaced", len(changed))
