"""r13: flag buildings outside the old centre (beyond the Singel inner edge) as ghost.
NOT idempotent: run once from a clean public/data (git checkout first), or the fade doubles.
Ghost buildings keep their walls/roofs but get no facade units (windows/doors/shops).
Reads data/processed/singel_inner_edge_auto.geojson (scene coords) and public/data/buildings_meta.json.
"""
import json
from shapely.geometry import shape, Point
ring = shape({'type': 'Polygon', 'coordinates': json.load(open('data/processed/singel_inner_edge_auto.geojson'))['geometry']['coordinates']})
m = json.load(open('public/data/buildings_meta.json'))
for b in m:
    b['ghost'] = not ring.contains(Point(b['cx'], b['cz']))
json.dump(m, open('public/data/buildings_meta.json', 'w'), separators=(',', ':'))
print('ghost:', sum(b['ghost'] for b in m), 'of', len(m))

# r13 fade: ghost buildings are recoloured to a pale, washed-out tone (per-vertex rgb in the
# cell bins; 9 floats per vertex, 27 per triangle). Walls use w0/wn, roofs r0/rn (triangle ranges).
import numpy as np, os
FADE = np.array([0.93, 0.92, 0.90], dtype=np.float32)   # pale warm grey (old-city paper tone)
MIX = 0.6                                              # 60 % toward the pale tone
by_cell = {}
for b in m:
    if b['ghost']:
        by_cell.setdefault(b['cell'], []).append(b)
for cell, bs in by_cell.items():
    for kind, r0k, rnk in (('w', 'w0', 'wn'), ('r', 'r0', 'rn')):
        path = os.path.join('public/data', f'cell_{cell}_{kind}.bin')
        if not os.path.exists(path):
            continue
        a = np.fromfile(path, dtype=np.float32).reshape(-1, 27)
        for b in bs:
            s, n = b[r0k], b[rnk]
            if n <= 0:
                continue
            seg = a[s:s + n].reshape(-1, 3, 9)
            seg[:, :, 6:9] = seg[:, :, 6:9] * (1 - MIX) + FADE * MIX
            a[s:s + n] = seg.reshape(-1, 27)
        a.tofile(path)
print('faded ghost buildings in', len(by_cell), 'cells')
