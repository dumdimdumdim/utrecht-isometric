"""Check that each data commit since BASE still survives in FIN (meta keys + per-building wall/roof slices). Usage: edit BASE/FIN, run from repo root."""
import json,subprocess,sys
def show(c,p):
    r=subprocess.run(['git','show',f'{c}:{p}'],capture_output=True); return r.stdout if r.returncode==0 else None
BASE='48d0d05'
FIN='HEAD'
commits=subprocess.run(['git','log','--reverse','--format=%h',BASE+'..'+FIN],capture_output=True,text=True).stdout.split()
def meta(c): return {x['id']:x for x in json.loads(show(c,'public/data/buildings_meta.json'))}
def sl(c,cell,t,o,n,cache):
    k=(c,cell,t)
    if k not in cache: cache[k]=show(c,f'public/data/cell_{cell}_{t}.bin') or b''
    return cache[k][o*108:(o+n)*108]
Mf=meta(FIN); cache={}
for c in commits:
    files=subprocess.run(['git','show','--name-only','--format=',c],capture_output=True,text=True).stdout.split()
    data=[f for f in files if f.startswith('public/data/')]
    subj=subprocess.run(['git','log','-1','--format=%s',c],capture_output=True,text=True).stdout.strip()[:70]
    print(f'== {c} {subj}')
    if not data: print('   (no data)'); continue
    Mc=meta(c); Mp=meta(c+'^')
    lost=[]; kept=0
    for bid,b in Mc.items():
        a=Mp.get(bid,{}); f=Mf.get(bid,{})
        for k in set(a)|set(b):
            if k in('w0','r0','wn','rn'): continue
            if a.get(k)!=b.get(k):
                if f.get(k)==b.get(k): kept+=1
                else: lost.append(f'{bid[-10:]}.{k}')
        for t,o,n in (('w','w0','wn'),('r','r0','rn')):
            if b.get(n) is None or not a: continue
            if f'public/data/cell_{b["cell"]}_{t}.bin' not in data: continue
            x=sl(c,b['cell'],t,b[o],b[n],cache); y=sl(c+'^',a['cell'],t,a[o],a[n],cache)
            if x!=y:
                z=sl(FIN,f['cell'],t,f[o],f[n],cache)
                if z==x: kept+=1
                else: lost.append(f'{bid[-10:]}.{t}')
    other=[f for f in data if 'cell_' not in f and 'meta' not in f and 'manifest' not in f]
    for f in other:
        same = show(c,f)==show(FIN,f)
        print('  ',f.split('/')[-1],'final==this' if same else 'CHANGED LATER')
    print('   kept',kept,'LOST',lost[:20])
