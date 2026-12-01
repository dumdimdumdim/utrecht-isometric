"""r13: flag buildings outside the old centre (beyond the Singel inner edge) as ghost.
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
