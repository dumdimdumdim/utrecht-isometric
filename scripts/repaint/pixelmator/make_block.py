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
    M.write_psd(os.path.join(REPO, "repaint", "pixelmator", "blocks", f"{name}.psd"), layers, new)
    print("wrote", name, x0, y0, size)
if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
