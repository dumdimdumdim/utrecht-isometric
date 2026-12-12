import json, math
from PIL import Image, ImageDraw
exec(open('poly.py').read().split('img=Image.open')[0])
m=json.load(open('../../../public/tiles_painted/manifest.json'))
painted=set(map(tuple,m['levels'][5]['tiles']))
def dist_pt_seg(px,py,ax,ay,bx,by):
    dx,dy=bx-ax,by-ay; L=dx*dx+dy*dy
    t=0 if L==0 else max(0,min(1,((px-ax)*dx+(py-ay)*dy)/L))
    return math.hypot(px-(ax+t*dx),py-(ay+t*dy))
segs=list(zip(P,P[1:]))  # open line (no NE closure)
ring=set()
for tx in range(14,60):
  for ty in range(0,40):
    if (tx,ty) in painted: continue
    # must touch painted (8-neighbour)
    if not any((tx+a,ty+b) in painted for a in(-1,0,1) for b in(-1,0,1)): continue
    cx,cy=(tx-22)*32+16,(ty-6)*32+16
    d=min(dist_pt_seg(cx,cy,*s[0],*s[1]) for s in segs)
    if d<=32: ring.add((tx,ty))
ring=sorted(ring)
print(len(ring)); print(ring)
json.dump(ring,open('ring_tiles.json','w'))
# overlay
img=Image.open('overview_L5.png').convert('RGB'); S=2
img=img.resize((img.width*S,img.height*S),Image.NEAREST); d=ImageDraw.Draw(img)
for tx,ty in ring:
    x=(tx-22)*32*S; y=(ty-6)*32*S; d.rectangle([x,y,x+32*S-1,y+32*S-1],outline=(0,200,0),width=3)
d.line([(a*S,b*S) for a,b in P],fill=(255,0,160),width=4)
img.save('ring_preview.png'); print(img.size)
