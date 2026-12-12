#!/usr/bin/env python3
"""Put owner-edited 4x4 windows (_work/nb/west-outline/outside/edit/eNN_txX_tyY.png, 2048 px RGBA) back into
public/tiles_painted_ring: only windows whose file changed since the cut (mtime newer than index.json) or the ones named.
Alpha of the file is used as is (transparent = removed). Rebuilds L4..L0.
Usage: python3 scripts/repaint/apply_edit_windows.py [e05 e12 ...]"""
import json, os, sys
from PIL import Image
O = "_work/nb/west-outline/outside/edit"; R = "public/tiles_painted_ring"; T = 512
idx = json.load(open(O + "/index.json")); t0 = os.path.getmtime(O + "/index.json"); want = sys.argv[1:]
ch = set()
for w in idx:
    p = f"{O}/{w['file']}"
    if (want and w["file"][:3] not in want) or (not want and os.path.getmtime(p) <= t0 + 1): continue
    im = Image.open(p).convert("RGBA").resize((4 * T, 4 * T), Image.LANCZOS)
    for j in range(4):
        for i in range(4):
            t = (w["tx0"] + i, w["ty0"] + j); tile = im.crop((i * T, j * T, (i + 1) * T, (j + 1) * T))
            if not os.path.exists(f"{R}/5/{t[0]}_{t[1]}.webp") and tile.getextrema()[3][1] == 0: continue
            tile.save(f"{R}/5/{t[0]}_{t[1]}.webp", quality=85, method=4); ch.add(t)
    print("applied", w["file"])
for lv in range(4, -1, -1):
    k = 2 ** (5 - lv); sub = T // k
    for ax, ay in {(x // k, y // k) for x, y in ch}:
        p = f"{R}/{lv}/{ax}_{ay}.webp"; base = Image.open(p).convert("RGBA") if os.path.exists(p) else Image.new("RGBA", (T, T))
        for c in ch:
            if (c[0] // k, c[1] // k) == (ax, ay):
                base.paste(Image.open(f"{R}/5/{c[0]}_{c[1]}.webp").convert("RGBA").resize((sub, sub), Image.LANCZOS), ((c[0] % k) * sub, (c[1] % k) * sub))
        base.save(p, quality=85, method=4)
print("tiles", len(ch))
