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
    ICL = os.path.expanduser("~/projects/utrecht isometric map/blocks")
    # top layer 'prev edit': the overlap strips from ALL earlier blocks that touch this one, each from the owner's saved
    # export (_work/blocks_export/<bNN>_owner.png), placed exactly; later blocks paint over earlier ones
    import numpy as np
    from PIL import Image
    canvas = np.zeros((size, size, 4), np.uint8)
    used = []
    for pn in list(plan.keys()):
        if pn == name: break
        pv = plan[pn]
        prev_png = os.path.join(REPO, "_work", "blocks_export", f"{pn}_owner.png")
        if not os.path.exists(prev_png): continue
        sx0 = max(x0, pv["x0"]); sx1 = min(x0 + size, pv["x0"] + pv["size"])
        sy0 = max(y0, pv["y0"]); sy1 = min(y0 + size, pv["y0"] + pv["size"])
        if sx1 <= sx0 or sy1 <= sy0: continue
        P = np.asarray(Image.open(prev_png).convert("RGBA"))
        part = P[sy0 - pv["y0"]:sy1 - pv["y0"], sx0 - pv["x0"]:sx1 - pv["x0"]]
        canvas[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = part
        used.append(pn)
    if used:
        layers.append(("prev edit", canvas, False))
        print("prev edit from", used)
    M.write_psd(os.path.join(ICL, f"{name}.psd"), layers, new)   # the one and only copy: owner's iCloud folder
    print("wrote", os.path.join(ICL, f"{name}.psd"), x0, y0, size)
if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
