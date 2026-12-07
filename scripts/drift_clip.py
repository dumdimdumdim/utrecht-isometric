#!/usr/bin/env python3
"""Drift: clip the parts of a few Drift buildings that stand over the water.

Owner decision (2026-12-07): Drift has one straight facade line along the street, so
the parts that overhang the quay/water are cut back. Works on the baked sample only:
drops triangles of the listed buildings whose XY centroid lies over the water polygons
(processed/near_water_debug + ring_water_debug, RD), then compacts the cell bins and
rewrites w0/wn/r0/rn, minx..maxz and manifest counts. Footprints are NOT moved, so no XY
source point changes; every removed triangle is counted in the log.

Run:  python scripts/drift_clip.py [--dry-run]     (OUT = _sample/city/data)
"""
import json, os, sys, collections
import numpy as np
from shapely.geometry import shape, Point
from shapely.ops import unary_union
from shapely import prepared

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "_sample", "city", "data")
PROC = os.path.join(ROOT, "data", "processed")  # near/ring water debug polygons (RD)
OX, OY = 136680.0, 455680.0
TARGETS = ["NL.IMBAG.Pand." + x for x in ("0344100000012233", "0344100000079582", "0344100000050632",
           "0344100000031654", "0344100000072723", "0344100000038006")]
DRY = "--dry-run" in sys.argv

W = []
for f in ("near_water_debug.geojson", "ring_water_debug.geojson"):
    for ft in json.load(open(os.path.join(PROC, f)))["features"]:
        try: W.append(shape(ft["geometry"]).buffer(0))
        except Exception: pass
WU = unary_union(W); WP = prepared.prep(WU)

meta = json.load(open(os.path.join(OUT, "buildings_meta.json")))
tg = {b["id"]: b for b in meta if b["id"] in TARGETS}
assert len(tg) == len(TARGETS), ("missing", set(TARGETS) - set(tg))
LOGP = os.path.join(OUT, "drift_clip_log.json")
log = json.load(open(LOGP)) if os.path.exists(LOGP) else {"rule": "drop triangles whose XY centroid is over BGT/near water; no XY moved", "buildings": {}}
done = set(log["buildings"])  # already clipped in an earlier run: do not overwrite their entry
by_cell = collections.defaultdict(list)
for b in meta: by_cell[b["cell"]].append(b)

for cell in sorted({b["cell"] for b in tg.values()}):
    todo = [b for b in by_cell[cell] if b["id"] in tg and b["id"] not in done]
    if not todo: continue
    arrs = {}
    for k in ("w", "r"):
        arrs[k] = np.fromfile(os.path.join(OUT, f"cell_{cell}_{k}.bin"), dtype=np.float32).reshape(-1, 27)
    keep_mask = {k: np.ones(len(arrs[k]), bool) for k in arrs}
    for b in by_cell[cell]:
        if b not in todo: continue
        for k in ("w", "r"):
            s, n = b[k + "0"], b[k + "n"]
            T = arrs[k][s:s + n]
            cx = (T[:, 0] + T[:, 9] + T[:, 18]) / 3 + OX
            cz = (T[:, 2] + T[:, 11] + T[:, 20]) / 3
            # scene (x,z) -> RD: rd_x = sx+OX, rd_y = OY - sz
            over = np.array([WP.contains(Point(x, OY - z)) for x, z in zip(cx, cz)], bool) if n else np.zeros(0, bool)
            keep_mask[k][s:s + n] = ~over
            e = log["buildings"].setdefault(b["id"], {"cell": cell, "removed": {"w": 0, "r": 0}, "total": {"w": n if k == "w" else 0, "r": n if k == "r" else 0}})
            e["removed"][k] = int(over.sum())
            e["total"][k] = int(n)
    if DRY: print(cell, {b["id"]: log["buildings"][b["id"]]["removed"] for b in todo}); continue
    # compact the cell bins and rewrite the ranges of every building in this cell
    for k in ("w", "r"):
        cur = 0; parts = []
        for b in sorted(by_cell[cell], key=lambda b: b[k + "0"]):
            s, n = b[k + "0"], b[k + "n"]
            kept = arrs[k][s:s + n][keep_mask[k][s:s + n]]
            parts.append(kept)
            if b in todo:
                # new bounds of the kept triangles
                if len(kept):
                    xs = np.concatenate([kept[:, 0], kept[:, 9], kept[:, 18]])
                    zs = np.concatenate([kept[:, 2], kept[:, 11], kept[:, 20]])
                    b["minx"], b["maxx"] = round(float(xs.min()), 2), round(float(xs.max()), 2)
                    b["minz"], b["maxz"] = round(float(zs.min()), 2), round(float(zs.max()), 2)
            b[k + "0"] = cur; b[k + "n"] = len(kept); cur += len(kept)
        np.concatenate(parts).astype(np.float32).tofile(os.path.join(OUT, f"cell_{cell}_{k}.bin"))

if not DRY:
    json.dump(meta, open(os.path.join(OUT, "buildings_meta.json"), "w"))
    mp = os.path.join(OUT, "manifest.json"); man = json.load(open(mp))
    for c in {b["cell"] for b in tg.values()}:  # manifest: refresh counts for every touched cell
        for k in ("w", "r"):
            f = os.path.join(OUT, f"cell_{c}_{k}.bin")
            man["cells"][c][k] = os.path.getsize(f) // 36
    json.dump(man, open(mp, "w"), indent=1)
    json.dump(log, open(LOGP, "w"), indent=1)
    print(json.dumps(log["buildings"], indent=1))
