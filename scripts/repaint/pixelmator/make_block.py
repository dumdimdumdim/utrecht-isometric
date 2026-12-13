#!/usr/bin/env python3
"""Block PSD bNN (6144 px square, from blocks/blocks.json). Layers top to bottom: 'new' = current map
(public/tiles_painted_ring/5), 'old' = painting before today (_work/ring_old), 'model' = grey render (public/tiles/5), hidden.
Usage: make_block.py <bNN>  -> repaint/pixelmator/blocks/<bNN>.psd"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import make_crop as M
REPO = M.REPO
def main(name):
    plan = json.load(open(os.path.join(M.REPO, "repaint", "pixelmator", "blocks", "blocks.json")))
    v = plan[name]; x0, y0, size = v["x0"], v["y0"], v["size"]
    new = M.tiles_crop(os.path.join(REPO, "public", "tiles_painted_ring", "5"), x0, y0, size)
    old = M.tiles_crop(os.path.join(REPO, "_work", "ring_old", "public", "tiles_painted_ring", "5"), x0, y0, size)
    layers = [("old", old, False), ("new", new, False)]
    md = os.path.join(REPO, "public", "tiles", "5")
    if os.path.isdir(md):
        layers.insert(0, ("model", M.tiles_crop(md, x0, y0, size), True))
    ICL = os.path.expanduser("~/Library/Mobile Documents/com~apple~CloudDocs/work/Tending")
    # top layer 'prev edit': the overlap strip from the previous block as the owner saved it (its export), in place
    keys = list(plan.keys())
    if name in keys and keys.index(name) > 0:
        pn = keys[keys.index(name) - 1]
        pv = plan[pn]
        prev_png = os.path.join(REPO, "_work", "blocks_export", f"{pn}_owner.png")
        if os.path.exists(prev_png):
            from PIL import Image
            import numpy as np
            P = np.asarray(Image.open(prev_png).convert("RGBA"))
            sx0 = max(x0, pv["x0"]); sx1 = min(x0 + size, pv["x0"] + pv["size"])
            sy0 = max(y0, pv["y0"]); sy1 = min(y0 + size, pv["y0"] + pv["size"])
            canvas = np.zeros((size, size, 4), np.uint8)
            if sx1 > sx0 and sy1 > sy0:
                canvas[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = P[sy0 - pv["y0"]:sy1 - pv["y0"], sx0 - pv["x0"]:sx1 - pv["x0"]]
            layers.append(("prev edit", canvas, False))
            print("prev edit strip from", pn, "x", sx0, sx1, "y", sy0, sy1)
    M.write_psd(os.path.join(ICL, f"{name}.psd"), layers, new)   # the one and only copy: owner's iCloud folder
    print("wrote", os.path.join(ICL, f"{name}.psd"), x0, y0, size)
if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
