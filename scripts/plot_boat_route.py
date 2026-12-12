"""Draws the boat route (public/routes.json) over painted L<level> tiles -> _work/boats_shots/route_L<level>.png.
Usage: python3 scripts/plot_boat_route.py [level] [routes.json]"""
import json, sys, math, os
from PIL import Image, ImageDraw
L = int(sys.argv[1]) if len(sys.argv) > 1 else 4
rp = sys.argv[2] if len(sys.argv) > 2 else 'public/routes.json'
m = json.load(open('public/tiles_painted/manifest.json')); f = m['frame']
k = 2 ** L; W, H, s = f['W0'] * k, f['H0'] * k, f['s0'] * k
def px(p):
    q = [p[i] - f['C'][i] for i in range(3)]
    return (W / 2 + sum(a * b for a, b in zip(q, f['right'])) * s, H / 2 - sum(a * b for a, b in zip(q, f['up'])) * s)
pts = [px(p) for p in next(r for r in json.load(open(rp))['routes'] if r['id'] == 'boat')['points']]
x0, x1 = min(p[0] for p in pts) - 150, max(p[0] for p in pts) + 150
y0, y1 = min(p[1] for p in pts) - 150, max(p[1] for p in pts) + 150
T = 512; tx0, ty0 = int(x0 // T), int(y0 // T)
img = Image.new('RGB', (int((x1 // T - tx0 + 1) * T), int((y1 // T - ty0 + 1) * T)), 'white')
for ty in range(ty0, int(y1 // T) + 1):
    for tx in range(tx0, int(x1 // T) + 1):
        fn = f'public/tiles_painted/{L}/{tx}_{ty}.webp'
        if os.path.exists(fn): img.paste(Image.open(fn).convert('RGB'), ((tx - tx0) * T, (ty - ty0) * T))
d = ImageDraw.Draw(img)
loc = [(x - tx0 * T, y - ty0 * T) for x, y in pts]
d.line(loc, fill=(255, 0, 0), width=3)
for i, p in enumerate(loc):
    if i % 10 == 0: d.text((p[0] + 4, p[1]), str(i), fill=(255, 0, 0))
out = f'_work/boats_shots/route_L{L}.png'; img.save(out); print(out, img.size)
