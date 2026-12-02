import json, sys, glob, numpy as np
from PIL import Image, ImageDraw, ImageFont
R, rowsf, out = sys.argv[1], sys.argv[2], sys.argv[3]
OX, OY = 136680.0, 455680.0
rows = {r['id']: r for r in json.load(open(rowsf))}
G = json.load(open(rowsf + '.geom.json'))
wg = json.load(open(f'{R}/data/raw/watergevels.geojson'))['features']
def tris(p):
    a = np.fromfile(p, dtype=np.float32).reshape(-1, 27); a = a[a[:, 4] > 0.5]
    return np.stack([a[:, [0, 9, 18]] + OX, OY - a[:, [2, 11, 20]]], -1), a[:, 1]
def render(x0, y0, x1, y1, ppm, path, labels):
    W, H = int((x1 - x0) * ppm), int((y1 - y0) * ppm)
    im = Image.new('RGB', (W, H), (238, 234, 222)); d = ImageDraw.Draw(im)
    tf = lambda x, y: ((x - x0) * ppm, (y1 - y) * ppm)
    def fill(P, col):
        m = (P[:, :, 0].max(1) >= x0) & (P[:, :, 0].min(1) <= x1) & (P[:, :, 1].max(1) >= y0) & (P[:, :, 1].min(1) <= y1)
        for t in P[m]: d.polygon([tf(*p) for p in t], fill=col)
    for name, col in [('terrain', (232, 226, 210)), ('green', (196, 216, 170)), ('streets', (220, 214, 200)), ('water', (150, 196, 214)), ('bridges', (200, 190, 175))]:
        fill(tris(f'{R}/public/data/{name}.bin')[0], col)
    roofs = [tris(p)[0] for p in glob.glob(f'{R}/public/data/cell_*_r.bin')]
    fill(np.concatenate(roofs), (186, 160, 150))
    def rings(geo):
        polys = geo['coordinates'] if geo['type'] == 'MultiPolygon' else [geo['coordinates']]
        for p in polys:
            for r in p: yield r
    for r in rings(G['bgt']): d.line([tf(*p) for p in r], fill=(40, 70, 160), width=1)
    for r in rings(G['water']): d.line([tf(*p) for p in r], fill=(20, 110, 140), width=max(1, int(ppm / 2)))
    try: font = ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc', max(11, int(ppm * 4)))
    except Exception: font = ImageFont.load_default()
    for f in wg:
        r = rows[f['properties']['ID']]; m = r['dW_max']
        col = (0, 150, 60) if m <= 0.5 else (240, 140, 0) if m <= 2 else (220, 0, 0)
        d.line([tf(*p) for p in f['geometry']['coordinates']], fill=col, width=max(3, int(ppm * 1.2)))
        if labels and m > 2:
            cx, cy = tf(r['x'], r['y']); d.text((cx + 6, cy - 6), f"{r['id']} {m:.1f}m", fill=(160, 0, 0), font=font)
    lg = ["watergevels: green <=0.5 m, orange 0.5-2 m, red >2 m from build water edge",
          "teal = r13 build water edge, thin blue = BGT waterdeel edge, brown = r13 roofs"]
    d.rectangle([0, 0, W, 16 * len(lg) * max(1, ppm // 2) + 8], fill=(255, 255, 255))
    for i, s in enumerate(lg): d.text((8, 4 + i * 16 * max(1, ppm // 2)), s, fill=(0, 0, 0), font=font if labels else None)
    im.save(path, optimize=True); print(path, W, H)
xs = [c[0] for f in wg for c in f['geometry']['coordinates']]; ys = [c[1] for f in wg for c in f['geometry']['coordinates']]
render(min(xs) - 40, min(ys) - 40, max(xs) + 40, max(ys) + 40, 4, out + '_detail.png', True)
for nm, (cx, cy) in {'west': (136690, 455890), 'south': (136735, 455745)}.items():
    render(cx - 60, cy - 60, cx + 60, cy + 60, 10, out + f'_zoom_{nm}.png', True)
