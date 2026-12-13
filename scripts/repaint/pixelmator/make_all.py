#!/usr/bin/env python3
"""Layered PSD for every centre window (old below, new on top) and an index map with window outlines and names.
Writes repaint/pixelmator/<window>.psd and repaint/pixelmator/index_map.png. Inputs: _work/centre_sample/<n>_old.png
(previous painting) and _work/centre_sample/raw/<n>_final.png (new NB3 window, whole, no masks)."""
import json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(REPO, "repaint", "pixelmator")
os.makedirs(OUT, exist_ok=True)
W = json.load(open(os.path.join(REPO, "repaint", "sources", "windows.json")))["windows"]
for w in W:
    n = w["name"]
    old = os.path.join(REPO, "_work", "centre_sample", f"{n}_old.png")
    new = os.path.join(REPO, "_work", "centre_sample", "raw", f"{n}_final.png")
    dst = os.path.join(OUT, f"{n}.psd")
    if os.path.exists(dst): continue
    subprocess.run([sys.executable, os.path.join(HERE, "make_layers_psd.py"), n, old, new, dst], check=True)
# index map: painted ring level 4 (1/8 of L5 px), window outlines and names
D = os.path.join(REPO, "public", "tiles_painted_ring", "4")
ts = [tuple(map(int, f[:-5].split("_"))) for f in os.listdir(D) if f.endswith(".webp")]
x0 = min(t[0] for t in ts) * 1024; y0 = min(t[1] for t in ts) * 1024
X1 = max(t[0] for t in ts) * 1024 + 1024; Y1 = max(t[1] for t in ts) * 1024 + 1024
S = 8
canvas = Image.new("RGBA", ((X1 - x0) // S, (Y1 - y0) // S), (255, 255, 255, 255))
for t in ts:
    im = Image.open(os.path.join(D, f"{t[0]}_{t[1]}.webp")).convert("RGBA").resize((128, 128))
    canvas.alpha_composite(im, (((t[0] * 1024) - x0) // S, ((t[1] * 1024) - y0) // S))
d = ImageDraw.Draw(canvas)
try:
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 16)
except Exception:
    font = ImageFont.load_default()
for w in W:
    x, y = (w["x0"] - x0) / S, (w["y0"] - y0) / S
    d.rectangle([x, y, x + 2048 / S, y + 2048 / S], outline=(255, 0, 0, 255), width=2)
    d.text((x + 4, y + 4), w["name"], fill=(255, 0, 0, 255), font=font)
kept = json.load(open(os.path.join(REPO, "_work", "kept_ids.json")))
labels = {"stadskraan": "Stadskraan", "winkel_van_sinkel": "Winkel van Sinkel", "centraal_museum": "Centraal Museum",
          "nicolaikerk": "Nicolaikerk", "sonnenborgh": "Sonnenborgh", "tivoli": "TivoliVredenburg",
          "lange_nieuwstraat119a": "Lange Nieuwstraat 119A"}
for k, v in kept.items():
    if k in labels:
        X, Y = v["l5"]
        px, py = (X - x0) / S, (Y - y0) / S
        d.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(0, 0, 255, 255))
        d.text((px + 6, py - 8), labels[k], fill=(0, 0, 255, 255), font=font)
canvas.convert("RGB").save(os.path.join(OUT, "index_map.png"))
print("done", len(W), "windows; index", canvas.size)
