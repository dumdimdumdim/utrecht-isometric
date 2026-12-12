"""Lateral wobble per boat from a sweep: 24 s windows where the heading turns back and forth
(sum |turn| - |net turn| > 25 deg). Usage: wobble.py sweep.json"""
import json, math, sys
S = json.load(open(sys.argv[1])); tot_ev = 0
for bid, R in S.items():
    hd = []
    for a, b in zip(R, R[1:]):
        if b[0] - a[0] > 1.1 or math.hypot(b[1] - a[1], b[2] - a[2]) > 5: hd.append(None); continue
        hd.append((a[0], math.degrees(math.atan2(b[2] - a[2], b[1] - a[1])), a[1], a[2]))
    rate = [(a[0], ((b[1] - a[1] + 180) % 360) - 180, a[2], a[3]) for a, b in zip(hd, hd[1:]) if a and b]
    ev = []
    for i in range(len(rate) - 24):
        w = rate[i:i + 24]
        if w[-1][0] - w[0][0] > 25: continue
        t = sum(abs(x[1]) for x in w); n = abs(sum(x[1] for x in w))
        if t - n > 25 and (not ev or w[0][0] - ev[-1][0] > 30): ev.append((w[0][0], round(w[0][2]), round(w[0][3]), round(t - n)))
    tot_ev += len(ev); print(bid, len(ev), sorted(ev, key=lambda e: -e[3])[:3])
print('total', tot_ev)
