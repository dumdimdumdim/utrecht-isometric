#!/usr/bin/env python3
"""Full-width strip for Pixelmator (the owner's test). Usage: make_strip.py <name> <x0> <y0> <w> <h>
Layers top to bottom: 'prev edit' (overlap strips of every finished block that touches the strip, from the owner's saved
exports _work/blocks_export/<bNN>_owner.png, placed exactly), 'new' (current map), 'old' (painting before today),
'model' (grey render, hidden). Written to blocks/<name>.psd; the rectangle goes to blocks/strips.json."""
import json, os, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import make_crop as M
REPO = M.REPO; T = 512
BLK = os.path.expanduser("~/projects/utrecht isometric map/blocks")

def crop_rect(folder, x0, y0, w, h):
    out = np.zeros((h, w, 4), np.uint8)
    for ty in range(y0 // T, (y0 + h) // T):
        for tx in range(x0 // T, (x0 + w) // T):
            p = os.path.join(folder, f"{tx}_{ty}.webp")
            if os.path.exists(p):
                out[ty * T - y0: ty * T - y0 + T, tx * T - x0: tx * T - x0 + T] = np.asarray(Image.open(p).convert("RGBA"))
    return out

def main(name, x0, y0, w, h):
    new = crop_rect(os.path.join(REPO, "public", "tiles_painted_ring", "5"), x0, y0, w, h)
    old = crop_rect(os.path.join(REPO, "_work", "ring_old", "public", "tiles_painted_ring", "5"), x0, y0, w, h)
    layers = [("old", old, False), ("new", new, False)]
    md = os.path.join(REPO, "public", "tiles", "5")
    if os.path.isdir(md):
        layers.insert(0, ("model", crop_rect(md, x0, y0, w, h), True))
    blocks = json.load(open(os.path.join(REPO, "repaint", "pixelmator", "blocks", "blocks.json")))
    sp = os.path.join(REPO, "repaint", "pixelmator", "blocks", "strips.json")
    if os.path.exists(sp):
        for k, v in json.load(open(sp)).items():
            blocks[k] = {"x0": v["x0"], "y0": v["y0"], "size": None, "w": v["w"], "h": v["h"]}
    canvas = np.zeros((h, w, 4), np.uint8); used = []
    for bn, v in blocks.items():
        png = os.path.join(REPO, "_work", "blocks_export", f"{bn}_owner.png")
        if not os.path.exists(png): continue
        bx0, by0 = v["x0"], v["y0"]; bw = v.get("w") or v["size"]; bh = v.get("h") or v["size"]
        sx0 = max(x0, bx0); sx1 = min(x0 + w, bx0 + bw); sy0 = max(y0, by0); sy1 = min(y0 + h, by0 + bh)
        if sx1 <= sx0 or sy1 <= sy0: continue
        P = np.asarray(Image.open(png).convert("RGBA"))
        canvas[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = P[sy0 - by0:sy1 - by0, sx0 - bx0:sx1 - bx0]
        used.append(bn)
    if used:
        layers.append(("prev edit", canvas, False))
    print("prev edit from", used)
    os.makedirs(BLK, exist_ok=True)
    M.write_psd(os.path.join(BLK, f"{name}.psd"), layers, new)
    sp = os.path.join(REPO, "repaint", "pixelmator", "blocks", "strips.json")
    s = json.load(open(sp)) if os.path.exists(sp) else {}
    s[name] = {"x0": x0, "y0": y0, "w": w, "h": h}
    json.dump(s, open(sp, "w"), indent=1)
    print("wrote", os.path.join(BLK, f"{name}.psd"), x0, y0, w, h, "MB", round(os.path.getsize(os.path.join(BLK, f"{name}.psd")) / 1e6))

if __name__ == "__main__":
    if len(sys.argv) != 6: sys.exit(__doc__)
    main(sys.argv[1], *map(int, sys.argv[2:6]))
