"""pin fixes (houses), temporary copy only.
1. ghost everything from building ...011708 (pin c774b924) toward the station: non-ghost buildings
   west of x = -430 in the station band z -560..150 (scene metres); building ...012848 (pin b7972f73,
   railway company building) is coloured again.
2. styles: 'glass' for modern glass buildings, 'big' for the university building (pins).
3. floating buildings: a building whose base sits above the ground under it (street 3.0, werf 1.3,
   water 0.8) gets a skirt wall from that ground up to its base (appended to the cell roof bin, so
   buildings.js leaves every wall triangle past the last building range out of the window pass).
Run once from the state before this script (it re-fades / un-fades colours)."""
import json, glob, os, sys, numpy as np, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ground_lookup import ground_at
from shapely.geometry import Polygon, Point, shape
from shapely.ops import unary_union
from shapely.geometry.polygon import orient
D = 'public/data'; OX, OY = 136680.0, 455680.0
FADE = np.array([0.93, 0.92, 0.90], np.float32); MIX = 0.6
m = json.load(open(f'{D}/buildings_meta.json')); byid = {b['id']: b for b in m}
P = 'NL.IMBAG.Pand.0344100000'
pin_ghost_from = byid[P + '011708']
new_ghost = [b for b in m if not b.get('ghost') and b['cx'] < -430 and -560 <= b['cz'] <= 150 and b.get('style') != 'church']
unghost = [byid[P + '012848']] if byid[P + '012848'].get('ghost') else []
styles = {P + '067435': 'glass', P + '019036': 'glass', P + '047923': 'glass', P + '040698': 'glass', P + '002215': 'big'}
cells = {}
def cellbin(cell, kind):
    k = (cell, kind)
    if k not in cells: cells[k] = np.fromfile(f'{D}/cell_{cell}_{kind}.bin', dtype=np.float32).reshape(-1, 27)
    return cells[k]
def recolor(b, fn):
    for kind, r0, rn in (('w', 'w0', 'wn'), ('r', 'r0', 'rn')):
        a = cellbin(b['cell'], kind); s, n = b[r0], b[rn]
        if n <= 0: continue
        seg = a[s:s + n].reshape(-1, 3, 9); seg[:, :, 6:9] = fn(seg[:, :, 6:9]); a[s:s + n] = seg.reshape(-1, 27)
for b in new_ghost: b['ghost'] = True; recolor(b, lambda c: c * (1 - MIX) + FADE * MIX)
for b in unghost: b['ghost'] = False; recolor(b, lambda c: np.clip((c - FADE * MIX) / (1 - MIX), 0, 2))
for i, st in styles.items():
    if i in byid and not byid[i].get('ghost'): byid[i]['style'] = st
# floating buildings
a = np.fromfile(f'{D}/water.bin', dtype=np.float32).reshape(-1, 27)
water = unary_union([q for q in (Polygon([(t[0], t[2]), (t[9], t[11]), (t[18], t[20])]) for t in a) if q.area > 1e-4])
W = shape(json.load(open('data/processed/werf.geojson'))['geometry'])
from shapely.affinity import affine_transform
werf = affine_transform(W, [1, 0, 0, -1, -OX, OY])           # RD -> scene (x, z)
skirts = collections.defaultdict(list); n_float = 0; skirt_m = 0.0
# footprints first; only OUTSIDE edges of a block get a skirt (party walls between houses stay bare)
FP = {}
for b in m:
    R = cellbin(b['cell'], 'r')[b['r0']:b['r0'] + b['rn']]
    if len(R): FP[b['id']] = unary_union([q for q in (Polygon([(t[0], t[2]), (t[9], t[11]), (t[18], t[20])]) for t in R) if q.area > 1e-3])
from shapely import STRtree
_ids = [i for i in FP if not FP[i].is_empty]; _tree = STRtree([FP[i] for i in _ids])
for b in m:
    fp = FP.get(b['id'])
    if fp is None or fp.is_empty: continue
    _c = fp.representative_point()
    ground = 0.75 if fp.intersects(water) else 1.25 if fp.intersects(werf) else min(ground_at(_c.x, _c.y), b['base']) - 0.05
    if b['base'] <= ground + 0.3: continue          # < 30 cm gaps are invisible at map scale
    Wt = cellbin(b['cell'], 'w')[b['w0']:b['w0'] + b['wn']]
    col = Wt[0, 6:9] if len(Wt) else np.array([0.8, 0.7, 0.6], np.float32)
    n_float += 1
    fpo = fp.buffer(0.02).simplify(0.35)          # coarse outline: skirts need no roof-level detail
    nb = unary_union([FP[_ids[k]] for k in _tree.query(fp.buffer(0.5)) if _ids[k] != b['id']])
    for pg in getattr(fpo, 'geoms', [fpo]):
        pg = orient(pg, 1.0); cc = list(pg.exterior.coords)
        for (x0, z0), (x1, z1) in zip(cc[:-1], cc[1:]):
            L = ((x1 - x0) ** 2 + (z1 - z0) ** 2) ** .5
            if L < 0.3: continue
            if not nb.is_empty and nb.distance(Point((x0 + x1) / 2, (z0 + z1) / 2)) < 0.4: continue   # shared with a neighbour
            nx, nz = (z1 - z0) / L, -(x1 - x0) / L
            q = [(x0, ground, z0), (x1, ground, z1), (x1, b['base'] + 0.05, z1), (x0, b['base'] + 0.05, z0)]
            for tri in ((q[0], q[2], q[1]), (q[0], q[3], q[2])):   # outward-facing only (footprint CCW in RD = CW in scene)
                skirts[b['cell']].append([v for p in tri for v in (*p, nx, 0.0, nz, *col)])
            skirt_m += L
for b in m: cellbin(b['cell'], 'w')
for (cell, kind), arr in cells.items():
    if kind == 'w' and cell in skirts: arr = np.vstack([arr, np.array(skirts[cell], np.float32)])   # appended after all building ranges
    arr.astype(np.float32).tofile(f'{D}/cell_{cell}_{kind}.bin')
json.dump(m, open(f'{D}/buildings_meta.json', 'w'), separators=(',', ':'))
print(json.dumps({'new_ghost': len(new_ghost), 'unghost': [b['id'] for b in unghost], 'styles': {k[-6:]: v for k, v in styles.items()},
                  'floating_buildings_skirted': n_float, 'skirt_wall_m': round(skirt_m), 'ghost_total': sum(b.get('ghost', False) for b in m)}))
# the manifest stores the vertex count of every cell bin: keep it in step with the skirts
man = json.load(open(f'{D}/manifest.json'))
for key in man['cells']:
    for s_ in ('w', 'r'): man['cells'][key][s_] = os.path.getsize(f'{D}/cell_{key}_{s_}.bin') // 36
json.dump(man, open(f'{D}/manifest.json', 'w'))
print('manifest cell counts updated')
