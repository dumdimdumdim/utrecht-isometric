import json, math
import numpy as np
from shapely.geometry import MultiPoint
D='public/data'
cen=np.array([644.6,415.7])
m=json.load(open(f'{D}/buildings_meta.json'))
cells={}
for b in m:
    if math.hypot(b['cx']-cen[0],b['cz']-cen[1])>70: continue
    c=b['cell']
    if c not in cells: cells[c]=np.fromfile(f"{D}/cell_{c}_r.bin",dtype=np.float32).reshape(-1,27)
    R=cells[c][b['r0']:b['r0']+b['rn']]
    xy=np.c_[R[:,[0,9,18]].ravel(),R[:,[2,11,20]].ravel()]
    hull=MultiPoint([tuple(p) for p in xy]).convex_hull
    ncv=len(hull.exterior.coords)-1 if hull.geom_type=='Polygon' else 0
    a=hull.area; per=hull.length; circ=4*math.pi*a/per**2 if per>0 else 0
    ymax=R[:,[1,10,19]].max()
    print(b['id'][-10:], 'c',round(b['cx'],1),round(b['cz'],1),'dist',round(math.hypot(b['cx']-cen[0],b['cz']-cen[1]),1),'hullverts',ncv,'circ',round(circ,2),'area',round(a,1),'ymax',round(float(ymax),1),'rn',b['rn'])
