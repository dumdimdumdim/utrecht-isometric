"""r13: re-trace the inner Singel edge from the built water (public/data/water.bin).

The auto edge (data/processed/singel_inner_edge_auto.geojson) turned onto the Oudegracht at
Vredenburg and followed it south, so the strip between the Oudegracht and the
Catharijnesingel / Tolsteegsingel counted as "outside the old centre".

Fix: the land pieces of the city centre are the holes of the water polygon. The missing
south-west strip is the large hole that the auto edge leaves out. We add that hole to the
auto edge, close the Oudegracht water between the two (morphological closing, only where
it touches the strip), and keep the auto edge unchanged everywhere else.

Writes data/processed/singel_inner_edge.geojson (scene coords [x, z], Polygon) and
review/singel_edge_compare.png. Prints the buildings whose ghost status changes.
Does not touch public/data (no fade, no tiles).

Run: ../utrecht-isometric/.venv/bin/python scripts/singel_edge.py
"""
import json, glob
import numpy as np
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union

CLOSE = 25.0      # m, wider than half the Oudegracht incl. werf
MIN_HOLE = 50000  # m2, the centre's land pieces are > 0.25 km2 each

def tris(path, up_only=True):
    a = np.fromfile(path, dtype=np.float32).reshape(-1, 27)
    if up_only:
        a = a[a[:, 4] > 0.5]
    return np.stack([a[:, [0, 9, 18]], a[:, [2, 11, 20]]], -1)  # scene x, z

water = unary_union([p for p in (Polygon(t) for t in tris('public/data/water.bin')) if p.area > 1e-4])
water = water.buffer(0.05).buffer(-0.05)
water = max(getattr(water, 'geoms', [water]), key=lambda g: g.area)
holes = [Polygon(r) for r in water.interiors]

old = Polygon(json.load(open('data/processed/singel_inner_edge_auto.geojson'))['geometry']['coordinates'][0])
# big land pieces mostly outside the auto edge but enclosed by water = the missed strip
missed = [h for h in holes if h.area > MIN_HOLE and h.intersection(old).area < 0.05 * h.area]
assert missed, 'no missed land piece found'
strip = unary_union(missed)
closed = unary_union([old, strip]).buffer(CLOSE).buffer(-CLOSE)
gap = closed.difference(old)
gap = unary_union([g for g in getattr(gap, 'geoms', [gap]) if g.distance(strip) < 1.0])
new = unary_union([old, strip, gap])
new = max(getattr(new, 'geoms', [new]), key=lambda g: g.area)
new = Polygon(new.exterior)

# Hoog Catharijne (user decision 2026-12-01: the shopping centre is part of the centre).
# It sits west of the restored Catharijnesingel, between the canal and the station/tracks.
# Take every building whose centre lies in HC_BOX (scene x, z) and is still outside, wrap the
# edge around their roof footprints and close the canal between them and the centre.
# Station hall and tracks (south-west of the box's diagonal side) stay outside; the added area
# is clipped to HC_CLIP (box plus the canal east of it) so the closing cannot spill onto the tracks.
HC_BOX = Polygon([(-640, -340), (-470, -340), (-400, 40), (-540, 40), (-640, -110)])
HC_CLIP = Polygon([(-640, -420), (-300, -420), (-250, 60), (-540, 40), (-640, -110)])
m = json.load(open('public/data/buildings_meta.json'))
hc = [b for b in m if HC_BOX.contains(Point(b['cx'], b['cz'])) and not new.contains(Point(b['cx'], b['cz']))]
foot = []
for cell in {b['cell'] for b in hc}:
    T = tris(f'public/data/cell_{cell}_r.bin')
    for b in (b for b in hc if b['cell'] == cell):
        foot += [p for p in (Polygon(t) for t in T[b['r0']:b['r0'] + b['rn']]) if p.area > 1e-4]
if foot:
    hc_area = unary_union(foot).buffer(4).buffer(-2)   # 2 m margin around the facades
    closed = unary_union([new, hc_area]).buffer(CLOSE).buffer(-CLOSE)
    gap = closed.difference(new)
    gap = unary_union([g for g in getattr(gap, 'geoms', [gap]) if g.distance(hc_area) < 1.0])
    new = unary_union([new, unary_union([hc_area, gap]).intersection(HC_CLIP)])
    new = Polygon(max(getattr(new, 'geoms', [new]), key=lambda g: g.area).exterior)
print(f'Hoog Catharijne: {len(hc)} buildings wrapped')
new = new.simplify(0.2)

json.dump({'type': 'Feature',
           'properties': {'name': 'Singel inner edge (r13, auto edge + Catharijnesingel/Tolsteegsingel strip)',
                          'source': 'singel_inner_edge_auto.geojson + holes of public/data/water.bin',
                          'coords': 'scene [x, z]'},
           'geometry': {'type': 'Polygon', 'coordinates': [[[round(x, 1), round(z, 1)] for x, z in new.exterior.coords]]}},
          open('data/processed/singel_inner_edge.geojson', 'w'))

hc_ids = {b['id'] for b in hc}
was_in = {b['id']: old.contains(Point(b['cx'], b['cz'])) for b in m}
now_in = {b['id']: new.contains(Point(b['cx'], b['cz'])) for b in m}
g2i = sorted(i for i in was_in if not was_in[i] and now_in[i])
i2g = sorted(i for i in was_in if was_in[i] and not now_in[i])
json.dump({'base': 'singel_inner_edge_auto.geojson', 'ghost_to_inside_count': len(g2i),
           'hoog_catharijne_count': len(hc_ids), 'hoog_catharijne': sorted(hc_ids),
           'ghost_to_inside': g2i, 'inside_to_ghost': i2g}, open('data/processed/singel_edge_changes.json', 'w'), indent=1)
print(f'old area {old.area:.0f} m2, new area {new.area:.0f} m2, missed pieces {len(missed)} ({strip.area:.0f} m2)')
print(f'buildings: {len(m)}; inside old {sum(was_in.values())}, inside new {sum(now_in.values())}')
print(f'ghost -> inside: {len(g2i)}; inside -> ghost: {len(i2g)}')

# map
from PIL import Image, ImageDraw, ImageFont
x0, z0, x1, z1 = new.union(old).bounds
x0 -= 120; z0 -= 120; x1 += 120; z1 += 120
ppm = 1.0
W, H = int((x1 - x0) * ppm), int((z1 - z0) * ppm)
im = Image.new('RGB', (W, H), (238, 234, 222)); d = ImageDraw.Draw(im)
tf = lambda x, z: ((x - x0) * ppm, (z - z0) * ppm)  # scene z grows south = down
for name, col in [('terrain', (232, 226, 210)), ('green', (196, 216, 170)), ('streets', (220, 214, 200)),
                  ('water', (150, 196, 214)), ('bridges', (200, 190, 175))]:
    for t in tris(f'public/data/{name}.bin'):
        d.polygon([tf(*p) for p in t], fill=col)
for p in glob.glob('public/data/cell_*_r.bin'):
    for t in tris(p):
        d.polygon([tf(*q) for q in t], fill=(186, 160, 150))
byid = {b['id']: b for b in m}
for i in g2i:
    b = byid[i]; cx, cz = tf(b['cx'], b['cz']); d.ellipse([cx - 3, cz - 3, cx + 3, cz + 3], fill=(0, 140, 60))
d.line([tf(*p) for p in old.exterior.coords], fill=(220, 0, 0), width=7)
d.line([tf(*p) for p in new.exterior.coords], fill=(40, 40, 200), width=3)
try:
    font = ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc', 22)
except Exception:
    font = ImageFont.load_default()
d.rectangle([0, 0, W, 72], fill=(255, 255, 255))
d.text((10, 8), 'Red (thick) = old singel_inner_edge_auto, blue = new singel_inner_edge', fill=(0, 0, 0), font=font)
d.text((10, 38), f'Green dots = buildings ghost -> inside: {len(g2i)}; inside -> ghost: {len(i2g)}', fill=(0, 0, 0), font=font)
# Hoog Catharijne inset, 3 px/m, pasted to the right
ix0, iz0, ix1, iz1 = -720, -460, -330, 120
ip = 3
ins = Image.new('RGB', (int((ix1 - ix0) * ip), int((iz1 - iz0) * ip)), (238, 234, 222)); di = ImageDraw.Draw(ins)
ti = lambda x, z: ((x - ix0) * ip, (z - iz0) * ip)
def clip(t): return t[:, 0].max() > ix0 and t[:, 0].min() < ix1 and t[:, 1].max() > iz0 and t[:, 1].min() < iz1
for name, col in [('terrain', (232, 226, 210)), ('green', (196, 216, 170)), ('streets', (220, 214, 200)),
                  ('water', (150, 196, 214)), ('bridges', (200, 190, 175))]:
    for t in tris(f'public/data/{name}.bin'):
        if clip(t): di.polygon([ti(*p) for p in t], fill=col)
for p in glob.glob('public/data/cell_*_r.bin'):
    for t in tris(p):
        if clip(t): di.polygon([ti(*q) for q in t], fill=(186, 160, 150))
for i in g2i:
    b = byid[i]
    if i in hc_ids: di.rectangle([ti(b['minx'], b['minz']), ti(b['maxx'], b['maxz'])], outline=(0, 140, 60), width=2)
    cx, cz = ti(b['cx'], b['cz']); di.ellipse([cx - 4, cz - 4, cx + 4, cz + 4], fill=(0, 140, 60))
di.line([ti(*p) for p in old.exterior.coords], fill=(220, 0, 0), width=9)
di.line([ti(*p) for p in new.exterior.coords], fill=(40, 40, 200), width=4)
di.rectangle([0, 0, ins.width, 40], fill=(255, 255, 255))
di.text((10, 8), f'Hoog Catharijne (zoom): {len(hc_ids)} buildings now inside, green boxes', fill=(0, 0, 0), font=font)
s = H / ins.height
ins = ins.resize((int(ins.width * s), H))
out = Image.new('RGB', (W + ins.width + 10, H), (255, 255, 255)); out.paste(im, (0, 0)); out.paste(ins, (W + 10, 0))
d2 = ImageDraw.Draw(out); bx = [tf(ix0, iz0), tf(ix1, iz1)]; d2.rectangle(bx, outline=(0, 0, 0), width=3)
im = out
im.save('review/singel_edge_compare.png', optimize=True)
print('map: review/singel_edge_compare.png', W, H)
