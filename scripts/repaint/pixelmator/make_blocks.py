#!/usr/bin/env python3
"""Block plan for the owner's 3x3 work: blocks are 6144 px (3x3 cells of 2048), origins on the 512 tile grid,
stride 4096 px (one cell overlap). Row by row from the NW corner; blocks with no painted pixel are skipped.
Writes repaint/pixelmator/blocks/blocks.json (name -> x0, y0, size, order) and blocks/plan.png (order + rectangles)."""
import glob, json, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
B = os.path.join(REPO, "repaint", "pixelmator", "blocks")
T, SZ, STRIDE = 512, 8192, 6144   # 4x4 cells (8192 px), stride 3 cells (one cell overlap)
DONE = {"b01": (9728, 1536, 6144)}   # written back already (3x3 block), kept in the plan as done
R5 = os.path.join(REPO, "public", "tiles_painted_ring", "5")
tiles = {}
for p in glob.glob(R5 + "/*.webp"):
    tx, ty = map(int, os.path.basename(p)[:-5].split("_"))
    tiles[(tx, ty)] = p
tx0 = min(t[0] for t in tiles); ty0 = min(t[1] for t in tiles)
tx1 = max(t[0] for t in tiles); ty1 = max(t[1] for t in tiles)
X0, Y0 = tx0 * T, ty0 * T
def has_paint(x, y):
    for tx in range(x // T, (x + SZ) // T):
        for ty in range(y // T, (y + SZ) // T):
            p = tiles.get((tx, ty))
            if p and np.asarray(__import__("PIL.Image", fromlist=["x"]).open(p).convert("RGBA"))[..., 3].max() > 0:
                return True
    return False
plan = {k: {"x0": v[0], "y0": v[1], "size": v[2]} for k, v in DONE.items()}; n = 0
for j, y in enumerate(range(Y0, ty1 * T + T, STRIDE)):
    for i, x in enumerate(range(X0, tx1 * T + T, STRIDE)):
        if not has_paint(x, y): continue
        if any(x >= dx and y >= dy and x + SZ <= dx + ds and y + SZ <= dy + ds for dx, dy, ds in DONE.values()):
            continue
        n += 1
        plan[f"b{n+1:02d}"] = {"x0": x, "y0": y, "size": SZ, "row": j, "col": i}
json.dump(plan, open(os.path.join(B, "blocks.json"), "w"), indent=1)
S = 32
W = (tx1 + 1 - tx0) * T // S; H = (ty1 + 1 - ty0) * T // S
img = Image.new("RGB", (W + 40, H + 40), (255, 255, 255))
d = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 16)
except Exception:
    font = ImageFont.load_default()
for name, v in plan.items():
    x = (v["x0"] - X0) / S + 20; y = (v["y0"] - Y0) / S + 20
    d.rectangle([x, y, x + SZ / S, y + SZ / S], outline=(200, 0, 0), width=2)
    d.text((x + 6, y + 6), name, fill=(200, 0, 0), font=font)
img.save(os.path.join(B, "plan.png"))
print("new blocks", n, "order", list(plan.keys())[:8], "...")
