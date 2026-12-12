#!/usr/bin/env python3
"""Locate an owner screenshot on the ring map (SIFT vs L3 composite = 1/4 of L5) and list L5 tiles under pink marks.
Usage: python3 scripts/repaint/locate_marks.py <screenshot.png> [<out.json>]"""
import glob, json, os, sys
import cv2, numpy as np
D = "public/tiles_painted_ring/3"
xs = [int(os.path.basename(p).split("_")[0]) for p in glob.glob(D + "/*.webp")]
ys = [int(os.path.basename(p).split("_")[1].split(".")[0]) for p in glob.glob(D + "/*.webp")]
X0, Y0 = min(xs), min(ys); comp = np.full(((max(ys)-Y0+1)*512, (max(xs)-X0+1)*512, 3), 238, np.uint8)
for p in glob.glob(D + "/*.webp"):
    x, y = os.path.basename(p)[:-5].split("_"); im = cv2.imread(p, cv2.IMREAD_UNCHANGED)
    if im.shape[2] == 4:
        a = im[..., 3:4] / 255.; im = (im[..., :3] * a + 238 * (1 - a)).astype(np.uint8)
    comp[(int(y)-Y0)*512:(int(y)-Y0+1)*512, (int(x)-X0)*512:(int(x)-X0+1)*512] = im
shot = cv2.imread(sys.argv[1]); s = float(os.environ.get("SHOT_SCALE", 0.5 if max(shot.shape) > 2000 else 1.0))
sh = cv2.resize(shot, None, fx=s, fy=s)
sift = cv2.SIFT_create(8000)
k1, d1 = sift.detectAndCompute(cv2.cvtColor(sh, cv2.COLOR_BGR2GRAY), None)
k2, d2 = sift.detectAndCompute(cv2.cvtColor(comp, cv2.COLOR_BGR2GRAY), None)
m = [a for a, b in cv2.BFMatcher().knnMatch(d1, d2, k=2) if a.distance < 0.75 * b.distance]
A, inl = cv2.estimateAffinePartial2D(np.float32([k1[x.queryIdx].pt for x in m]), np.float32([k2[x.trainIdx].pt for x in m]), ransacReprojThreshold=4)
print("matches", len(m), "inliers", int(inl.sum()))
b, g, r = [shot[..., i].astype(int) for i in range(3)]
pink = (r > 200) & (g < 120) & (b > 120)
py, px = np.nonzero(pink); pts = np.c_[px * s, py * s, np.ones(len(px))] @ A.T
L5 = (pts + [X0 * 512, Y0 * 512]) * 4
tiles = sorted({(int(x // 512), int(y // 512)) for x, y in L5})
print("L5 bbox", L5.min(0).astype(int).tolist(), L5.max(0).astype(int).tolist()); print("tiles", tiles)
if len(sys.argv) > 2: json.dump({"A": A.tolist(), "s": s, "X0": X0, "Y0": Y0, "pts_L5": L5[::7].astype(int).tolist(), "tiles": tiles}, open(sys.argv[2], "w"))
