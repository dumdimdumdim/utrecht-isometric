"""Check placed terraces against the owner's marked screenshots.

For every data/processed/owner_marks/<name>.json (screenshot -> level-3 affine), the table and
waiter anchors from public/data/terraces.json are projected back onto the owner's own
screenshot: yellow dot with black ring = table foot, cyan = waiter.  The red marks are the
owner's.  Output: review/verify/<name>.png

    python3 scripts/terraces/verify_marks.py [name ...]
"""
import json, os, sys
import numpy as np
import cv2

man = json.load(open('public/tiles_painted_ring/manifest.json'))
fr = man.get('frame', man)
C = np.array(fr['C']); R = np.array(fr['right']); U = np.array(fr['up'])
L = 3
W = fr['W0'] * 2 ** L; H = fr['H0'] * 2 ** L; S = fr['s0'] * 2 ** L

items = json.load(open('public/data/terraces.json'))['items']
names = sys.argv[1:] or sorted(f[:-5] for f in os.listdir('data/processed/owner_marks') if f.endswith('.json'))
os.makedirs('review/verify', exist_ok=True)
for name in names:
    d = json.load(open(f'data/processed/owner_marks/{name}.json'))
    img = cv2.imread(f'data/raw/owner_marks/{name}.png')
    A = np.array(d['affine']); M = np.vstack([A, [0, 0, 1]]); Mi = np.linalg.inv(M)
    h, w = img.shape[:2]
    n = 0
    for it in items:
        q = np.array([it['x'], it['y'], it['z']]) - C
        lx, ly = W / 2 + q @ R * S, H / 2 - q @ U * S
        px, py, _ = Mi @ np.array([lx, ly, 1.0])
        if not (0 <= px < w and 0 <= py < h):
            continue
        n += 1
        col = (0, 230, 255) if it['kind'] == 'table' else (255, 200, 0)
        cv2.circle(img, (int(px), int(py)), 6, (0, 0, 0), -1)
        cv2.circle(img, (int(px), int(py)), 4, col, -1)
    cv2.imwrite(f'review/verify/{name}.png', img)
    print(name, n, 'anchors in view')
