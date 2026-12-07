import sys, os, numpy as np, shapely
from PIL import Image, ImageDraw
from shapely.geometry import box
sys.argv=['x','_sample/city/data']
src=open('scripts/bridge_rebuild.py').read().split("up = br[:, :, 4]")[0]; exec(src)
x0,x1,z0,z1=map(float,os.environ['BOX'].split(',')); K=8
im=Image.new('RGB',(int((x1-x0)*K),int((z1-z0)*K)),'white'); d=ImageDraw.Draw(im,'RGBA')
T=lambda xs,zs:[((x-x0)*K,(z-z0)*K) for x,z in zip(xs,zs)]
B=box(x0,z0,x1,z1)
for g,col in ((WAT,(150,200,220,255)),(WERF,(220,200,170,255))):
  for p in parts(g.intersection(B)): d.polygon(T(*p.exterior.xy),fill=col)
c=np.fromfile(D+'/bridges.bin',np.float32).reshape(-1,3,9)
cc=c[:,:,[0,2]].mean(1); c=c[(cc[:,0]>x0)&(cc[:,0]<x1)&(cc[:,1]>z0)&(cc[:,1]<z1)]
up=c[:,:,4].mean(1)>0.9
for t in c[up&(c[:,:,1].mean(1)>2.9)]: d.polygon(T(t[:,0],t[:,2]),fill=(170,120,80,90))
for t in c[np.abs(c[:,:,4].mean(1))<0.3]: d.line(T(t[[0,1,2,0],0],t[[0,1,2,0],2]),fill=(220,0,0,255),width=1)
for p in parts(BGT.intersection(B)): d.line(T(*p.exterior.xy),fill=(0,140,0,255),width=2)
for gx in range(int(x0)//10*10,int(x1)+1,10): d.line([((gx-x0)*K,0),((gx-x0)*K,im.size[1])],fill=(0,0,0,40)); d.text(((gx-x0)*K+2,2),str(gx),fill='black')
for gz in range(int(z0)//10*10,int(z1)+1,10): d.line([(0,(gz-z0)*K),(im.size[0],(gz-z0)*K)],fill=(0,0,0,40)); d.text((2,(gz-z0)*K+2),str(gz),fill='black')
im.save(os.environ['OUT'])
