#!/usr/bin/env python3
"""Cut the ring sheet along the owner's street line (keep the centre side, east of the line).

Line: Vaartsestraat - Arthur van Schendelstraat - Herman Gorterstraat - Laan van Puntenburg -
Moreelsehoek - Smakkelaarshoek (NWB road centrelines, PDOK, projected to sheet px).
Rule per sheet row y: cut x = westernmost street point in that row (streets stay), median-smoothed
so short side stubs do not notch the edge. Above the line's top the top x continues straight up;
below the E-W part of Vaartsestraat the cut follows the east end of that street straight down.
Everything west of the cut x becomes transparent.

Usage: python3 scripts/repaint/cut_ring_by_streets.py <cut_lines_px.json> <sheet_rgba.png> <out.png>
"""
import json, sys
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
lines_f, sheet_f, out_f = sys.argv[1:4]
lines = json.load(open(lines_f))
sheet = Image.open(sheet_f).convert("RGBA")
Wd, Ht = sheet.size

# dense samples along every segment
pts = []
for _, p in lines:
    for (x0, y0), (x1, y1) in zip(p, p[1:]):
        n = max(2, int(max(abs(x1 - x0), abs(y1 - y0)) / 2))
        for i in range(n + 1):
            t = i / n
            pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
pts = np.array(pts)

# Vaartsestraat E-W part: the south end of the line
vs = [p for n, p in lines if n == "Vaartsestraat"]
ew = max(vs, key=lambda p: abs(p[-1][0] - p[0][0]) - abs(p[-1][1] - p[0][1]))
ew_pts = [q for p in vs for q in p if abs(q[1] - np.mean([e[1] for e in ew])) < 40]
y_south = max(q[1] for q in ew_pts)
x_south = max(q[0] for q in ew_pts)

ys = np.arange(Ht)
xcut = np.full(Ht, np.nan)
keep_pts = pts[pts[:, 1] <= y_south]
for y in range(int(keep_pts[:, 1].min()), int(y_south) + 1):
    sel = keep_pts[np.abs(keep_pts[:, 1] - y) < 3]
    if len(sel):
        xcut[y] = sel[:, 0].min()
# fill gaps between streets
ok = ~np.isnan(xcut)
xcut = np.interp(ys, ys[ok], xcut[ok])  # also extends the top x upward
# median smoothing over +-200 px removes side stubs
k = 200
sm = xcut.copy()
lo, hi = int(keep_pts[:, 1].min()), int(y_south)
for y in range(lo, hi + 1):
    sm[y] = np.median(xcut[max(lo, y - k):min(hi, y + k) + 1])
sm[:lo] = sm[lo]
sm[hi + 1:] = x_south
a = np.asarray(sheet).copy()
xx = np.arange(Wd)[None, :]
cut = xx < sm[:, None]
a[cut, 3] = 0
Image.fromarray(a, "RGBA").save(out_f)
print("cut", round(cut.mean() * 100, 1), "% of sheet px; top y", lo, "south y", round(y_south), "x_south", round(x_south))
json.dump({"xcut": [round(float(v), 1) for v in sm]}, open(out_f.replace(".png", "_xcut.json"), "w"))
