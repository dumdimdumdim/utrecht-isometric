"""Place the owner's café sprites on the street in front of the 15 outdoor_seating venues.

Reads:  data/processed/terrace_points_outdoor.geojson   (15 venues, scene coords [x, z])
        data/raw/bgt/wegdeel.geojson                   (BGT road/footpath polygons, RD New)
        public/sprites/terraces/index.json + t_NNN.png  (cut from the owner's sheet)
        public/tiles_painted_ring/manifest.json, tiles at level 5 (painted map)
Writes: data/processed/terrace_placements.json          (venue -> street point, sprite, distance)
        review/terraces_street_preview.png               (painted crop with sprites, the densest area)

Scene = RD New - (136680, 455680). Venue -> nearest footpath/road polygon within 25 m.
Sprite sits on that street point (bottom centre = ground). No depth occlusion yet.
Run: python3 scripts/terraces/place_street.py   (needs numpy, PIL, shapely)
"""
import json, math, os
import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import shape, Point
from shapely.ops import nearest_points

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
ORIGIN = (136680.0, 455680.0)
MAX_DIST = 25.0
STREET_FUNCS = {'voetpad', 'fietspad', 'parkeervlak', 'voetpad op trap'}  # no car lanes: terraces go on footpaths
TABLE_M = 4.0          # on-screen width of one table group, metres
TILE, LEVEL = 512, 5
STREET_Y = 3.0        # city street level, +3.0 m NAP (project fact); water +0.5, werf +0.8

venues = json.load(open('data/processed/terrace_points_outdoor.geojson'))['features']
pts = [(f['properties'], Point(*f['geometry']['coordinates'])) for f in venues]

# --- street polygons near the venues (scene coords) ---------------------
roads = json.load(open('data/raw/bgt/wegdeel.geojson'))['features']
near = []
for f in roads:
    if f['properties'].get('functie') not in STREET_FUNCS:
        continue
    g = shape(f['geometry'])
    gs = g.__class__.__name__
    if gs == 'MultiPolygon':
        g = max(g.geoms, key=lambda q: q.area)
    gx0, gz0, gx1, gz1 = g.bounds
    gx0 -= ORIGIN[0]; gx1 -= ORIGIN[0]; gz0 -= ORIGIN[1]; gz1 -= ORIGIN[1]
    # keep only polygons whose box is within 40 m of some venue
    if not any(gx0 - 40 <= p.x <= gx1 + 40 and gz0 - 40 <= p.y <= gz1 + 40 for _, p in pts):
        continue
    from shapely.affinity import translate
    near.append((f['properties']['functie'], translate(g, -ORIGIN[0], -ORIGIN[1])))
print('street polygons near venues:', len(near))

# --- nearest street point per venue ------------------------------------
placements = []
for props, p in pts:
    best = None
    for func, g in near:
        d = g.distance(p)
        if d <= MAX_DIST and (best is None or d < best[0]):
            q = nearest_points(g, p)[0]
            best = (d, func, q)
    if best is None:
        print('  no street within', MAX_DIST, 'm:', props.get('name'))
        continue
    d, func, q = best
    placements.append({'venue': props.get('name') or '(no name)', 'amenity': props.get('amenity'),
                       'street_type': func, 'dist_m': round(d, 2), 'x': round(q.x, 2), 'z': round(q.y, 2)})
print('placed:', len(placements), 'of', len(pts))
json.dump(placements, open('data/processed/terrace_placements.json', 'w'), ensure_ascii=False, indent=1)
for r in placements:
    print(f"  {r['venue']:35s} {r['street_type']:20s} {r['dist_m']:5.1f} m")

# --- preview: densest 280 m window, painted level 5 -----------------------
man = json.load(open('public/tiles_painted_ring/manifest.json'))
FR = man['frame']
K = 2 ** LEVEL
W, H, S = FR['W0'] * K, FR['H0'] * K, FR['s0'] * K


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def w2p(p):
    q = [p[i] - FR['C'][i] for i in range(3)]
    return (W / 2 + dot(q, FR['right']) * S, H / 2 - dot(q, FR['up']) * S)


if not placements:
    raise SystemExit('no placements')
best_c, best_n = None, -1
for r in placements:
    n = sum(1 for q in placements if math.hypot(q['x'] - r['x'], q['z'] - r['z']) <= 140)
    if n > best_n:
        best_c, best_n = (r['x'], r['z']), n
cxs, czs = best_c
sx, sy = w2p([cxs, 0.0, czs])
PAD = 1300
x0, y0, x1, y1 = sx - PAD, sy - PAD, sx + PAD, sy + PAD
tx0, ty0 = int(math.floor(x0 / TILE)), int(math.floor(y0 / TILE))
tx1, ty1 = int(math.floor(x1 / TILE)), int(math.floor(y1 / TILE))
canvas = Image.new('RGBA', ((tx1 - tx0 + 1) * TILE, (ty1 - ty0 + 1) * TILE), (0, 0, 0, 0))
for ty in range(ty0, ty1 + 1):
    for tx in range(tx0, tx1 + 1):
        pth = f'public/tiles_painted_ring/{LEVEL}/{tx}_{ty}.webp'
        if os.path.exists(pth):
            canvas.paste(Image.open(pth).convert('RGBA'), ((tx - tx0) * TILE, (ty - ty0) * TILE))
ox, oy = tx0 * TILE, ty0 * TILE
base = canvas.crop((int(x0 - ox), int(y0 - oy), int(x1 - ox), int(y1 - oy)))

index = json.load(open('public/sprites/terraces/index.json'))
# parasol-and-people groups: the sheet's parasol rows (indices 30-47 in the sorted cut)
PARASOL = [i for i in range(30, min(48, len(index)))]
# --- depth occlusion, same rule as the boats layer -------------------------
# scene depth (metres along the camera axis) from the depth tiles; a sprite pixel is hidden
# where a building is nearer the camera than the street point the sprite stands on.
SENT = 16777215
DM = man['depth']
dmin, dmax = DM['min'], DM['max']
ORIG_X, ORIG_Y = int(x0), int(y0)            # crop origin in level pixels
Dep = np.full((base.height, base.width), np.inf, np.float32)
for ty in range(ty0, ty1 + 1):
    for tx in range(tx0, tx1 + 1):
        dp = f'public/tiles/depth/{LEVEL}/{tx}_{ty}.png'
        if not os.path.exists(dp):
            continue
        arr = np.asarray(Image.open(dp).convert('RGB')).astype(np.int64)
        v = arr[..., 0] * 65536 + arr[..., 1] * 256 + arr[..., 2]
        dep = np.where(v >= SENT, np.inf, dmin + (v / SENT) * (dmax - dmin)).astype(np.float32)
        dx, dy = tx * TILE - ORIG_X, ty * TILE - ORIG_Y
        h, w = dep.shape
        ax0, ay0 = max(0, dx), max(0, dy)
        ax1, ay1 = min(base.width, dx + w), min(base.height, dy + h)
        if ax1 > ax0 and ay1 > ay0:
            Dep[ay0:ay1, ax0:ax1] = dep[ay0 - dy:ay1 - dy, ax0 - dx:ax1 - dx]
d_axis = FR['d']
def depth_of(p):
    return dot([p[i] - FR['C'][i] for i in range(3)], d_axis)

OCC_MARGIN = 0.8   # metres: a building this much nearer the camera hides the sprite
over = Image.new('RGBA', base.size, (0, 0, 0, 0))
drawn, hidden_px, total_px = 0, 0, 0
items = []
for k, r in enumerate(placements):
    px, py = w2p([r['x'], STREET_Y, r['z']])
    px, py = px - x0, py - y0
    if not (0 <= px < base.width and 0 <= py < base.height):
        continue
    idx = PARASOL[k % len(PARASOL)]
    spr = Image.open(os.path.join('public/sprites/terraces', index[idx]['file'])).convert('RGBA')
    bb = spr.getbbox()
    if bb:
        spr = spr.crop(bb)
    scale = (TABLE_M * S) / max(1, spr.width)
    spr = spr.resize((max(1, int(spr.width * scale)), max(1, int(spr.height * scale))), Image.LANCZOS)
    items.append((px, py, spr, r['venue'], depth_of([r['x'], STREET_Y, r['z']])))
items.sort(key=lambda t: t[1])            # back to front: smaller y is farther up the image
for px, py, spr, _, dA in items:
    left, top = int(round(px - spr.width / 2)), int(round(py - spr.height))
    arr = np.array(spr)
    h, w = arr.shape[:2]
    # overlap of the sprite box with the crop
    sx0, sy0 = max(0, -left), max(0, -top)
    sx1, sy1 = min(w, base.width - left), min(h, base.height - top)
    if sx1 > sx0 and sy1 > sy0:
        dreg = Dep[top + sy0:top + sy1, left + sx0:left + sx1]
        occ = np.isfinite(dreg) & (dreg < dA - OCC_MARGIN)
        region_alpha = arr[sy0:sy1, sx0:sx1, 3]
        total_px += int((region_alpha > 0).sum())
        hidden_px += int(((region_alpha > 0) & occ).sum())
        region_alpha[occ] = 0
        arr[sy0:sy1, sx0:sx1, 3] = region_alpha
    over.alpha_composite(Image.fromarray(arr, 'RGBA'), (left, top))
    drawn += 1
print('occlusion: hidden share of sprite pixels =', round(hidden_px / max(1, total_px), 3))
out = Image.alpha_composite(base, over)
out.convert('RGB').save('review/terraces_street_preview.png')

# close-up: 360 px around the densest venue (level-5 pixels), upscaled 3x so the people read clearly
CU = 180
ccx, ccy = sx - x0, sy - y0
cu = out.crop((int(ccx - CU), int(ccy - CU), int(ccx + CU), int(ccy + CU)))
cu = cu.resize((cu.width * 3, cu.height * 3), Image.LANCZOS)
cu.convert('RGB').save('review/terraces_closeup.png')
print('sprites drawn in preview window:', drawn, '(window centred on', round(cxs), round(czs), ')')
