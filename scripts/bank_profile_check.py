"""Checks for a bank_profile.py run: XY of BGT vertices, surface heights, odd walls.

Usage: python scripts/bank_profile_check.py OUT_DIR   -> prints a JSON report
"""
import json, os, sys
import numpy as np
import shapely
from shapely.geometry import shape
from shapely.affinity import affine_transform

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = "/Users/Kos/projects/utrecht isometric map/utrecht-isometric/data/raw/bgt"
OUT = sys.argv[1]
OX, OY = 136680.0, 455680.0
B = affine_transform(shape(json.load(open(os.path.join(ROOT, "data/processed/boundary.geojson")))["geometry"]), [1, 0, 0, -1, -OX, OY])

def load(n): return np.fromfile(os.path.join(OUT, n + ".bin"), np.float32).reshape(-1, 3, 9)
L = {n: load(n) for n in ["terrain", "streets", "green", "water"]}
rep = {"tris": {n: len(a) for n, a in L.items()}}

# surfaces vs walls
allv = np.concatenate(list(L.values()))
p = allv[:, :, [0, 2]].astype(float)
area = 0.5 * np.abs((p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 2, 0] - p[:, 0, 0]) * (p[:, 1, 1] - p[:, 0, 1]))
vert = area < 1e-6
surf = allv[~vert]; walls = allv[vert]
c = surf[:, :, [0, 2]].mean(1)
inB = shapely.contains_xy(B.buffer(-1), c[:, 0], c[:, 1])
y = surf[inB][:, :, 1]
rep["surface_y"] = {"min": float(y.min().round(3)), "max": float(y.max().round(3)),
                    "below_0.49": int((y.min(1) < 0.49).sum()), "above_3.1": int((y.max(1) > 3.1).sum())}
hw = walls[:, :, 1].max(1) - walls[:, :, 1].min(1)
rep["walls"] = {"count_tris": int(len(walls)), "taller_than_2.6m": int((hw > 2.6).sum()),
                "top_above_4.1": int((walls[:, :, 1].max(1) > 4.1).sum())}
odd = walls[(hw > 2.6) | (walls[:, :, 1].max(1) > 4.1)]
if len(odd):
    oc = odd[:, :, [0, 2]].mean(1)
    k = np.unique(np.round(oc / 20) * 20, axis=0)
    rep["odd_wall_spots_20m"] = k[:15].round().tolist()
bad = surf[inB][(y.min(1) < 0.49) | (y.max(1) > 3.1)]
if len(bad):
    bc = bad[:, :, [0, 2]].mean(1)
    rep["odd_surface_spots_20m"] = np.unique(np.round(bc / 20) * 20, axis=0)[:15].round().tolist()

# XY: BGT vertices (current versions) inside the map present as mesh vertices to 1 mm
mesh = set(map(tuple, np.round(allv[:, :, [0, 2]].reshape(-1, 2).astype(float), 3)))
tot = hit = 0
for n in ["waterdeel", "wegdeel", "begroeidterreindeel", "onbegroeidterreindeel"]:
    best = {}
    for f in json.load(open(os.path.join(RAW, n + ".geojson")))["features"]:
        pr = f["properties"]; lid = pr.get("lokaal_id")
        key = (pr.get("tijdstip_registratie") or "", pr.get("lv_publicatiedatum") or "")
        if lid not in best or key > best[lid][0]: best[lid] = (key, f)
    for _, f in best.values():
        if f["properties"].get("eind_registratie"): continue
        g = affine_transform(shape(f["geometry"]), [1, 0, 0, -1, -OX, OY])
        xy = shapely.get_coordinates(g)
        m = shapely.contains_xy(B.buffer(-2), xy[:, 0], xy[:, 1])
        for v in np.round(xy[m], 3):
            tot += 1; hit += (v[0], v[1]) in mesh
rep["bgt_vertices_in_mesh_1mm"] = {"checked": tot, "found": hit, "share": round(hit / max(tot, 1), 4)}
print(json.dumps(rep, indent=1))
