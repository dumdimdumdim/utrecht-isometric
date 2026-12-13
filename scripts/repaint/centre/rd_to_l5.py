#!/usr/bin/env python3
"""RD New (EPSG:28992) -> L5 map pixel, and the centre window that contains it.
Scene transform from scripts/process.py: sceneX = rd_x - 136680, sceneZ = -(rd_y - 455680), sceneY = NAP.
Projection from public/tiles_painted_ring/manifest.json 'frame' (s0 px/m at L0, L5 = 32 x L0).
Check: the Domtoren footprint centroid (136777.5, 455855) maps to L5 (19109, 9538), the owner's landmark ground point.
Usage: python3 scripts/repaint/centre/rd_to_l5.py <rd_x> <rd_y>   or   ... <lat> <lon> --wgs84"""
import json, os, sys
import numpy as np
from pyproj import Transformer
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
F = json.load(open(os.path.join(ROOT, "public", "tiles_painted_ring", "manifest.json")))["frame"]
C, R, U, S0 = np.array(F["C"]), np.array(F["right"]), np.array(F["up"]), F["s0"]

def l5(rd_x, rd_y, nap=0.0):
    p = np.array([rd_x - 136680.0, nap, -(rd_y - 455680.0)]); d = p - C
    return 32 * (512 + S0 * d.dot(R)), 32 * (312.5 - S0 * d.dot(U))

def window_of(x, y):
    W = json.load(open(os.path.join(ROOT, "repaint", "sources", "windows.json")))["windows"]
    return [(w["name"], x - w["x0"], y - w["y0"]) for w in W if w["x0"] <= x < w["x0"] + 2048 and w["y0"] <= y < w["y0"] + 2048]

if __name__ == "__main__":
    a = sys.argv[1:]
    if "--wgs84" in a:
        a.remove("--wgs84"); x, y = Transformer.from_crs(4326, 28992, always_xy=True).transform(float(a[1]), float(a[0]))
    else:
        x, y = float(a[0]), float(a[1])
    X, Y = l5(x, y); print("L5", round(X), round(Y), "window (name, px in window):", window_of(X, Y))
