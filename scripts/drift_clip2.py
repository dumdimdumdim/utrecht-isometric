#!/usr/bin/env python3
"""Drift, proper pass: cut the Drift buildings that overhang the water back to the straight
facade line, and close them again.

For each target building (sample only, _sample/city/data; public/data is never touched):
  1. footprint = convex hull of its triangles (scene XZ); water = near/ring water polygons.
  2. the part of the footprint over water is found; its inner boundary (not on the old
     outline) is fitted by one straight line = the facade line; keep side = side with the
     dry part of the footprint.
  3. every wall and roof triangle is clipped to the keep side (3D Sutherland-Hodgman,
     heights interpolated), so roofs and walls stop at the line.
  4. a vertical cap wall is built along the line from ground to the roof height, so the
     solid stays closed.
  5. cell bins are rewritten (ranges, bounds, manifest); XY changes are logged.
Source: --src DIR (pre-clip copy of buildings_meta.json and cell bins). Run:
  python scripts/drift_clip2.py --src <pre-clip copy dir>
"""
import json, os, sys, collections
import numpy as np
from shapely.geometry import shape, Polygon, MultiPoint, Point, LineString
from shapely.ops import unary_union
from shapely import prepared

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "_sample", "city", "data")
PROC = os.path.join(ROOT, "data", "processed")
OX, OY = 136680.0, 455680.0
# obstacle per building: water polygons, or BGT carriageway (rijbaan + OV-baan) for street overhangs
TARGETS = {("NL.IMBAG.Pand." + x): "water" for x in ("0344100000012233", "0344100000079582", "0344100000072723",
                                          "0344100000050632", "0344100000031654", "0344100000038006")}
TARGETS.update({("NL.IMBAG.Pand." + x): "road" for x in ("0344100000082348", "0344100000020313")})
# 031654 street-mode cut (road + pavement) tried in review: 144 wall vertices still lie >0.1 m inside
# BGT wegdeel after it, so it is NOT applied; the street mode stays available for a corrected line.
RAW3DBAG = os.environ.get("DRIFT_RAW3DBAG", "/Users/Kos/projects/utrecht isometric map/utrecht-isometric/data/raw/3dbag")  # 3DBAG tiles (not in this repo)
ROAD_JSON = os.path.join(ROOT, "review", "drift-clip", "bgt_wegdeel_drift.json")
SRC = sys.argv[sys.argv.index("--src") + 1]
CAP_STEP = 0.5

# water polygons -> scene XZ
def rd_to_scene(g):
    from shapely.affinity import affine_transform
    return affine_transform(g, [1, 0, 0, -1, -OX, OY])   # x=rx-OX, z=-(ry-OY)
W = []
for f in ("near_water_debug.geojson", "ring_water_debug.geojson"):
    for ft in json.load(open(os.path.join(PROC, f)))["features"]:
        try: W.append(rd_to_scene(shape(ft["geometry"]).buffer(0)))
        except Exception: pass
WU = unary_union(W)
ROADS = [rd_to_scene(shape(f["geometry"]).buffer(0)) for f in json.load(open(ROAD_JSON))["features"]
         if f["properties"].get("functie") in ("rijbaan lokale weg", "OV-baan")]
ROADU = unary_union(ROADS)
STREETU = unary_union([rd_to_scene(shape(f["geometry"]).buffer(0)) for f in json.load(open(ROAD_JSON))["features"]])

meta_src = json.load(open(os.path.join(SRC, "buildings_meta.json")))
meta = json.load(open(os.path.join(SRC, "buildings_meta.json")))  # fresh copy to edit
by_id = {b["id"]: b for b in meta}
bins_src = {}
def load_bin(cell, k):
    key = (cell, k)
    if key not in bins_src:
        bins_src[key] = np.fromfile(os.path.join(SRC, f"cell_{cell}_{k}.bin"), dtype=np.float32).reshape(-1, 27)
    return bins_src[key]

def tris_of(b, k):
    a = load_bin(b["cell"], k)
    return a[b[k + "0"]:b[k + "0"] + b[k + "n"]].reshape(-1, 3, 9)   # tri, vert, (xyz nxnynz rgb)

def clip_tri_keep(tri, n, c):
    """Sutherland-Hodgman: keep part of a 3D triangle where n.(x,z) <= c. tri (3,9)."""
    pts = [tri[i].copy() for i in range(3)]
    out = []
    for i in range(3):
        p, q = pts[i], pts[(i + 1) % 3]
        sp = n[0] * p[0] + n[1] * p[2] - c; sq = n[0] * q[0] + n[1] * q[2] - c
        if sp <= 0: out.append(p)
        if (sp < 0 < sq) or (sq < 0 < sp):
            t = sp / (sp - sq)
            r = p + t * (q - p)     # interpolates x, y(height), z and the per-face data
            out.append(r)
    return out

def fan(poly, nrm, col):
    rows = []
    for i in range(1, len(poly) - 1):
        for v in (poly[0], poly[i], poly[i + 1]):
            rows.append([v[0], v[1], v[2], nrm[0], nrm[1], nrm[2], col[0], col[1], col[2]])
    return rows

def roof_height(tris_xz, x, z):
    """max height of the building surface above (x,z): plane of each non-degenerate triangle."""
    best = None
    for t in tris_xz:
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = t[0][:3], t[1][:3], t[2][:3]
        den = (z1 - z2) * (x0 - x2) + (x2 - x1) * (z0 - z2)
        if abs(den) < 1e-9: continue
        l0 = ((z1 - z2) * (x - x2) + (x2 - x1) * (z - z2)) / den
        l1 = ((z2 - z0) * (x - x2) + (x0 - x2) * (z - z2)) / den
        l2 = 1 - l0 - l1
        eps = -1e-6
        if l0 >= eps and l1 >= eps and l2 >= eps:
            h = l0 * y0 + l1 * y1 + l2 * y2
            best = h if best is None else max(best, h)
    return best

log = {"rule": "footprint and surfaces clipped to the straight facade line over water; closed with cap walls; no source XY moved",
       "buildings": {}}
results = {}   # id -> {"w": rows, "r": rows}
def ground_xz(bid):
    """footprint from the 3DBAG ground faces (faces at the lowest height), scene XZ."""
    import gzip, glob
    rd_id = bid
    for fn in sorted(glob.glob(os.path.join(RAW3DBAG, "*.city.json.gz"))):
        cj = json.load(gzip.open(fn, "rt")); tr = cj["transform"]; sc = tr["scale"]; tt = tr["translate"]
        o = cj["CityObjects"].get(bid)
        if o is None: continue
        V = [(v[0] * sc[0] + tt[0], v[1] * sc[1] + tt[1], v[2] * sc[2] + tt[2]) for v in cj["vertices"]]
        allv = set()
        def coll(x):
            if isinstance(x, int): allv.add(x); return
            for y in x: coll(y)
        for g in o.get("geometry", []): coll(g["boundaries"])
        zmin = min(V[j][2] for j in allv)
        polys = []
        for g in o.get("geometry", []):
            faces = g["boundaries"] if g["type"] != "Solid" else [f for sh in g["boundaries"] for f in sh]
            for f in faces:
                ring = f[0] if isinstance(f[0], list) else f
                if all(V[j][2] < zmin + 0.3 for j in ring) and len(ring) >= 3:
                    polys.append(Polygon([(V[j][0] - OX, -(V[j][1] - OY)) for j in ring]).buffer(0))
        return unary_union(polys).buffer(0)
    raise SystemExit("3DBAG tile not found for " + bid)

for bid, mode in TARGETS.items():
    b = by_id[bid]
    OBST = WU if mode == "water" else (STREETU if mode == "street" else ROADU)
    W_tr = tris_of(b, "w"); R_tr = tris_of(b, "r")
    alltr = np.concatenate([W_tr, R_tr]) if len(R_tr) else W_tr
    hull = ground_xz(bid)
    over = hull.intersection(OBST)
    dry = hull.difference(OBST)
    if over.area < 0.3 or dry.is_empty:
        print(bid, "no overhang; skipped"); continue
    # inner cut boundary: boundary of dry part not on the hull outline
    pts = []
    rings = [dry.exterior] if dry.geom_type == "Polygon" else [g.exterior for g in dry.geoms if g.geom_type == "Polygon"]
    from shapely import segmentize
    for ring in rings:
        for x, z in segmentize(ring, 0.5).coords:   # dense points: a cut edge can run corner to corner
            if hull.boundary.distance(Point(x, z)) > 0.3: pts.append((x, z))
    if mode in ("road", "street"):
        # the road strip cuts through the footprint: take the road edge on the house side
        # (the edge facing the main body of the house), not the centre of the strip
        rb = []
        for ring in ([g.exterior for g in (ROADU.intersection(hull)).geoms] if hasattr(ROADU.intersection(hull), "geoms") else [ROADU.intersection(hull).exterior]):
            for x, z in segmentize(ring, 0.5).coords:
                if hull.boundary.distance(Point(x, z)) > 0.3: rb.append((x, z))
        if len(rb) < 2:
            print(bid, "no road edge inside footprint; skipped"); continue
        R = np.array(rb); rc = R.mean(0)
        _, _, vr = np.linalg.svd(R - rc, full_matrices=False)
        dr = vr[0]; nr = np.array([-dr[1], dr[0]])
        bulk = max(dry.geoms if hasattr(dry, "geoms") else [dry], key=lambda g: g.area).centroid
        sgn = 1.0 if nr[0] * (bulk.x - rc[0]) + nr[1] * (bulk.y - rc[1]) > 0 else -1.0
        proj = ((R - rc) @ nr) * sgn
        P = R[proj >= proj.max() - 0.5]          # the road edge facing the house
        if len(P) < 2:
            print(bid, "no house-side road edge; skipped"); continue
        m = P.mean(0)
        _, _, vt = np.linalg.svd(P - m, full_matrices=False)
        d = vt[0]; n = np.array([-d[1], d[0]])
        rep = bulk                                  # keep side = the house body, away from the road
    else:
        if len(pts) < 2:
            print(bid, "no inner cut found; skipped"); continue
        P = np.array(pts); m = P.mean(0)
        _, _, vt = np.linalg.svd(P - m, full_matrices=False)
        d = vt[0]; n = np.array([-d[1], d[0]])
        rep = dry.representative_point()
    if n[0] * (rep.x - m[0]) + n[1] * (rep.y - m[1]) > 0: n = -n   # keep side holds the dry part
    c = n[0] * m[0] + n[1] * m[1]
    # clip walls and roofs
    def clip_all(tr):
        rows = []
        for t in tr:
            poly = clip_tri_keep(t, n, c)
            if len(poly) < 3: continue
            nrm = t[0][3:6]; col = t[0][6:9]
            rows += fan(poly, nrm, col)
        return rows
    new_w = clip_all(W_tr); new_r = clip_all(R_tr)
    # cap wall along the cut line inside the hull
    line = LineString([m + d * 500, m - d * 500])
    seg = hull.intersection(line)
    segs = [seg] if seg.geom_type == "LineString" else [g for g in getattr(seg, "geoms", []) if g.geom_type == "LineString"]
    base = float(b["base"]); wall_cols = W_tr[:, 0, 6:9]
    cap_col = wall_cols.mean(0) if len(wall_cols) else np.array([0.6, 0.5, 0.45])
    cap_n = np.array([n[0], 0.0, n[1]])   # faces the removed (water) side
    cap_rows = []
    for sg in segs:
        L = sg.length; k = max(2, int(L / CAP_STEP) + 1)
        samp = [sg.interpolate(i / (k - 1), normalized=True) for i in range(k)]
        hs = []
        for p in samp:
            h = roof_height(alltr, p.x, p.y)
            hs.append(h if h is not None else base)
        for i in range(k - 1):
            p0, p1 = samp[i], samp[i + 1]; h0, h1 = max(hs[i], base), max(hs[i + 1], base)
            A = [p0.x, base, p0.y]; B = [p1.x, base, p1.y]; C = [p1.x, h1, p1.y]; D = [p0.x, h0, p0.y]
            for v in (A, B, C, A, C, D):
                pass
            for tri3 in ((A, B, C), (A, C, D)):
                for v in tri3:
                    cap_rows.append(list(v) + list(cap_n) + list(cap_col))
    new_w = new_w + cap_rows
    # XY log
    old_area = float(hull.area); new_area = float(hull.difference(over).area)
    log["buildings"][bid] = {
        "cell": b["cell"], "obstacle": mode,
        "cut_line_scene": [[round(float(m[0] + d[0] * s), 3), round(float(m[1] + d[1] * s), 3)] for s in (-200, 200)],
        "keep_normal": [round(float(n[0]), 4), round(float(n[1]), 4)],
        "footprint_area_before_m2": round(old_area, 2),
        "footprint_area_after_m2": round(new_area, 2),
        "over_water_removed_m2": round(float(over.area), 2),
        "walls_tris_before": int(len(W_tr)), "walls_tris_after": int(len(new_w) // 3),
        "roof_tris_before": int(len(R_tr)), "roof_tris_after": int(len(new_r) // 3),
        "cap_tris": int(len(cap_rows) // 3),
    }
    results[bid] = {"w": new_w, "r": new_r}
    print(bid, log["buildings"][bid])

# rewrite cell bins for touched cells
cells = collections.defaultdict(list)
for b in meta: cells[b["cell"]].append(b)
touched = {by_id[i]["cell"] for i in results}
for cell in sorted(touched):
    out = {}
    for k in ("w", "r"):
        cur = 0; parts = []
        for b in sorted(cells[cell], key=lambda b: b[k + "0"]):
            if b["id"] in results:
                rows = np.array(results[b["id"]][k], dtype=np.float32).reshape(-1, 27) if results[b["id"]][k] else np.zeros((0, 27), np.float32)
                # rows are per vertex (9 floats); group to triangles of 27
                rows = np.array(results[b["id"]][k], dtype=np.float32).reshape(-1, 9)
                arr = rows.reshape(-1, 27)
            else:
                arr = load_bin(cell, k)[b[k + "0"]:b[k + "0"] + b[k + "n"]]
            if b["id"] in results and len(arr):
                xs = arr.reshape(-1, 9)[:, 0]; zs = arr.reshape(-1, 9)[:, 2]
                b["minx"], b["maxx"] = round(float(xs.min()), 2), round(float(xs.max()), 2)
                b["minz"], b["maxz"] = round(float(zs.min()), 2), round(float(zs.max()), 2)
            parts.append(arr)
            b[k + "0"] = cur; b[k + "n"] = len(arr); cur += len(arr)
        out[k] = np.concatenate(parts).astype(np.float32) if parts else np.zeros((0, 27), np.float32)
        out[k].tofile(os.path.join(OUT, f"cell_{cell}_{k}.bin"))
json.dump(meta, open(os.path.join(OUT, "buildings_meta.json"), "w"))
mp = os.path.join(OUT, "manifest.json"); man = json.load(open(mp))
for c in touched:
    for k in ("w", "r"):
        man["cells"][c][k] = os.path.getsize(os.path.join(OUT, f"cell_{c}_{k}.bin")) // 36
json.dump(man, open(mp, "w"), indent=1)
json.dump(log, open(os.path.join(OUT, "drift_clip_log.json"), "w"), indent=1)
print("written", sorted(touched), "buildings", len(results))
