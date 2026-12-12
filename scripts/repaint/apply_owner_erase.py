#!/usr/bin/env python3
"""Owner erased parts in nb3_v2/edited/<w>.png; tiles not in the window's ring list (old painted tiles) ignored that.
Where the original window (alpha/<w>.png) had content and the edited one is transparent, make the ring tile transparent.
Rebuilds L4..L0. Usage: python3 scripts/repaint/apply_owner_erase.py <W>"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage
W = sys.argv[1]; D = os.path.join(W, "nb3_v2"); DST = "public/tiles_painted_ring"; T = 512
changed = {}
for w in json.load(open(os.path.join(D, "index.json"))):
    f = w["file"]
    orig = np.asarray(Image.open(os.path.join(D, "alpha", f)).convert("RGBA").resize((4*T, 4*T), Image.NEAREST))[..., 3]
    ed = np.asarray(Image.open(os.path.join(D, "edited", f)).convert("RGBA").resize((4*T, 4*T), Image.NEAREST))[..., 3]
    er = (orig > 0) & (ed == 0)
    er = ndimage.binary_opening(er, iterations=2)
    if er.sum() < 500: continue
    for j in range(4):
        for i in range(4):
            t = (w["tx0"] + i, w["ty0"] + j); m = er[j*T:(j+1)*T, i*T:(i+1)*T]
            p = f"{DST}/5/{t[0]}_{t[1]}.webp"
            if m.sum() < 50 or not os.path.exists(p): continue
            a = changed.get(t)
            if a is None: a = np.asarray(Image.open(p).convert("RGBA")).copy()
            n = int((a[..., 3][m] > 0).sum())
            if n: a[m, 3] = 0; changed[t] = a; print(f, t, n)
for t, a in changed.items():
    Image.fromarray(a, "RGBA").save(f"{DST}/5/{t[0]}_{t[1]}.webp", quality=85, method=4)
for L in range(4, -1, -1):
    k = 2 ** (5 - L); sub = T // k
    for (ax, ay) in {(x // k, y // k) for (x, y) in changed}:
        p = f"{DST}/{L}/{ax}_{ay}.webp"; base = Image.open(p).convert("RGBA")
        for c in changed:
            if (c[0] // k, c[1] // k) == (ax, ay):
                base.paste(Image.open(f"{DST}/5/{c[0]}_{c[1]}.webp").convert("RGBA").resize((sub, sub), Image.LANCZOS), ((c[0] % k) * sub, (c[1] % k) * sub))
        base.save(p, quality=85, method=4)
print("tiles erased", len(changed))
