import json,os
from PIL import Image, ImageDraw
# pink outline, screenshot display coords (2218x1652)
PINK=[(755,150),(690,150),(620,172),(575,190),(570,305),(520,302),(395,302),(388,308),(395,400),(400,920),(175,925),(180,1550),(855,1490),(855,1430),(1310,1420),(1310,1190),(1535,1205),(1530,955),(1750,975)]
def to_ov(sx,sy):  # screenshot -> overview px (overview origin = L5 tile (22,6))
    return ((sx-170)/1.765, 35+(sy-135)/1.769)
P=[to_ov(*p) for p in PINK]
img=Image.open('overview_L5.png').convert('RGB')
d=ImageDraw.Draw(img)
d.line(P+[P[0]],fill=(255,0,160),width=3)
img=img.resize((img.width*2,img.height*2),Image.NEAREST)
# grid every 4 tiles (128px at 1x -> 256 at 2x) with labels
d=ImageDraw.Draw(img)
for k in range(0,img.width,64): d.line([(k,0),(k,img.height)],fill=(0,160,255,),width=1)
for k in range(0,img.height,64): d.line([(0,k),(img.width,k)],fill=(0,160,255),width=1)
img.save('check_poly.png')
print(img.size)
