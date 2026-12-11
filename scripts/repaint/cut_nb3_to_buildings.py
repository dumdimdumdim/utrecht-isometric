"""Cut a Nano Banana 3 window output along building silhouettes (id mask from the 3D model).
Inside the building mask (dilated by DIL px) the NB3 pixels are kept; everywhere else the clean render is used,
so NB3 cannot paint water, bridges or roads on railways/paving.
Usage: python3 scripts/repaint/cut_nb3_to_buildings.py w01 9560 5248 [DIL]
Reads _work/nb/west/tiles (colour, id) and _work/nb/out_alt/<w>_nb3_west.png; writes _work/nb/west/cut/<w>_cut.png."""
import os, sys
import numpy as np
from PIL import Image, ImageFilter
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.normpath(os.path.join(HERE, "..", "..", "_work", "nb"))
TILES = os.path.join(NB, "west", "tiles")
TS, S = 512, 2048
name, x0, y0 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
DIL = int(sys.argv[4]) if len(sys.argv) > 4 else 3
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
mask = Image.fromarray((idm * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * DIL + 1))
mask = np.asarray(mask) > 127
clean = np.asarray(Image.open(os.path.join(NB, "big", f"{name}_render.png")).convert("RGB"))
nb = np.asarray(Image.open(os.path.join(NB, "out_alt", f"{name}_nb3_west.png")).convert("RGB").resize((S, S)))
out = np.where(mask[..., None], nb, clean).astype(np.uint8)
os.makedirs(os.path.join(NB, "west", "cut"), exist_ok=True)
Image.fromarray(out).save(os.path.join(NB, "west", "cut", f"{name}_cut.png"))
print(f"{name}: building px {mask.mean():.3f}; wrote west/cut/{name}_cut.png")
