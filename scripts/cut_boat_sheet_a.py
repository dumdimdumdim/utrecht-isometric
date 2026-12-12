"""Cut an owner-drawn boat sheet labelled a=-90..90 (step 10, row by row) into viewer sprites.

a is the GROUND heading (0 = bow to screen right, +90 = bow away from the viewer, -90 = towards
the viewer), as on the pose guides of make_boat_angles.py. Per cell: alpha from the sheet,
label dropped (largest blob), cropped. The long axis is measured (PCA of the alpha mask); the bow
end is the one that points the way heading a looks on screen, (cos a, 0.553 sin a) for this camera.
FLIP=a1,a2,...: cells drawn the other way round (bow where the label says stern): bow end reversed.
Screen heading h (0 = bow right, 90 = bow up) goes to index.json like the other sets.

Usage: [FLIP=-40,-30] python3 scripts/cut_boat_sheet_a.py <sheet> <kind> <cols> <rows>
Out: public/sprites/boats/<kind>/a<A>.png + index.json ; check sheet _work/boat_sheets/<kind>_cut.png"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

src, kind, NC, NR = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
FLIP = {int(v) for v in os.environ.get('FLIP', '').split(',') if v.strip()}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'public', 'sprites', 'boats', kind)
os.makedirs(OUT, exist_ok=True)
for fn in os.listdir(OUT):
    if fn.endswith('.png'): os.remove(os.path.join(OUT, fn))
A = np.asarray(Image.open(src).convert('RGBA')).astype(np.int32)
cw, ch = A.shape[1] / NC, A.shape[0] / NR
EF = 0.553                                  # screen up per unit ground 'away' (camera frame)
cells = []
for i, a in enumerate(range(-90, 91, 10)):
    row, col = divmod(i, NC)
    c = A[int(row * ch):int((row + 1) * ch), int(col * cw):int((col + 1) * cw)].copy()
    mask = c[..., 3] > 100
    lab, n = ndimage.label(mask)
    if not n: print('empty cell', a); continue
    sizes = ndimage.sum(mask, lab, range(1, n + 1))
    keep = ndimage.binary_fill_holes(lab == (1 + int(np.argmax(sizes))))
    keep = ndimage.binary_dilation(keep, iterations=2) & (c[..., 3] > 0)    # keep the soft rim
    ys, xs = np.nonzero(keep)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    out = c[y0:y1, x0:x1].copy(); out[..., 3] = np.where(keep[y0:y1, x0:x1], out[..., 3], 0)
    k = out[..., 3] > 100
    yy, xx = np.nonzero(k); mx, my = xx.mean(), yy.mean()
    ev, evec = np.linalg.eigh(np.cov(np.vstack([xx - mx, yy - my])))
    ux, uy = evec[:, 1]
    t = (xx - mx) * ux + (yy - my) * uy
    ex, ey = math.cos(math.radians(a)), -EF * math.sin(math.radians(a))   # expected bow, screen y down
    if abs(a) == 90: ex = 0.0
    bx, by = (ux, uy) if ux * ex + uy * ey >= 0 else (-ux, -uy)
    if a in FLIP: bx, by = -bx, -by
    h = math.degrees(math.atan2(-by, bx)) % 360
    cells.append(dict(a=a, h=round(h, 1), axisPx=round(float(t.max() - t.min()), 1),
                      elong=round(float(math.sqrt(ev[1] / max(ev[0], 1e-6))), 2), cx=round(float(mx), 1), cy=round(float(my), 1), img=out))
# +-80/+-90 are near top-down: keep one each side (the more upright one wins on near-equal h)
cells.sort(key=lambda c: c['h'])
kept = []
for c in cells:
    if kept and abs(c['h'] - kept[-1]['h']) < 4:
        if c['elong'] > kept[-1]['elong']: kept[-1] = c
        continue
    kept.append(c)
index = []
for c in kept:
    fn = f"a{c['a']}.png"
    Image.fromarray(c['img'].astype(np.uint8), 'RGBA').save(os.path.join(OUT, fn))
    index.append({k: c[k] for k in ('h', 'axisPx', 'elong', 'cx', 'cy')} | {'label': c['a'], 'file': fn})
json.dump({'source': os.path.basename(src), 'sprites': index}, open(os.path.join(OUT, 'index.json'), 'w'), indent=1)
S = 180; cols = 7; rows = math.ceil(len(cells) / cols)
sheet = Image.new('RGB', (cols * S, rows * S), (246, 243, 234)); dr = ImageDraw.Draw(sheet)
for i, c in enumerate(sorted(cells, key=lambda c: c['a'])):
    sp = Image.fromarray(c['img'].astype(np.uint8), 'RGBA'); sc = min(1, (S - 30) / max(sp.size))
    sp = sp.resize((max(1, int(sp.width * sc)), max(1, int(sp.height * sc))))
    ox, oy = (i % cols) * S + (S - sp.width) // 2, (i // cols) * S + 20 + (S - 20 - sp.height) // 2
    sheet.paste(sp, (ox, oy), sp)
    cx, cy = (i % cols) * S + S / 2, (i // cols) * S + S / 2 + 10
    hr = math.radians(c['h']); dr.line([cx, cy, cx + 55 * math.cos(hr), cy - 55 * math.sin(hr)], fill=(220, 0, 0), width=4)
    dr.text(((i % cols) * S + 4, (i // cols) * S + 4), f"a {c['a']}  h {c['h']:.0f}" + ('  FLIP' if c['a'] in FLIP else ''), fill=(0, 0, 0))
os.makedirs(os.path.join(ROOT, '_work', 'boat_sheets'), exist_ok=True)
chk = os.path.join(ROOT, '_work', 'boat_sheets', f'{kind}_cut.png'); sheet.save(chk)
print(f'{kind}: {len(cells)} cells, {len(kept)} kept; h = {sorted(c["h"] for c in kept)}; check {chk}')
