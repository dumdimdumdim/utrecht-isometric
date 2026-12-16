"""Step 1 of the café terraces: OSM cafés/restaurants/bars/pubs inside the Singel.

Input:  data/processed/osm_cafes_raw.json  (Overpass: amenity cafe|restaurant|bar|pub|biergarten|ice_cream,
        bbox 52.085,5.105 .. 52.098,5.132; fetched with out center tags)
Edge:   data/processed/singel_inner_edge_auto.geojson (scene coords [x, z]; scene = RD New - (136680, 455680))
Writes: data/processed/cafes_inside_singel.geojson  (scene coords, one point per venue)
        review/cafes_inside_singel.png            (map for the owner)
Run:    python3 scripts/terraces/osm_cafes.py  (needs pyproj, shapely, PIL)
"""
import json, collections
from pyproj import Transformer
from shapely.geometry import Polygon, Point

ORIGIN = (136680.0, 455680.0)
to_rd = Transformer.from_crs(4326, 28992, always_xy=True)

raw = json.load(open('data/processed/osm_cafes_raw.json'))['elements']
edge = Polygon(json.load(open('data/processed/singel_inner_edge_auto.geojson'))['geometry']['coordinates'][0])

rows = []
for e in raw:
    lat = e.get('lat', e.get('center', {}).get('lat'))
    lon = e.get('lon', e.get('center', {}).get('lon'))
    x, y = to_rd.transform(lon, lat)
    sx, sz = x - ORIGIN[0], y - ORIGIN[1]
    t = e['tags']
    rows.append(dict(id=f"{e['type']}/{e['id']}", name=t.get('name', ''), amenity=t['amenity'],
                     outdoor_seating=t.get('outdoor_seating', ''), x=sx, z=sz,
                     inside=edge.contains(Point(sx, sz))))

inside = [r for r in rows if r['inside']]
print('venues total', len(rows), '| inside Singel', len(inside))
print('by type inside:', dict(collections.Counter(r['amenity'] for r in inside)))
print('with outdoor_seating tag inside:', sum(1 for r in inside if r['outdoor_seating'] == 'yes'))

fc = {'type': 'FeatureCollection', 'features': [
    {'type': 'Feature', 'properties': {k: v for k, v in r.items() if k not in ('x', 'z', 'inside')},
     'geometry': {'type': 'Point', 'coordinates': [round(r['x'], 2), round(r['z'], 2)]}}
    for r in inside]}
json.dump(fc, open('data/processed/cafes_inside_singel.geojson', 'w'), ensure_ascii=False, indent=1)

from PIL import Image, ImageDraw
xs = [r['x'] for r in rows]; zs = [r['z'] for r in rows]
x0, x1, z0, z1 = min(xs) - 30, max(xs) + 30, min(zs) - 30, max(zs) + 30
W = 1100; sc = W / (x1 - x0); H = int((z1 - z0) * sc)
img = Image.new('RGB', (W, H + 40), 'white'); d = ImageDraw.Draw(img)
P = lambda x, z: ((x - x0) * sc, (z - z0) * sc)
d.line([P(x, z) for x, z in edge.exterior.coords], fill='#2b6cb0', width=3)
for r in rows:
    px, py = P(r['x'], r['z'])
    if r['inside']:
        d.ellipse([px-4, py-4, px+4, py+4], fill='#d1480f')
    else:
        d.ellipse([px-2, py-2, px+2, py+2], fill='#bbbbbb')
d.text((10, H + 10), f"blue: Singel inner edge | grey: outside ({len(rows)-len(inside)}) | orange: inside ({len(inside)})", fill='black')
img.save('review/cafes_inside_singel.png')
