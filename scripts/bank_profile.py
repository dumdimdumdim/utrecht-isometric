"""Bank profile built from BGT polygons (build step, run after water.py).

Inside the sample boxes the ground is rebuilt from 2D polygons; outside, the old mesh
is kept and old triangles that cross the box edge are cut exactly at the box.

Levels (NAP m = scene y): water 0.5, werf 0.8, city 3.0.
  * Water edge: a 0.3 m lip (0.5 -> 0.8) wherever the land there starts at 0.8.
  * Werf (BGT polygons that lie mostly on the AHN werf outline): flat 0.8, wall 0.8 -> 3.0
    on its city side.
  * No werf: land between the water and the first object (road/path = BGT wegdeel, building)
    is a slope from 0.8 at the water to 3.0 at 1 m before the object (1 m flat strip at 3.0).
    If the object is within 1 m of the water there is no slope: a vertical wall 0.5 -> 3.0.
    Slopes are capped at CAP m from the water when no object is near.
  * Stairs ('voetpad op trap') are never objects. A stair on grass is part of the slope.
    A stair on its own is a straight ramp from 0.8 (werf/water end) to 3.0 (far end).
  * Walls are made wherever two neighbouring surfaces differ in height, facing the low side.
BGT lines are simplified to SIMPLIFY m (Douglas-Peucker, topology kept) before triangulation; the largest
deviation and area change per layer are logged to OUT/simplify_log.json. Triangles with 3D area below
MIN_TRI_AREA m2 (slivers, zero-area leftovers of earlier runs) are dropped from every output layer.

Usage: python scripts/bank_profile.py OUT_DIR [--all]   (reads public/data, writes OUT_DIR; --all = whole map)
"""
import json, os, shutil, sys
import numpy as np
import shapely
from shapely.affinity import affine_transform
from shapely.geometry import shape, box, Point, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "public", "data")
RAW = "/Users/Kos/projects/utrecht isometric map/utrecht-isometric/data/raw/bgt"
OUT = sys.argv[1]
OX, OY = 136680.0, 455680.0
WATER_Z, WERF_Z, CITY_Z = 0.5, 0.8, 3.0
STRIP, CAP, GRID = 1.0, 15.0, 1.0
WALL_COL = np.array((0.612, 0.533, 0.471), np.float32)
EPS_H = 0.02
SIMPLIFY = 0.05                  # m: BGT line simplification tolerance (was none: cm-long edges -> slivers)
MIN_TRI_AREA = 1e-4              # m2: triangles below this (3D area) are invisible and make up ~70 % of the file
SIMPL_LOG = {}                   # layer name -> {features, max_dev_m, area_change_m2}

def to_scene(g): return affine_transform(g, [1, 0, 0, -1, -OX, OY])

# ---------------- sample boxes ----------------
werf_ahn = to_scene(shape(json.load(open(os.path.join(ROOT, "data/processed/werf.geojson")))["geometry"]))
PRISON = box(263, -1047, 563, -747)
WERF_BOX = box(*sorted(werf_ahn.geoms, key=lambda p: -p.area)[0].buffer(40).bounds)
SAMPLE = unary_union([PRISON, WERF_BOX])
if "--all" in sys.argv:              # whole map: the map boundary instead of the two sample boxes
    SAMPLE = to_scene(shape(json.load(open(os.path.join(ROOT, "data/processed/boundary.geojson")))["geometry"])).buffer(0)

# ---------------- BGT (current versions only) ----------------
def simplify_bgt(g, name):
    """simplify one BGT feature to SIMPLIFY m and log the deviation (for review of the change)."""
    s = g.simplify(SIMPLIFY, preserve_topology=True)
    if s.is_empty or not s.is_valid: s = s.buffer(0) if not s.is_empty else g
    if s.is_empty: return g
    e = SIMPL_LOG.setdefault(name, {"features": 0, "max_dev_m": 0.0, "area_change_m2": 0.0})
    e["features"] += 1
    e["max_dev_m"] = round(max(e["max_dev_m"], float(g.hausdorff_distance(s))), 4)
    e["area_change_m2"] = round(e["area_change_m2"] + float(s.area - g.area), 2)
    return s

def load_layer(name):
    gj = json.load(open(os.path.join(RAW, name + ".geojson")))
    best = {}
    for f in gj["features"]:
        pr = f.get("properties", {})
        lid = pr.get("lokaal_id") or id(f)
        key = (pr.get("tijdstip_registratie") or "", pr.get("lv_publicatiedatum") or "")
        if lid not in best or key > best[lid][0]: best[lid] = (key, f)
    out = []
    for _, f in best.values():
        pr = f.get("properties", {})
        if pr.get("eind_registratie"): continue
        g = shape(f["geometry"])
        if g.is_empty: continue
        if not g.is_valid: g = g.buffer(0)
        g = simplify_bgt(to_scene(g), name)
        if not g.intersects(SAMPLE): continue
        out.append((g.intersection(SAMPLE), pr))
    return out

def polys(g):
    return [p for p in shapely.get_parts(g) if p.geom_type == "Polygon" and p.area > 1e-4]

def U(gs): return unary_union([g for g in gs if not g.is_empty]) if gs else Polygon()

L_water = load_layer("waterdeel")
L_road = load_layer("wegdeel")
L_land = []
for n in ["begroeidterreindeel", "onbegroeidterreindeel", "ondersteunendwegdeel", "ondersteunendwaterdeel"]:
    L_land += load_layer(n)

# old rendered water (keeps gap-fill under bridges) -- needed for the water region
def load_bin(n):
    p = os.path.join(SRC, n + ".bin")
    return np.fromfile(p, dtype=np.float32).reshape(-1, 3, 9).copy()
old = {n: load_bin(n) for n in ["water", "terrain", "streets", "green"]}

def tri_polys(a):
    xz = a[:, :, [0, 2]].astype(float)
    ring = np.concatenate([xz, xz[:, :1]], axis=1)
    return shapely.polygons(ring)

def area2d(a):
    p = a[:, :, [0, 2]].astype(float)
    return 0.5 * np.abs((p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 2, 0] - p[:, 0, 0]) * (p[:, 1, 1] - p[:, 0, 1]))

ow = old["water"]; owp = tri_polys(ow)
ow_in = shapely.intersects(owp, SAMPLE) & (area2d(ow) > 1e-6)
OLD_W = unary_union(list(owp[ow_in])).intersection(SAMPLE)

W_bgt = U([g for g, p in L_water])
# old rendered water that BGT does not cover: only true holes (not BGT land/roads, which it used to paint over)
gap = OLD_W.difference(W_bgt.buffer(0.3)).difference(U([g for g, p in L_road + L_land]))
_br_fp = U([g for g, p in L_road if p.get("functie") != "voetpad op trap" and (p.get("relatieve_hoogteligging") or 0) > 0]
           + [g for g, p in load_layer("overbruggingsdeel")])
gap = U([p for p in polys(gap.buffer(-0.3).buffer(0.3)) if p.area > 5 and p.distance(_br_fp) < 2.0])   # gap-fill only under bridges
W = U([W_bgt, gap]).intersection(SAMPLE)
# bridges' road decks lie over water: not land
stairs_all = [(g, p) for g, p in L_road if p.get("functie") == "voetpad op trap"]
roads_all = [(g, p) for g, p in L_road if p.get("functie") != "voetpad op trap" and (p.get("relatieve_hoogteligging") or 0) == 0]
LAND = SAMPLE.difference(W)
W01, W03, W001 = W.buffer(0.1), W.buffer(0.3), W.buffer(0.01)
shapely.prepare(W01); shapely.prepare(W03); shapely.prepare(W); shapely.prepare(werf_ahn)
_wb = []
for ring in shapely.get_parts(shapely.get_parts(W.boundary)):
    c = shapely.get_coordinates(ring)
    if len(c) > 1: _wb.append(shapely.linestrings(np.stack([c[:-1], c[1:]], 1)))
WB_SEG = np.concatenate(_wb) if _wb else np.array([])
WB_TREE = STRtree(WB_SEG)
def water_dist(geom):
    i = np.atleast_1d(WB_TREE.query_nearest(geom))
    return float(shapely.distance(geom, WB_SEG[i]).min()) if not W.contains(geom.representative_point()) else 0.0
def water_nearest_pt(pt):
    i = np.atleast_1d(WB_TREE.query_nearest(pt))
    return np.asarray(shapely.get_coordinates(shapely.shortest_line(WB_SEG[i[0]], pt))[0])

# werf = BGT polygons lying mostly (>=50 %) on the AHN werf outline
werf_parts = []
for g, p in roads_all + L_land + stairs_all:
    if g.area > 0.5 and shapely.intersects(werf_ahn, g) and g.intersection(werf_ahn).area >= 0.5 * g.area: werf_parts.append(g)
# werven of the inner canals (Oudegracht, Nieuwegracht...): BGT has no werf polygons and the AHN outline above
# covers only part of the Oudegracht. A BGT polygon near narrow canal water is a werf when its ground is low:
# AHN dtm 0.5 m where we have it, else the old rendered mesh. Singel banks and the approved prison box are left out.
_dtm = np.load(os.path.join(ROOT, "data/processed/ahn_cache/dtm.npy")).astype(float); _dtm[_dtm > 1e30] = np.nan
_DH, _DW = _dtm.shape                                # grid origin scene (-280, -1070), 0.5 m
def _ahn_low(g):
    x0, z0, x1, z1 = g.bounds
    c0, c1 = int(max((x0 + 280) * 2, 0)), int(min((x1 + 280) * 2 + 1, _DW))
    r0, r1 = int(max((z0 + 1070) * 2, 0)), int(min((z1 + 1070) * 2 + 1, _DH))
    if c1 <= c0 or r1 <= r0: return None
    cc, rr = np.meshgrid(np.arange(c0, c1), np.arange(r0, r1))
    m = shapely.contains_xy(g, -280 + 0.5 * cc + 0.25, -1070 + 0.5 * rr + 0.25)
    v = _dtm[rr[m], cc[m]]; v = v[~np.isnan(v)]
    if len(v) < 4: return None
    f = (v < 2.2).mean()
    # mostly low, or a narrow strip along the water with a real low part (werf partly under trees/terraces)
    return bool((np.median(v) < 2.0 and f >= 0.6) or (f >= 0.3 and np.median(v) < 3.0 and 2 * g.area / g.length <= 8))
_om = np.concatenate([old[n] for n in ["terrain", "streets", "green"]]); _om = _om[area2d(_om) > 0.05]
_oy = _om[:, :, 1].mean(1); _otree = STRtree(shapely.points(_om[:, :, [0, 2]].mean(1)))
def _old_low(g):
    i = _otree.query(g, predicate="contains")
    return bool(np.median(_oy[i]) < 2.0 and (_oy[i] < 2.0).mean() >= 0.6) if len(i) >= 3 else False
_WIDE = U([q for q in polys(W.buffer(-9).buffer(9.5)) if q.area > 1000])   # Singel (wide, long water); small wide spots of the canals stay
_mainW = max(polys(W), key=lambda q: q.area)
_CORE = U([Polygon(r) for r in _mainW.interiors if Polygon(r).area > 10000]).difference(_WIDE.buffer(25)).difference(PRISON)
_Wb12 = W.buffer(12); shapely.prepare(_Wb12); _W05 = W.buffer(0.5); shapely.prepare(_CORE)
_CARWAY = ("rijbaan", "parkeer", "fiets", "woonerf", "ov-baan", "inrit")
_BUILD0B = U([q for q in polys(LAND.difference(U([g for g, p in L_road + L_land])).buffer(-0.1).buffer(0.1))
              if q.area > 4 and 2 * q.area / q.length >= 1.5]).buffer(0.3)
shapely.prepare(_BUILD0B)
WERF_LOW = []
for g, p in roads_all + L_land:
    if g.area < 2 or not shapely.intersects(_Wb12, g) or not _CORE.contains(g.representative_point()): continue
    if any(g is q for q in werf_parts): continue
    f = str(p.get("functie"))
    if any(k in f for k in _CARWAY) or g.boundary.intersection(_BUILD0B).length > 0.2 * g.length:
        continue                                      # streets and the strip in front of the houses stay at city level
    a = _ahn_low(g)
    if a is None:                                     # no AHN here (east part, Nieuwegracht): old mesh, or BGT geometry:
        w = 2 * g.area / g.length                     # a narrow strip running along the canal water is the werf
        a = (_old_low(g) and w <= 12) or (w <= 6 and g.boundary.intersection(_W05).length >= 0.3 * g.length / 2)
    if a: werf_parts.append(g); WERF_LOW.append(g)
# low paths: a narrow path along the water that a stair leads down to (towpath) is a werf too
_stairs_u = U([g for g, p in stairs_all])
LOW_PATHS = []
for g, p in roads_all:
    if g.area < 2 or not shapely.intersects(W01, g) or g.distance(_stairs_u) > 0.1: continue
    if 2 * g.area / max(g.length, 1e-6) > 4.0: continue          # mean width > 4 m: a street, not a towpath
    if g.boundary.intersection(W01).length < 0.3 * g.length / 2: continue   # must run along the water
    werf_parts.append(g); LOW_PATHS.append(g)
WERF = U(werf_parts).intersection(LAND)
WERF = U(polys(WERF))
# small BGT pieces enclosed by the werf (tree beds, kerbs between werf paths) belong to the werf too
_WB = WERF.buffer(0.15); shapely.prepare(_WB); n_encl = 0
for g, p in roads_all + L_land:
    if g.area > 150 or g.area < 0.2 or not shapely.intersects(_WB, g) or any(g is q for q in werf_parts): continue
    if any(k in str(p.get("functie")) for k in _CARWAY) or g.boundary.intersection(_BUILD0B).length > 0.2 * g.length: continue
    if g.boundary.intersection(_WB).length >= (0.6 if g.area > 40 else 0.5) * g.length:
        werf_parts.append(g); n_encl += 1
WERF = U(polys(U(werf_parts).intersection(LAND)))

ROADS = U([g for g, p in roads_all]).intersection(LAND).difference(WERF)
STAIRS = U([g for g, p in stairs_all]).intersection(LAND).difference(WERF)
SURF = U([g for g, p in L_road + L_land])
# gaps in BGT = buildings; thin gaps (mean width < 1.5 m) are quay walls / kerbs from layers we do not load: not objects
BUILD = U([p for p in polys(LAND.difference(SURF).buffer(-0.1).buffer(0.1)) if p.area > 4 and 2 * p.area / p.length >= 1.5])
# thin gaps that do not run along the water are free-standing walls (dividers on a slope or on the street)
DIV_H = 1.0
DIVIDERS = []
for p in polys(LAND.difference(SURF)):
    if p.area < 0.5 or 2 * p.area / p.length >= 1.5: continue
    if p.boundary.intersection(W03).length > 0.8 * p.length: continue   # lies wholly on the water edge: quay edge, not a divider
    DIVIDERS.append(p)
# no wall along the water: cut dividers into 2 m pieces and drop pieces near the water that run parallel to it
WB = W.boundary
def _along_water(q):
    if water_dist(q) > 3.0: return False
    r = q.minimum_rotated_rectangle; c = np.asarray(r.exterior.coords)[:4]
    e1, e2 = c[1] - c[0], c[2] - c[1]
    ax = e1 if np.hypot(*e1) >= np.hypot(*e2) else e2
    ax = ax / max(np.hypot(*ax), 1e-9)
    m = np.asarray(q.centroid.coords[0])
    q1 = water_nearest_pt(Point(*(m - ax)))
    q2 = water_nearest_pt(Point(*(m + ax)))
    d = q2 - q1; L = np.hypot(*d)
    if L < 1.0: return False                     # wall runs towards the water, not along it
    return abs(np.dot(d / L, ax)) > np.cos(np.radians(35))
import shapely.ops
_div = []
for p in DIVIDERS:
    x0, z0, x1, z1 = p.bounds
    X, Z = np.meshgrid(np.arange(np.floor(x0), x1 + 2, 2.0), np.arange(np.floor(z0), z1 + 2, 2.0))
    cells = shapely.box(X.ravel(), Z.ravel(), X.ravel() + 2, Z.ravel() + 2)
    for q in polys(shapely.get_parts(shapely.intersection(cells[shapely.intersects(cells, p)], p))):
        if q.area > 0.05 and not _along_water(q) and q.distance(STAIRS) > 0.3: _div.append(q)   # stair sides get their own walls
DIVIDERS = polys(U(_div))
# bridge heads (road on a bridge, BGT overbruggingsdeel) are objects too: no slope under a bridge
BRIDGE_FP = U([g for g, p in L_road if p.get("functie") != "voetpad op trap" and (p.get("relatieve_hoogteligging") or 0) > 0]
              + [g for g, p in load_layer("overbruggingsdeel")])
OBJ = U([ROADS, BUILD, BRIDGE_FP.intersection(LAND)]).difference(STAIRS)

S0 = LAND.intersection(W.buffer(CAP)).difference(WERF).difference(OBJ.buffer(STRIP)).difference(STAIRS)
S0 = U([p for p in polys(S0) if p.area > 0.5 and p.distance(W) < 0.05])
LOW = U([W, WERF])
# a stair that reaches the water or a werf/landing is its own ramp down to it; a stair lying only on grass is part of the slope
_st = [q for q in polys(STAIRS.difference(WERF).intersection(LAND)) if q.area > 0.3]
ST_OWN = [q for q in _st if q.distance(LOW) < 0.05]
S = U([S0] + [q for q in _st if q.distance(LOW) >= 0.05]).difference(WERF).intersection(LAND).difference(U(ST_OWN))
comps = [c for c in polys(S) if c.area > 0.3 and c.distance(LOW) < 0.05] + ST_OWN
S = U(comps)
CITY = LAND.difference(WERF).difference(S)
# divider walls only stand on slopes; small gaps on werven and in the city (tree pits, posts) get no walls
DIVIDERS = [d for d in DIVIDERS if d.distance(S) < 0.5]

# ---------------- height functions ----------------
BOXEDGE = SAMPLE.boundary.buffer(0.01)
LOWB = LOW.buffer(0.01)
comp_fn = []
for c in comps:
    b = c.boundary
    s0a = c.intersection(S0).area
    if s0a >= 0.5 * c.area:          # slope: 0.8 at the water, 3.0 at the high edge (a werf edge is neither)
        Lline = b.intersection(W001)
        Hline = b.difference(LOWB).difference(BOXEDGE)
        def f(xz, L=Lline, H=Hline):
            pts = shapely.points(xz)
            dl = shapely.distance(pts, L)
            dh = shapely.distance(pts, H) if not H.is_empty else np.full(len(xz), CAP)
            t = dl / np.maximum(dl + dh, 1e-6)
            return WERF_Z + (CITY_Z - WERF_Z) * np.clip(t, 0, 1)
    else:                            # stair on its own
        Lline = b.intersection(LOWB)   # straight ramp along its length
        bc = np.asarray(b.coords if b.geom_type == "LineString" else shapely.get_coordinates(b))
        dmax = max(float(shapely.distance(shapely.points(bc), Lline).max()), 0.3)
        def f(xz, L=Lline, dmax=dmax):
            dl = shapely.distance(shapely.points(xz), L)
            return WERF_Z + (CITY_Z - WERF_Z) * np.clip(dl / dmax, 0, 1)
    comp_fn.append(f)
comp_tree = STRtree(comps)

# old surfaces (outside the box) for heights across the box edge
def plane_h(tri, xz):
    p = tri[:, [0, 2]].astype(float); y = tri[:, 1].astype(float)
    v0, v1 = p[1] - p[0], p[2] - p[0]; d = v0[0] * v1[1] - v0[1] * v1[0]
    if abs(d) < 1e-12: return np.full(len(xz), y.mean())
    q = xz - p[0]
    l1 = (q[:, 0] * v1[1] - q[:, 1] * v1[0]) / d
    l2 = (v0[0] * q[:, 1] - v0[1] * q[:, 0]) / d
    return y[0] + l1 * (y[1] - y[0]) + l2 * (y[2] - y[0])

REG = {"water": W, "werf": WERF, "slope": S, "city": CITY}

# ---------------- remove old geometry inside the box, cut at the box ----------------
def cut_outside(a):
    keep = []
    ar = area2d(a)
    c = a[:, :, [0, 2]].mean(1)
    vert = ar < 1e-6
    vin = shapely.contains_xy(SAMPLE, c[:, 0], c[:, 1])
    keep.append(a[vert & ~vin])
    tp = tri_polys(a)
    inter = shapely.intersects(tp, SAMPLE) & ~vert
    keep.append(a[~vert & ~inter])
    nin = 0
    for i in np.where(inter)[0]:
        t = a[i]
        rest = tp[i].difference(SAMPLE)
        for pc in polys(rest):
            for tr in shapely.get_parts(shapely.constrained_delaunay_triangles(pc)):
                xz = np.asarray(tr.exterior.coords)[:3]
                y = plane_h(t, xz)
                o = np.repeat(t[:1], 3, 0).copy()
                o[:, 0] = xz[:, 0]; o[:, 2] = xz[:, 1]; o[:, 1] = y
                o[:, 3:9] = t[0, 3:9]
                keep.append(o[None])
        nin += 1
    return np.concatenate(keep).astype(np.float32), nin

old_tree = {}
for n in ["streets", "green", "terrain", "water"]:
    a = old[n]
    nv = area2d(a) > 1e-6
    a = a[nv]
    tp = tri_polys(a)
    old_tree[n] = (a, tp, STRtree(tp))

def old_surface_h(xz):
    """top old surface height at points (outside the box)."""
    h = np.full(len(xz), np.nan)
    pts = shapely.points(xz)
    for n in ["streets", "green", "terrain", "water"]:
        a, tp, tr = old_tree[n]
        pi, ti = tr.query(pts, predicate="intersects")
        for k, j in zip(pi, ti):
            v = plane_h(a[j], xz[k:k + 1])[0]
            if np.isnan(h[k]) or v > h[k]: h[k] = v
    return h

def old_lookup(cent, layers):
    """colour + layer of the old surface under each point (first hit in layer order)."""
    col = np.full((len(cent), 3), np.nan, np.float32); lay = np.full(len(cent), -1)
    pts = shapely.points(cent)
    for li, n in enumerate(layers):
        a, tp, tr = old_tree[n]
        todo = np.where(lay < 0)[0]
        if not len(todo): break
        pi, ti = tr.query(pts[todo], predicate="intersects")
        for k, j in zip(pi, ti):
            kk = todo[k]
            if lay[kk] < 0: lay[kk] = li; col[kk] = a[j, 0, 6:9]
    return col, lay

# ---------------- triangulate regions ----------------
FEATS = [g for g, p in roads_all + stairs_all + L_land] + polys(BUILD)
FEATS = [f for f in FEATS if not f.is_empty]
FEAT_TREE = STRtree(FEATS)
# BGT layers overlap: each spot goes to the first feature only (no z-fighting); done once, locally
_fno = []
for k, f in enumerate(FEATS):
    prev = [j for j in FEAT_TREE.query(f, predicate="intersects") if j < k]
    _fno.append(f.difference(U([FEATS[j] for j in prev])) if prev else f)
FEATS = _fno
FEAT_TREE = STRtree(FEATS)
TILE = 100.0

def split_feats(g):
    """region -> pieces along every BGT polygon boundary (colours follow BGT); 100 m tiles keep it local."""
    out = []
    x0, z0, x1, z1 = g.bounds
    for tx in np.arange(np.floor(x0 / TILE) * TILE, x1, TILE):
        for tz in np.arange(np.floor(z0 / TILE) * TILE, z1, TILE):
            try: R = shapely.clip_by_rect(g, tx, tz, tx + TILE, tz + TILE)
            except shapely.errors.GEOSException: R = g.intersection(box(tx, tz, tx + TILE, tz + TILE))
            if R.is_empty: continue
            if not R.is_valid: R = R.buffer(0)
            for p in polys(R):
                idx = FEAT_TREE.query(p, predicate="intersects")
                for k in idx:
                    out += polys(p.intersection(FEATS[k]))
                rest = p.difference(U([FEATS[k] for k in idx])) if len(idx) else p
                out += polys(rest)
    return [q for q in out if q.area > 1e-4]

def tris_of(ps, grid=False):
    """triangles (n,3,2) and the piece index of each."""
    xz_all, pid_all = [], []
    for pi_, p in enumerate(ps):
        parts = [p]
        if grid:
            x0, z0, x1, z1 = p.bounds
            xs = np.arange(np.floor(x0), np.ceil(x1) + GRID, GRID); zs = np.arange(np.floor(z0), np.ceil(z1) + GRID, GRID)
            if len(xs) > 2 or len(zs) > 2:
                X, Z = np.meshgrid(xs[:-1], zs[:-1]); X = X.ravel(); Z = Z.ravel()
                cells = shapely.box(X, Z, X + GRID, Z + GRID)
                cells = cells[shapely.intersects(cells, p)]
                parts = polys(shapely.get_parts(shapely.intersection(cells, p)))
        parts = [q for q in parts if q.area > 1e-5]
        if not parts: continue
        tr = shapely.get_parts(shapely.constrained_delaunay_triangles(np.array(parts, dtype=object)))
        tr = [t for t in tr if t.geom_type == "Polygon" and t.area > 1e-7]
        if not tr: continue
        xz = shapely.get_coordinates(np.array(tr, dtype=object)).reshape(-1, 4, 2)[:, :3]
        xz_all.append(xz); pid_all.append(np.full(len(xz), pi_))
    if not xz_all: return np.zeros((0, 3, 2)), np.zeros(0, int)
    return np.concatenate(xz_all), np.concatenate(pid_all)

def h_region(name, xz, reach=0.02):
    if name == "water": return np.full(len(xz), WATER_Z)
    if name == "werf": return np.full(len(xz), WERF_Z)
    if name == "city": return np.full(len(xz), CITY_Z)
    h = np.full(len(xz), CITY_Z)
    pts = shapely.points(xz)
    pi, ci = comp_tree.query(pts, predicate="dwithin", distance=reach)
    done = np.zeros(len(xz), bool)
    for c in np.unique(ci):
        k = pi[(ci == c)]; k = k[~done[k]]
        if len(k): h[k] = comp_fn[c](xz[k]); done[k] = True
    return h

def make_surface(xz3, h3, col, normal_up=True, hfun=None):
    n = len(xz3)
    o = np.zeros((n, 3, 9), np.float32)
    o[:, :, 0] = xz3[:, :, 0]; o[:, :, 2] = xz3[:, :, 1]; o[:, :, 1] = h3
    e1 = o[:, 1, :3] - o[:, 0, :3]; e2 = o[:, 2, :3] - o[:, 0, :3]
    cr = np.cross(e1, e2)
    flip = cr[:, 1] < 0
    o[flip] = o[flip][:, [0, 2, 1]]; cr[flip] = -cr[flip]
    nrm = cr / np.maximum(np.linalg.norm(cr, axis=1, keepdims=True), 1e-9)
    o[:, :, 3:6] = nrm[:, None, :]
    if hfun is not None:             # smooth shading on slopes: vertex normal from the height gradient
        v = o[:, :, [0, 2]].reshape(-1, 2).astype(float); e = 0.05
        gx = (hfun(v + [e, 0]) - hfun(v - [e, 0])) / (2 * e); gz = (hfun(v + [0, e]) - hfun(v - [0, e])) / (2 * e)
        vn = np.stack([-gx, np.ones_like(gx), -gz], 1); vn /= np.linalg.norm(vn, axis=1, keepdims=True)
        o[:, :, 3:6] = vn.reshape(-1, 3, 3)
    o[:, :, 6:9] = col[:, None, :]
    return o

new = {"water": [], "terrain": [], "streets": [], "green": []}
reg_tris = {}
med = {n: np.median(old[n][:, 0, 6:9], axis=0) for n in old}
for name, g in REG.items():
    ps = polys(g) if name == "water" else split_feats(g)
    xz3, pid = tris_of(ps, grid=(name == "slope"))
    if not len(xz3): continue
    h3 = h_region(name, xz3.reshape(-1, 2)).reshape(-1, 3)
    reg_tris[name] = (xz3, h3)
    rep = np.array([q.representative_point().coords[0] for q in ps])
    if name == "water":
        pc, pl = old_lookup(rep, ["water"])
        pc[pl < 0] = med["water"]
        new["water"].append(make_surface(xz3, h3, pc[pid]))
    else:
        layers = ["streets", "green", "terrain"]
        pc, pl = old_lookup(rep, layers)
        pc[pl < 0] = med["terrain"]; pl[pl < 0] = 2
        if name == "slope":            # a slope is grass (BGT bank/erf/green bits interlock in steps); stairs keep their own colour
            st = np.array([not STAIRS.buffer(0.05).contains(q.representative_point()) for q in ps])
            pc[st] = med["green"]; pl[st] = 1
        col, lay = pc[pid], pl[pid]
        for li, n in enumerate(layers):
            m = lay == li
            if m.any(): new[n].append(make_surface(xz3[m], h3[m], col[m], hfun=(lambda v: h_region("slope", v, reach=0.5)) if name == "slope" else None))

# ---------------- walls between neighbours of different height ----------------
reg_names = list(REG.keys())
def which_region(pts_xz):
    r = np.full(len(pts_xz), -1)
    for i, n in enumerate(reg_names):
        m = (r < 0) & shapely.contains_xy(REG[n], pts_xz[:, 0], pts_xz[:, 1])
        r[m] = i
    return r

def boundary_edges(xz3, h3):
    e = np.concatenate([np.stack([xz3[:, i], xz3[:, (i + 1) % 3]], 1) for i in range(3)])
    hh = np.concatenate([np.stack([h3[:, i], h3[:, (i + 1) % 3]], 1) for i in range(3)])
    k = np.round(e, 4).reshape(-1, 4)
    first = (k[:, 0] < k[:, 2]) | ((k[:, 0] == k[:, 2]) & (k[:, 1] <= k[:, 3]))
    ks = np.where(first[:, None], k, k[:, [2, 3, 0, 1]])
    _, inv, cnt = np.unique(ks, axis=0, return_inverse=True, return_counts=True)
    once = cnt[inv.ravel()] == 1
    return e[once], hh[once]

walls = []
n_box_skirt = 0
for name, (xz3, h3) in reg_tris.items():
    e, hh = boundary_edges(xz3, h3)
    a, b = e[:, 0], e[:, 1]
    d = b - a; L = np.hypot(d[:, 0], d[:, 1]); ok = L > 1e-4
    a, b, d, L, hh = a[ok], b[ok], d[ok], L[ok], hh[ok]
    nrm = np.stack([-d[:, 1], d[:, 0]], 1) / L[:, None]
    m = (a + b) / 2
    own = REG[name]
    probe = m + nrm * 0.03
    inside_own = shapely.contains_xy(own, probe[:, 0], probe[:, 1])
    nrm[inside_own] *= -1                          # outward normal
    probe = m + nrm * 0.03
    rid = which_region(probe)
    nb = np.full((len(a), 2), np.nan)
    for i, n in enumerate(reg_names):
        k = rid == i
        if k.any():
            nb[k, 0] = h_region(n, a[k]); nb[k, 1] = h_region(n, b[k])
    outside = (rid < 0) & ~shapely.contains_xy(SAMPLE, probe[:, 0], probe[:, 1])
    if outside.any():
        oa = old_surface_h(a[outside] + nrm[outside] * 0.03); ob = old_surface_h(b[outside] + nrm[outside] * 0.03)
        nb[outside, 0] = oa; nb[outside, 1] = ob
    ok = ~np.isnan(nb).any(1)
    a, b, hh, nb, nrm, outside = a[ok], b[ok], hh[ok], nb[ok], nrm[ok], outside[ok]
    top, bot, nn = hh.copy(), nb.copy(), nrm.copy()
    flipm = outside & (bot > top + EPS_H).all(1)      # box edge: old side higher -> skirt faces inward
    top[flipm], bot[flipm] = nb[flipm], hh[flipm]; nn[flipm] *= -1
    keep = (top > bot + EPS_H).any(1)
    a, b, top, bot, nn = a[keep], b[keep], top[keep], bot[keep], nn[keep]
    n_box_skirt += int((outside[keep]).sum())
    t = np.maximum(top, bot); lo = np.minimum(top, bot)
    A = np.stack([a[:, 0], lo[:, 0], a[:, 1]], 1); B_ = np.stack([b[:, 0], lo[:, 1], b[:, 1]], 1)
    Bt = np.stack([b[:, 0], t[:, 1], b[:, 1]], 1); At = np.stack([a[:, 0], t[:, 0], a[:, 1]], 1)
    nv = np.stack([nn[:, 0], np.zeros(len(nn)), nn[:, 1]], 1)
    for P in (np.stack([A, B_, Bt], 1), np.stack([A, Bt, At], 1)):
        cr = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        good = np.linalg.norm(cr, axis=1) > 1e-8
        fl = (cr * nv).sum(1) < 0
        P[fl] = P[fl][:, [0, 2, 1]]
        o = np.zeros((good.sum(), 3, 9), np.float32)
        o[:, :, 0:3] = P[good]; o[:, :, 3:6] = nv[good][:, None, :]; o[:, :, 6:9] = WALL_COL
        walls.append(o)
# ---- divider walls: extruded BGT gap outline, DIV_H above the ground it stands on ----
def ground_at(xz):
    r = which_region(xz); h = np.full(len(xz), CITY_Z)
    miss = np.where(r < 0)[0]
    if len(miss):                    # points on a region boundary: take the nearest land region
        pts = shapely.points(xz[miss])
        land = [i for i, n in enumerate(reg_names) if n != "water"]
        d = np.stack([shapely.distance(pts, REG[reg_names[i]]) for i in land], 1)
        r[miss] = np.array(land)[d.argmin(1)]
    for i, n in enumerate(reg_names):
        k = r == i
        if k.any(): h[k] = h_region(n, xz[k], reach=0.5)
    return h
n_div = 0
for p in DIVIDERS:
    ring = shapely.segmentize(p.exterior, 0.5)
    xy = np.asarray(ring.coords)
    g0 = ground_at(xy)
    for i in range(len(xy) - 1):
        a_, b_ = xy[i], xy[i + 1]; d = b_ - a_; L = np.hypot(*d)
        if L < 1e-4: continue
        n2 = np.array([-d[1], d[0]]) / L
        if p.contains(Point(*((a_ + b_) / 2 + n2 * 0.01))): n2 = -n2
        A = (a_[0], g0[i] - 0.05, a_[1]); B = (b_[0], g0[i + 1] - 0.05, b_[1])
        Bt = (b_[0], g0[i + 1] + DIV_H, b_[1]); At = (a_[0], g0[i] + DIV_H, a_[1])
        nv = np.array((n2[0], 0.0, n2[1]))
        for tri in [(A, B, Bt), (A, Bt, At)]:
            q = np.array(tri); cr = np.cross(q[1] - q[0], q[2] - q[0])
            if np.dot(cr, nv) < 0: q = q[[0, 2, 1]]
            o = np.zeros((1, 3, 9), np.float32); o[0, :, 0:3] = q; o[0, :, 3:6] = nv; o[0, :, 6:9] = WALL_COL
            walls.append(o)
    cap, _ = tris_of([shapely.segmentize(p, 0.5)])
    if len(cap):
        hc = ground_at(cap.reshape(-1, 2)).reshape(-1, 3) + DIV_H
        walls.append(make_surface(cap, hc, np.repeat(WALL_COL[None], len(cap), 0)))
    n_div += 1
walls = np.concatenate(walls) if walls else np.zeros((0, 3, 9), np.float32)

# ---------------- write ----------------
os.makedirs(OUT, exist_ok=True)
for f in os.listdir(SRC):
    if f.endswith((".json", ".bin")):
        dst = os.path.join(OUT, f)
        if os.path.exists(dst): os.remove(dst)
        if f in ("terrain.bin", "streets.bin", "green.bin", "water.bin", "trees.json"): continue
        if f.startswith(("bank", "ground", "bridge_report")): continue   # old layers the page does not load
        os.link(os.path.join(SRC, f), dst)
# pilot layer (src/pilot.js): its hand-built werf ribbons sit at the old levels (werf 1.3, street 4.81) and clash
# with the rebuilt banks; mark the werf as baked in (werf_source 'ahn' skips the ribbons) and use the new levels.
_pj = json.load(open(os.path.join(SRC, "pilot.json")))
_pj["werf_source"] = "ahn"
_pj["werf_arches"] = []      # doors placed along the old werfmuur line: drop
_pj["bridges"] = []          # hand-built pilot bridges: BGT bridges are in bridges.bin
_pj["levels"] = dict(_pj.get("levels", {}), water=WATER_Z, wharf=WERF_Z, street=CITY_Z)
_dst = os.path.join(OUT, "pilot.json")
if os.path.exists(_dst): os.remove(_dst)
json.dump(_pj, open(_dst, "w"))
def tri_area3d(a):
    e1 = a[:, 1, :3].astype(np.float64) - a[:, 0, :3]; e2 = a[:, 2, :3].astype(np.float64) - a[:, 0, :3]
    return 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1)

stats = {}
for n in ["water", "terrain", "streets", "green"]:
    kept, ncut = cut_outside(old[n])
    parts = [kept] + new[n] + ([walls] if n == "terrain" else [])
    arr = np.concatenate(parts).astype(np.float32)
    big = tri_area3d(arr) >= MIN_TRI_AREA
    arr = arr[big]
    arr.tofile(os.path.join(OUT, n + ".bin"))
    stats[n] = {"old": len(old[n]), "kept_outside": len(kept), "cut_at_box": ncut, "new_inside": int(sum(len(x) for x in new[n])),
                "slivers_dropped": int((~big).sum()), "written": len(arr)}
json.dump(SIMPL_LOG, open(os.path.join(OUT, "simplify_log.json"), "w"), indent=1)

# ---- bridges in the box: shift each bridge so its deck meets the city level ----
br = np.fromfile(os.path.join(SRC, "bridges.bin"), np.float32).reshape(-1, 3, 9).copy()
bc = br[:, :, [0, 2]].mean(1)
bin_ = shapely.contains_xy(SAMPLE.buffer(20), bc[:, 0], bc[:, 1])
fp = [Polygon(t[:, [0, 2]]).buffer(0.3) for t in br[bin_] if area2d(t[None])[0] > 1e-4]
n_br = 0
if fp:
    bridges_g = polys(unary_union(fp))
    for bg in bridges_g:
        if not bg.intersects(SAMPLE): continue
        m = bin_ & shapely.contains_xy(bg, bc[:, 0], bc[:, 1])
        up = m & (br[:, 0, 4] > 0.9)
        if not up.any(): continue
        dy = CITY_Z + 0.06 - float(np.median(br[up][:, :, 1]))   # deck just above the street: no z-fighting
        br[m, :, 1] += dy; n_br += 1
dst = os.path.join(OUT, "bridges.bin"); os.remove(dst); br.tofile(dst)

# ---- buildings in the box: move each building as a whole so its base sits on the new ground ----
meta = json.load(open(os.path.join(SRC, "buildings_meta.json")))
moves = {}
# old ground around each building (old surface mesh): a building with underground walls (garage) has a base far
# below the street; moving it by its base would lift the whole building into the air
_os = np.concatenate([old[n] for n in ["terrain", "streets", "green"]]); _os = _os[area2d(_os) > 1e-4]
_oc = _os[:, :, [0, 2]].mean(1); _oyy = _os[:, :, 1].mean(1)
_otr = STRtree(shapely.points(_oc))
n_under = 0
for b in meta:
    if not SAMPLE.contains(Point(b["cx"], b["cz"])): continue
    r = which_region(np.array([[b["cx"], b["cz"]]]))[0]
    lvl = WERF_Z if r == 1 else CITY_Z
    ref = b["base"]
    i = _otr.query(box(b["minx"] - 3, b["minz"] - 3, b["maxx"] + 3, b["maxz"] + 3))
    if len(i):
        g0 = float(np.median(_oyy[i]))
        if ref < g0 - 1.0: ref = g0; n_under += 1
    dy = round(lvl - ref, 3)
    if abs(dy) < 0.01: continue
    moves.setdefault(b["cell"], []).append((b, dy))
for cell, lst in moves.items():
    for kind, k0, kn in (("w", "w0", "wn"), ("r", "r0", "rn")):
        f = os.path.join(SRC, f"cell_{cell}_{kind}.bin")
        a = np.fromfile(f, np.float32)
        a = a.reshape(-1, 3, 9).copy()
        for b, dy in lst:
            a[b[k0]:b[k0] + b[kn], :, 1] += dy
        dst = os.path.join(OUT, f"cell_{cell}_{kind}.bin"); os.remove(dst); a.tofile(dst)
    for b, dy in lst:
        b["base"] = round(b["base"] + dy, 3); b["top"] = round(b["top"] + dy, 3)
dst = os.path.join(OUT, "buildings_meta.json"); os.remove(dst); json.dump(meta, open(dst, "w"), separators=(",", ":"))
n_bld = sum(len(v) for v in moves.values())

trees = json.load(open(os.path.join(SRC, "trees.json")))
tx = np.array([[t["x"], t["z"]] for t in trees])
tin = shapely.contains_xy(SAMPLE, tx[:, 0], tx[:, 1])
rid = which_region(tx[tin])
hh = np.full(tin.sum(), CITY_Z)
for i, n in enumerate(reg_names):
    k = rid == i
    if k.any(): hh[k] = h_region(n, tx[tin][k])
for t, h in zip([t for t, m in zip(trees, tin) if m], hh): t["y"] = round(float(h), 3)
for t in trees: t.pop("lv", None)
json.dump(trees, open(os.path.join(OUT, "trees.json"), "w"))

stats.update({"werf_enclosed": n_encl, "buildings_with_underground": n_under, "werf_low_polys": len(WERF_LOW), "werf_area": round(WERF.area), "dividers": n_div, "bridges_moved": n_br, "buildings_moved": n_bld,
    "areas_m2": {n: round(REG[n].area) for n in REG},
    "werf_bgt_polys": len(werf_parts), "low_paths": len(LOW_PATHS), "stairs_m2": round(STAIRS.area), "slope_parts": len(comps),
    "wall_tris": len(walls), "box_skirt_edges": n_box_skirt, "trees_in_box": int(tin.sum()),
})
print(json.dumps(stats, indent=1))
