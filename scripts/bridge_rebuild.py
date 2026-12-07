"""Rebuild chosen bridges as ONE whole piece (sample data only).

usage: python3 scripts/bridge_rebuild.py <data_dir> <x,z> [<x,z> ...]   (scene coords of the deck)

For each bridge: all old triangles of its group are removed from bridges.bin; a new bridge
is built on the BGT bridge outline (oriented rectangle), stretched along the span until both
ends stand on city ground (+3.0). Along the span centre line every water interval gets an
arch and every werf interval a passage (crown >= +2.6); a werf floor (+0.8) runs through it.
Reads bridges.orig.bin (made on the first run), so the script can be re-run.
"""
import sys, os, json, math, shutil
import numpy as np, shapely
from shapely.geometry import Polygon, Point, LineString, shape, box
from shapely.ops import unary_union
from shapely import affinity
import mapbox_earcut as earcut

D = sys.argv[1]
TARGETS = [tuple(map(float, a.split(","))) for a in sys.argv[2:]]
# point fixes (owner's spots), matched to a target within 6 m:
#   CLEAN: drop every old bridge triangle within 5 m of the deck (walls that broke off the old deck)
#   BGTRECT: build the rectangle from the BGT deck only (the old rendered deck is skewed)
#   OPEN: outline mode without thin slivers of the BGT outline (a sliver along the bank becomes a loose wall)
#   SQUARE: rectangle square to the canal (span across the water), not the minimum rectangle of a skew deck
def _pts(v): return [tuple(map(float, q.split(","))) for q in os.environ.get(v, "").split(";") if q]
CLEAN, BGTRECT, SQUARE, OPEN = _pts("CLEAN"), _pts("BGTRECT"), _pts("SQUARE"), _pts("OPEN")
def _near(L, x, z): return any(math.hypot(x - a, z - b) < 6 for a, b in L)
CLEANZ = []
WATER_Z, WERF_Z, CITY_Z = 0.5, 0.8, 3.0
DECK = CITY_Z + 0.06
WERF_CROWN = 2.65                    # clear passage over the werf: crown >= +2.6
DECK_COL = (0.800, 0.769, 0.702); BRICK = (0.612, 0.533, 0.471)
RAW = "/Users/Kos/projects/utrecht isometric map/utrecht-isometric/data/raw/bgt"
OX, OY = 136680.0, 455680.0

def load(n): return np.fromfile(os.path.join(D, n), np.float32).reshape(-1, 3, 9)
def area2(t):
    a = t[:, 1, [0, 2]] - t[:, 0, [0, 2]]; b = t[:, 2, [0, 2]] - t[:, 0, [0, 2]]
    return 0.5 * np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
def footprint(t):
    t = t[area2(t) > 1e-4]
    return unary_union(shapely.polygons(t[:, :, [0, 2]].astype(float)).tolist()).buffer(0.05).buffer(-0.05)
def parts(g): return [p for p in (g.geoms if hasattr(g, "geoms") else [g]) if p.geom_type == "Polygon" and not p.is_empty]

orig = os.path.join(D, "bridges.orig.bin")
if not os.path.exists(orig): shutil.copy(os.path.join(D, "bridges.bin"), orig)
br = np.fromfile(orig, np.float32).reshape(-1, 3, 9)
ter = load("terrain.bin"); wat = load("water.bin")
WAT = footprint(wat)
wm = (np.abs(ter[:, :, 1] - WERF_Z) < 0.12).all(1)
WERF = footprint(ter[wm])
werf_col = tuple(float(c) for c in np.median(ter[wm][:, 0, 6:9], axis=0))

def cur(name, hl=True):
    best = {}
    for f in json.load(open(os.path.join(RAW, name + ".geojson")))["features"]:
        p = f["properties"]; k = (p.get("tijdstip_registratie") or "", p.get("lv_publicatiedatum") or "")
        if p["lokaal_id"] not in best or k > best[p["lokaal_id"]][0]: best[p["lokaal_id"]] = (k, f)
    out = []
    for _, f in best.values():
        p = f["properties"]
        if p.get("eind_registratie") or (hl and not (p.get("relatieve_hoogteligging") or 0) > 0): continue
        g = shape(f["geometry"]); g = g if g.is_valid else g.buffer(0)
        out.append(shapely.transform(g, lambda c: np.column_stack([c[:, 0] - OX, -(c[:, 1] - OY)])))
    return out
BGT = unary_union(cur("overbruggingsdeel", False))   # the bridge deck itself; roads on it (wegdeel) spill onto the streets

up = br[:, :, 4].mean(1) > 0.9
fp = unary_union([Polygon(t[:, [0, 2]]).buffer(0.3) for t in br[up]])
groups = parts(fp)
bc = br[:, :, [0, 2]].mean(1)
drop = np.zeros(len(br), bool)
out = []          # list of (tris[n,3,3], normal, colour)

def add(tris, n, col, both=True):
    tris = np.asarray(tris, float).reshape(-1, 3, 3)
    out.append((tris, n, col))
    if both: out.append((tris[:, ::-1, :], -np.asarray(n, float), col))

def tri_poly(pg, y, col):
    ext = np.array(pg.exterior.coords)[:, :2]; vl = [ext]; rl = [len(ext)]
    for h in pg.interiors: h2 = np.array(h.coords)[:, :2]; vl.append(h2); rl.append(len(h2))
    v2 = np.vstack(vl)
    idx = np.array(earcut.triangulate_float64(v2, np.cumsum(rl).astype(np.uint32)), dtype=np.int32).reshape(-1, 3)
    p3 = np.column_stack([v2[:, 0], np.full(len(v2), y), v2[:, 1]])
    t = p3[idx]   # both windings, both lit as facing up (a flat deck seen from above)
    out.append((t, (0, 1, 0), col)); out.append((t[:, ::-1, :], (0, 1, 0), col))

def outline_bridge(sh, ext=None):
    # ext: werf strips the bridge has to span (deck reaches the werfmuur, passage underneath)
    if ext is not None and not ext.is_empty:
        tri_poly_floor = [q for q in parts(ext.buffer(0.3).intersection(WERF.buffer(0.3)))]
        for q in tri_poly_floor: tri_poly(q, WERF_Z + 0.01, werf_col)
        UNDER.append(ext.buffer(0.3))
        sh = unary_union([sh, ext]).buffer(0.05).buffer(-0.05)
    sh = sh.simplify(0.3)
    WERFB = WERF.buffer(0.5)
    for pg in parts(sh):
        tri_poly(pg, DECK, DECK_COL)
        cc = np.array(pg.exterior.coords)
        for i in range(len(cc) - 1):
            a0, b0 = cc[i], cc[i + 1]; L0 = float(np.hypot(*(b0 - a0)))
            if L0 < 0.5: continue
            mid = Point(*((a0 + b0) / 2))
            onwater = WAT.buffer(0.5).contains(mid); onwerf = WERFB.contains(mid)
            if not (onwater or onwerf): continue          # sides over water / werf only; land edges join the street
            d = (b0 - a0) / L0
            wf = LineString([a0, b0]).intersection(WERFB.difference(WAT))
            # an arch only where the water runs THROUGH the edge: wet 4 m on both sides (not a strip along the bank)
            nn = np.array([d[1], -d[0]]) if 'd' in dir() else None
            _d = (b0 - a0) / L0; _n = np.array([_d[1], -_d[0]])
            _ss = np.arange(0.0, L0 + 1e-6, 0.25)
            _ok = [all(WAT.contains(Point(*(a0 + _d * t_ + _n * o_))) for o_ in (1.5, -1.5, 4.0, -4.0)) and WAT.contains(Point(*(a0 + _d * t_))) for t_ in _ss]
            _segs = []; _st = None
            for t_, o_ in zip(_ss, _ok):
                if o_ and _st is None: _st = t_
                if not o_ and _st is not None: _segs.append((_st, t_)); _st = None
            if _st is not None: _segs.append((_st, _ss[-1]))
            wet = unary_union([LineString([a0 + _d * x0, a0 + _d * x1]) for x0, x1 in _segs if x1 - x0 > 0.3]) if _segs else LineString()
            ops = []
            for w in (wet.geoms if hasattr(wet, "geoms") else [wet]):
                if w.is_empty or w.geom_type != "LineString" or w.length < 2.5: continue
                ss = sorted(float(np.dot(np.array(q) - a0, d)) for q in w.coords)
                w0, w1 = ss[0], ss[-1]; k = max(1, math.ceil((w1 - w0 - 0.6) / 16.0)); pier = 1.2 if k > 1 else 0.0
                ow = (w1 - w0 - 0.6 - pier * (k - 1)) / k
                if ow < 1.5: continue
                for j in range(k):
                    o0 = w0 + 0.3 + j * (ow + pier); apex = DECK - 0.5
                    ops.append(Polygon(arch(o0, o0 + ow, max(WATER_Z + 0.3, apex - min(ow / 2, 1.8)), apex, WATER_Z - 0.1)))
            for w in (wf.geoms if hasattr(wf, "geoms") else [wf]):
                if w.is_empty or w.geom_type != "LineString" or w.length < 1.2: continue
                ss = sorted(float(np.dot(np.array(q) - a0, d)) for q in w.coords)
                o0, o1 = ss[0] + 0.2, ss[-1] - 0.2
                if o1 - o0 >= 0.8:
                    ops.append(Polygon(arch(o0, o1, WERF_CROWN - min(0.25, (o1 - o0) / 4), WERF_CROWN, WERF_Z - 0.05)))
                    PASS.append(dict(a=list(a0 + d * (o0 + o1) / 2 + np.array([d[1], -d[0]]) * 3), b=list(a0 + d * (o0 + o1) / 2 - np.array([d[1], -d[0]]) * 3), u=(o0, o1), outline=True))
            face = Polygon([(0, WATER_Z - 0.1), (L0, WATER_Z - 0.1), (L0, DECK), (0, DECK)])
            if ops: face = face.difference(unary_union(ops))
            n3 = (d[1], 0.0, -d[0])
            for fp_ in parts(face):
                ext = np.array(fp_.exterior.coords)[:, :2]; vl = [ext]; rl = [len(ext)]
                for h in fp_.interiors: h2 = np.array(h.coords)[:, :2]; vl.append(h2); rl.append(len(h2))
                v2 = np.vstack(vl)
                idx = np.array(earcut.triangulate_float64(v2, np.cumsum(rl).astype(np.uint32)), dtype=np.int32).reshape(-1, 3)
                p3 = np.column_stack([a0[0] + d[0] * v2[:, 0], v2[:, 1], a0[1] + d[1] * v2[:, 0]])
                add(p3[idx], n3, BRICK)

def arch(u0, u1, spring, apex, bottom, n=14):
    r = (u1 - u0) / 2; m = (u0 + u1) / 2; rise = apex - spring
    pts = [(u0, bottom), (u0, spring)]
    for k in range(1, n):
        a = math.pi - math.pi * k / n
        pts.append((m + r * math.cos(a), spring + rise * math.sin(a)))
    return pts + [(u1, spring), (u1, bottom)]

report = []
RECTS = []
CORR = []     # werf passages stretched 5 m out on both sides: no walls standing on the werf there
PASS = []
UNDER = []    # the passage itself: nothing may stand between the werf floor and the vault
for tx_, tz_ in TARGETS:
    G = min(groups, key=lambda g: g.distance(Point(tx_, tz_)))
    m = shapely.contains_xy(G.buffer(1.0), bc[:, 0], bc[:, 1])
    deck0 = G.buffer(-0.3)
    b = BGT.intersection(deck0.buffer(4.0))
    bp = [q for q in parts(b) if q.area > 1 and q.intersection(deck0.buffer(0.5)).area >= 0.5 * q.area]   # BGT pieces of THIS bridge, not the streets it joins
    shape_ = unary_union(bp + [deck0]) if not (_near(BGTRECT, tx_, tz_) and bp) else unary_union(bp)
    if _near(CLEAN, tx_, tz_): CLEANZ.append(unary_union(bp + [deck0]).buffer(5.0))
    rect = shape_.minimum_rotated_rectangle
    if _near(SQUARE, tx_, tz_):
        wr = WAT.intersection(Point(tx_, tz_).buffer(30)).minimum_rotated_rectangle
        wc = list(wr.exterior.coords); w1 = np.subtract(wc[1], wc[0]); w2 = np.subtract(wc[2], wc[1])
        wd = w1 if np.linalg.norm(w1) > np.linalg.norm(w2) else w2      # canal direction
        ang = math.degrees(math.atan2(wd[1], wd[0]))
        sw = shape_.intersection(WAT.buffer(0.5)); o_ = sw.centroid     # width from the part over the water; the ends stretch to the street
        rect = affinity.rotate(affinity.rotate(sw, -ang, origin=o_).envelope, ang, origin=o_)
    c = rect.centroid; cs = list(rect.exterior.coords)
    e1 = np.subtract(cs[1], cs[0]); e2 = np.subtract(cs[2], cs[1])
    # span axis = the rectangle axis whose ends are NOT in water (bank to bank)
    def ends_dry(e):
        d = e / np.linalg.norm(e); L = np.linalg.norm(e) / 2 + 1.0
        return sum(not WAT.contains(Point(c.x + s * d[0] * L, c.y + s * d[1] * L)) for s in (-1, 1))
    S = e1 if ends_dry(e1) >= ends_dry(e2) else e2
    sx, sy = S / np.linalg.norm(S); tx, ty = -sy, sx
    co = [(x - c.x, y - c.y) for x, y in cs]
    us = [x * sx + y * sy for x, y in co]; vs = [x * tx + y * ty for x, y in co]
    umin, umax, vmin, vmax = min(us), max(us), min(vs), max(vs)
    P = lambda u, v: (c.x + sx * u + tx * v, c.y + sy * u + ty * v)
    # classify the centre line (and both side lines) every 0.25 m, stretching the ends to city ground
    def kind(u):
        ks = []
        for v in (vmin + 0.3, 0.0, vmax - 0.3):
            p = Point(*P(u, v))
            ks.append(0 if WAT.contains(p) else 1 if WERF.contains(p) else 2)
        if sorted(ks)[1] == 0: return 0      # water where most lines are wet
        return 1 if 1 in ks else 2           # werf wherever any line meets it: the passage takes the whole werf
    step = 0.25
    def stretch(u, sg):
        u0 = u; crossed = False
        while abs(u - u0) < 30:
            k = kind(u)
            if k == 1: crossed = True
            elif not (k == 0 and abs(u - u0) < 1.5): break
            u += sg * step
        return u + sg * 0.6 if crossed else u      # across a werf: bear 0.6 m on the street
    umin = stretch(umin, -1); umax = stretch(umax, 1)
    # guard: viaducts, skew or odd decks - keep the old bridge, report it
    span0 = max(us) - min(us); why = None
    if not WAT.intersects(deck0.buffer(-0.2)): why = "no water under the deck"
    if why:
        report.append(dict(at=[tx_, tz_], skipped=why)); continue
    drop |= m
    has_werf = any(kind(u) == 1 for u in np.arange(umin, umax, 0.5))
    # a canal bridge with a werf under it keeps the rectangle (vault + werf passages); the outline
    # mode is for skew / odd / very wide decks without a werf
    if not _near(SQUARE, tx_, tz_) and (shape_.area < 0.8 * rect.area and not (has_werf and vmax - vmin <= 1.2 * (umax - umin))) or vmax - vmin > 45:
        # the deck may not run onto land: keep it within 2 m of the water / werf (abutments)
        shape_ = shape_.intersection(WAT.buffer(0.5)).buffer(0.05).buffer(-0.05)
        if _near(OPEN, tx_, tz_): shape_ = unary_union([q for q in parts(shape_.buffer(-0.75).buffer(0.75)) if q.area > 2])   # over water + 0.5 m bearing on the quay; land under the deck stays land
        # skew / odd / very wide deck: keep its own BGT outline, brick sides with arches on every edge over water
        sweep = unary_union([affinity.translate(shape_, sx * k, sy * k) for k in np.arange(-25, 25.1, 0.5)])
        ext = unary_union([q for q in parts(WERF.intersection(sweep).difference(shape_)) if q.area > 1 and q.distance(shape_) < 0.5])
        outline_bridge(shape_, ext); RECTS.append(unary_union([shape_.intersection(WAT.buffer(-0.3)), ext]))   # bank walls along the quay stay: no holes
        report.append(dict(at=[tx_, tz_], mode="outline", fill=round(shape_.area / rect.area, 2), area=round(shape_.area))); continue
    uu = np.arange(umin, umax + 1e-6, step); kk = [kind(u) for u in uu]
    runs = []
    for u, k in zip(uu, kk):
        if runs and runs[-1][2] == k: runs[-1][1] = u
        else: runs.append([u, u, k])
    # a thin 'city' strip (quay edge, kerb) between werf and water is just the quay line
    i = 1
    while i < len(runs) - 1:
        if runs[i][2] == 2 and runs[i][1] - runs[i][0] < 1.0 and runs[i - 1][2] < 2 and runs[i + 1][2] < 2:
            mid = (runs[i][0] + runs[i][1]) / 2; runs[i - 1][1] = mid; runs[i + 1][0] = mid; runs.pop(i)
        else: i += 1
    i = 1
    while i < len(runs):                      # join neighbours of the same kind
        if runs[i][2] == runs[i - 1][2]: runs[i - 1][1] = runs[i][1]; runs.pop(i)
        else: i += 1
    for i in range(len(runs) - 1): runs[i][1] = runs[i + 1][0] = (runs[i][1] + runs[i + 1][0]) / 2   # shared edges
    # openings
    ops = []
    for u0, u1, k in runs:
        w = u1 - u0
        if k == 2 or w < 1.2: continue
        if k == 0:
            kk_ = max(1, math.ceil((w - 0.8) / 16.0)); pier = 1.2 if kk_ > 1 else 0.0
            ow = (w - 0.6 - pier * (kk_ - 1)) / kk_
            for j in range(kk_):
                o0 = u0 + 0.3 + j * (ow + pier)
                apex = DECK - 0.5; spring = max(WATER_Z + 0.3, apex - min(ow / 2, 1.8))
                ops.append((arch(o0, o0 + ow, spring, apex, WATER_Z - 0.1), "water"))
        else:
            o0, o1 = u0 + 0.2, u1 - 0.2          # 0.2 m jamb at the werfmuur, half of a 0.6 m pier on the quay line
            if o1 - o0 < 0.8: continue
            UNDER.append(Polygon([P(o0, vmin - 0.5), P(o1, vmin - 0.5), P(o1, vmax + 0.5), P(o0, vmax + 0.5)]))
            CORR.append(Polygon([P(o0, vmin - 5), P(o1, vmin - 5), P(o1, vmax + 5), P(o0, vmax + 5)]))
            PASS.append(dict(a=P((o0 + o1) / 2, vmin - 3), b=P((o0 + o1) / 2, vmax + 3), u=(o0, o1)))
            ops.append((arch(o0, o1, WERF_CROWN - min(0.25, (o1 - o0) / 4), WERF_CROWN, WERF_Z - 0.05), "werf"))
            # werf floor through the passage
            q = [P(o0 - 0.3, vmin - 0.6), P(o1 + 0.3, vmin - 0.6), P(o1 + 0.3, vmax + 0.6), P(o0 - 0.3, vmax + 0.6)]
            y = WERF_Z + 0.01
            add([[(q[0][0], y, q[0][1]), (q[2][0], y, q[2][1]), (q[1][0], y, q[1][1])],
                 [(q[0][0], y, q[0][1]), (q[3][0], y, q[3][1]), (q[2][0], y, q[2][1])]], (0, 1, 0), werf_col, both=False)
    # deck top (one clean rectangle)
    q = [P(umin, vmin), P(umax, vmin), P(umax, vmax), P(umin, vmax)]
    add([[(q[0][0], DECK, q[0][1]), (q[2][0], DECK, q[2][1]), (q[1][0], DECK, q[1][1])],
         [(q[0][0], DECK, q[0][1]), (q[3][0], DECK, q[3][1]), (q[2][0], DECK, q[2][1])]], (0, 1, 0), DECK_COL, both=False)
    # side faces with the openings cut out
    face = Polygon([(umin, WATER_Z - 0.1), (umax, WATER_Z - 0.1), (umax, DECK), (umin, DECK)])
    face = face.difference(unary_union([Polygon(o) for o, _ in ops]))
    for vv, sgn in ((vmin, -1), (vmax, 1)):
        n3 = (tx * sgn, 0.0, ty * sgn)
        for pg in parts(face):
            ext = np.array(pg.exterior.coords)[:, :2]; vl = [ext]; rl = [len(ext)]
            for h in pg.interiors: h2 = np.array(h.coords)[:, :2]; vl.append(h2); rl.append(len(h2))
            v2 = np.vstack(vl)
            idx = np.array(earcut.triangulate_float64(v2, np.cumsum(rl).astype(np.uint32)), dtype=np.int32).reshape(-1, 3)
            x, z = P(v2[:, 0], vv)
            p3 = np.column_stack([x, v2[:, 1], z])
            add(p3[idx], n3, BRICK)
    # vaults / jambs between the two faces
    for o, _ in ops:
        for (u0, h0), (u1, h1) in zip(o[:-1], o[1:]):
            a0 = P(u0, vmin); a1 = P(u1, vmin); b1 = P(u1, vmax); b0 = P(u0, vmax)
            Q = [(a0[0], h0, a0[1]), (a1[0], h1, a1[1]), (b1[0], h1, b1[1]), (b0[0], h0, b0[1])]
            ex, eh = u1 - u0, h1 - h0; ln = math.hypot(ex, eh) or 1
            add([[Q[0], Q[1], Q[2]], [Q[0], Q[2], Q[3]]], (sx * eh / ln, -ex / ln, sy * eh / ln), BRICK)
    RECTS.append(Polygon([P(umin, vmin), P(umax, vmin), P(umax, vmax), P(umin, vmax)]))
    report.append(dict(at=[tx_, tz_], span=[round(umin, 1), round(umax, 1)], width=round(vmax - vmin, 1),
                       runs=[(round(a, 1), round(b_, 1), "water werf city".split()[k]) for a, b_, k in runs],
                       openings=[k for _, k in ops], old_tris=int(m.sum())))

# old bridge walls left outside their group (slivers of skew decks) but standing inside a new bridge
if RECTS:
    vert = np.abs(br[:, :, 4].mean(1)) < 0.3
    drop |= vert & shapely.contains_xy(unary_union(RECTS).buffer(0.3), bc[:, 0], bc[:, 1])
if CLEANZ: drop |= shapely.contains_xy(unary_union(CLEANZ), bc[:, 0], bc[:, 1])
new = []
for tris, n, col in out:
    v = np.zeros((len(tris), 3, 9), np.float32)
    v[:, :, 0:3] = tris; v[:, :, 3:6] = n; v[:, :, 6:9] = col
    new.append(v)
res = np.concatenate([br[~drop]] + new)
res.tofile(os.path.join(D, "bridges.bin"))
print(json.dumps(report))
json.dump(PASS, open(os.path.join(D, "..", "reports", "bridge_passages.json"), "w"))
print("tris old/new:", len(br), len(res))
# walls of the banks (werf end walls, dividers, quay walls) standing inside a rebuilt bridge
# block its passages or poke through the deck: drop vertical triangles inside the footprint
# and anything above the deck there. Reads <layer>.orig.bin (made on the first run).
ZONE = unary_union([r.buffer(-0.15) for r in RECTS])
for layer in ("terrain", "streets", "green"):
    src = os.path.join(D, layer + ".orig.bin")
    if not os.path.exists(src): shutil.copy(os.path.join(D, layer + ".bin"), src)
    t = np.fromfile(src, np.float32).reshape(-1, 3, 9)
    cxz = t[:, :, [0, 2]].mean(1); cy = t[:, :, 1].mean(1); ny = np.abs(t[:, :, 4].mean(1))
    inside = shapely.contains_xy(ZONE, cxz[:, 0], cxz[:, 1])
    kill = inside & ((ny < 0.3) | (cy > DECK + 0.02))
    if CORR:
        lowy = t[:, :, 1].min(1)
        incorr = shapely.contains_xy(unary_union(CORR), cxz[:, 0], cxz[:, 1])
        # tried: dropping walls 5 m out along the werf - those walls close the step between the
        # werf and the stairs/slopes next to the bridge, and white holes opened. Kept off.
        pass
    if UNDER:
        und = shapely.contains_xy(unary_union(UNDER), cxz[:, 0], cxz[:, 1])
        kill |= und & (t[:, :, 1].max(1) > WERF_Z + 0.15) & (t[:, :, 1].min(1) < DECK - 0.1)
    if layer == "terrain":      # pale default ground lying at werf level by the bridges ('sand'): paint it werf
        near = shapely.contains_xy(unary_union([r.buffer(12) for r in RECTS]), cxz[:, 0], cxz[:, 1])
        cream = (np.abs(t[:, 0, 6:9] - [0.93, 0.89, 0.80]).sum(1) < 0.02) & (cy < WERF_Z + 0.8) & (ny > 0.9)
        rc = near & cream & ~kill; t[rc, :, 6:9] = werf_col; print("terrain recoloured to werf:", int(rc.sum()))
    t[~kill].tofile(os.path.join(D, layer + ".bin"))
    print(layer, "removed tris:", int(kill.sum()))
