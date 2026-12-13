#!/usr/bin/env python3
"""Index map repaint/pixelmator/index_map.png: the single p-grid (green outlines, labels pNN), kept landmarks (blue)."""
import json, os
from PIL import Image, ImageDraw, ImageFont
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(REPO, "repaint", "pixelmator")
G = json.load(open(os.path.join(OUT, "grid_index.json")))
WIN = json.load(open(os.path.join(REPO, "repaint", "sources", "windows.json")))["windows"]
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
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 18)
except Exception:
    font = ImageFont.load_default()
for w in WIN:
    px, py = (w["x0"] - x0) / S, (w["y0"] - y0) / S
    d.rectangle([px, py, px + 2048 / S, py + 2048 / S], outline=(255, 0, 0, 255), width=2)
    d.text((px + 4, py + 4), w["name"], fill=(255, 0, 0, 255), font=font)
for name, v in G.items():
    px, py = (v["x0"] - x0) / S, (v["y0"] - y0) / S
    d.rectangle([px, py, px + 2048 / S, py + 2048 / S], outline=(0, 130, 0, 255), width=3)
    d.text((px + 6, py + 6), name, fill=(0, 130, 0, 255), font=font)
labels = {"Stadskraan": (19518, 4385), "Winkel van Sinkel": (18600, 8176), "Centraal Museum": (16080, 14313),
          "Nicolaikerk": (15516, 14420), "Sonnenborgh": (19249, 14143), "TivoliVredenburg": (15635, 6335),
          "Lange Nieuwstraat 119A": (16414, 13613)}
for label, (X, Y) in labels.items():
    px, py = (X - x0) / S, (Y - y0) / S
    d.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(0, 0, 255, 255))
    d.text((px + 7, py - 9), label, fill=(0, 0, 255, 255), font=font)
canvas.convert("RGB").save(os.path.join(OUT, "index_map.png"))
print("index", canvas.size, "cells", len(G))
