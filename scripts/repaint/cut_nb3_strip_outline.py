"""Variant B with ONE outline for the whole western strip (not per window): the building mask of all west id tiles
is closed heavily at 1/4 scale (fills gaps between sparse houses, keeps the outer edge at the last houses),
then each window is cut with that shared mask, so sparse windows no longer break into islands.
Usage: python3 scripts/repaint/cut_nb3_strip_outline.py   (writes _work/nb/west/strip_mask.png and cut_strip/<w>_strip.png)"""
import json, os
import numpy as np
from PIL import Image
from scipy import ndimage
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.normpath(os.path.join(HERE, "..", "..", "_work", "nb"))
TILES = os.path.join(NB, "west", "tiles")
TS, F = 512, 4                      # tile px, downscale factor for the outline
TX0, TX1, TY0, TY1 = 12, 23, 2, 34  # west tile range
W, H = (TX1 - TX0 + 1) * TS, (TY1 - TY0 + 1) * TS
small = np.zeros((H // F, W // F), bool)
for ty in range(TY0, TY1 + 1):
    for tx in range(TX0, TX1 + 1):
        p = os.path.join(TILES, f"L5_{tx}_{ty}_id.png")
        if not os.path.exists(p):
            continue
        v = np.asarray(Image.open(p).convert("RGB")).astype(np.int64)
        m = (v[..., 0] * 65536 + v[..., 1] * 256 + v[..., 2]) > 0
        ox, oy = (tx - TX0) * TS // F, (ty - TY0) * TS // F
        small[oy:oy + TS // F, ox:ox + TS // F] = m.reshape(TS // F, F, TS // F, F).mean((1, 3)) > 0.05
R = int(os.environ.get("CLOSE_SMALL", "60"))  # closing radius in 1/4-scale px (60 = 240 L5 px)
st = ndimage.generate_binary_structure(2, 1)
mask_s = ndimage.binary_dilation(small, structure=st, iterations=R)
mask_s = ndimage.binary_erosion(mask_s, structure=st, iterations=R)
mask_s = ndimage.binary_fill_holes(mask_s)
mask_full = np.kron(mask_s, np.ones((F, F), bool))
Image.fromarray((mask_full * 255).astype(np.uint8)).resize((W // 4, H // 4)).save(os.path.join(NB, "west", "strip_mask.png"))
meta = {"TX0": TX0, "TY0": TY0, "TS": TS}
os.makedirs(os.path.join(NB, "west", "cut_strip"), exist_ok=True)
for name, x0, y0 in [l.split() for l in open(os.path.join(NB, "west", "windows_list.txt"))]:
    x0, y0 = int(x0), int(y0)
    ox, oy = x0 - TX0 * TS, y0 - TY0 * TS
    m = mask_full[oy:oy + 2048, ox:ox + 2048]
    clean = np.asarray(Image.open(os.path.join(NB, "big", f"{name}_render.png")).convert("RGB"))
    nb = np.asarray(Image.open(os.path.join(NB, "out_alt", f"{name}_nb3_west.png")).convert("RGB").resize((2048, 2048)))
    out = np.where(m[..., None], nb, np.array([246, 243, 234], np.uint8)).astype(np.uint8)
    Image.fromarray(out).save(os.path.join(NB, "west", "cut_strip", f"{name}_strip.png"))
    print(name, "inside", round(float(m.mean()), 3))
