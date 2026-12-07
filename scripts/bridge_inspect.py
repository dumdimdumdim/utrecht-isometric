"""Read-only bridge inspection of a data folder (default _sample/city/data).
For each bridge (group of bridges.bin triangles): water / werf under it, whether the werf
and the water pass under it at an open height, and whether it is one whole piece."""
import sys, os, json, math
import numpy as np, shapely
from shapely.geometry import Polygon, Point, LineString
from shapely.ops import unary_union
D = sys.argv[1] if len(sys.argv) > 1 else "_sample/city/data"
WATER_Z, WERF_Z, CITY_Z = 0.5, 0.8, 3.0
def load(n): return np.fromfile(os.path.join(D, n), np.float32).reshape(-1, 3, 9)
def area2(t):
    a = t[:, 1, [0, 2]] - t[:, 0, [0, 2]]; b = t[:, 2, [0, 2]] - t[:, 0, [0, 2]]
    return 0.5 * np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
def footprint(t, keep):
    t = t[keep & (area2(t) > 1e-4)]
    return unary_union(shapely.polygons(t[:, :, [0, 2]].astype(float)).tolist()).buffer(0.05).buffer(-0.05) if len(t) else Polygon()
br = load("bridges.bin"); ter = load("terrain.bin"); wat = load("water.bin")
WAT = footprint(wat, np.ones(len(wat), bool))
ty = ter[:, :, 1]
WERF = footprint(ter, (np.abs(ty - WERF_Z) < 0.12).all(1))
print("water m2", round(WAT.area), "werf m2", round(WERF.area))
n = br[:, :, 3:6].mean(1); up = n[:, 1] > 0.9; vert = np.abs(n[:, 1]) < 0.2
# group: deck pieces + every triangle touching them
fp = [Polygon(t[:, [0, 2]]).buffer(0.3) for t in br[up]]
groups = [g for g in (unary_union(fp).geoms if unary_union(fp).geom_type == "MultiPolygon" else [unary_union(fp)])]
bc = br[:, :, [0, 2]].mean(1)
# name lookup from OSM (optional)
names = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else []
res = []
for gi, G in enumerate(groups):
    m = shapely.contains_xy(G.buffer(1.0), bc[:, 0], bc[:, 1])
    T = br[m]; tu = T[up[m]]; tv = T[vert[m]]
    deck = footprint(T, up[m])
    pieces = [p for p in (deck.geoms if deck.geom_type == "MultiPolygon" else [deck]) if p.area > 0.5]
    deck_y = float(np.median(tu[:, :, 1])); deck_ys = np.round(np.unique(np.round(tu[:, :, 1].mean(1), 1)), 1)
    wl = WAT.intersection(deck).area; wf = WERF.intersection(deck).area
    # walls: 2D segments
    wall_bot = float(tv[:, :, 1].min()) if len(tv) else None; wall_top = float(tv[:, :, 1].max()) if len(tv) else None
    # slivers: wall stuff farther than 0.5 m outside the deck
    out = 0.0
    for t in tv:
        s = LineString(t[:, [0, 2]].astype(float))
        if s.length > 0.05: out = max(out, s.distance(deck) if not deck.buffer(0.5).contains(s) else 0.0) if False else out
    seg = [LineString(t[:, [0, 2]].astype(float)) for t in tv]
    outside = sum(s.difference(deck.buffer(0.5)).length for s in seg if s.length > 0.05)
    # probes: points on the deck outline that lie over werf / water; is the wall face closed at height h?
    def blocked(pt, h):
        for t in tv:
            P = t[:, [0, 2]].astype(float); a = P[0]; e = P[1:] - a
            # choose the segment direction with the biggest extent
            d = e[np.argmax(np.linalg.norm(e, axis=1))]; L = np.linalg.norm(d)
            if L < 1e-3: continue
            d /= L; nrm = np.array([-d[1], d[0]])
            if abs((np.array(pt) - a) @ nrm) > 0.25: continue
            s = (P - a) @ d; y = t[:, 1].astype(float); sp = (np.array(pt) - a) @ d
            # point-in-triangle in (s, y)
            x1, y1, x2, y2, x3, y3 = s[0], y[0], s[1], y[1], s[2], y[2]
            den = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
            if abs(den) < 1e-9: continue
            l1 = ((y2 - y3) * (sp - x3) + (x3 - x2) * (h - y3)) / den; l2 = ((y3 - y1) * (sp - x3) + (x1 - x3) * (h - y3)) / den
            if l1 >= -1e-3 and l2 >= -1e-3 and l1 + l2 <= 1 + 1e-3: return True
        return False
    ring = unary_union([LineString(p.exterior.coords) for p in pieces]) if pieces else LineString()
    def probe(region, h):
        r = ring.intersection(region.buffer(-0.3))
        pts = []
        for s in (r.geoms if hasattr(r, "geoms") else [r]):
            if s.is_empty or s.geom_type != "LineString": continue
            k = max(1, int(s.length / 1.0))
            pts += [s.interpolate(i / k, normalized=True) for i in range(k + 1)]
        if not pts: return None
        return sum(blocked((p.x, p.y), h) for p in pts) / len(pts)
    werf_block = probe(WERF, WERF_Z + 1.2) if wf > 1 else None      # a person on the werf: 0.8 .. 2.0
    water_block = probe(WAT, WATER_Z + 0.4) if wl > 1 else None
    werf_adj = WERF.intersection(deck.buffer(3.0)).difference(deck).area
    werf_sides = sum(1 for q in (lambda g: g.geoms if hasattr(g, 'geoms') else [g])(WERF.intersection(deck.buffer(3.0)).difference(deck)) if q.area > 1.0)
    off = int(sum(1 for t in tv if abs(float(t[:, 1].max()) - deck_y) > 0.15 and float(t[:, 1].max()) > deck_y - 0.6))
    c = G.centroid
    res.append(dict(i=gi, x=round(c.x, 1), z=round(c.y, 1), rd=[round(c.x + 136680, 1), round(-c.y + 455680, 1)],
        deck_m2=round(deck.area), pieces=len(pieces), deck_levels=len(deck_ys), deck_y=round(deck_y, 2),
        water_m2=round(wl), werf_adj_m2=round(werf_adj), werf_sides=werf_sides, walls_off_deck=off, werf_m2=round(wf), walls=len(tv), wall_bot=None if wall_bot is None else round(wall_bot, 2),
        wall_top=None if wall_top is None else round(wall_top, 2), wall_outside_m=round(outside, 1),
        werf_blocked=None if werf_block is None else round(werf_block, 2),
        water_blocked=None if water_block is None else round(water_block, 2)))
json.dump(res, open(os.path.join(os.environ.get("OUTDIR", "."), "bridge_inspect.json"), "w"), indent=0)
print("bridges", len(res))
