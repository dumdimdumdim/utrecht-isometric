#!/usr/bin/env python3
"""Redraw repaint/pixelmator/index_map.png with the centre windows (red) and the ring windows (green, names rNN)."""
import json, os
from PIL import Image, ImageDraw, ImageFont
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(REPO, "repaint", "pixelmator")
W = json.load(open(os.path.join(REPO, "repaint", "sources", "windows.json")))["windows"]
R = json.load(open(os.path.join(OUT, "rings_index.json")))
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
def box(name, x, y, color):
    px, py = (x - x0) / S, (y - y0) / S
    d.rectangle([px, py, px + 2048 / S, py + 2048 / S], outline=color, width=2)
    d.text((px + 4, py + 4), name, fill=color, font=font)
for name, v in R.items():
    box(name, v["x0"], v["y0"], (0, 130, 0, 255))
for w in W:
    box(w["name"], w["x0"], w["y0"], (255, 0, 0, 255))
labels = {"stadskraan": ((19518, 4385), "Stadskraan"), "winkel_van_sinkel": ((18600, 8176), "Winkel van Sinkel"),
          "centraal_museum": ((16080, 14313), "Centraal Museum"), "nicolaikerk": ((15516, 14420), "Nicolaikerk"),
          "sonnenborgh": ((19249, 14143), "Sonnenborgh"), "tivoli": ((15635, 6335), "TivoliVredenburg"),
          "lange_nieuwstraat119a": ((16414, 13613), "Lange Nieuwstraat 119A")}
for k, (xy, label) in labels.items():
    px, py = (xy[0] - x0) / S, (xy[1] - y0) / S
    d.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(0, 0, 255, 255))
    d.text((px + 6, py - 8), label, fill=(0, 0, 255, 255), font=font)
canvas.convert("RGB").save(os.path.join(OUT, "index_map.png"))
print("index", canvas.size)
