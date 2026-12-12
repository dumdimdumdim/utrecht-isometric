#!/usr/bin/env python3
"""Owner-marked Singel quays (painted as brick quay walls, model has a green slope).
Builds a mask per marked spot, 4x4-tile windows covering them, and NB3 inputs:
 big/<w>_render.png = painted tiles with the masked area replaced by the model colour render
 big/<w>_mask.png   = area to repaint (white)
Usage: python3 scripts/repaint/quay_prep.py <Q dir with marks*.json> [need]   ('need' prints missing colour tiles)"""
import glob, json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage
Q = sys.argv[1]; T = 512; MT = "_work/nb/west-outline/tiles"; P = "public/tiles_painted_ring/5"
pts = np.concatenate([np.array(json.load(open(f))["pts_L5"]) for f in sorted(glob.glob(Q + "/marks*.json"))])
S = 4  # work at 1/4
x0, y0 = (pts.min(0) // T - 1) * T; x1, y1 = (pts.max(0) // T + 2) * T
can = np.zeros(((y1 - y0) // S, (x1 - x0) // S), bool)
q = ((pts - [x0, y0]) // S).astype(int); can[q[:, 1], q[:, 0]] = True
can = ndimage.binary_dilation(can, iterations=6); can = ndimage.binary_fill_holes(can)
can = ndimage.binary_opening(can, iterations=2)
can = ndimage.binary_dilation(can, iterations=3)  # margin around the quay
lab, n = ndimage.label(can); print("spots", n)
wins = []
for l in range(1, n + 1):
    ys, xs = np.nonzero(lab == l)
    tiles = sorted({((x * S + x0) // T, (y * S + y0) // T) for x, y in zip(xs[::5], ys[::5])})
    left = set(tiles)
    while left:
        tx, ty = min(left, key=lambda t: (t[1], t[0]))
        cand = [(a, b) for a in range(tx - 3, tx + 1) for b in range(ty, ty + 1)]
        best = max(cand, key=lambda c: sum(1 for t in left if c[0] <= t[0] < c[0] + 4 and c[1] <= t[1] < c[1] + 4))
        cov = {t for t in left if best[0] <= t[0] < best[0] + 4 and best[1] <= t[1] < best[1] + 4}
        wins.append({"spot": l, "tx0": best[0], "ty0": best[1]}); left -= cov
need = sorted({(w["tx0"] + i, w["ty0"] + j) for w in wins for i in range(4) for j in range(4) if not os.path.exists(f"{MT}/L5_{w['tx0']+i}_{w['ty0']+j}_color.webp")})
if len(sys.argv) > 2:
    json.dump(need, open(Q + "/need.json", "w")); print("need", len(need)); sys.exit()
os.makedirs(Q + "/big", exist_ok=True)
for k, w in enumerate(wins):
    name = f"q{k+1:02d}_tx{w['tx0']}_ty{w['ty0']}"; w["name"] = name
    rend = Image.new("RGB", (4 * T, 4 * T), (240, 236, 226)); mask = np.zeros((4 * T, 4 * T), bool)
    for j in range(4):
        for i in range(4):
            t = (w["tx0"] + i, w["ty0"] + j)
            if os.path.exists(f"{P}/{t[0]}_{t[1]}.webp"):
                im = Image.open(f"{P}/{t[0]}_{t[1]}.webp").convert("RGBA"); bg = Image.new("RGBA", im.size, (240, 236, 226, 255)); bg.alpha_composite(im)
                rend.paste(bg.convert("RGB"), (i * T, j * T))
            gx, gy = t[0] * T - x0, t[1] * T - y0
            sub = (lab[gy // S:(gy + T) // S, gx // S:(gx + T) // S] == w["spot"])
            if sub.shape == (T // S, T // S):
                mask[j * T:(j + 1) * T, i * T:(i + 1) * T] = np.kron(sub, np.ones((S, S), bool))
    r = np.asarray(rend).copy()
    for j in range(4):
        for i in range(4):
            t = (w["tx0"] + i, w["ty0"] + j); m = mask[j * T:(j + 1) * T, i * T:(i + 1) * T]
            if m.any():
                c = np.asarray(Image.open(f"{MT}/L5_{t[0]}_{t[1]}_color.webp").convert("RGB")); blk = r[j * T:(j + 1) * T, i * T:(i + 1) * T]; blk[m] = c[m]
    Image.fromarray(r).save(f"{Q}/big/{name}_render.png"); Image.fromarray((mask * 255).astype(np.uint8)).save(f"{Q}/big/{name}_mask.png")
    Image.fromarray(r).resize((768, 768)).save(f"{Q}/big/{name}_preview.jpg")
json.dump(wins, open(Q + "/index.json", "w"), indent=1); print(len(wins), "windows", [w["name"] for w in wins])
