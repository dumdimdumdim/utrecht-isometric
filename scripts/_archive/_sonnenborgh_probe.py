import json, math
import numpy as np
D='public/data'; OX,OY=136680.0,455680.0
def wgs2rd(lat, lon):
    dp = 0.36 * (lat - 52.15517440); dl = 0.36 * (lon - 5.38720621)
    R = [(0, 1, 190094.945), (1, 1, -11832.228), (2, 1, -114.221), (0, 3, -32.391), (1, 0, -0.705), (3, 1, -2.340), (1, 3, -0.608), (0, 2, -0.008), (2, 3, 0.148)]
    S = [(1, 0, 309056.544), (0, 2, 3638.893), (2, 0, 73.077), (1, 2, -157.984), (3, 0, 59.788), (0, 1, 0.433), (2, 2, -6.439), (1, 1, -0.032), (0, 4, 0.092), (1, 4, -0.054)]
    return (155000 + sum(c * dp ** p * dl ** q for p, q, c in R), 463000 + sum(c * dp ** p * dl ** q for p, q, c in S))
pts=[]
for t in open('data/raw/osm_sonnenborgh_way1548561416.txt').read().split():
    la,lo=t.split(','); x,y=wgs2rd(float(la),float(lo)); pts.append((x-OX,-(y-OY)))
P=np.array(pts); print('ring bounds x',P[:,0].min().round(1),P[:,0].max().round(1),'z',P[:,1].min().round(1),P[:,1].max().round(1))
cen=P.mean(0); print('ring centroid',cen.round(1))
m=json.load(open(f'{D}/buildings_meta.json'))
low=[b for b in m if math.hypot(b['cx']-cen[0],b['cz']-cen[1])<45]
for b in sorted(low,key=lambda b: math.hypot(b['cx']-cen[0],b['cz']-cen[1])):
    print(b['id'][-12:], 'cx',round(b['cx'],1),'cz',round(b['cz'],1),'dist',round(math.hypot(b['cx']-cen[0],b['cz']-cen[1]),1),'w',round(b['maxx']-b['minx'],1),'d',round(b['maxz']-b['minz'],1),'rn',b['rn'],'cell',b['cell'])
