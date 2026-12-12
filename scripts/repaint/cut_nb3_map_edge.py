"""Variant B of the building cut: keep the full NB3 painting and cut only the outer edge of the map along the
last row of buildings. Map area = building mask closed (dilate then erode, big radius) with holes filled, so
streets/greenery inside the built area stay; the railway strip outside the last houses falls outside the map.
Usage: python3 scripts/repaint/cut_nb3_map_edge.py w09 9560 12928 [CLOSE_PX]
Writes _work/nb/west/cut_b/<w>_edge.png (paper colour outside the map area)."""
import os, sys
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.normpath(os.path.join(HERE, "..", "..", "_work", "nb"))
TILES = os.path.join(NB, "west", "tiles")
TS, S = 512, 2048
name, x0, y0 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
CLOSE = int(sys.argv[4]) if len(sys.argv) > 4 else 40
tx0, ty0, tx1, ty1 = x0 // TS, y0 // TS, (x0 + S - 1) // TS, (y0 + S - 1) // TS
idm = np.zeros((S, S), bool)
for ty in range(ty0, ty1 + 1):
    for tx in range(tx0, tx1 + 1):
        p = os.path.join(TILES, f"L5_{tx}_{ty}_id.png")
        if not os.path.exists(p):
            continue
        v = np.asarray(Image.open(p).convert("RGB")).astype(np.int64)
        v = v[..., 0] * 65536 + v[..., 1] * 256 + v[..., 2]
        ax0, ay0 = tx * TS, ty * TS
        sx0, sy0 = max(x0, ax0), max(y0, ay0); sx1, sy1 = min(x0 + S, ax0 + TS), min(y0 + S, ay0 + TS)
        idm[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = (v[sy0 - ay0:sy1 - ay0, sx0 - ax0:sx1 - ax0] > 0)
b = ndimage.binary_closing(idm, structure=np.ones((3, 3)), iterations=CLOSE // 2)
b = ndimage.binary_fill_holes(b)
b = ndimage.binary_opening(b, iterations=2)
nb = np.asarray(Image.open(os.path.join(NB, "out_alt", f"{name}_nb3_west.png")).convert("RGB").resize((S, S)))
paper = np.array([246, 243, 234], np.uint8)
out = np.where(b[..., None], nb, paper).astype(np.uint8)
os.makedirs(os.path.join(NB, "west", "cut_b"), exist_ok=True)
Image.fromarray(out).save(os.path.join(NB, "west", "cut_b", f"{name}_edge.png"))
print(f"{name}: map area {b.mean():.3f} of window; wrote west/cut_b/{name}_edge.png")
