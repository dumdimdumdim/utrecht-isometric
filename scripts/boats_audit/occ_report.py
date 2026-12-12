"""occ_sweep.json -> places where a boat is hidden over open water (hidden > 15% while
> 85% of its hull is over painted water) or drawn over land/deck (> 25% of visible hull
over non-water paint)."""
import json, sys
S = json.load(open(sys.argv[1] if len(sys.argv) > 1 else '_work/boats/occ_all.json'))
A, B = [], []
for s in S:
    o = s['o']
    if not o or not o['tot']: continue
    hid = 1 - o['vis'] / o['tot']; wat = o['wat'] / o['tot']; non = o['visNon'] / o['tot']
    if hid > 0.15 and wat > 0.85: A.append((s['bid'], s['d'], round(hid, 2), round(wat, 2), o['depth'], o['column'], o['front'], o['nodepth'], o['depthOk']))
    if non > 0.25: B.append((s['bid'], s['d'], round(non, 2), o['depthOk']))
print('steps', len(S), '| hidden over open water:', len(A), '| drawn over land/deck:', len(B))
for a in A[:15]: print(' A', a)
for b in B[:15]: print(' B', b)
