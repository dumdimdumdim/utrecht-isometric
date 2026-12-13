#!/usr/bin/env python3
"""Keep the old painting for chosen buildings, by building-id mask (no API calls).
KEEP maps a name to building ids from ids_nowin (found with ids_at.py at the building's point).
For each window: final/<n>_final.png gets the old window (<n>_old.png) pasted where the id mask is set, feathered 6 px.
Writes final2/<n>_final.png and final2/contact.jpg."""
import json, os, sys
import numpy as np
from PIL import Image, ImageFilter
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "..", "..", "..", "_work", "centre_sample")
IDS = os.path.join(WORK, "ids_nowin"); SRC = os.path.join(WORK, "final"); DST = os.path.join(WORK, "final2")
os.makedirs(DST, exist_ok=True)
KEEP = {"domtoren": [15141120], "domkerk": [14813952], "oude_hortus_kas": [398592]}
S = 2048
wins = json.load(open(os.path.join(HERE, "..", "..", "..", "repaint", "sources", "windows.json")))["windows"]
keep_ids = {i for ids in KEEP.values() for i in ids}
def id_map(x0, y0):
    out = np.zeros((S, S), np.int64)
    for ty in range(y0 // 512, (y0 + S - 1) // 512 + 1):
        for tx in range(x0 // 512, (x0 + S - 1) // 512 + 1):
            p = os.path.join(IDS, f"L5_{tx}_{ty}_id.png")
            if not os.path.exists(p): continue
            a = np.asarray(Image.open(p).convert("RGB")).astype(np.int64)
            v = a[..., 0] + a[..., 1] * 256 + a[..., 2] * 65536
            ax0, ay0 = tx * 512, ty * 512
            ox0, oy0 = max(ax0, x0), max(ay0, y0); ox1, oy1 = min(ax0 + 512, x0 + S), min(ay0 + 512, y0 + S)
            out[oy0 - y0:oy1 - y0, ox0 - x0:ox1 - x0] = v[oy0 - ay0:oy1 - ay0, ox0 - ax0:ox1 - ax0]
    return out
report = {}
for w in wins:
    n, x0, y0 = w["name"], w["x0"], w["y0"]
    fin = os.path.join(SRC, f"{n}_final.png"); old = os.path.join(WORK, f"{n}_old.png")
    if not (os.path.exists(fin) and os.path.exists(old)):
        print(n, "missing input"); continue
    ids = id_map(x0, y0)
    m = np.isin(ids, list(keep_ids)).astype(np.uint8) * 255
    if not m.any():
        Image.open(fin).convert("RGB").save(os.path.join(DST, f"{n}_final.png")); continue
    mask = Image.fromarray(m, "L").filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(3))
    base = Image.open(fin).convert("RGB")
    oldim = Image.open(old).convert("RGB")
    if oldim.size != (S, S): oldim = oldim.resize((S, S), Image.LANCZOS)
    out = Image.composite(oldim, base, mask)
    out.save(os.path.join(DST, f"{n}_final.png"))
    report[n] = int((m > 0).sum())
    print(n, "kept px:", report[n], flush=True)
print(json.dumps(report))
