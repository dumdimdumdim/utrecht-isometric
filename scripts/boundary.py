import json, os
import numpy as np
from shapely.geometry import shape, Polygon, MultiPolygon, Point, mapping
from shapely.ops import unary_union
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW=os.path.join(ROOT,"data","raw"); PROC=os.path.join(ROOT,"data","processed")
os.makedirs(PROC,exist_ok=True)
C=Point(136680.0,455680.0)
wj=json.load(open(os.path.join(RAW,"bgt","waterdeel.geojson")))
seen=set(); near=[]; allw=[]
for f in wj['features']:
    g=shape(f['geometry'])
    if g.is_empty: continue
    if not g.is_valid: g=g.buffer(0)
    key=(f['properties'].get('lokaal_id'), round(g.area), g.centroid.wkt)
    if key in seen: continue
    seen.add(key)
    dist=C.distance(g.centroid)
    allw.append((g,dist,g.area))
    if dist<960 and g.area<60000:
        near.append(g)
print("deduped:",len(allw),"near:",len(near),"near area sum:",round(sum(p.area for p in near)))
U=unary_union(near)
print("union type:",U.geom_type,"area:",round(U.area))
buf=U.buffer(34, resolution=12)
if buf.geom_type=='MultiPolygon':
    parts=[p for p in buf.geoms if p.contains(C)]
    B=parts[0] if parts else max(buf.geoms,key=lambda p:p.area)
else:
    B=buf
B=Polygon(B.exterior)
# smooth outer edge: convex hull of the buffered water ring removes outlet spikes/islands
B=B.convex_hull.buffer(6, resolution=8).simplify(8)
print("boundary bbox:",tuple(round(v) for v in B.bounds),"area:",round(B.area))
landmarks={"Domplein":(136797.557,455862.387),"Ledig Erf":(136972.535,454797.188),
 "Weerdsingel":(136704.343,456571.658),"Maliesingel":(137316.241,455600.393),
 "Catharijnesingel":(136530.053,455326.438),"Wittevrouwensingel":(137136.276,456346.551),
 "Tolsteegsingel":(137131.918,454913.723),"Stadhuisbrug":(136648.325,455959.036),
 "Maartensbrug":(136715.001,455827.387),"Domtoren":(136797.0,455800.0)}
ok=True
for n,(x,y) in landmarks.items():
    ins=B.contains(Point(x,y)); ok=ok and ins
    print(f"  {n}: inside={ins}")
print("ALL LANDMARKS INSIDE:",ok)
json.dump({"type":"Feature","properties":{"name":"scene_boundary",
  "method":"Exterior contour of the union of BGT waterdeel within 1250m of center (136680,455680), excluding rivers >60000m2; this is the Stadsbuitengracht outer edge because inner canals (Oudegracht/Nieuwegracht/Drift/etc.) lie inside the ring. Buffered +85m to include both quays, bridges and outer-bank building approaches; interior holes filled; simplified 6m.",
  "crs":"EPSG:28992","center_rd":[136680.0,455680.0],"buffer_m":85},
  "geometry":mapping(B)}, open(os.path.join(PROC,"boundary.geojson"),"w"))
json.dump({"type":"FeatureCollection","features":[{"type":"Feature","properties":{"area":round(a),"dist":round(d)},"geometry":mapping(g)} for g,d,a in allw if d<1250 and a<60000]}, open(os.path.join(PROC,"near_water_debug.geojson"),"w"))
print("saved boundary.geojson + near_water_debug.geojson")