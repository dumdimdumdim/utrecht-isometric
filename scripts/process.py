#!/usr/bin/env python3
"""Process raw geodata -> compact Three.js assets. Reproducible: python scripts/process.py
Transform (single, all layers): sceneX = rd_x - OX ; sceneZ = -(rd_y - OY) ; sceneY = nap_z - OZ.
Origin OX=136680, OY=455680 (RD New), OZ=0 (NAP). Units: metres.
"""
import gzip, json, os, glob, math, hashlib, sys
import numpy as np
import mapbox_earcut as earcut
from shapely.geometry import shape, Polygon, MultiPolygon, Point, LineString, mapping, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW=os.path.join(ROOT,"data","raw"); PROC=os.path.join(ROOT,"data","processed")
OUT=os.path.join(ROOT,"public","data"); os.makedirs(OUT,exist_ok=True)
OX,OY,OZ=136680.0,455680.0,0.0
CELL=250.0
GROUND_Z=3.0; WATER_Z=0.5
# --buildings-only: rebake ONLY cell_*_w/r.bin + buildings_meta.json + manifest.json.
# trees/water/terrain/bridges/pilot belong to sibling branches and stay untouched.
BUILDINGS_ONLY="--buildings-only" in sys.argv

# ---------- palette (Pocket City: muted gouache-on-paper pastel) ----------
# walls: muted brick/salmon x2, dusty mauve-pink x2, pale ochre x1, cream x3
WALLS=[(0.659,0.424,0.329),(0.612,0.408,0.314),(0.706,0.659,0.659),(0.612,0.565,0.565),
       (0.847,0.784,0.565),(0.910,0.863,0.753),(0.937,0.902,0.816),(0.847,0.784,0.659)]
# roofs: dominant cool LIGHT blue-gray x3, terracotta x2, cream x1
ROOFS=[(0.612,0.612,0.612),(0.565,0.565,0.533),(0.659,0.659,0.627),
       (0.659,0.424,0.329),(0.690,0.471,0.345),(0.847,0.800,0.659)]
def hseed(s):
    return int(hashlib.md5(s.encode()).hexdigest()[:8],16)
def wall_color(seed,roof):
    return WALLS[seed%len(WALLS)]
def roof_color(seed,dak):
    if dak=='flat': return ROOFS[seed%3]
    return ROOFS[3+(seed%3)] if (seed//3)%2 else ROOFS[seed%3]

# ---------- triangulation ----------
def newell(pts):
    n=np.zeros(3)
    for i in range(len(pts)):
        a=pts[i]; b=pts[(i+1)%len(pts)]
        n[0]+=(a[1]-b[1])*(a[2]+b[2]); n[1]+=(a[2]-b[2])*(a[0]+b[0]); n[2]+=(a[0]-b[0])*(a[1]+b[1])
    L=np.linalg.norm(n)
    return n/L if L>1e-9 else np.array([0,0,1.0])
def tri_ring(pts):
    """pts Nx3 planar polygon -> (tris Nx3x3, ring normal, per-face normals Nx3)."""
    if len(pts)<3: return None,None,None
    n=newell(pts)
    ax=int(np.argmax(np.abs(n)))
    axes=[i for i in range(3) if i!=ax]
    flat=pts[:,axes].astype(np.float64)
    rings=np.array([len(pts)],dtype=np.uint32)
    try:
        idx=earcut.triangulate_float64(flat,rings)
    except Exception:
        return None,None,None
    idx=np.array(idx,dtype=np.int32).reshape(-1,3)
    if len(idx)==0: return None,None,None
    tris=pts[idx]
    # drop degenerate slivers (zero-area tris from duplicate/collinear ring points)
    cr=np.cross(tris[:,1]-tris[:,0],tris[:,2]-tris[:,0])
    keep=np.linalg.norm(cr,axis=1)>1e-8
    tris=tris[keep]; cr=cr[keep]
    if len(tris)==0: return None,None,None
    # orient winding consistently with the ring normal
    if np.dot(newell(tris[0]),n)<0: tris=tris[:,::-1,:]; cr=-cr
    fn=cr/np.linalg.norm(cr,axis=1)[:,None]
    return tris,n,fn

def clean_ring(pts):
    """Heal a raw CityJSON ring (Nx3 RD/NAP) for triangulation; returns a list of
    rings (usually one). Fixes the minor val3dity ring defects at bake time:
      * 102 CONSECUTIVE_POINTS_SAME: drop consecutive duplicates (tol 0.1 mm);
      * 104 RING_SELF_INTERSECTION: project to the dominant plane, shapely
        buffer(0), keep every resulting lobe and re-interpolate the lost
        coordinate along the ORIGINAL ring so slopes keep their true heights.
    Non-planarity (203/204) needs no repair: tri_ring earcuts the projection."""
    if len(pts)<3: return []
    keep=[pts[0]]
    for p in pts[1:]:
        if np.linalg.norm(p-keep[-1])>1e-4: keep.append(p)
    if len(keep)>1 and np.linalg.norm(keep[0]-keep[-1])<=1e-4: keep.pop()
    pts=np.asarray(keep,dtype=np.float64)
    if len(pts)<3: return []
    n=newell(pts)
    ax=int(np.argmax(np.abs(n)))
    axes=[i for i in range(3) if i!=ax]
    flat=pts[:,axes]
    try:
        poly=Polygon(flat)
        if poly.is_valid: return [pts]
        fixed=poly.buffer(0)
        lobes=list(fixed.geoms) if fixed.geom_type=='MultiPolygon' else ([fixed] if fixed.geom_type=='Polygon' else [])
        closed=np.vstack([flat,flat[:1]])
        line=LineString(closed)
        cum=np.concatenate([[0.0],np.cumsum(np.linalg.norm(np.diff(closed,axis=0),axis=1))])
        out=[]
        for pg in lobes:
            if pg.area<1e-6: continue
            ext=np.array(pg.exterior.coords)[:-1]
            if len(ext)<3: continue
            rec=np.empty((len(ext),3))
            for i,q in enumerate(ext):
                d=line.project(Point(q))
                j=int(np.searchsorted(cum,d,side='right')-1)
                j=max(0,min(j,len(pts)-1))
                seg=cum[j+1]-cum[j]
                t=(d-cum[j])/seg if seg>1e-12 else 0.0
                rec[i,axes]=q
                rec[i,ax]=pts[j,ax]+t*(pts[(j+1)%len(pts),ax]-pts[j,ax])
            out.append(rec)
        return out if out else [pts]
    except Exception:
        return [pts]

def rings_from_geom(g):
    """yield (ring_vertex_indices, surface_type) for any CityJSON geometry type.
    Recursively walks boundaries to leaf rings (lists of int), pairing with the
    mirrored semantics.values surface index."""
    b=g.get('boundaries',[]); sem=g.get('semantics',{})
    surfs=sem.get('surfaces',[]); vals=sem.get('values',[])
    def styp(i):
        if isinstance(i,int) and 0<=i<len(surfs): return surfs[i].get('type','Unknown')
        return 'Unknown'
    def walk(node,v):
        if isinstance(node,list) and len(node)>0 and isinstance(node[0],int):
            yield node, styp(v)
        elif isinstance(node,list):
            if isinstance(v,list):
                for i,sub in enumerate(node):
                    yield from walk(sub, v[i] if i<len(v) else None)
            else:
                for sub in node:
                    yield from walk(sub, v)
    yield from walk(b, vals)

# ---------- accumulators ----------
class Mesh:
    def __init__(self): self.v=[]
    def add(self,tris,n,col):
        for t in tris:
            for p in t:
                self.v.extend([float(p[0]),float(p[1]),float(p[2]),float(n[0]),float(n[1]),float(n[2]),col[0],col[1],col[2]])
    def add_fn(self,tris,fn,col):
        # per-triangle face normals (fn Nx3): honest shading of non-planar roof
        # surfaces (val3dity 203/204) instead of one averaged ring normal.
        for t,f in zip(tris,fn):
            for p in t:
                self.v.extend([float(p[0]),float(p[1]),float(p[2]),float(f[0]),float(f[1]),float(f[2]),col[0],col[1],col[2]])
    def write(self,path):
        a=np.array(self.v,dtype=np.float32)
        a.tofile(path)
        return len(a)//9

def to_scene(pts_rd):
    """pts Nx3 (rd_x,rd_y,nap_z) -> scene Nx3."""
    out=np.empty_like(pts_rd)
    out[:,0]=pts_rd[:,0]-OX; out[:,1]=pts_rd[:,2]-OZ; out[:,2]=-(pts_rd[:,1]-OY)
    return out

# ---------- boundary ----------
B=shape(json.load(open(os.path.join(PROC,"boundary.geojson")))['geometry'])
Bprep=B.buffer(2)  # keep whole buildings touching boundary
OUTSIDE_KEEP_M=12.0  # r13: see building loop

# ---------- trees: species+age size model ----------
# Bomenkaart (data/raw/bomen/bomen.geojson) carries species (Legenda=genus,
# Nederlands=cultivar/species NL, Wetenschap=latin) and Plantjaar, but NO height
# or crown fields (Boomhoogte/Kroondiameter are absent). Size is therefore derived:
#   scene_h = clamp(typical_mature_height * STYLIZE_H * age_factor, H_MIN, H_MAX)
#   scene_r = clamp(typical_mature_crown_radius * STYLIZE_R * age_factor, R_MIN, R_MAX)
# age_factor = 0.30 + 0.70*min(age,50)/50  (young trees smaller; mature at 50 y;
# Plantjaar blank -> assume 40 y). STYLIZE keeps the reference look of small tidy
# crowns: real 25 m plane trees would dwarf the stylized streets. Rendered total
# height ~= 0.38*h + 1.5*r (see src/trees.js). KEEP IN SYNC with tests/test_trees.mjs.
TREE_GENUS={  # genus -> (typical mature height m, typical mature crown radius m)
 "Tilia":(20,5.5),"Platanus":(25,7.0),"Ulmus":(20,6.0),"Acer":(18,5.5),
 "Fraxinus":(22,6.0),"Aesculus":(20,6.0),"Quercus":(22,7.0),"Prunus":(8,3.0),
 "Pyrus":(9,2.5),"Robinia":(15,5.0),"Salix":(18,5.5),"Malus":(7,3.0),
 "Carpinus":(15,4.5),"Gleditsia":(15,5.0),"Sorbus":(10,3.5),"Liquidambar":(18,5.0),
 "Populus":(25,6.0),"Fagus":(20,6.0),"Alnus":(18,5.0),"Crataegus":(8,3.0),
 "Ginkgo":(15,4.0),"Parrotia":(10,4.0),"Catalpa":(12,5.0),"Styphnolobium":(12,4.5),
 "Magnolia":(8,3.0),"Taxus":(8,2.5),"Juglans":(20,6.0),"Ailanthus":(18,5.0),
 "Pterocarya":(18,6.0),"Metasequoia":(20,4.0),"Corylus":(6,3.0),"Betula":(15,4.0),
 "Taxodium":(18,4.0),"Cornus":(6,3.0),"Castanea":(20,6.0),"Morus":(12,5.0),
 "Paulownia":(15,5.0),"Pinus":(15,4.0),"Amelanchier":(6,2.5),"Zelkova":(15,5.0),
 "Laburnum":(6,2.5),"Broussonetia":(10,4.0),"Liriodendron":(20,5.0),"Cedrus":(18,5.0),
 "Cercis":(6,3.0),"Ostrya":(10,3.5),"Davidia":(12,4.0),"Koelreuteria":(8,3.5),
 "Juniperus":(6,1.5),"Ilex":(8,2.5),"Sequoiadendron":(25,5.0),"Larix":(20,4.0),
 "Sambucus":(5,2.5),"Picea":(18,3.5),"Clerodendrum":(4,2.0),"Nothofagus":(15,5.0),
 "Ficus":(10,4.0),"Soortnaam":(10,3.5)}
TREE_DEFAULT=(10,3.5)
# cultivar overrides by Nederlands: (H, R, crown form). Columnar/globe cultivars
# really do have a different silhouette than the species default.
TREE_CULTIVARS={
 "Sierpeer":(9,1.8,"column"),            # Pyrus calleryana 'Chanticleer'
 "Smalkronige iep":(15,2.2,"column"),    # Ulmus 'Lobel'
 "Zuilbeuk":(12,1.8,"column"),           # Fagus sylvatica 'Dawyck'
 "Kegelvormige haagbeuk":(10,1.8,"column"),  # Carpinus betulus 'Fastigiata'
 "Kogelrobinia":(5,2.5,"globe"),         # Robinia pseudoacacia 'Umbraculifera'
 "Noorse bolesdoorn":(6,3.0,"globe"),    # Acer platanoides 'Globosum'
 "Oosterse plataan":(20,6.0,"round"),    # Platanus orientalis
 "Dubbelbloemige paardenkastanje":(15,5.0,"round")}  # Aesculus 'Baumannii'
TREE_STYLIZE_H,TREE_STYLIZE_R=0.5,0.35
TREE_H_MIN,TREE_H_MAX,TREE_R_MIN,TREE_R_MAX=3.5,12.0,0.9,2.6
TREE_DEDUP_M=0.5  # same-genus points closer than this = one physical tree

def tree_age(pj):
    try: age=2026-int(pj)
    except Exception: age=40
    return max(0,min(250,age))

def tree_size(legenda,nederlands,pj):
    """-> (scene height m, crown radius m, form) from species table + age."""
    if nederlands in TREE_CULTIVARS: h,r,form=TREE_CULTIVARS[nederlands]
    else: h,r=TREE_GENUS.get(legenda,TREE_DEFAULT); form="round"
    f=0.30+0.70*min(tree_age(pj),50)/50.0
    H=max(TREE_H_MIN,min(TREE_H_MAX,h*TREE_STYLIZE_H*f))
    R=max(TREE_R_MIN,min(TREE_R_MAX,r*TREE_STYLIZE_R*f))
    return round(H,2),round(R,2),form

def process_trees():
    """Bomenkaart -> public/data/trees.json (ONLY this asset is written).
    Dedups same-genus registrations <0.5 m apart (double records / unremoved
    replantings): keeps the newer Plantjaar, tie -> smaller Boomnummer."""
    tj=json.load(open(os.path.join(RAW,"bomen","bomen.geojson")))
    cand=[]
    for f in tj['features']:
        x,y=f['geometry']['coordinates']
        if B.contains(Point(x,y)): cand.append((x,y,f))
    cand.sort(key=lambda t:(t[0],t[1]))
    kept=[]; dropped=[]
    for x,y,f in cand:
        p=f['properties']; gen=p.get('Legenda') or 'Soortnaam'
        try: pj=int(p.get('Plantjaar'))
        except Exception: pj=None
        try: bn=int(p.get('Boomnummer') or 0)
        except Exception: bn=0
        dup=None
        for k in reversed(kept):
            if x-k[0]>TREE_DEDUP_M: break
            if math.hypot(x-k[0],y-k[1])<TREE_DEDUP_M and k[3]==gen:
                dup=k; break
        if dup is not None:
            mine=(pj if pj is not None else 0,-bn)
            theirs=(dup[4] if dup[4] is not None else 0,-dup[5])
            if mine>theirs:
                dropped.append(dup[2]['properties'].get('Boomnummer'))
                dup[0],dup[1],dup[2],dup[4],dup[5]=x,y,f,pj,bn
            else: dropped.append(p.get('Boomnummer'))
            continue
        kept.append([x,y,f,gen,pj,bn])
    trees=[]
    for x,y,f,gen,pj,bn in kept:
        p=f['properties']; nl=p.get('Nederlands')
        h,r,form=tree_size(gen,nl,p.get('Plantjaar'))
        age=tree_age(p.get('Plantjaar'))
        trees.append({"x":round(x-OX,2),"z":round(-(y-OY),2),"sp":gen,"nl":nl,
                      "pj":pj,"s":round(0.7+min(age,120)/120*0.9,2),
                      "h":h,"r":r,"form":form,"seed":hseed(str(p.get('Boomnummer','x')))})
    json.dump(trees,open(os.path.join(OUT,"trees.json"),"w"))
    print(f"TREES in boundary: {len(trees)} (raw {len(tj['features'])}, dedup dropped {len(dropped)}: {dropped})")
    return trees

# --trees-only: regenerate just trees.json, leave every other asset untouched.
if "--trees-only" in sys.argv:
    process_trees()
    raise SystemExit(0)

# ---------- buildings ----------
# lod2.2 validation gate. 3DBAG ships a val3dity report per building
# (b3_val3dity_lod22). The OLD gate rejected EVERY non-empty report, throwing
# away geometrically usable pitched lod2.2 models (Domkerk [102,104,203], the
# station massing [104,203], ...) and baking the inferior lod1.3 fallback as
# shattered stepped plates. Every code observed in this dataset is minor for
# surface rendering and is handled at bake time:
#   102 CONSECUTIVE_POINTS_SAME          -> deduplicated in clean_ring
#   104 RING_SELF_INTERSECTION           -> ring healed in clean_ring (shapely)
#   203 NON_PLANAR_POLYGON_DISTANCE_PLANE-> projection earcut tolerates cm warp
#   204 NON_PLANAR_POLYGON_NORMALS_DEV   -> same (Newell normal per ring)
#   302 SHELL_NOT_CLOSED                 -> surfaces render without watertightness
#   303 NON_MANIFOLD_CASE                -> topology flag, shape is fine
#   306 SHELL_SELF_INTERSECTION          -> mm-scale surface overlaps, invisible
#   307 POLYGON_WRONG_ORIENTATION        -> roof normals re-oriented up at bake
# Unknown/severe codes (101 too few points, 201 intersecting rings, 4xx solid
# errors, unparseable reports) still fall back to lod1.3.
VAL3DITY_MINOR={102,104,203,204,302,303,306,307}
def val3dity_minor(report):
    if report in (None,'','[]'): return True
    try: codes=json.loads(report)
    except Exception: return False
    if not isinstance(codes,list): return False
    return all(isinstance(c,int) and c in VAL3DITY_MINOR for c in codes)

cells={}  # key -> {'wall':Mesh,'roof':Mesh}
meta=[]
lod_counts={'2.2':0,'1.3':0,'1.2':0,'none':0}
# The real 3DBAG Domtoren (pand 039864, bouwjaar 1382) is a plain flat-topped box.
# The pilot renders a stylized spired Domtoren at the same real location; suppress
# the raw box so the landmark is not drawn twice (two towers). See REVIEW.md.
# Also suppress three 3DBAG height artifacts beside the Domtoren: tiny footprints
# extruded to implausible heights (051237: 20 m2 @ 78 m; 005581: 168 m2 @ 78 m;
# 039778: 197 m2 @ 46.5 m) that render as erroneous tall slabs next to the Domkerk.
SUPPRESS={"NL.IMBAG.Pand.0344100000039864",
          "NL.IMBAG.Pand.0344100000051237",
          "NL.IMBAG.Pand.0344100000005581",
          "NL.IMBAG.Pand.0344100000039778"}
def cellkey(lx,lz): return f"{int(math.floor(lx/CELL))}_{int(math.floor(lz/CELL))}"
def getcell(k):
    if k not in cells: cells[k]={'wall':Mesh(),'roof':Mesh()}
    return cells[k]

total_tiles=0
for p in sorted(glob.glob(os.path.join(RAW,"3dbag","*.gz"))):
    d=json.load(gzip.open(p,'rt')); total_tiles+=1
    tr=d['transform']; sc=np.array(tr['scale']); tl=np.array(tr['translate'])
    V=np.array(d['vertices'],dtype=np.float64)*sc+tl
    cos=d['CityObjects']
    # map building -> parts
    for bid,obj in cos.items():
        if obj.get('type')!='Building': continue
        if bid in SUPPRESS: continue
        attrs=obj.get('attributes',{})
        parts=obj.get('children',[]) or [bid]
        # footprint bbox from all parts lod1.2
        allpts=[]
        chosen=[]  # (part_id, geom, lod)
        for pid in parts:
            po=cos.get(pid)
            if not po: continue
            geoms=po.get('geometry',[])
            best=None
            for lod in ('2.2','1.3','1.2'):
                cand=[g for g in geoms if g.get('lod')==lod]
                if cand:
                    # lod2.2 gate: only MINOR val3dity codes pass (see VAL3DITY_MINOR);
                    # their geometry is healed at bake time by clean_ring/tri_ring.
                    if lod=='2.2' and not val3dity_minor(attrs.get('b3_val3dity_lod22')):
                        continue
                    best=(cand[0],lod); break
            if best: chosen.append((pid,best[0],best[1]))
        if not chosen:
            lod_counts['none']+=1; continue
        # gather footprint (use first part lod1.2 ground ring or bbox of vertices)
        fp_pts=[]
        for pid,g,lod in chosen:
            for ring,st in rings_from_geom(g):
                if ring: fp_pts.extend(V[ring][:,:2].tolist())
        if not fp_pts: continue
        fp=np.asarray(fp_pts,dtype=np.float64).reshape(-1,2)
        minx=float(fp[:,0].min()); miny=float(fp[:,1].min())
        maxx=float(fp[:,0].max()); maxy=float(fp[:,1].max())
        fb=box(minx,miny,maxx,maxy)
        if not Bprep.intersects(fb): continue
        # r13: a huge bbox can touch the boundary while the building itself stands far
        # outside it, floating without ground. Keep only buildings whose centre is inside
        # the boundary or at most OUTSIDE_KEEP_M beyond it.
        if B.exterior.distance(Point((minx+maxx)/2,(miny+maxy)/2))>OUTSIDE_KEEP_M and not B.contains(Point((minx+maxx)/2,(miny+maxy)/2)): continue
        # keep whole building
        used_lod=chosen[0][2]
        # prefer 2.2 if any part has it
        if any(l=='2.2' for _,_,l in chosen): used_lod='2.2'
        elif any(l=='1.3' for _,_,l in chosen): used_lod='1.3'
        lod_counts[used_lod]+=1
        seed=hseed(bid)
        dak=attrs.get('b3_dak_type','slanted')
        wcol=wall_color(seed,dak); rcol=roof_color(seed,dak)
        base=attrs.get('b3_h_maaiveld'); top=attrs.get('b3_h_dak_70p') or attrs.get('b3_h_dak_max')
        floors=attrs.get('b3_bouwlagen') or 3
        zs=[]
        cx=(minx+maxx)/2; cy=(miny+maxy)/2
        lx=cx-OX; lz=-(cy-OY)
        ck=cellkey(lx,lz); cell=getcell(ck)
        # exact per-building triangle ranges in the cell bins (audit/repair use these
        # instead of bbox-centroid attribution, which mixes neighbours in dense rows)
        w0=len(cell['wall'].v)//27; r0=len(cell['roof'].v)//27
        bmin=[1e9,1e9,1e9]; bmax=[-1e9,-1e9,-1e9]
        for pid,g,lod in chosen:
            for ring,st in rings_from_geom(g):
                if not ring or len(ring)<3: continue
                for pts in clean_ring(V[ring]):
                    zs.extend(pts[:,2].tolist())
                    tris,n,fn=tri_ring(pts)
                    if tris is None or n is None or fn is None: continue
                    if st=='RoofSurface':
                        # Per-facet UP orientation: warped / self-intersecting lod2.2
                        # rings (203/204/104/307) can contain individual slopes facing
                        # down even when the ring Newell points up (e.g. 079564 baked 75%
                        # inverted). Flip each down facet — winding AND normal together —
                        # so every roof slope is lit from above and the baked normal still
                        # matches its true facet orientation (no normal/slope contradiction).
                        down=fn[:,2]<0
                        if down.any():
                            tris[down]=tris[down][:,::-1,:]; fn[down]=-fn[down]
                        ts=to_scene(tris.reshape(-1,3)).reshape(-1,3,3)
                        # per-face normals: warped slopes shade by their true orientation,
                        # not one averaged ring normal.
                        fns=np.column_stack([fn[:,0],fn[:,2],-fn[:,1]])
                        cell['roof'].add_fn(ts,fns,rcol)
                    else:
                        # walls/other keep their baked winding (DoubleSide renders both faces)
                        ts=to_scene(tris.reshape(-1,3)).reshape(-1,3,3)
                        ns=np.array([n[0],n[2],-n[1]])  # rotate normal same as coords
                        if st=='GroundSurface': pass
                        else: cell['wall'].add(ts,ns,wcol)
                    for t in ts:
                        for q in t:
                            for a in range(3):
                                bmin[a]=min(bmin[a],q[a]); bmax[a]=max(bmax[a],q[a])
        if not zs: continue
        basez=min(zs); topz=max(zs)
        meta.append({"id":bid,"cx":round(lx,2),"cz":round(lz,2),
          "minx":round(bmin[0],2),"maxx":round(bmax[0],2),"minz":round(bmin[2],2),"maxz":round(bmax[2],2),
          "base":round(basez,2),"top":round(topz,2),"h":round(topz-basez,2),
          "floors":int(floors),"roof":dak,"seed":seed,"lod":used_lod,
          "jaar":attrs.get('oorspronkelijkbouwjaar'),"cell":ck,
          "w0":w0,"wn":len(cell['wall'].v)//27-w0,"r0":r0,"rn":len(cell['roof'].v)//27-r0})
    print("tile",os.path.basename(p),"buildings so far",len(meta),flush=True)

# write cells
cellindex={}
for ck,cm in cells.items():
    nw=cm['wall'].write(os.path.join(OUT,f"cell_{ck}_w.bin"))
    nr=cm['roof'].write(os.path.join(OUT,f"cell_{ck}_r.bin"))
    cellindex[ck]={"w":nw,"r":nr}
json.dump(meta,open(os.path.join(OUT,"buildings_meta.json"),"w"))
print("BUILDINGS:",len(meta),"lod:",lod_counts,"cells:",len(cells))

if BUILDINGS_ONLY:
    # Rebake ONLY building assets. trees.json/water.bin/terrain.bin/bridges.bin/
    # pilot.json belong to sibling branches and stay byte-identical; their counts
    # are carried over from the existing manifest unchanged.
    mp=os.path.join(OUT,"manifest.json")
    old=json.load(open(mp)) if os.path.exists(mp) else {}
    oc=old.get('counts',{})
    manifest={"origin_rd":[OX,OY],"origin_nap":OZ,"crs_xy":"EPSG:28992","vertical":"NAP",
      "transform":"sceneX=rd_x-OX; sceneY=nap_z-OZ; sceneZ=-(rd_y-OY)",
      "cell_size":CELL,"ground_z":GROUND_Z,"water_z":WATER_Z,
      "counts":{"buildings":len(meta),"lod":lod_counts,"cells":len(cells),
                "trees":oc.get('trees',0),"surface_verts":oc.get('surface_verts',{})},
      "cells":cellindex,"boundary_bbox":[round(v,1) for v in B.bounds],
      "palette":{"walls":WALLS,"roofs":ROOFS}}
    json.dump(manifest,open(mp,"w"),indent=1)
    print("BUILDINGS-ONLY rebake done. MANIFEST written (other assets untouched).")
    raise SystemExit(0)

# ---------- BGT surfaces ----------
def load_layer(name):
    p=os.path.join(RAW,"bgt",name+".geojson")
    if not os.path.exists(p): return []
    gj=json.load(open(p)); out=[]
    for f in gj['features']:
        g=shape(f['geometry'])
        if g.is_empty: continue
        if not g.is_valid: g=g.buffer(0)
        out.append((g,f.get('properties',{})))
    return out

def poly_tris(g):
    """shapely polygon -> list of Nx3 rings at z=0 (rd coords)."""
    rings=[]
    polys=g.geoms if g.geom_type=='MultiPolygon' else [g]
    for pg in polys:
        if pg.geom_type!='Polygon': continue
        ext=np.array(pg.exterior.coords)
        rings.append((ext,[np.array(h.coords) for h in pg.interiors]))
    return rings

def surface_mesh(layers, z, color, color2=None, clip=True, simp=0.4, minarea=2.0):
    m=Mesh()
    for g,props in layers:
        if clip:
            try: g=g.intersection(B)
            except Exception: pass
        if g.is_empty: continue
        if simp>0:
            try: g=g.simplify(simp, preserve_topology=True)
            except Exception: pass
        if g.area<minarea: continue
        for ext,holes in poly_tris(g):
            pts=np.column_stack([ext[:,0],ext[:,1],np.full(len(ext),z)])
            # earcut with holes
            flat=ext[:,:2].astype(np.float64)
            verts=[flat]
            ringlens=[len(flat)]
            for h in holes:
                hh=h[:,:2].astype(np.float64); verts.append(hh); ringlens.append(len(hh))
            allv2d=np.vstack(verts).astype(np.float64)
            rings=np.cumsum(ringlens).astype(np.uint32)  # earcut wants cumulative ring ENDS
            try: idx=np.array(earcut.triangulate_float64(allv2d,rings),dtype=np.int32).reshape(-1,3)
            except Exception: continue
            allpts=np.column_stack([allv2d[:,0],allv2d[:,1],np.full(len(allv2d),z)])
            tris=allpts[idx]
            n=np.array([0,1,0])
            ts=to_scene(tris.reshape(-1,3)).reshape(-1,3,3)
            col=color
            if color2 and (hseed(props.get('lokaal_id','x'))%5==0): col=color2
            m.add(ts,n,col)
    return m

GROUND_Z=3.0; WATER_Z=0.5
# water union (clipped to boundary) -> used to cut holes in the ground plane so water shows through
_wlayers=load_layer("waterdeel")+load_layer("ondersteunendwaterdeel")
_wpolys=[]
for g,_p in _wlayers:
    # unclipped: the heuristic boundary B must not chop the canal into pinches
    if not g.is_empty and g.area>5: _wpolys.append(g)
WATER_UNION = unary_union(_wpolys) if _wpolys else None
# Navigable under-bridge corridor: BGT waterdeel is interrupted by bridge decks.
# Union a canal-width corridor along the pilot axis so water (and the boat route)
# continues under Maartensbrug / Stadhuisbrug instead of pinching to zero.
from shapely.geometry import LineString as _LS2, mapping as _map2
_pilot_axis_rd = _LS2([(136714, 455826), (136703, 455881), (136659, 455957)])
_pilot_corridor_rd = _pilot_axis_rd.buffer(5.5, resolution=8)
PILOT_WATER = WATER_UNION.union(_pilot_corridor_rd) if WATER_UNION is not None else _pilot_corridor_rd

# ---- reconcile the Oudegracht pilot with the REAL BGT water polygon ----
# The stylized centerline is not centered on the real canal (one bank can be 1 m,
# the other side has no water at all). Recenter it onto the water medial axis and
# measure per-frame left/right bank distances so the wharf terrace, people and the
# ground cut all sit OUTSIDE the real water. Exported as authoritative frames+banks.
OUDE_RD = [
    (136778, 455600), (136748, 455720), (136714, 455826), (136703, 455881),
    (136659, 455957), (136612, 456050), (136560, 456150),
]
def _cr(p0, p1, p2, p3, t):
    t2, t3 = t * t, t * t * t
    return [0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3) for k in range(2)]
def _smooth(pts, per=10):
    if len(pts) < 3: return [list(p) for p in pts]
    e = [pts[0]] + list(pts) + [pts[-1]]; out = []
    for i in range(len(pts) - 1):
        for j in range(per): out.append(_cr(e[i], e[i + 1], e[i + 2], e[i + 3], j / per))
    out.append(list(pts[-1])); return out
def _sample(pts, sp=1.6):
    cum = [0.0]
    for i in range(1, len(pts)): cum.append(cum[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    total = cum[-1]; n = max(2, int(total / sp)); out = []; j = 0
    for i in range(n + 1):
        s = total * i / n
        while j < len(cum) - 2 and cum[j + 1] < s: j += 1
        seg = cum[j + 1] - cum[j] or 1.0; t = (s - cum[j]) / seg
        a, b = pts[j], pts[j + 1]
        x = a[0] + (b[0] - a[0]) * t; z = a[1] + (b[1] - a[1]) * t
        dx, dz = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dz) or 1.0
        tx, tz = dx / L, dz / L
        out.append({"x": round(x, 2), "z": round(z, 2), "tx": round(tx, 4), "tz": round(tz, 4), "nx": round(-tz, 4), "nz": round(tx, 4), "s": round(s, 2)})
    return out, total
def _bank(rd, nrd, sgn):
    from shapely.geometry import LineString as _LS, Point as _Pt
    ray = _LS([rd, (rd[0] + nrd[0] * sgn * 20, rd[1] + nrd[1] * sgn * 20)])
    it = PILOT_WATER.boundary.intersection(ray)
    if it.is_empty: return None, None
    pts = list(it.geoms) if it.geom_type == 'MultiPoint' else ([it] if it.geom_type == 'Point' else [])
    if not pts: return None, None
    q = max(pts, key=lambda g: _Pt(rd).distance(g))   # outer bank, not an island/hole edge
    return _Pt(rd).distance(q), (q.x, q.y)
PILOT_FRAMES = None; PILOT_BANKS = None; PILOT_CORRIDOR = None; NEW_CL = None
try:
    if PILOT_WATER is not None:
        line = [[p[0] - OX, -(p[1] - OY)] for p in OUDE_RD[2:5]]
        # Keep the smoothed cartographic axis as centerline (it lies inside
        # PILOT_WATER on both sides). Banks = ray distances to the TRUE water edge
        # (under-bridge gaps filled by the corridor), so wharves / people / boats
        # sit relative to the real bank, not a fixed ±hw.
        fr2, tot2 = _sample(_smooth(line, 12), 1.6)
        NEW_CL = [[round(f["x"], 2), round(f["z"], 2)] for f in fr2]
        banks = []
        for f in fr2:
            rd = (f["x"] + OX, -f["z"] + OY); nrd = (f["nx"], -f["nz"])
            dl, _ = _bank(rd, nrd, 1); dr, _ = _bank(rd, nrd, -1)
            banks.append([round(dl if dl else 6.0, 2), round(dr if dr else 6.0, 2)])
        PILOT_FRAMES = fr2; PILOT_BANKS = banks
        xs = [f["x"] for f in fr2]; zs = [f["z"] for f in fr2]
        from shapely.geometry import box as _box
        pb = _box(min(xs) - 12, min(zs) - 12, max(xs) + 12, max(zs) + 12)
        # corridor in RD coords, limited to the span the wharf terraces cover (no end gaps)
        _span_rd = _LS2([(f["x"] + OX, -f["z"] + OY) for f in fr2]).buffer(3.6, resolution=8)
        PILOT_CORRIDOR = PILOT_WATER.buffer(2.8 + 0.6).intersection(_span_rd)
        print("pilot reconciled: frames", len(fr2), "banks L/R sample", banks[::max(1,len(banks)//6)])
except Exception as e:
    print("pilot reconciliation skipped:", e)

# base ground plane = boundary MINUS water MINUS the Oudegracht wharf corridor (so the werf terrace is exposed)
from shapely.geometry import LineString
_oudegracht_rd=[(136778,455600),(136748,455720),(136714,455826),(136703,455881),(136659,455957),(136612,456050),(136560,456150)]
_corridor=LineString(_oudegracht_rd).buffer(6.0+2.8, resolution=8)
if PILOT_CORRIDOR is not None and not PILOT_CORRIDOR.is_empty:
    _corridor=PILOT_CORRIDOR   # wharf corridor derived from REAL BGT water edge (pilot region)
ground_poly=B.difference(PILOT_WATER) if PILOT_WATER is not None else B
ground_poly=ground_poly.difference(_corridor)
gm=Mesh()
for ext,holes in poly_tris(ground_poly):
    flat=ext[:,:2].astype(np.float64); verts=[flat]; ringlens=[len(flat)]
    for h in holes:
        hh=h[:,:2].astype(np.float64); verts.append(hh); ringlens.append(len(hh))
    allv2d=np.vstack(verts).astype(np.float64); rings=np.cumsum(ringlens).astype(np.uint32)  # earcut wants cumulative ring ENDS
    try: idx=np.array(earcut.triangulate_float64(allv2d,rings),dtype=np.int32).reshape(-1,3)
    except Exception: continue
    allpts=np.column_stack([allv2d[:,0],allv2d[:,1],np.full(len(allv2d),GROUND_Z-0.05)])
    tris=allpts[idx]; ts=to_scene(tris.reshape(-1,3)).reshape(-1,3,3)
    gm.add(ts,np.array([0,1,0]),(0.930,0.890,0.800))
nt=gm.write(os.path.join(OUT,"terrain.bin"))
water=surface_mesh(load_layer("waterdeel")+load_layer("ondersteunendwaterdeel")+[(_pilot_corridor_rd, {})], WATER_Z, (0.420,0.720,0.720), clip=True, simp=0.25, minarea=5)
streets=surface_mesh(load_layer("wegdeel")+load_layer("ondersteunendwegdeel"), GROUND_Z+0.02, (0.800,0.700,0.620),(0.740,0.640,0.560), simp=0.6, minarea=4)
green=surface_mesh(load_layer("begroeidterreindeel"), GROUND_Z+0.01, (0.659,0.753,0.565),(0.565,0.659,0.424), simp=0.6, minarea=4)
bridges=surface_mesh(load_layer("overbruggingsdeel"), GROUND_Z+0.35, (0.800,0.769,0.702), clip=False, simp=0.3, minarea=2)
nw=water.write(os.path.join(OUT,"water.bin"))
ns=streets.write(os.path.join(OUT,"streets.bin"))
ng=green.write(os.path.join(OUT,"green.bin"))
nb=bridges.write(os.path.join(OUT,"bridges.bin"))
print("SURFACES verts water/streets/green/terrain/bridges:",nw,ns,ng,nt,nb)

# ---------- trees ----------
trees=process_trees()

# ---------- pilot (Oudegracht wharf) + landmarks ----------
def sc(rd): return [round(rd[0]-OX,2), round(-(rd[1]-OY),2)]
# Oudegracht centerline control points (RD), south->north, traced through real bridges
oudegracht_rd=[(136778,455600),(136748,455720),(136714,455826),(136703,455881),(136659,455957),(136612,456050),(136560,456150)]
pilot_bridges=[{"name":"Maartensbrug","rd":[136714,455826],"pos":sc((136714,455826))},
               {"name":"Lijnmarktbrug","rd":[136703,455881],"pos":sc((136703,455881))},
               {"name":"Stadhuisbrug","rd":[136659,455957],"pos":sc((136659,455957))}]
# ---- Domtoren axis + under-tower passage (Domplein -> Pandhof) ----
# Real orientation, measured from the raw 3DBAG footprint of pand 039864 (tile
# 10-492-594): the footprint is elongated along RD bearing 18.3 deg (long edges
# 19.4 m / 16.4 m at 18.29 deg, cross edges at 108.5 deg). The vaulted passage runs
# through the WSW/ENE faces along that long axis: Domplein (west) -> Pandhof (east).
# The Oudegracht tangent at the nearest bridge (Maartensbrug) is ~99.4 deg RD, so in
# reality the passage crosses the canal direction (~81 deg) and is roughly parallel
# to the bridge deck span (~7.3 deg RD per BGT overbruggingsdeel).
# For the stylized scene we snap the passage axis EXACTLY perpendicular to the pilot
# tangent at the nearest bridge (= parallel to the rendered bridge deck and the
# wharf street), an 8.9 deg snap from the raw footprint bearing. This keeps the tower
# parallel to the bridge/street instead of standing at an angle to them.
DOM_POS_RD=(136777.5,455855)
DOM_REAL_AXIS_RD_DEG=18.3
def _dom_axis():
    pos=sc(DOM_POS_RD)
    br=min(pilot_bridges,key=lambda b:math.hypot(b["pos"][0]-pos[0],b["pos"][1]-pos[1]))
    frs=PILOT_FRAMES
    if not frs:
        frs,_=_sample(_smooth([sc(p) for p in oudegracht_rd],12),1.6)
    fr=min(frs,key=lambda f:math.hypot(f["x"]-br["pos"][0],f["z"]-br["pos"][1]))
    tx,tz=fr["tx"],fr["tz"]
    ax,az=-tz,tx                     # perpendicular to canal tangent = bridge deck span axis
    if ax<0: ax,az=-ax,-az           # orient Domplein -> Pandhof (eastward, +sceneX)
    L=math.hypot(ax,az); ax,az=ax/L,az/L
    tangent_rd=math.degrees(math.atan2(-tz,tx))   # scene->RD bearing
    axis_rd=math.degrees(math.atan2(-az,ax))
    return pos,br["name"],[round(ax,4),round(az,4)],round(tangent_rd,2),round(axis_rd,2)
DOM_POS,DOM_BRIDGE,DOM_AXIS,DOM_TAN_RD,DOM_AXIS_RD=_dom_axis()
DOM_PASSAGE={"width":4.6,"spring":4.1,"apex":6.4,"block_h":12.0}
print(f"DOMToren axis: nearest bridge {DOM_BRIDGE}, canal tangent {DOM_TAN_RD} deg RD, "
      f"passage axis {DOM_AXIS_RD} deg RD (real footprint {DOM_REAL_AXIS_RD_DEG} deg, "
      f"snap {round(DOM_REAL_AXIS_RD_DEG-DOM_AXIS_RD,2)} deg)")
pilot={"canal":"Oudegracht",
  "centerline":([NEW_CL[round(k/6*(len(NEW_CL)-1))] for k in range(7)] if NEW_CL else [sc(p) for p in oudegracht_rd]),
  "canal_halfwidth":6.0,"wharf_width":2.8,
  "levels":{"water":WATER_Z,"wharf":1.3,"street":GROUND_Z},
  "pilot_segment":[2,4],
  "bridges":pilot_bridges,
  "domtoren":{"pos":DOM_POS,"height":112.5,"base":GROUND_Z,
    "axis":DOM_AXIS,
    "axis_ref":{"bridge":DOM_BRIDGE,"tangent_rd_deg":DOM_TAN_RD,"axis_rd_deg":DOM_AXIS_RD,
                "real_footprint_rd_deg":DOM_REAL_AXIS_RD_DEG,
                "real_pand":"NL.IMBAG.Pand.0344100000039864"},
    "passage":DOM_PASSAGE},
  "domplein":[round(DOM_POS[0]-DOM_AXIS[0]*14,2),round(DOM_POS[1]-DOM_AXIS[1]*14,2)],
  "pandhof":[round(DOM_POS[0]+DOM_AXIS[0]*18,2),round(DOM_POS[1]+DOM_AXIS[1]*18,2)],
  "stadhuis":sc((136648,455959)),
  "boat_route":(NEW_CL if NEW_CL else [sc(p) for p in oudegracht_rd]),
  "frames":PILOT_FRAMES,"banks":PILOT_BANKS,
  "note":"Wharf two-level split (street/wharf/water), werfmuur arches and stairs are a procedural reconstruction placed on the real BGT Oudegracht centerline; 3DBAG/BGT do not encode the werf level split. Domtoren passage axis is snapped perpendicular to the canal tangent at the nearest bridge (real 3DBAG footprint bearing 18.3 deg RD, Domplein->Pandhof); the under-tower arch is a procedural reconstruction. Buildings, bridges and canal position are real data."}
json.dump(pilot,open(os.path.join(OUT,"pilot.json"),"w"),indent=1)
print("PILOT exported. Domtoren pos",pilot["domtoren"]["pos"])

# ---------- manifest ----------
manifest={"origin_rd":[OX,OY],"origin_nap":OZ,"crs_xy":"EPSG:28992","vertical":"NAP",
  "transform":"sceneX=rd_x-OX; sceneY=nap_z-OZ; sceneZ=-(rd_y-OY)",
  "cell_size":CELL,"ground_z":GROUND_Z,"water_z":WATER_Z,
  "counts":{"buildings":len(meta),"lod":lod_counts,"cells":len(cells),"trees":len(trees),
            "surface_verts":{"water":nw,"streets":ns,"green":ng,"terrain":nt,"bridges":nb}},
  "cells":cellindex,"boundary_bbox":[round(v,1) for v in B.bounds],
  "palette":{"walls":WALLS,"roofs":ROOFS}}
json.dump(manifest,open(os.path.join(OUT,"manifest.json"),"w"),indent=1)
print("MANIFEST written. done.")