"""QA: street-level visibility from place_visible.py's ray model drawn over the painted map.
green = a sprite here would be visible, red = hidden (building/tree/quay), around the start view.
Writes review/terraces_visibility' + ('' if TS_DIR == 'tiles_painted_ring' else '_model') + '.png. Run: python3 scripts/terraces/visibility_map.py"""
import runpy, math, os, json
import numpy as np
from PIL import Image, ImageDraw
g = runpy.run_path(os.path.join(os.path.dirname(__file__), 'place_visible.py'))
FR = g['FR']; LEVEL, TILE = 4, 512; K = 2 ** LEVEL
man = json.load(open('public/tiles_painted_ring/manifest.json'))
W, H, S = FR['W0'] * K, FR['H0'] * K, FR['s0'] * K
def w2p(p):
    q = [p[i] - FR['C'][i] for i in range(3)]
    return (W / 2 + sum(a * b for a, b in zip(q, FR['right'])) * S, H / 2 - sum(a * b for a, b in zip(q, FR['up'])) * S)
import sys
TS_DIR = sys.argv[1] if len(sys.argv) > 1 else 'tiles_painted_ring'
cx, cz = 70, -200
sx, sy = w2p([cx, 3, cz]); PAD = 700
x0, y0 = sx - PAD, sy - PAD
tx0, ty0, tx1, ty1 = int(x0 // TILE), int(y0 // TILE), int((sx + PAD) // TILE), int((sy + PAD) // TILE)
cv = Image.new('RGBA', ((tx1 - tx0 + 1) * TILE, (ty1 - ty0 + 1) * TILE))
for ty in range(ty0, ty1 + 1):
    for tx in range(tx0, tx1 + 1):
        p = f'public/{TS_DIR}/{LEVEL}/{tx}_{ty}.webp'
        if os.path.exists(p): cv.paste(Image.open(p).convert('RGBA'), ((tx - tx0) * TILE, (ty - ty0) * TILE))
cv = cv.crop((int(x0 - tx0 * TILE), int(y0 - ty0 * TILE), int(x0 - tx0 * TILE) + 2 * PAD, int(y0 - ty0 * TILE) + 2 * PAD))
ov = Image.new('RGBA', cv.size); d = ImageDraw.Draw(ov)
for x in np.arange(cx - 160, cx + 160, 2.0):
    for z in np.arange(cz - 160, cz + 160, 2.0):
        if not g['pave_u'].contains(g['Point'](x, z)): continue
        i, j, ok = g['cell'](np.array([x]), np.array([z]))
        if not ok[0]: continue
        y0g = float(g['G'][j[0], i[0]])
        if g['B'][j[0], i[0]] > 0: continue
        vis = g['visible'](x, z, y0g)
        px, py = w2p([x, y0g, z]); px -= x0; py -= y0
        d.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(0, 200, 0, 200) if vis else (230, 0, 0, 150))
for v in g['venues']:
    px, py = w2p([v['x'], 3, v['z']]); px -= x0; py -= y0
    d.rectangle([px - 4, py - 4, px + 4, py + 4], outline=(0, 0, 255, 255), width=2)
Image.alpha_composite(cv, ov).convert('RGB').save('review/terraces_visibility' + ('' if TS_DIR == 'tiles_painted_ring' else '_model') + '.png')
