"""pin fixes (other), temporary copy only: close the passages that the pins say are walls/fences,
and wall in the pinned garden. Appends brick wall quads to public/data/terrain.bin, so run it
after scripts/water.py (which rewrites terrain.bin)."""
import json, glob, numpy as np, collections
from shapely.geometry import Polygon, Point, LineString, shape
from shapely.ops import unary_union, nearest_points
from shapely.geometry.polygon import orient
from shapely import STRtree
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ground_lookup import ground_at
D = 'public/data'; OX, OY = 136680.0, 455680.0; G = 3.0; COL = (0.612, 0.533, 0.471)
pins = {p['id']: p for p in json.load(open('data/processed/pin_review.json'))['pins']}
GAP_PINS = ['43cc484e', '869ae9ac', 'ce63ff8d']      # "no gap here: wall, fence or building"
# fbe51cd7 (Hanengeschrei alley by Vismarkt) removed: it is a pedestrian passage, the wall blocked it
GARDEN_PINS = []   # 0683c5fc is the Pandhof: enclosed by the Kruisgang cloister (OSM + your aerial photo), no free-standing wall
m = json.load(open(f'{D}/buildings_meta.json')); cells = {}
fps = []
for b in m:
    A = cells.setdefault(b['cell'], np.fromfile(f"{D}/cell_{b['cell']}_r.bin", dtype=np.float32).reshape(-1, 27))
    R = A[b['r0']:b['r0'] + b['rn']]
    if len(R):
        fp = unary_union([q for q in (Polygon([(t[0], t[2]), (t[9], t[11]), (t[18], t[20])]) for t in R) if q.area > 1e-3])
        if not fp.is_empty: fps.append(fp)
tree = STRtree(fps)
tris = []
def wall(a, b, h):
    (x0, z0), (x1, z1) = a, b; L = ((x1 - x0) ** 2 + (z1 - z0) ** 2) ** .5
    if L < 0.2: return 0
    nx, nz = (z1 - z0) / L, -(x1 - x0) / L
    G = ground_at((x0 + x1) / 2, (z0 + z1) / 2)
    for side in (1, -1):
        ox, oz = nx * 0.15 * side, nz * 0.15 * side
        q = [(x0 + ox, G - 0.05, z0 + oz), (x1 + ox, G - 0.05, z1 + oz), (x1 + ox, G + h, z1 + oz), (x0 + ox, G + h, z0 + oz)]
        for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3]), (q[0], q[2], q[1]), (q[0], q[3], q[2])):
            tris.append([v for p in t for v in (*p, nx * side, 0.0, nz * side, *COL)])
    # coping on top
    c = [(x0 + nx * .15, G + h, z0 + nz * .15), (x1 + nx * .15, G + h, z1 + nz * .15), (x1 - nx * .15, G + h, z1 - nz * .15), (x0 - nx * .15, G + h, z0 - nz * .15)]
    for t in ((c[0], c[2], c[1]), (c[0], c[3], c[2])): tris.append([v for p in t for v in (*p, 0.0, 1.0, 0.0, *COL)])
    return L
report = {}
for pid in GAP_PINS:
    p = pins[pid]; P = Point(p['scene'][0], p['scene'][2])
    near = sorted({i for i in tree.query(P.buffer(15))}, key=lambda i: fps[i].distance(P))
    if len(near) < 2: report[pid] = 'no two buildings within 15 m'; continue
    A = fps[near[0]]; B = next((fps[i] for i in near[1:] if fps[i].distance(A) > 0.5), None)
    if B is None: report[pid] = 'no gap found'; continue
    a = nearest_points(A, P)[0]; b = nearest_points(B, P)[0]
    if a.distance(b) > 15 or a.distance(b) < 0.8: report[pid] = f'gap {a.distance(b):.1f} m skipped'; continue
    L = wall((a.x, a.y), (b.x, b.y), 2.6); report[pid] = f'wall {L:.1f} m between two buildings'
green = [shape(f['geometry']) for f in json.load(open('/Users/Kos/projects/utrecht isometric map/utrecht-isometric/data/raw/bgt/begroeidterreindeel.geojson'))['features']
         if f['properties'].get('eind_registratie') is None]
for pid in GARDEN_PINS:
    p = pins[pid]; Prd = Point(p['scene'][0] + OX, OY - p['scene'][2])
    g = min(green, key=lambda q: q.distance(Prd))
    if g.distance(Prd) > 8: report[pid] = 'no green area at the pin'; continue
    gs = shape({'type': 'Polygon', 'coordinates': [[(x - OX, -(y - OY)) for x, y in g.exterior.coords]]})
    tot = 0.0; cc = list(gs.exterior.coords)
    for (x0, z0), (x1, z1) in zip(cc[:-1], cc[1:]):
        mid = Point((x0 + x1) / 2, (z0 + z1) / 2)
        if any(fps[i].distance(mid) < 0.6 for i in tree.query(mid.buffer(1.0))): continue   # building wall already there
        tot += wall((x0, z0), (x1, z1), 2.0)
    report[pid] = f'garden wall {tot:.0f} m'
a = np.fromfile(f'{D}/terrain.bin', dtype=np.float32).reshape(-1, 27)
np.vstack([a, np.array(tris, np.float32)]).tofile(f'{D}/terrain.bin')
print(json.dumps(report, ensure_ascii=False), 'triangles added', len(tris))
