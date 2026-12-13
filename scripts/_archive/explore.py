import gzip, json, os, glob
import numpy as np
from shapely.geometry import shape, Polygon, MultiPolygon
from shapely.ops import unary_union
RAW=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"data","raw")

# ---- CityJSON structure ----
d=json.load(gzip.open(os.path.join(RAW,"3dbag","10-492-594.city.json.gz"),'rt'))
print("tile keys:", list(d.keys()), "transform:", d.get('transform'))
cos=d['CityObjects']; types={}; lods={}
for k,v in cos.items():
    types[v.get('type')]=types.get(v.get('type'),0)+1
    for g in v.get('geometry',[]): lods[g.get('lod')]=lods.get(g.get('lod'),0)+1
print("types:", types, "lods:", lods, "nverts:", len(d['vertices']))
for k,v in cos.items():
    g22=[g for g in v.get('geometry',[]) if g.get('lod')=='2.2']
    if g22 and v.get('type')=='Building':
        g=g22[0]
        print("SAMPLE", k, "attrs:", json.dumps(v.get('attributes',{}))[:400])
        print("geom type:", g.get('type'), "sem:", json.dumps(g.get('semantics',{}))[:300])
        b=g.get('boundaries',[])
        print("shells:", len(b), "rings shell0:", len(b[0]) if b else 0, "ring0:", b[0][0][:6] if b and b[0] else None)
        break

# ---- waterdeel: identify singel ring ----
wj=json.load(open(os.path.join(RAW,"bgt","waterdeel.geojson")))
C=np.array([136750.0,455750.0])
rows=[]
for f in wj['features']:
    g=shape(f['geometry'])
    if g.is_empty: continue
    c=np.array(g.centroid.coords[0])
    dist=np.linalg.norm(c-C)
    # max vertex distance
    try:
        coords=np.array(g.exterior.coords) if g.geom_type=='Polygon' else np.array(g.geoms[0].exterior.coords)
        maxd=np.max(np.linalg.norm(coords-C,axis=1))
    except Exception:
        maxd=dist
    rows.append((f['properties'].get('lokaal_id','')[:20], round(g.area), round(dist), round(maxd), f['properties'].get('plus_type') or f['properties'].get('type')))
rows.sort(key=lambda r:-r[1])
print("\nTOP 25 water by area (id,area,centroid_dist,maxvert_dist,type):")
for r in rows[:25]: print(r)
print("n water:", len(rows))
# distance histogram of centroids
dists=np.array([r[2] for r in rows])
print("centroid dist percentiles:", np.percentile(dists,[10,25,50,75,90,95]).round(0))

# ---- building ground heights (NAP) across tiles for datum ----
gz=[]
for p in glob.glob(os.path.join(RAW,"3dbag","*.gz"))[:4]:
    dd=json.load(gzip.open(p,'rt'))
    tr=dd['transform']; sc=np.array(tr['scale']); tl=np.array(tr['translate'])
    V=np.array(dd['vertices'])*sc+tl
    for k,v in dd['CityObjects'].items():
        for g in v.get('geometry',[]):
            if g.get('lod') in ('1.2','1.3','2.2') and g.get('type') in ('Solid','MultiSurface','CompositeSolid'):
                sem=g.get('semantics',{})
                surfs=sem.get('surfaces',[])
                vals=sem.get('values',[])
                # ground surface z
                b=g['boundaries']
                # collect min z of building
                def collect(x):
                    if isinstance(x[0],int): return [x]
                    out=[]
                    for y in x: out+=collect(y)
                    return out
                rings=collect(b)
                zs=[]
                for ring in rings:
                    if ring: zs.append(V[ring][:,2].min())
                if zs: gz.append(min(zs))
                break
        if len(gz)>4000: break
    if len(gz)>4000: break
gz=np.array(gz)
print("\nbuilding min-z (NAP) percentiles:", np.percentile(gz,[5,25,50,75,95]).round(2), "n=",len(gz))