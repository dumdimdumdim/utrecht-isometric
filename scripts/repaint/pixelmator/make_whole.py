#!/usr/bin/env python3
"""Assemble the live painted map (public/tiles_painted_ring/5, level 5) into ONE RGBA PNG for Pixelmator Pro.

Outputs (in _work/pixelmator_whole/, not in git):
- whole_ref.png      the reference: read-only, write-back diffs exports against it. Never edit or overwrite it.
- whole_ref.json     origin tile (x0, y0), tile size, canvas size. Tile (tx, ty) sits at ((tx-x0)*512, (ty-y0)*512).
- whole_overview.jpg 1/4 size preview on white, for a quick look.

Usage: python3 scripts/repaint/pixelmator/make_whole.py
"""
import glob, json, os
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None  # the whole map is ~299 Mpx, our own files
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
T = 512
RING5 = os.path.join(REPO, "public", "tiles_painted_ring", "5")
OUT = os.path.join(REPO, "_work", "pixelmator_whole")


def main():
    os.makedirs(OUT, exist_ok=True)
    tiles = {}
    for f in glob.glob(os.path.join(RING5, "*.webp")):
        a, b = os.path.basename(f)[:-5].split("_")
        tiles[(int(a), int(b))] = f
    x0 = min(k[0] for k in tiles)
    y0 = min(k[1] for k in tiles)
    x1 = max(k[0] for k in tiles) + 1
    y1 = max(k[1] for k in tiles) + 1
    W, H = (x1 - x0) * T, (y1 - y0) * T
    canvas = np.zeros((H, W, 4), np.uint8)  # transparent where no tile exists
    for (tx, ty), f in tiles.items():
        im = np.asarray(Image.open(f).convert("RGBA"))
        canvas[(ty - y0) * T:(ty - y0 + 1) * T, (tx - x0) * T:(tx - x0 + 1) * T] = im
    ref = os.path.join(OUT, "whole_ref.png")
    Image.fromarray(canvas, "RGBA").save(ref, compress_level=6)
    os.chmod(ref, 0o444)
    meta = {"x0": x0, "y0": y0, "tile": T, "w": W, "h": H, "tiles": len(tiles)}
    json.dump(meta, open(os.path.join(OUT, "whole_ref.json"), "w"), indent=1)
    ov = Image.fromarray(canvas, "RGBA")
    bg = Image.new("RGBA", ov.size, (255, 255, 255, 255))
    bg.alpha_composite(ov)
    bg.convert("RGB").resize((W // 4, H // 4), Image.LANCZOS).save(
        os.path.join(OUT, "whole_overview.jpg"), quality=88)
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
