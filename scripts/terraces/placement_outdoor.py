"""Redo of step 2 placement: only venues tagged outdoor_seating=yes inside the Singel.

Reads:  data/processed/cafes_inside_singel.geojson  (70 venues, scene coords [x, z])
Writes: data/processed/terrace_points_outdoor.geojson  (venues with outdoor_seating=yes)
        review/terraces_placement_outdoor.png  (painted crop around Domtoren with markers only, no sprites)
Run:    python3 scripts/terraces/placement_outdoor.py   (needs PIL)

Markers are the café points. Sprites are NOT drawn here: the owner rejected code-drawn sprites.
"""
import json, math, os
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
TILE, LEVEL, START, HALF_M = 512, 5, [97.5, 40.0, -175.0], 140.0
man = json.load(open('public/tiles_painted_ring/manifest.json'))
FR = man['frame']
K = 2 ** LEVEL
W, H, S = FR['W0'] * K, FR['H0'] * K, FR['s0'] * K


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def w2p(p):
    q = [p[i] - FR['C'][i] for i in range(3)]
    return (W / 2 + dot(q, FR['right']) * S, H / 2 - dot(q, FR['up']) * S)


feats = json.load(open('data/processed/cafes_inside_singel.geojson'))['features']
outdoor = [f for f in feats if f['properties'].get('outdoor_seating') == 'yes']
print('inside Singel with outdoor_seating=yes:', len(outdoor))
json.dump({'type': 'FeatureCollection', 'features': outdoor},
          open('data/processed/terrace_points_outdoor.geojson', 'w'), ensure_ascii=False, indent=1)
for f in outdoor:
    print(' ', f['properties'].get('amenity'), '|', f['properties'].get('name') or '(no name)',
          f['geometry']['coordinates'])

# painted crop around the same stretch as the step-2 sample
cx, cy = w2p(START)
PAD = 900
x0, y0, x1, y1 = cx - PAD, cy - PAD, cx + PAD, cy + PAD
tx0, ty0 = int(math.floor(x0 / TILE)), int(math.floor(y0 / TILE))
tx1, ty1 = int(math.floor(x1 / TILE)), int(math.floor(y1 / TILE))
canvas = Image.new('RGBA', ((tx1 - tx0 + 1) * TILE, (ty1 - ty0 + 1) * TILE), (0, 0, 0, 0))
for ty in range(ty0, ty1 + 1):
    for tx in range(tx0, tx1 + 1):
        p = f'public/tiles_painted_ring/{LEVEL}/{tx}_{ty}.webp'
        if os.path.exists(p):
            canvas.paste(Image.open(p).convert('RGBA'), ((tx - tx0) * TILE, (ty - ty0) * TILE))
ox, oy = tx0 * TILE, ty0 * TILE
img = canvas.crop((int(x0 - ox), int(y0 - oy), int(x1 - ox), int(y1 - oy))).convert('RGB')
d = ImageDraw.Draw(img)
for f in feats:
    x, z = f['geometry']['coordinates']
    if abs(x - START[0]) > HALF_M or abs(z - START[2]) > HALF_M:
        continue
    px, py = w2p([x, 0.0, z])
    px, py = px - x0, py - y0
    if f['properties'].get('outdoor_seating') == 'yes':
        d.ellipse([px - 7, py - 7, px + 7, py + 7], fill=(209, 72, 15), outline=(255, 255, 255))
    else:
        d.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(150, 150, 150), outline=(255, 255, 255))
d.text((10, 10), 'orange: outdoor_seating=yes (15 in Singel) | grey: other venues | markers only, no sprites', fill=(0, 0, 0))
img.save('review/terraces_placement_outdoor.png')
print('wrote review/terraces_placement_outdoor.png')
