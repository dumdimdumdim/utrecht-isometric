#!/usr/bin/env python3
"""Step after the full run (no API calls): re-make each window's kept composite with the owner's landmark polygons
(old painting pasted back inside the polygon, feathered) and a contact sheet for review.
Polygons: _work/nb/landmarks/masks.json (L5 px). Outputs: _work/centre_sample/final/<window>_final.png and contact.jpg."""
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run_centre_sample as R
Image.MAX_IMAGE_PIXELS = None
KEPT_NOW = ["stadsschouwburg", "bibliotheek_neude11", "jacobikerk"]   # polygons we have; others need ids first
TAG = "_nowin_wl_m256"; m = 256; S = R.S
FIN = os.path.join(R.OUT, "final"); os.makedirs(FIN, exist_ok=True)

def mask_for(n):
    x0, y0 = R.WIN[n]["x0"], R.WIN[n]["y0"]; mk = Image.new("L", (S, S), 0); d = ImageDraw.Draw(mk); hit = []
    for k in KEPT_NOW:
        poly = [(x - x0, y - y0) for x, y in R.MASKS[k]]
        xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
        if max(xs) < 0 or min(xs) > S or max(ys) < 0 or min(ys) > S: continue
        d.polygon(poly, fill=255); hit.append(k)
    return mk.filter(ImageFilter.GaussianBlur(R.FEATHER)), hit

names = [f"c{i:02d}" for i in range(41)]
thumbs = []
for n in names:
    old = Image.open(os.path.join(R.OUT, f"{n}_old.png")).convert("RGB")
    nb3 = Image.open(os.path.join(R.OUT, f"{n}{TAG}_nb3.png")).convert("RGB")
    full = nb3.resize((S + 2 * m, S + 2 * m), Image.LANCZOS).crop((m, m, m + S, m + S))
    km, hit = mask_for(n)
    final = Image.composite(old, full, km) if hit else full
    final.save(os.path.join(FIN, f"{n}_final.png"))
    thumbs.append((n, final.resize((256, 256), Image.LANCZOS), hit))
    print(n, "kept:", hit, flush=True)
cols = 7; rows = (len(thumbs) + cols - 1) // cols
sheet = Image.new("RGB", (cols * 262, rows * 286), (255, 255, 255))
from PIL import ImageFont
for i, (n, th, hit) in enumerate(thumbs):
    x, y = (i % cols) * 262, (i // cols) * 286
    sheet.paste(th, (x + 3, y + 26))
    ImageDraw.Draw(sheet).text((x + 3, y + 6), n + (" *" if hit else ""), fill=(0, 0, 0))
sheet.save(os.path.join(FIN, "contact.jpg"), quality=88)
print("contact sheet:", os.path.join(FIN, "contact.jpg"))
