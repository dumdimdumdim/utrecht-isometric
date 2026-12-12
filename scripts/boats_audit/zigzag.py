"""Zigzag count of water routes (heading swing >25 deg and back within 20 m), optional
gaussian smoothing (sigma m) as in motion.js smoothRoute. Usage: zigzag.py [sigma ...]"""
import json, math, sys

def resample(P, hw=None, step=1.0):
    c = [0]
    for i in range(1, len(P)): c.append(c[-1] + math.hypot(P[i][0]-P[i-1][0], P[i][2]-P[i-1][2]))
    n = max(2, int(c[-1] / step) + 1); out, ho, i = [], [], 1
    for k in range(n):
        d = min(c[-1], k * c[-1] / (n - 1))
        while i < len(c) - 1 and c[i] < d: i += 1
        f = (d - c[i-1]) / ((c[i] - c[i-1]) or 1); a, b = P[i-1], P[i]
        out.append([a[j] + (b[j] - a[j]) * f for j in range(3)])
        if hw: ho.append(hw[i-1] + (hw[i] - hw[i-1]) * f)
    return out, ho

def smooth(P, sigma):
    if sigma <= 0: return P
    R = int(3 * sigma); w = [math.exp(-0.5 * (k / sigma) ** 2) for k in range(-R, R + 1)]; n = len(P); out = []
    for i in range(n):
        # shrink the window near the ends so the end points stay put
        r = min(R, i, n - 1 - i); sx = sz = sw = 0
        for k in range(-r, r + 1):
            ww = w[k + R]; sx += P[i+k][0] * ww; sz += P[i+k][2] * ww; sw += ww
        out.append([sx / sw, P[i][1], sz / sw])
    return out

def zigzags(P):
    c = [0]
    for i in range(1, len(P)): c.append(c[-1] + math.hypot(P[i][0]-P[i-1][0], P[i][2]-P[i-1][2]))
    def at(d):
        d = max(0, min(c[-1], d)); i = 1
        while i < len(c) - 1 and c[i] < d: i += 1
        f = (d - c[i-1]) / ((c[i] - c[i-1]) or 1); a, b = P[i-1], P[i]
        return a[0] + (b[0]-a[0]) * f, a[2] + (b[2]-a[2]) * f
    H = []
    for d in range(5, int(c[-1]) - 5, 2):
        a = at(d - 5); b = at(d + 5); H.append((d, math.degrees(math.atan2(b[1]-a[1], b[0]-a[0]))))
    k = []
    for i in range(len(H) - 10):
        h0 = H[i][1]
        dev = max(abs(((h - h0 + 180) % 360) - 180) for _, h in H[i:i+11]); back = abs(((H[i+10][1] - h0 + 180) % 360) - 180)
        if dev > 25 and back < 10 and (not k or H[i][0] - k[-1] > 20): k.append(H[i][0])
    return k

R = [r for r in json.load(open('public/routes.json'))['routes'] if r['surface'] == 'water']
for s in [float(x) for x in sys.argv[1:]] or [0]:
    tot = 0; det = []
    for r in R:
        P, _ = resample(r['points'], r.get('hw')); z = zigzags(smooth(P, s)); tot += len(z); det.append(f"{r['id']}:{len(z)}")
    print('sigma', s, 'zigzags', tot, ' '.join(det))
