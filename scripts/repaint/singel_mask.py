#!/usr/bin/env python3
"""Mask 'inside the Singel' (old town + the Singel water + its banks), 1 px = 16 L5 px, from the ring copy L3 tiles.
Water = turquoise pixels, dilated 10 px; the gaps of the Singel loop (bridges, culverts) are closed by hand-picked
links (SEGS, in 1/16 px); holes filled; eroded back 7 px so the outer bank stays inside.
Writes <out>/singel_inside.png and singel_check.jpg. Usage: python3 scripts/repaint/singel_mask.py <outdir>"""
import glob, os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
SEGS = [[(945, 400), (922, 470)], [(1060, 255), (1170, 268)], [(1180, 268), (1240, 272)], [(1470, 378), (1520, 385)],
        [(1600, 525), (1610, 495)], [(1560, 625), (1600, 615)], [(1500, 630), (1560, 625)]]
out = sys.argv[1]; D = "public/tiles_painted_ring/3"
comp = np.zeros((10 * 512, 16 * 512, 4), np.uint8)
for p in glob.glob(D + "/*.webp"):
    x, y = map(int, os.path.basename(p)[:-5].split("_")); comp[y*512:(y+1)*512, x*512:(x+1)*512] = np.asarray(Image.open(p).convert("RGBA"))
r, g, b = [comp[..., i].astype(int) for i in range(3)]
water = (comp[..., 3] > 0) & (g > r + 35) & (b > r + 30) & (abs(g - b) < 40) & (b > 150)
sm = ndimage.binary_dilation(water.reshape(1280, 4, 2048, 4).mean((1, 3)) > 0.25, iterations=10)
im = Image.fromarray((sm * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
for s in SEGS: d.line(s, fill=255, width=22)
disk = ndimage.binary_fill_holes(np.asarray(im) > 0)
lab, n = ndimage.label(disk); disk = lab == (1 + int(np.argmax(ndimage.sum(disk, lab, range(1, n + 1)))))
disk = ndimage.binary_erosion(disk, iterations=7)
os.makedirs(out, exist_ok=True); Image.fromarray((disk * 255).astype(np.uint8)).save(out + "/singel_inside.png")
small = np.asarray(Image.fromarray(comp[..., :3]).resize((2048, 1280))).copy()
small[~disk] = (small[~disk] * 0.4 + np.array([255, 0, 160]) * 0.6).astype(np.uint8)
Image.fromarray(small[200:1000, 600:1850]).save(out + "/singel_check.jpg", quality=85); print("inside px", int(disk.sum()))
