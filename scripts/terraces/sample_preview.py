"""Step 2 sample: café terraces (tables, parasols, chairs, people) drawn on the painted map.

Local preview only. Not wired into the viewer yet.

Reads:  public/tiles_painted_ring/manifest.json  (camera frame, same math as src/export/tiles.js)
        public/tiles_painted_ring/5/<tx>_<ty>.webp  (painted tiles at max level)
        data/processed/cafes_inside_singel.geojson  (70 venues, scene coords [x, z])
Writes: review/terraces_sample_before.png, review/terraces_sample_after.png
Run:    python3 scripts/terraces/sample_preview.py   (needs PIL)

Sample scope: one stretch around the START_VIEW (Domtoren, scene [97.5, 40, -175]).
Objects stand at the café point (no street-side placement, no depth occlusion yet).
"""
import json, math, os, random
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
TILE = 512
LEVEL = 5
START = [97.5, 40.0, -175.0]
HALF_M = 140.0                       # stretch half-width in metres around Domtoren

man = json.load(open('public/tiles_painted_ring/manifest.json'))
FR = man['frame']
K = 2 ** LEVEL
W, H, S = FR['W0'] * K, FR['H0'] * K, FR['s0'] * K   # level dims, px per metre


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def w2p(p):
    q = [p[i] - FR['C'][i] for i in range(3)]
    return (W / 2 + dot(q, FR['right']) * S, H / 2 - dot(q, FR['up']) * S)


def depth(p):
    return dot([p[i] - FR['C'][i] for i in range(3)], FR['d'])


cx, cy = w2p(START)
# --- compose painted level-5 window around the stretch -------------------
PAD = 900
x0, y0, x1, y1 = cx - PAD, cy - PAD, cx + PAD, cy + PAD
tx0, ty0 = int(math.floor(x0 / TILE)), int(math.floor(y0 / TILE))
tx1, ty1 = int(math.floor(x1 / TILE)), int(math.floor(y1 / TILE))
canvas = Image.new('RGBA', ((tx1 - tx0 + 1) * TILE, (ty1 - ty0 + 1) * TILE), (0, 0, 0, 0))
for ty in range(ty0, ty1 + 1):
    for tx in range(tx0, tx1 + 1):
        path = f'public/tiles_painted_ring/{LEVEL}/{tx}_{ty}.webp'
        if os.path.exists(path):
            canvas.paste(Image.open(path).convert('RGBA'), ((tx - tx0) * TILE, (ty - ty0) * TILE))
ox, oy = tx0 * TILE, ty0 * TILE
crop_box = (int(x0 - ox), int(y0 - oy), int(x1 - ox), int(y1 - oy))
base = canvas.crop(crop_box)
base.save('review/terraces_sample_before.png')
CX, CY = cx - x0, cy - y0      # Domtoren point inside the crop


def to_crop(p):
    px, py = w2p(p)
    return px - x0, py - y0


# --- procedural sprites (metres -> px at this level) ----------------------
UP_Y = FR['up'][1]            # vertical metres -> px factor on screen


def draw_table(d, x, y, sc):
    # table top (ellipse), pole, base shadow
    w = 0.8 * sc; h = w * 0.55
    d.ellipse([x - w / 2, y - 0.75 * sc * UP_Y - h / 2, x + w / 2, y - 0.75 * sc * UP_Y + h / 2],
              fill=(246, 240, 226, 255), outline=(120, 95, 70, 255))
    d.line([x, y - 0.75 * sc * UP_Y, x, y], fill=(90, 70, 55, 255), width=max(1, int(sc * 0.05)))


def draw_parasol(d, x, y, sc, col):
    top = y - 2.2 * sc * UP_Y
    w = 2.4 * sc
    d.line([x, top, x, y], fill=(90, 70, 55, 255), width=max(1, int(sc * 0.06)))
    d.polygon([(x - w / 2, top + w * 0.12), (x, top - w * 0.12), (x + w / 2, top + w * 0.12), (x, top + w * 0.3)], fill=col, outline=(60, 40, 30, 255))


def draw_chair(d, x, y, sc):
    w = 0.45 * sc; h = 0.9 * sc * UP_Y
    d.rectangle([x - w / 2, y - h, x + w / 2, y], fill=(80, 64, 52, 255))


def draw_person(d, x, y, sc, shirt, trousers):
    hgt = 1.7 * sc * UP_Y
    body_w = 0.42 * sc
    d.rectangle([x - body_w / 2, y - hgt * 0.62, x + body_w / 2, y - hgt * 0.22], fill=shirt)
    d.rectangle([x - body_w / 2, y - hgt * 0.22, x + body_w / 2, y], fill=trousers)
    r = max(1.5, 0.12 * sc)
    d.ellipse([x - r, y - hgt * 0.62 - 2 * r, x + r, y - hgt * 0.62], fill=(232, 190, 150, 255))


def terrace(d, p, seed):
    rnd = random.Random(seed)
    x, z = p
    sc = S
    tx, ty = to_crop([x, 0.0, z])
    # draw order: farther objects first (larger depth = farther along d)
    items = []
    items.append(('table', tx, ty, 0.0))
    for sx in (-0.7, 0.7):
        ax, ay = to_crop([x + sx, 0.0, z + 0.25])
        items.append(('chair', ax, ay, depth([x + sx, 0, z + 0.25])))
    px1, py1 = to_crop([x + 1.1, 0.0, z - 0.6])
    px2, py2 = to_crop([x - 1.2, 0.0, z + 0.9])
    items.append(('person', px1, py1, 0))
    items.append(('person', px2, py2, 0))
    items.append(('parasol', tx, ty, 0))
    items.sort(key=lambda it: -(it[3]))
    shirts = [(180, 60, 60, 255), (60, 110, 170, 255), (235, 225, 210, 255), (90, 140, 90, 255)]
    for kind, ix, iy, _ in items:
        if kind == 'table':
            draw_table(d, ix, iy, sc)
        elif kind == 'chair':
            draw_chair(d, ix, iy, sc)
        elif kind == 'parasol':
            draw_parasol(d, ix, iy, sc, (200, 70, 60, 255) if rnd.random() < 0.5 else (240, 240, 235, 255))
        elif kind == 'person':
            draw_person(d, ix, iy, sc, rnd.choice(shirts), (50, 50, 60, 255))


# --- place on the stretch -------------------------------------------------
pts = json.load(open('data/processed/cafes_inside_singel.geojson'))['features']
sel = []
for f in pts:
    x, z = f['geometry']['coordinates']
    if abs(x - START[0]) <= HALF_M and abs(z - START[2]) <= HALF_M:
        sel.append((f['properties'].get('name', ''), x, z))
print('cafés in stretch:', len(sel))

over = Image.new('RGBA', base.size, (0, 0, 0, 0))
dr = ImageDraw.Draw(over)
for i, (name, x, z) in enumerate(sel):
    terrace(dr, (x, z), seed=i)
out = Image.alpha_composite(base, over)
out.save('review/terraces_sample_after.png')
print('wrote review/terraces_sample_before.png and review/terraces_sample_after.png', out.size)
