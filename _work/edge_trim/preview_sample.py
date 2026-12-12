import numpy as np, os
from PIL import Image, ImageDraw
Image.MAX_IMAGE_PIXELS=None
exec(open('/private/tmp/claude-502/s/240942657574/scratchpad/sample_cut.py').read().split('# blue west line')[0])
TS=512
def render(cut):
    # region screen box
    bx0,by0,bx1,by1=100,180,720,1400
    W,H=bx1-bx0,by1-by0
    out=np.zeros((H,W,4),np.float32)
    for tx in range(22,42):
        for ty in range(5,34):
            p=f'{REPO}/public/tiles_painted/5/{tx}_{ty}.webp'
            if not os.path.exists(p): continue
            im=Image.open(p).convert('RGBA')
            if cut and (tx,ty) in cut: im=cut[(tx,ty)]
            # tile screen rect
            sx0,sy0=L2s(tx*TS,ty*TS); sx1,sy1=L2s((tx+1)*TS,(ty+1)*TS)
            w=max(1,round(sx1-sx0)); h=max(1,round(sy1-sy0))
            r=im.resize((w,h),Image.BILINEAR)
            a=np.asarray(r).astype(np.float32)
            X=int(round(sx0))-bx0; Y=int(round(sy0))-by0
            x0,y0=max(X,0),max(Y,0); x1,y1=min(X+w,W),min(Y+h,H)
            if x1<=x0 or y1<=y0: continue
            sub=a[y0-Y:y1-Y, x0-X:x1-X]
            al=sub[...,3:4]/255.
            out[y0:y1,x0:x1,:3]=sub[...,:3]*al+out[y0:y1,x0:x1,:3]*(1-al)
            out[y0:y1,x0:x1,3]=np.maximum(out[y0:y1,x0:x1,3],sub[...,3])
    bg=np.array([234,241,244],np.float32)
    rgb=out[...,:3]*(out[...,3:4]/255.)+bg*(1-out[...,3:4]/255.)
    return Image.fromarray(rgb.clip(0,255).astype(np.uint8))
# recompute cut tiles from the same logic
exec(open('/private/tmp/claude-502/s/240942657574/scratchpad/sample_cut.py').read().split('# sample: painted')[0].split('print(\'line rows\'')[0]) if False else None
LYa,LXa=np.load(S+'/w_line.npy')[:,0],np.load(S+'/w_line.npy')[:,1]
cut={}
for tx in range(22,42):
    for ty in range(5,34):
        p=f'{REPO}/public/tiles_painted/5/{tx}_{ty}.webp'
        if not os.path.exists(p): continue
        im=Image.open(p).convert('RGBA'); a=np.array(im)
        yy,xx=np.mgrid[0:TS,0:TS]
        Ly=ty*TS+yy+0.5; Lx=tx*TS+xx+0.5
        lx=np.interp(Ly,LYa,LXa)
        c=(Ly>=LYa.min())&(Ly<=LYa.max())&(Lx<lx)
        if c.any():
            a2=a.copy(); a2[...,3]=np.where(c,0,a[...,3]); cut[(tx,ty)]=Image.fromarray(a2)
before=render(None); after=render(cut)
scr=Image.open('/Users/Kos/.claude/uploads/365ce387-df07-4598-be0c-289471fd66a5/48762f5e-image.png').convert('RGB').crop((100,180,720,1400))
W,H=scr.size
canvas=Image.new('RGB',(W*3+20,H),(255,255,255))
canvas.paste(scr,(0,0)); canvas.paste(before,(W+10,0)); canvas.paste(after,(2*W+20,0))
canvas=canvas.resize((canvas.width*2//2*1,canvas.height*1))
canvas.save(S+'/preview_sample_sw.png')
print('ok',canvas.size)
