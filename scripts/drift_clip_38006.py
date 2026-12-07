#!/usr/bin/env python3
"""Drift 25-27: cut the full-height protrusion of Pand 0344100000038006 that stands across the
Drift road, at the house-side road edge (the street facade line), and close it with a cap wall.
Sample only (_sample/city/data). Source = review/drift-clip/pre38006 (pre-cut copy).
The cut line goes through the protrusion's own base corners on the facade line; it was checked
that no vertex of the building outside the protrusion (z -609.3..-601.9) lies on the cut side.
XY change is logged in drift_clip_log.json."""
import json, os, shutil
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "_sample", "city", "data")
SRC = os.path.join(ROOT, "review", "drift-clip", "pre38006")
BID = "NL.IMBAG.Pand.0344100000038006"
P0 = np.array([249.50, -603.56]); P1 = np.array([250.04, -607.68])   # scene x,z
d = (P1 - P0) / np.linalg.norm(P1 - P0); n = np.array([-d[1], d[0]])   # n points to house body (+x)
c = n @ P0
meta = json.load(open(os.path.join(SRC, "buildings_meta.json")))
b = next(x for x in meta if x["id"] == BID); cell = b["cell"]
bins = {k: np.fromfile(os.path.join(SRC, f"cell_{cell}_{k}.bin"), np.float32).reshape(-1, 27) for k in "wr"}

def clip(tri):  # keep n.(x,z) >= c
    pts = [tri[i] for i in range(3)]; out = []
    for i in range(3):
        p, q = pts[i], pts[(i + 1) % 3]
        sp = c - (n[0] * p[0] + n[1] * p[2]); sq = c - (n[0] * q[0] + n[1] * q[2])
        if sp <= 0: out.append(p)
        if (sp < 0 < sq) or (sq < 0 < sp): out.append(p + sp / (sp - sq) * (q - p))
    return out
def fan(poly):
    return [np.concatenate([poly[0], poly[i], poly[i + 1]]) for i in range(1, len(poly) - 1)]
def top(tris, x, z):
    best = None
    for t in tris.reshape(-1, 3, 9):
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = t[0][:3], t[1][:3], t[2][:3]
        den = (z1 - z2) * (x0 - x2) + (x2 - x1) * (z0 - z2)
        if abs(den) < 1e-9: continue
        l0 = ((z1 - z2) * (x - x2) + (x2 - x1) * (z - z2)) / den
        l1 = ((z2 - z0) * (x - x2) + (x0 - x2) * (z - z2)) / den
        if min(l0, l1, 1 - l0 - l1) >= -1e-6:
            h = l0 * y0 + l1 * y1 + (1 - l0 - l1) * y2; best = h if best is None else max(best, h)
    return best

old = {k: bins[k][b[k + "0"]:b[k + "0"] + b[k + "n"]] for k in "wr"}
new = {}
for k in "wr":
    rows = []
    for t in old[k]:
        poly = clip(t.reshape(3, 9).copy())
        if len(poly) >= 3: rows += fan(poly)
    new[k] = np.array(rows, np.float32).reshape(-1, 27)
# cap wall on the line across the protrusion (z -602.13 .. -609.20), facing the road (-n)
both = np.concatenate([old["w"], old["r"]])
base = float(b["base"]); col = old["w"].reshape(-1, 9)[:, 6:9].mean(0)
def on_line(z): s = (z - P0[1]) / d[1]; return P0 + s * d
zs = np.linspace(-602.13, -609.20, 16); cap = []
pts = [on_line(z) for z in zs]; hs = [max(top(both, p[0] + 0.02 * n[0], p[1] + 0.02 * n[1]) or base, base) for p in pts]
hs[0] = hs[1] if hs[0] <= base else hs[0]; hs[-1] = hs[-2] if hs[-1] <= base else hs[-1]   # edge samples miss the roof
cn = [-n[0], 0.0, -n[1]]
for i in range(len(pts) - 1):
    A = [pts[i][0], base, pts[i][1]]; B = [pts[i + 1][0], base, pts[i + 1][1]]
    C = [pts[i + 1][0], hs[i + 1], pts[i + 1][1]]; D = [pts[i][0], hs[i], pts[i][1]]
    for tri in ((A, C, B), (A, D, C)):
        cap.append(np.concatenate([np.r_[v, cn, col] for v in tri]))
new["w"] = np.concatenate([new["w"], np.array(cap, np.float32)])
# rewrite cell bins: shift ranges of the cell's buildings
for k in "wr":
    parts = []; cur = 0
    for x in sorted([x for x in meta if x["cell"] == cell], key=lambda x: x[k + "0"]):
        arr = new[k] if x["id"] == BID else bins[k][x[k + "0"]:x[k + "0"] + x[k + "n"]]
        x[k + "0"] = cur; x[k + "n"] = len(arr); cur += len(arr); parts.append(arr)
    np.concatenate(parts).astype(np.float32).tofile(os.path.join(OUT, f"cell_{cell}_{k}.bin"))
allv = np.concatenate([new["w"], new["r"]]).reshape(-1, 9)
b["minx"], b["maxx"] = round(float(allv[:, 0].min()), 2), round(float(allv[:, 0].max()), 2)
b["minz"], b["maxz"] = round(float(allv[:, 2].min()), 2), round(float(allv[:, 2].max()), 2)
json.dump(meta, open(os.path.join(OUT, "buildings_meta.json"), "w"))
man = json.load(open(os.path.join(SRC, "manifest.json")))
for k in "wr": man["cells"][cell][k] = os.path.getsize(os.path.join(OUT, f"cell_{cell}_{k}.bin")) // 36
json.dump(man, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)
log = json.load(open(os.path.join(SRC, "drift_clip_log.json")))
log["buildings"][BID] = {"cell": cell, "obstacle": "road (Drift street facade line, manual)",
    "cut_line_scene": [P0.round(3).tolist(), P1.round(3).tolist()], "keep_normal": n.round(4).tolist(),
    "removed_part_scene_bbox": [[243.87, -609.2], [250.24, -602.13]], "removed_m2_approx": 37,
    "walls_tris_before": len(old["w"]), "walls_tris_after": len(new["w"]), "roof_tris_before": len(old["r"]),
    "roof_tris_after": len(new["r"]), "cap_tris": len(cap), "cap_heights": [round(h, 2) for h in hs]}
json.dump(log, open(os.path.join(OUT, "drift_clip_log.json"), "w"), indent=1)
shutil.copy(os.path.join(OUT, "drift_clip_log.json"), os.path.join(ROOT, "review", "drift-clip", "drift_clip_log.json"))
print(json.dumps(log["buildings"][BID]))
