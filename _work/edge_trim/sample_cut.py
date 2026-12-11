import numpy as np, cv2, os
from PIL import Image
Image.MAX_IMAGE_PIXELS=None
S='/private/tmp/claude-502/s/240942657574/scratchpad'
REPO='/Users/Kos/projects/utrecht isometric map/utrecht-isometric'
SCR='/Users/Kos/.claude/uploads/365ce387-df07-4598-be0c-289471fd66a5/48762f5e-image.png'
K=0.0915; OX,OY=236,151; LX0,LY0=11264,3072
def s2L(sx,sy): return LX0+(sx-OX)/K, LY0+(sy-OY)/K
def L2s(lx,ly): return OX+(lx-LX0)*K, OY+(ly-LY0)*K
# blue west line in screenshot, rows 850..1360, cols 150..340
blue=np.asarray(Image.open(S+'/blue.png'))>0
rows=[];xs=[]
for y in range(850,1361):
    cx=np.nonzero(blue[y,150:340])[0]
    if len(cx): rows.append(y); xs.append(cx.mean()+150)
rows=np.array(rows); xs=np.array(xs)
print('line rows',rows.min(),rows.max(),'n',len(rows))
# screen -> L5 line
LY=np.array([s2L(x,y)[1] for x,y in zip(xs,rows)]); LXl=np.array([s2L(x,y)[0] for x,y in zip(xs,rows)])
ly_lo,ly_hi=LY.min(),LY.max()
print('line L5 x range',LXl.min(),LXl.max(),'y',ly_lo,ly_hi)
np.save(S+'/w_line.npy',np.stack([LY,LXl],1))
# sample: painted L5 tiles x22..25, y 22..31
TS=512
before={}; after={}
mods=[]
for tx in range(22,26):
    for ty in range(22,32):
        p=f'{REPO}/public/tiles_painted/5/{tx}_{ty}.webp'
        if not os.path.exists(p): continue
        im=Image.open(p).convert('RGBA'); a=np.array(im)
        gx0,gy0=tx*TS,ty*TS
        yy,xx=np.mgrid[0:TS,0:TS]
        Ly=gy0+yy+0.5; Lx=gx0+xx+0.5
        lx_line=np.interp(Ly,LY,LXl)
        inside_span=(Ly>=ly_lo)&(Ly<=ly_hi)
        cut=inside_span&(Lx<lx_line)
        if cut.any():
            a2=a.copy(); a2[...,3]=np.where(cut,0,a[...,3])
            mods.append((tx,ty,int(cut.sum())))
            Image.fromarray(a2).save(f'{S}/sample_tiles/5/{tx}_{ty}.webp' if False else f'{S}/_tmp_{tx}_{ty}.webp')
            before[(tx,ty)]=im
            after[(tx,ty)]=Image.fromarray(a2)
print('modified tiles',mods)
