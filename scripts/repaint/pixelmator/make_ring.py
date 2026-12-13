#!/usr/bin/env python3
"""Outskirts ring as layered PSDs, same 2048 px grid as the centre windows, extended over the whole ring.
Names r00, r01, ... (only windows that contain ring pixels). Layer 'new' = current ring tiles (public/tiles_painted_ring/5),
layer 'old' = ring backup (_work/ring_backup/tiles_painted_ring_20261213_141547.tar, extracted to _work/ring_old).
Writes repaint/pixelmator/rNN.psd, rings_index.json (name -> x0,y0), and the crops under _work/ring_psd/."""
import glob, json, os, subprocess, sys
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(REPO, "repaint", "pixelmator"); WORK = os.path.join(REPO, "_work", "ring_psd")
os.makedirs(WORK, exist_ok=True)
T, S = 512, 2048
NEW = os.path.join(REPO, "public", "tiles_painted_ring", "5")
OLD = os.path.join(REPO, "_work", "ring_old", "public", "tiles_painted_ring", "5")
tiles = [tuple(map(int, os.path.basename(p)[:-5].split("_"))) for p in glob.glob(NEW + "/*.webp")]
tx0 = min(t[0] for t in tiles); tx1 = max(t[0] for t in tiles)
ty0 = min(t[1] for t in tiles); ty1 = max(t[1] for t in tiles)
X0 = tx0 * T; Y0 = ty0 * T
def crop(folder, x, y):
    out = np.zeros((S, S, 4), np.uint8)
    for tx in range((x) // T, (x + S - 1) // T + 1):
        for ty in range((y) // T, (y + S - 1) // T + 1):
            p = os.path.join(folder, f"{tx}_{ty}.webp")
            if not os.path.exists(p): continue
            im = np.asarray(Image.open(p).convert("RGBA"))
            ax, ay = tx * T, ty * T
            ox0, oy0 = max(ax, x), max(ay, y); ox1, oy1 = min(ax + T, x + S), min(ay + T, y + S)
            out[oy0 - y:oy1 - y, ox0 - x:ox1 - x] = im[oy0 - ay:oy1 - ay, ox0 - ax:ox1 - ax]
    return out
index = {}
k = 0
for gy in range(Y0, ty1 * T + T, S):
    for gx in range(X0, tx1 * T + T, S):
        new = crop(NEW, gx, gy)
        if (new[..., 3] > 0).sum() < 20000:   # no ring content here
            continue
        old = crop(OLD, gx, gy)
        name = f"r{k:02d}"; k += 1
        pn = os.path.join(WORK, f"{name}_new.png"); po = os.path.join(WORK, f"{name}_old.png")
        Image.fromarray(new, "RGBA").save(pn); Image.fromarray(old, "RGBA").save(po)
        subprocess.run([sys.executable, os.path.join(HERE, "make_layers_psd.py"), name, po, pn,
                        os.path.join(OUT, f"{name}.psd")], check=True)
        index[name] = {"x0": gx, "y0": gy}
        print(name, gx, gy, flush=True)
json.dump(index, open(os.path.join(OUT, "rings_index.json"), "w"), indent=1)
print("ring windows", len(index))
