"""Round 2 (item 8): playgrounds and tree density from OSM.
- trees: OSM natural=tree nodes and natural=tree_row lines (every 8 m) that are not within 3 m of a
  Bomenkaart tree, not on a building, water or the werf, are added to trees.json (size from OSM
  height / crown diameter tags when present, else 10 m / 6 m crown).
- playgrounds: OSM leisure=playground outlines (points get a 6 m disc) become a soft rubber pad on
  the ground with a small slide and a swing frame, appended to green.bin.
Run after water.py and pin_ground_objects.py."""
import json, math, os, sys, hashlib, numpy as np
from shapely.geometry import Point, Polygon, LineString, shape
from shapely.ops import unary_union, triangulate
from shapely import STRtree
from pyproj import Transformer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ground_lookup import ground_at
D = 'public/data'; OX, OY = 136680.0, 455680.0
tr = Transformer.from_crs(4326, 28992, always_xy=True)
def sc(lon, lat):
    x, y = tr.transform(lon, lat); return (x - OX, -(y - OY))
els = json.load(open('data/raw_osm_play_trees.json'))['elements']
trees = json.load(open(f'{D}/trees.json'))
bnd = shape(json.load(open('data/processed/boundary.geojson'))['geometry'])
from shapely.affinity import affine_transform
bnd_s = affine_transform(bnd, [1, 0, 0, -1, -OX, OY])
a = np.fromfile(f'{D}/water.bin', dtype=np.float32).reshape(-1, 27)
water = unary_union([q for q in (Polygon([(t[0], t[2]), (t[9], t[11]), (t[18], t[20])]) for t in a) if q.area > 1e-4])
werf = affine_transform(shape(json.load(open('data/processed/werf.geojson'))['geometry']), [1, 0, 0, -1, -OX, OY])
m = json.load(open(f'{D}/buildings_meta.json'))
bb = [Polygon([(b['minx'], b['minz']), (b['maxx'], b['minz']), (b['maxx'], b['maxz']), (b['minx'], b['maxz'])]) for b in m]
cells = {}; fps = []
for b in m:
    A = cells.setdefault(b['cell'], np.fromfile(f"{D}/cell_{b['cell']}_r.bin", dtype=np.float32).reshape(-1, 27))
    R = A[b['r0']:b['r0'] + b['rn']]
    if len(R): fps.append(unary_union([q for q in (Polygon([(t[0], t[2]), (t[9], t[11]), (t[18], t[20])]) for t in R) if q.area > 1e-3]))
ftree = STRtree(fps)
ttree = STRtree([Point(t['x'], t['z']) for t in trees])
def free(x, z):
    P = Point(x, z)
    if not bnd_s.contains(P) or water.contains(P) or werf.contains(P): return False
    if any(fps[i].contains(P) for i in ftree.query(P)): return False
    return len(ttree.query(P.buffer(3.0))) == 0
new = []
def add_tree(x, z, tags, src):
    h = float(tags.get('height', '0').split()[0] or 0) if tags.get('height', '').replace('.', '', 1).split()[0:1] and tags.get('height', '').split()[0].replace('.', '', 1).isdigit() else 10.0
    cd = tags.get('diameter_crown', '').split()[0] if tags.get('diameter_crown') else ''
    r = float(cd) / 2 if cd.replace('.', '', 1).isdigit() else 3.0
    seed = int(hashlib.md5(f'{x:.1f},{z:.1f}'.encode()).hexdigest()[:8], 16)
    new.append({'x': round(x, 2), 'z': round(z, 2), 'sp': tags.get('genus', tags.get('species', 'osm')), 'nl': tags.get('species:nl', ''), 'pj': None,
                's': 0.75, 'h': round(max(4.0, min(25.0, h)), 1), 'r': round(max(1.5, min(7.0, r)), 1), 'form': 'round', 'seed': seed, 'y': round(ground_at(x, z), 2), 'src': src})
for e in els:
    t = e.get('tags', {})
    if e['type'] == 'node' and t.get('natural') == 'tree':
        x, z = sc(e['lon'], e['lat'])
        if free(x, z): add_tree(x, z, t, 'osm_tree')
for e in els:
    t = e.get('tags', {})
    if e['type'] == 'way' and t.get('natural') == 'tree_row':
        L = LineString([sc(q['lon'], q['lat']) for q in e['geometry']])
        for k in range(int(L.length // 8) + 1):
            p = L.interpolate(k * 8.0)
            if free(p.x, p.y) and all(math.hypot(p.x - q['x'], p.y - q['z']) > 3 for q in new[-60:]): add_tree(p.x, p.y, t, 'osm_tree_row')
trees.extend(new); json.dump(trees, open(f'{D}/trees.json', 'w'))
# playgrounds
PAD = (0.80, 0.52, 0.42); POST = (0.36, 0.42, 0.55); SLIDE = (0.93, 0.74, 0.30)
tris = []
def T(p0, p1, p2, col, n=None):
    if n is None:
        n = np.cross(np.subtract(p1, p0), np.subtract(p2, p0)); l = np.linalg.norm(n) or 1; n = n / l
        if n[1] < 0 and abs(n[1]) > 0.5: p1, p2 = p2, p1; n = -n
    tris.append([*p0, *n, *col, *p1, *n, *col, *p2, *n, *col])
def boxm(cx, cz, w, d, y0, h, col):
    xs, zs = (cx - w / 2, cx + w / 2), (cz - d / 2, cz + d / 2)
    V = [(x, y, z) for x in xs for y in (y0, y0 + h) for z in zs]
    for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (1, 5, 7, 3), (0, 2, 6, 4)):
        a_, b_, c_, d_ = (V[i] for i in f); T(a_, b_, c_, col, (0, 1, 0)); T(a_, c_, d_, col, (0, 1, 0)); T(a_, c_, b_, col, (0, 1, 0)); T(a_, d_, c_, col, (0, 1, 0))
n_pg = 0
for e in els:
    t = e.get('tags', {})
    if t.get('leisure') != 'playground': continue
    if e['type'] == 'way' and len(e.get('geometry', [])) >= 4:
        pg = Polygon([sc(q['lon'], q['lat']) for q in e['geometry']]).buffer(0)
    elif e['type'] == 'node':
        x, z = sc(e['lon'], e['lat']); pg = Point(x, z).buffer(6.0, 8)
    else: continue
    if pg.is_empty or not bnd_s.intersects(pg): continue
    pg = pg.intersection(bnd_s)
    for tri in triangulate(pg):
        if not pg.contains(tri.representative_point()): continue
        cs = list(tri.exterior.coords)[:3]
        P = [(x, ground_at(x, z) + 0.06, z) for x, z in cs]
        T(P[0], P[1], P[2], PAD, (0, 1, 0)) if np.cross(np.subtract(P[1], P[0]), np.subtract(P[2], P[0]))[1] > 0 else T(P[0], P[2], P[1], PAD, (0, 1, 0))
    c = pg.representative_point(); g = ground_at(c.x, c.y); n_pg += 1
    boxm(c.x - 1.2, c.y, 0.8, 3.2, g, 1.6, SLIDE)                        # slide
    for dz in (-1.0, 1.0): boxm(c.x + 1.6, c.y + dz, 0.12, 0.12, g, 2.2, POST)   # swing posts
    boxm(c.x + 1.6, c.y, 0.12, 2.1, g + 2.2, 0.12, POST)                  # swing beam
G = np.fromfile(f'{D}/green.bin', dtype=np.float32).reshape(-1, 27)
np.vstack([G, np.array(tris, np.float32)]).tofile(f'{D}/green.bin')
print(json.dumps({'trees_before': len(trees) - len(new), 'trees_added': len(new), 'from_osm_tree': sum(t['src'] == 'osm_tree' for t in new),
                  'from_tree_rows': sum(t['src'] == 'osm_tree_row' for t in new), 'playgrounds': n_pg, 'triangles': len(tris)}))
