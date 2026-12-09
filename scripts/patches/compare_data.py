"""Compare public/data of two refs: per-building meta + own wall/roof triangles, cell tails, surfaces, trees. Usage: python3 scripts/patches/compare_data.py origin/main work/combined"""
import json,subprocess,sys,os,io
import numpy as np
sys.path.insert(0,'scripts'); import index_layers as IL
A,B=sys.argv[1],sys.argv[2]
def show(c,p):
    r=subprocess.run(['git','show',f'{c}:{p}'],capture_output=True); return r.stdout if r.returncode==0 else None
def dec(raw):
    if raw is None: return None
    if raw[:4]==b'IDX1': return IL.decode(raw).reshape(-1,27)
    return np.frombuffer(raw,np.float32).reshape(-1,27)
ma={x['id']:x for x in json.loads(show(A,'public/data/buildings_meta.json'))}
mb={x['id']:x for x in json.loads(show(B,'public/data/buildings_meta.json'))}
cache={}
def cell(c,k,t):
    key=(c,k,t)
    if key not in cache: cache[key]=dec(show(c,f'public/data/cell_{k}_{t}.bin'))
    return cache[key]
diff=[]
for bid in sorted(set(ma)|set(mb)):
    a=ma.get(bid,{}); b=mb.get(bid,{}); why=[]
    ks=[k for k in set(a)|set(b) if k not in('w0','r0','wn','rn') and a.get(k)!=b.get(k)]
    if ks: why.append('meta:'+','.join(sorted(ks)))
    for t,o,n in(('w','w0','wn'),('r','r0','rn')):
        if not a or not b or a.get(n) is None: continue
        x=cell(A,a['cell'],t)[a[o]:a[o]+a[n]]; y=cell(B,b['cell'],t)[b[o]:b[o]+b[n]]
        if x.shape!=y.shape or not np.allclose(x,y,atol=1e-3): why.append(f'{t}:{a[n]}->{b[n]}')
    if why: diff.append((bid[-10:],b.get('addr') or b.get('name') or '',' '.join(why)))
print('BUILDINGS differing:',len(diff))
for d in diff: print(' ',*d)
# tail geometry per cell (triangles beyond all building ranges)
for k in sorted({b['cell'] for b in mb.values()}):
    for t in 'wr':
        x=cell(A,k,t); y=cell(B,k,t)
        if x is None or y is None: continue
        ea=max([v[t+'0']+v[t+'n'] for v in ma.values() if v['cell']==k and v.get(t+'n') is not None]+[0])
        eb=max([v[t+'0']+v[t+'n'] for v in mb.values() if v['cell']==k and v.get(t+'n') is not None]+[0])
        ta,tb=x[ea:],y[eb:]
        if ta.shape!=tb.shape or not np.allclose(ta,tb,atol=1e-3): print(f'TAIL cell {k}_{t}: {len(ta)} -> {len(tb)} tris')
for f in ['terrain','streets','green','water','bridges']:
    x=dec(show(A,f'public/data/{f}.bin')); y=dec(show(B,f'public/data/{f}.bin'))
    same = x.shape==y.shape and np.allclose(x,y,atol=1e-3)
    if same: print(f,'same'); continue
    # rows only in one side (rounded)
    ra={r.tobytes() for r in np.round(x,2).astype(np.float32)}; rb={r.tobytes() for r in np.round(y,2).astype(np.float32)}
    print(f,f'{len(x)} vs {len(y)} tris; only {A}: {len(ra-rb)}, only {B}: {len(rb-ra)}')
ta=json.loads(show(A,'public/data/trees.json')); tb=json.loads(show(B,'public/data/trees.json'))
def tk(t): return json.dumps(t,sort_keys=True)
la=ta if isinstance(ta,list) else ta.get('trees',ta); lb=tb if isinstance(tb,list) else tb.get('trees',tb)
sa={tk(t) for t in la}; sb={tk(t) for t in lb}
print('trees',len(la),'vs',len(lb),'only A',len(sa-sb),'only B',len(sb-sa))
