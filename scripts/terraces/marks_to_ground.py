"""Owner's red marks on a screenshot of the painted map -> ground shapes in scene coords.

The screenshot is found on the painted map by SIFT features against the level-3 mosaic
(similarity transform, RANSAC), so any zoom / crop works. Red strokes are split into
connected marks: a closed outline becomes an 'area' polygon, an open stroke a 'line'.
Screen points go to the ground along the camera axis at street level (+3.0 m); where that
lands on the wharf the point is re-projected at wharf level (+0.8 m).

Run:   python3 scripts/terraces/marks_to_ground.py <screenshot.png> <name>
Writes data/processed/owner_marks/<name>.json and review/marks/<name>_check.png
"""
import json, os, sys
import numpy as np
import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
SHOT, NAME = sys.argv[1], sys.argv[2]
LEVEL, TILE = 3, 512
man = json.load(open('public/tiles_painted_ring/manifest.json'))
FR = man['frame']
C, R, U, D = (np.array(FR[k]) for k in ('C', 'right', 'up', 'd'))
K = 2 ** LEVEL
W, H, S = FR['W0'] * K, FR['H0'] * K, FR['s0'] * K

# --- level-3 mosaic and its features (cached) ---------------------------
cache = 'data/processed/owner_marks/_l3_sift.npz'
os.makedirs('data/processed/owner_marks', exist_ok=True); os.makedirs('review/marks', exist_ok=True)
sift = cv2.SIFT_create(nfeatures=0)
if os.path.exists(cache):
    z = np.load(cache)
    kp_ref, des_ref = z['pts'], z['des']
else:
    lv = next(l for l in man['levels'] if l['L'] == LEVEL)
    mos = np.full((lv['h'], lv['w']), 255, np.uint8)
    for ty in range(lv['nty']):
        for tx in range(lv['ntx']):
            f = f'public/tiles_painted_ring/{LEVEL}/{tx}_{ty}.webp'
            if os.path.exists(f):
                t = cv2.imread(f, cv2.IMREAD_GRAYSCALE)
                hh, ww = min(TILE, lv['h'] - ty * TILE), min(TILE, lv['w'] - tx * TILE)
                mos[ty * TILE:ty * TILE + hh, tx * TILE:tx * TILE + ww] = t[:hh, :ww]
    kps, des_ref = sift.detectAndCompute(mos, None)
    kp_ref = np.array([k.pt for k in kps], np.float32)
    np.savez_compressed(cache, pts=kp_ref, des=des_ref)
print('reference features:', len(kp_ref))

# --- the screenshot -------------------------------------------------------
img = cv2.imread(SHOT, cv2.IMREAD_COLOR)
b, g, r = [img[..., i].astype(int) for i in range(3)]
red = (r > 190) & (g < 120) & (b < 110) & (r - g > 110)
gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
gray = cv2.inpaint(gray, cv2.dilate(red.astype(np.uint8) * 255, np.ones((9, 9), np.uint8)), 5, cv2.INPAINT_TELEA)
# bring the shot near level-3 scale first (screenshots are 2-10x larger), then match
scale0 = 1.0
for sc in (1.0, 0.5, 0.25, 0.125):
    sm = cv2.resize(gray, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
    kps, des = sift.detectAndCompute(sm, None)
    if des is None or len(kps) < 30:
        continue
    m = cv2.BFMatcher(cv2.NORM_L2).knnMatch(des, des_ref, k=2)
    good = [a for a, c in m if a.distance < 0.75 * c.distance]
    if len(good) < 12:
        continue
    src = np.float32([kps[a.queryIdx].pt for a in good]) / sc
    dst = np.float32([kp_ref[a.trainIdx] for a in good])
    A, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=4.0, maxIters=20000)
    if A is not None and inl.sum() >= 15:
        print(f'match at prescale {sc}: {int(inl.sum())} inliers of {len(good)}, scale {np.hypot(A[0,0], A[1,0]):.4f}')
        break
else:
    raise SystemExit('screenshot not found on the map')

# --- red marks -> ground ----------------------------------------------------
G = None
try:
    from shapely.geometry import shape, Point
    from shapely.prepared import prep
    werf = shape(json.load(open('data/processed/werf.geojson'))['geometry'])
    werf_p = prep(werf)
except Exception:
    werf_p = None


def to_ground(px, py):
    """screenshot px -> scene [x, z] and ground y"""
    lx, ly = A @ np.array([px, py, 1.0])
    u, v = (lx - W / 2) / S, (H / 2 - ly) / S
    P0 = C + R * u + U * v
    for y in (3.0, 0.8):
        q = P0 + (y - P0[1]) / D[1] * D
        on_werf = werf_p is not None and werf_p.contains(Point(q[0] + 136680, -q[2] + 455680))
        if y == 3.0 and on_werf:
            continue
        return [round(float(q[0]), 2), round(float(q[2]), 2)], y
    return [round(float(q[0]), 2), round(float(q[2]), 2)], 0.8


mask = cv2.morphologyEx(red.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
n, lab, st, _ = cv2.connectedComponentsWithStats(mask, 8)
marks = []
for k in range(1, n):
    if st[k, cv2.CC_STAT_AREA] < 60:
        continue
    comp = (lab == k).astype(np.uint8)
    filled = comp.copy()
    cs, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(filled, cs, -1, 1, cv2.FILLED)
    holes = (filled.sum() - comp.sum()) / max(1, comp.sum())
    if holes > 1.5:                                   # closed outline -> area
        cnt = max(cs, key=cv2.contourArea)
        cnt = cv2.approxPolyDP(cnt, 3, True)[:, 0, :]
        pts = [to_ground(*p) for p in cnt]
        marks.append(dict(type='area', pts=[p for p, _ in pts], y=float(np.median([y for _, y in pts]))))
    else:                                             # stroke -> line, ordered along its main axis
        ys, xs = np.nonzero(comp)
        P = np.stack([xs, ys], 1).astype(float)
        c0 = P.mean(0); _, _, vt = np.linalg.svd(P - c0, full_matrices=False)
        t = (P - c0) @ vt[0]
        # trace: bin along the main axis, take the centre of each bin
        bins = np.linspace(t.min(), t.max(), max(2, int((t.max() - t.min()) / 6)) + 1)
        line = []
        for a0, a1 in zip(bins[:-1], bins[1:]):
            s = (t >= a0) & (t <= a1)
            if s.any():
                line.append(P[s].mean(0))
        pts = [to_ground(*p) for p in line]
        marks.append(dict(type='line', pts=[p for p, _ in pts], ys=[y for _, y in pts]))
print('marks:', [(m['type'], len(m['pts'])) for m in marks])
json.dump(dict(shot=os.path.basename(SHOT), affine=A.tolist(), marks=marks),
          open(f'data/processed/owner_marks/{NAME}.json', 'w'), indent=1)

# check image: the matched level-3 crop with the marks re-projected from the ground
hh, ww = img.shape[:2]
corners = np.array([[0, 0, 1], [ww, 0, 1], [0, hh, 1], [ww, hh, 1]], float) @ A.T
x0, y0 = corners.min(0).astype(int); x1, y1 = corners.max(0).astype(int)
out = np.full((y1 - y0, x1 - x0, 3), 255, np.uint8)
for ty in range(y0 // TILE, y1 // TILE + 1):
    for tx in range(x0 // TILE, x1 // TILE + 1):
        f = f'public/tiles_painted_ring/{LEVEL}/{tx}_{ty}.webp'
        if not os.path.exists(f):
            continue
        t = cv2.imread(f)
        ax, ay = tx * TILE - x0, ty * TILE - y0
        sx0, sy0 = max(0, -ax), max(0, -ay)
        sx1, sy1 = min(t.shape[1], out.shape[1] - ax), min(t.shape[0], out.shape[0] - ay)
        if sx1 > sx0 and sy1 > sy0:
            out[ay + sy0:ay + sy1, ax + sx0:ax + sx1] = t[sy0:sy1, sx0:sx1]


def back(p, y):
    q = np.array([p[0], y, p[1]]) - C
    return (int(W / 2 + q @ R * S - x0), int(H / 2 - q @ U * S - y0))


for m in marks:
    ys = m.get('ys') or [m.get('y', 3.0)] * len(m['pts'])
    pp = np.array([back(p, y) for p, y in zip(m['pts'], ys)], np.int32)
    cv2.polylines(out, [pp], m['type'] == 'area', (0, 0, 255), 2)
out = cv2.resize(out, None, fx=2, fy=2)
cv2.imwrite(f'review/marks/{NAME}_check.png', out)
