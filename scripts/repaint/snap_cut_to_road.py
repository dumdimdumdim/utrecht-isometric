"""Snap the owner's hand-drawn cut line to the nearest road edge on its west side (dark thin road line),
then keep NB3 right of the snapped line. Works on the 1/6-scale grid image (origin L5 (6144,1024)).
Usage: python3 scripts/repaint/snap_cut_to_road.py <grid_png> [max_search_px]"""
import os, sys
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.normpath(os.path.join(HERE, "..", "..", "_work", "nb"))
D, OX, OY = 6, 6144, 1024
a = np.asarray(Image.open(sys.argv[1]).convert("RGB")).astype(int)
H, W = a.shape[:2]
MAXS = int(sys.argv[2]) if len(sys.argv) > 2 else 160
blue = (a[..., 2] > 230) & (a[..., 0] < 60) & (a[..., 1] < 60)
lx = np.full(H, np.nan)
for y in range(H):
    xs = np.nonzero(blue[y])[0]
    if len(xs): lx[y] = np.median(xs)
ys = np.nonzero(~np.isnan(lx))[0]
lx = np.interp(np.arange(H), ys, lx[ys])
lum = a.mean(2)
dark = lum < 120
snap = lx.copy()
for y in range(H):
    x0 = int(lx[y])
    lo = max(0, x0 - MAXS)
    seg = dark[y, lo:x0]
    idx = np.nonzero(seg)[0]
    if len(idx): snap[y] = lo + idx[-1]     # nearest dark (road) pixel to the west of the line
snap = ndimage.median_filter(snap, size=41)  # smooth jitter from buildings and trees
keep_s = np.arange(W)[None, :] >= snap[:, None]
keep = np.kron(keep_s, np.ones((D, D), bool))
os.makedirs(os.path.join(NB, "west", "cut_road"), exist_ok=True)
paper = np.array([246, 243, 234], np.uint8)
for l in open(os.path.join(NB, "west", "windows_list.txt")):
    name, x0, y0 = l.split(); x0, y0 = int(x0), int(y0)
    ox, oy = x0 - OX, y0 - OY
    if ox < 0 or oy < 0:
        print(name, "outside outline"); continue
    m = keep[oy:oy + 2048, ox:ox + 2048]
    nb = np.asarray(Image.open(os.path.join(NB, "out_alt", f"{name}_nb3_west.png")).convert("RGB").resize((2048, 2048)))
    out = np.where(m[..., None], nb, paper).astype(np.uint8)
    Image.fromarray(out).save(os.path.join(NB, "west", "cut_road", f"{name}_road.png"))
    print(name, "kept", round(float(m.mean()), 3))
# preview of the snapped line over the grid
pv = a.copy().astype(np.uint8)
pv[keep_s == False] = (pv[keep_s == False] * 0.3 + np.array([200, 200, 200]) * 0.7).astype(np.uint8)
Image.fromarray(pv).save(os.path.join(NB, "west", "road_cut_preview.jpg"), quality=85)
print("kept frac", round(float(keep_s.mean()), 3))
