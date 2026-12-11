"""Apply the owner's hand-drawn cut line on the west strip grid (strip_grid_for_outline.png, 1/6 scale of L5,
origin L5 (6144, 1024)). Everything LEFT of the blue line is removed (paper colour); right of it NB3 is kept.
Above/below the drawn stroke the line is extended vertically from its end points.
Usage: python3 scripts/repaint/cut_nb3_by_user_line.py <grid_png>"""
import os, sys
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.normpath(os.path.join(HERE, "..", "..", "_work", "nb"))
D, OX, OY = 6, 6144, 1024
a = np.asarray(Image.open(sys.argv[1]).convert("RGB")).astype(int)
H, W = a.shape[:2]
blue = (a[..., 2] > 230) & (a[..., 0] < 60) & (a[..., 1] < 60)
line_x = np.full(H, np.nan)
for y in range(H):
    xs = np.nonzero(blue[y])[0]
    if len(xs): line_x[y] = np.median(xs)
ys = np.nonzero(~np.isnan(line_x))[0]
line_x = np.interp(np.arange(H), ys, line_x[ys])   # extend end points vertically
keep_s = np.arange(W)[None, :] > line_x[:, None]    # right of the line stays
# to L5 full resolution
keep = np.kron(keep_s, np.ones((D, D), bool))
os.makedirs(os.path.join(NB, "west", "cut_user"), exist_ok=True)
paper = np.array([246, 243, 234], np.uint8)
TX0, TY0 = 12, 2
for l in open(os.path.join(NB, "west", "windows_list.txt")):
    name, x0, y0 = l.split(); x0, y0 = int(x0), int(y0)
    ox, oy = x0 - OX, y0 - OY
    m = keep[oy:oy + 2048, ox:ox + 2048] if ox >= 0 and oy >= 0 else None
    if m is None or m.shape != (2048, 2048):
        print(name, "outside outline"); continue
    nb = np.asarray(Image.open(os.path.join(NB, "out_alt", f"{name}_nb3_west.png")).convert("RGB").resize((2048, 2048)))
    out = np.where(m[..., None], nb, paper).astype(np.uint8)
    Image.fromarray(out).save(os.path.join(NB, "west", "cut_user", f"{name}_user.png"))
    print(name, "kept", round(float(m.mean()), 3))
