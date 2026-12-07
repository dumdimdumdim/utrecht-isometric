"""Simple bank rules, written as a post-pass over public/data (no cutting of existing triangles).

Levels (NAP m, shown as scene y): water 0.5, wharf (werf) 0.8, city ground 3.0.
  1. Water triangles inside the sample box -> y = 0.5 (flat).
  2. Land triangles inside the box: werf (centroid inside werf.geojson) -> y = 0.8,
     everything else -> y = 3.0 (streets +0.02, green +0.01 as before). Flat, normal up.
  3. Vertical walls appended as NEW triangles on the water edge: 0.5 up to the land level
     (0.8 next to a werf, 3.0 otherwise). Walls on the werf's city-side outline: 0.8 up to 3.0.
  4. Nothing is cut: existing triangles keep their XY. Heights of the box triangles change.

Usage: .venv/bin/python _sample/make_walls.py OUT_DIR   (reads public/data, writes OUT_DIR/*.bin)
"""
import json, os, shutil, sys
import numpy as np
import shapely
from shapely.affinity import affine_transform
from shapely.geometry import Polygon, shape, LineString, box
from shapely.ops import unary_union

OX, OY = 136680.0, 455680.0
SRC = "public/data"
OUT = sys.argv[1]
WATER_Z, WHARF_Z, CITY_Z = 0.5, 0.8, 3.0
WALL_COL = (0.612, 0.533, 0.471)
SEG = 1.0                                          # wall segment length, m

def load(n):
    return np.fromfile(os.path.join(SRC, n + ".bin"), dtype=np.float32).reshape(-1, 3, 9).copy()

def tri_poly(t):
    return Polygon(t[:, [0, 2]].astype(float))

# ---- werf outline (RD -> scene) ----
g = json.load(open("data/processed/werf.geojson"))["geometry"]
werf_all = affine_transform(shape(g), [1, 0, 0, -1, -OX, OY])
parts = sorted(werf_all.geoms, key=lambda p: -p.area)
# sample boxes: prison (scene x 413, z -897, +/-150) and the largest Oudegracht werf part (+40 m)
PRISON = box(263, -1047, 563, -747)
WERF_PART = parts[0]
WERF_BOX = box(*WERF_PART.buffer(40).bounds)
SAMPLE = unary_union([PRISON, WERF_BOX])
WERF = werf_all.intersection(SAMPLE)
# stairs: BGT wegdeel functie 'voetpad op trap' (RD -> scene). They are not roads: keep their own heights.
_bgt = json.load(open("/Users/Kos/projects/utrecht isometric map/utrecht-isometric/data/raw/bgt/wegdeel.geojson"))
_stair_polys = [shape(f["geometry"]) for f in _bgt["features"] if f["properties"].get("functie") == "voetpad op trap"]
STAIRS = affine_transform(unary_union(_stair_polys), [1, 0, 0, -1, -OX, OY]).buffer(0.05).intersection(SAMPLE)

# ---- water ----
water = load("water")
wp = [tri_poly(t) for t in water]
W = unary_union([p for p in wp if p.area > 1e-6]).buffer(0)
c_w = water[:, :, [0, 2]].mean(1)
in_w = shapely.contains_xy(SAMPLE, c_w[:, 0], c_w[:, 1])
water[in_w, :, 1] = WATER_Z
water[in_w, :, 3:6] = (0, 1, 0)

os.makedirs(OUT, exist_ok=True)
for f in os.listdir(SRC):
    if f.endswith((".json", ".bin")) and not os.path.exists(os.path.join(OUT, f)):
        shutil.copy(os.path.join(SRC, f), os.path.join(OUT, f))

def flatten(name, base):
    a = load(name)
    c = a[:, :, [0, 2]].mean(1)
    in_s = shapely.contains_xy(SAMPLE, c[:, 0], c[:, 1])
    in_wf = shapely.contains_xy(WERF, c[:, 0], c[:, 1])
    lvl = np.where(in_wf, WHARF_Z, base)
    in_stair = shapely.contains_xy(STAIRS, c[:, 0], c[:, 1])
    sel = in_s & ~in_stair
    a[sel, :, 1] = lvl[sel, None]
    a[sel, :, 3:6] = (0, 1, 0)
    return a, int(sel.sum()), int(in_wf[sel].sum())

ter, n_t, n_tw = flatten("terrain", CITY_Z)
gr, n_g, _ = flatten("green", CITY_Z + 0.01)
st, n_s, _ = flatten("streets", CITY_Z + 0.02)
water_out = water

# ---- walls ----
def ring_segments(geom):
    lines = []
    for poly in getattr(geom, "geoms", [geom]):
        if poly.is_empty: continue
        for ring in [poly.exterior, *poly.interiors]:
            lines.append(LineString(ring.coords))
    return lines

def subdivide(line):
    L = line.length
    if L < 1e-6: return []
    n = max(1, int(np.ceil(L / SEG)))
    pts = [line.interpolate(i / n, normalized=True) for i in range(n + 1)]
    return [(p.coords[0], q.coords[0]) for p, q in zip(pts[:-1], pts[1:])]

def quad(a0, a1, z0, z1, n_out):
    # a0,a1 = (x,z) ends; z0,z1 = (y_bottom, y_top) ; n_out = outward unit normal (x,z)
    A = (a0[0], z0, a0[1]); B = (a1[0], z0, a1[1])
    Bt = (a1[0], z1, a1[1]); At = (a0[0], z1, a0[1])
    nrm = (n_out[0], 0.0, n_out[1])
    tris = []
    for tri in [(A, B, Bt), (A, Bt, At)]:
        p = np.array(tri); cr = np.cross(p[1] - p[0], p[2] - p[0])
        if np.dot(cr, nrm) < 0: tri = (tri[0], tri[2], tri[1])
        tris.append(tri)
    out = np.zeros((2, 3, 9), dtype=np.float32)
    for i, tri in enumerate(tris):
        for j, v in enumerate(tri):
            out[i, j, 0:3] = v; out[i, j, 3:6] = nrm; out[i, j, 6:9] = WALL_COL
    return out

def walls_for(lines, land_fn, top_fn, base_fn, outside_fn, keep=None):
    res = []
    for ln in lines:
        for p, q in subdivide(ln):
            p = np.array(p); q = np.array(q)
            d = q - p; L = np.hypot(*d)
            if L < 1e-6: continue
            m = (p + q) / 2
            if not SAMPLE.contains(shapely.points(m[0], m[1])): continue
            n = np.array([-d[1], d[0]]) / L
            if not outside_fn(m, n): n = -n
            if keep is not None and not keep(m, n): continue
            # keep only walls on the land side (outward normal points away from the region)
            top = top_fn(m + n * 0.5)
            bottom = base_fn
            if top <= bottom + 1e-6: continue
            res.append(quad(p, q, bottom, top, n))
    return np.concatenate(res) if res else np.zeros((0, 3, 9), np.float32)

# water edge: walls from 0.5 up to 0.8 (werf) or 3.0 (city), only inside the sample box
water_edge = ring_segments(W)
def is_in_water(pt): return W.contains(shapely.points(pt[0], pt[1]))
def top_at(pt):
    return WHARF_Z if WERF.buffer(0.6).contains(shapely.points(pt[0], pt[1])) else CITY_Z
walls_edge = walls_for(water_edge,
                       land_fn=None,
                       top_fn=lambda pt: float(top_at(pt)),
                       base_fn=WATER_Z,
                       outside_fn=lambda m, n: not is_in_water(m + n * 0.2))

# werf city-side outline: 0.8 up to 3.0, only where it does not touch the water
werf_lines = ring_segments(werf_all)
def werf_outside(m, n):
    return not werf_all.contains(shapely.points(*(m + n * 0.2)))
# keep only where the outward side is land (not water): the werf city edge, not the canal edge
def werf_keep(m, n):
    return not W.contains(shapely.points(*(m + n * 0.3)))
walls_werf = walls_for(werf_lines,
                       land_fn=None,
                       top_fn=lambda pt: CITY_Z,
                       base_fn=WHARF_Z,
                       outside_fn=werf_outside,
                       keep=werf_keep)

# ---- trees: re-seat on the flattened ground inside the sample boxes (trees.json carries its own y) ----
trees = json.load(open(os.path.join(SRC, "trees.json")))
n_tree = n_tree_werf = n_tree_water = 0
for tr in trees:
    pt = shapely.points(tr["x"], tr["z"])
    if not SAMPLE.contains(pt): continue
    n_tree += 1
    if W.buffer(0.3).contains(pt): n_tree_water += 1
    lvl = WHARF_Z if WERF.contains(pt) else CITY_Z
    if WERF.contains(pt): n_tree_werf += 1
    tr["y"] = round(lvl + (tr["y"] - tr["y"]), 3)   # same root offset as before the flatten: base = level
json.dump(trees, open(os.path.join(OUT, "trees.json"), "w"))
walls = np.concatenate([walls_edge, walls_werf])
ter_all = np.concatenate([ter, walls])

ter_all.astype(np.float32).tofile(os.path.join(OUT, "terrain.bin"))
gr.astype(np.float32).tofile(os.path.join(OUT, "green.bin"))
st.astype(np.float32).tofile(os.path.join(OUT, "streets.bin"))
water_out.astype(np.float32).tofile(os.path.join(OUT, "water.bin"))
print(json.dumps({
    "sample_boxes": ["prison", "werf_part0"],
    "werf_parts_in_box": len(WERF.geoms) if hasattr(WERF, "geoms") else 1,
    "water_tris_flat": int(in_w.sum()),
    "terrain_tris_flat": n_t, "terrain_tris_werf": n_tw,
    "green_tris_flat": n_g, "streets_tris_flat": n_s,
    "wall_tris_water_edge": int(len(walls_edge)), "wall_tris_werf_city_edge": int(len(walls_werf)),
    "stair_tris_kept_as_is": None,
    "trees_in_box": n_tree, "trees_on_werf": n_tree_werf, "trees_near_water": n_tree_water,
}, indent=1))
