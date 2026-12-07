"""Second pass (read-only): compare each rendered deck with the current BGT bridge
polygons, attach OSM names, classify. Needs bridge_inspect.json + osm json."""
import sys, json, os
import numpy as np, shapely
from shapely.geometry import shape, Polygon, LineString, Point
from shapely.ops import unary_union, transform
from pyproj import Transformer
D, INS, OSM = sys.argv[1], sys.argv[2], sys.argv[3]
RAW = "/Users/Kos/projects/utrecht isometric map/utrecht-isometric/data/raw/bgt"
OX, OY = 136680.0, 455680.0
def cur(name, hl=True):
    best = {}
    for f in json.load(open(os.path.join(RAW, name + ".geojson")))["features"]:
        p = f["properties"]; k = (p.get("tijdstip_registratie") or "", p.get("lv_publicatiedatum") or "")
        if p["lokaal_id"] not in best or k > best[p["lokaal_id"]][0]: best[p["lokaal_id"]] = (k, f)
    out = []
    for _, f in best.values():
        p = f["properties"]
        if p.get("eind_registratie"): continue
        if hl and not (p.get("relatieve_hoogteligging") or 0) > 0: continue
        g = shape(f["geometry"]); g = g if g.is_valid else g.buffer(0)
        out.append(transform(lambda x, y, z=None: (x - OX, -(y - OY)), g))
    return out
BGT = unary_union(cur("overbruggingsdeel", False) + cur("wegdeel") + cur("ondersteunendwegdeel"))
tr = Transformer.from_crs(4326, 28992, always_xy=True)
osm = []
for e in json.load(open(OSM))["elements"]:
    nm = e.get("tags", {}).get("name")
    if not nm or not e.get("geometry"): continue
    pts = [tr.transform(q["lon"], q["lat"]) for q in e["geometry"]]
    osm.append((LineString([(x - OX, -(y - OY)) for x, y in pts]) if len(pts) > 1 else Point(pts[0][0] - OX, -(pts[0][1] - OY)), nm))
br = np.fromfile(os.path.join(D, "bridges.bin"), np.float32).reshape(-1, 3, 9)
up = br[:, :, 4].mean(1) > 0.9
fp = unary_union([Polygon(t[:, [0, 2]]).buffer(0.3) for t in br[up]])
groups = list(fp.geoms) if fp.geom_type == "MultiPolygon" else [fp]
R = json.load(open(INS))
for r, G in zip(R, groups):
    deck = G.buffer(-0.3)
    b = BGT.intersection(deck.buffer(4.0))
    bp = [q for q in (b.geoms if hasattr(b, "geoms") else [b]) if q.area > 1 and q.intersects(deck)]
    bg = unary_union(bp) if bp else Polygon()
    r["bgt_m2"] = round(bg.area); r["iou"] = round(bg.intersection(deck).area / max(bg.union(deck).area, 1), 2)
    r["bgt_outside_deck_m2"] = round(bg.difference(deck).area); r["deck_outside_bgt_m2"] = round(deck.difference(bg).area)
    mr = deck.minimum_rotated_rectangle; c = list(mr.exterior.coords)
    r["deck_rect"] = sorted([round(LineString(c[i:i+2]).length, 1) for i in range(2)])
    if not bg.is_empty:
        c = list(bg.minimum_rotated_rectangle.exterior.coords); r["bgt_rect"] = sorted([round(LineString(c[i:i+2]).length, 1) for i in range(2)])
    r["rect_fill"] = round(deck.area / max(mr.area, 1), 2)
    hits = sorted({nm for g, nm in osm if g.distance(deck) < 2})
    r["name"] = "; ".join(hits[:3])
json.dump(R, open(INS, "w"), indent=0)
