import json, sys, glob, numpy as np
from shapely.geometry import shape, LineString, Polygon
from PIL import Image, ImageDraw, ImageFont
R, out = sys.argv[1], sys.argv[2]
OX, OY = 136680.0, 455680.0
ring = json.load(open(f'{R}/data/processed/singel_inner_edge_auto.geojson'))['geometry']['coordinates'][0]
edge_rd = [(x + OX, OY - z) for x, z in ring]
E = Polygon(edge_rd); eb = E.exterior
wg = json.load(open(f'{R}/data/raw/watergevels.geojson'))['features']
rows = []; alld = []
for f in wg:
    L = LineString(f['geometry']['coordinates']); n = max(2, int(L.length) + 1)
    d = np.array([L.interpolate(i / (n - 1), normalized=True).distance(eb) for i in range(n)])
    alld += list(d)
    rows.append(dict(id=f['properties']['ID'], dSingel_min=round(float(d.min()), 2), dSingel_mean=round(float(d.mean()), 2),
                     inside_singel=E.contains(L.centroid), touches_1m=bool(d.min() <= 1.0)))
alld = np.array(alld)
summ = dict(n=len(rows), within_1m=sum(r['touches_1m'] for r in rows), inside_ring=sum(r['inside_singel'] for r in rows),
            dist_min=round(float(alld.min()), 1), dist_median=round(float(np.median(alld)), 1), dist_max=round(float(alld.max()), 1),
            edge_length_m=round(eb.length))
print(summ); json.dump(dict(summary=summ, rows=rows), open(out + '_singel.json', 'w'), indent=1)
# map: whole model at 0.5 m/px
x0, y0, x1, y1 = E.bounds; x0 -= 120; y0 -= 120; x1 += 120; y1 += 120; ppm = 1.0
W, H = int((x1 - x0) * ppm), int((y1 - y0) * ppm)
im = Image.new('RGB', (W, H), (238, 234, 222)); dr = ImageDraw.Draw(im)
tf = lambda x, y: ((x - x0) * ppm, (y1 - y) * ppm)
def tris(p):
    a = np.fromfile(p, dtype=np.float32).reshape(-1, 27); a = a[a[:, 4] > 0.5]
    return np.stack([a[:, [0, 9, 18]] + OX, OY - a[:, [2, 11, 20]]], -1)
for name, col in [('terrain', (232, 226, 210)), ('green', (196, 216, 170)), ('streets', (220, 214, 200)), ('water', (150, 196, 214)), ('bridges', (200, 190, 175))]:
    for t in tris(f'{R}/public/data/{name}.bin'): dr.polygon([tf(*p) for p in t], fill=col)
for p in glob.glob(f'{R}/public/data/cell_*_r.bin'):
    for t in tris(p): dr.polygon([tf(*q) for q in t], fill=(186, 160, 150))
dr.line([tf(*p) for p in edge_rd], fill=(150, 0, 170), width=4)
for f in wg: dr.line([tf(*p) for p in f['geometry']['coordinates']], fill=(220, 0, 0), width=6)
try: font = ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc', 22)
except Exception: font = ImageFont.load_default()
dr.rectangle([0, 0, W, 70], fill=(255, 255, 255))
dr.text((10, 8), 'r13 top view (933a38d). Purple = singel_inner_edge_auto, red = watergevels (67 lines)', fill=(0, 0, 0), font=font)
dr.text((10, 38), f"lines within 1 m of Singel edge: {summ['within_1m']} / {summ['n']}; distance min {summ['dist_min']} m, median {summ['dist_median']} m", fill=(0, 0, 0), font=font)
im.save(out + '_singel.png', optimize=True); print(out + '_singel.png', W, H)
