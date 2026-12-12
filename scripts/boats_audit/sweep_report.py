"""Summarise sweep.json: heading misfit (|d|>25), lateral jumps (sideways step > 0.25 m
per 1 s step), teleports (> 3x speed)."""
import json, math, sys
S = json.load(open(sys.argv[1] if len(sys.argv) > 1 else '_work/boats/sweep.json'))
for bid, R in S.items():
    mis = [(r[0], r[1], r[2], r[3], r[4], r[5], r[6]) for r in R if r[6] is not None and abs(r[6]) > 25]
    lat = []; tel = []
    for a, b in zip(R, R[1:]):
        if b[0] - a[0] > 1.01: continue
        dx, dz = b[1] - a[1], b[2] - a[2]; tl = math.hypot(a[7], a[8]) or 1
        along = (dx * a[7] + dz * a[8]) / tl; across = abs(dx * a[8] - dz * a[7]) / tl
        if math.hypot(dx, dz) > 5: tel.append((a[0], round(math.hypot(dx, dz), 1)))
        elif across > 0.25: lat.append((a[0], round(across, 2), round(a[1]), round(a[2])))
    print(f"{bid:22s} steps {len(R):4d} misfit {len(mis):3d} {mis[:2]}  sideways {len(lat):3d} {lat[:3]} teleports {len(tel)}")
