"""Sample re-slice of the owner's boat sheets (does NOT touch public/sprites).

Per cell, on top of what scripts/cut_boat_sheet_a.py does (same FLIP cells):
  - size: resized by 1/scale_rel from the box-model fit (docs/boats_sprite_audit.json, run
    scripts/boats_audit/sprite_audit.py first), so every cell is drawn at one true scale
  - pivot: cx, cy = hull mid-point (middle of the extent along and across the long axis),
    not the alpha centroid
  - thinning: cells closer than MIN_DH deg in h keep one (scale_rel nearest 1)
Out: _work/boats/recut/<kind>/a<A>.png + index.json (same format as the runtime's),
     docs/boats_recut_before_after.png (current set vs recut, one scale per sheet, pivot = cross)
Usage: python3 scripts/boats_audit/recut_normalized.py"""
import json, math, os
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EF, MIN_DH = 0.553, 10
FLIP = {'tour': {10, 20, 30, 40, 50, 60, 70}, 'kater': set(), 'cargo': {-40, -30, -20}}
AUD = json.load(open(os.path.join(ROOT, 'docs/boats_sprite_audit.json')))


def measure(img):
    k = img[..., 3] > 100
    yy, xx = np.nonzero(k); mx, my = xx.mean(), yy.mean()
    ev, evec = np.linalg.eigh(np.cov(np.vstack([xx - mx, yy - my])))
    ux, uy = evec[:, 1]
    t = (xx - mx) * ux + (yy - my) * uy; s = -(xx - mx) * uy + (yy - my) * ux
    tm, sm = (t.max() + t.min()) / 2, (s.max() + s.min()) / 2
    return ux, uy, float(t.max() - t.min()), float(np.sqrt(ev[1] / max(ev[0], 1e-6))), mx + tm * ux - sm * uy, my + tm * uy + sm * ux


def cut(kind):
    A = np.asarray(Image.open(os.path.join(ROOT, 'assets/boat_sheets', kind + '_a.png')).convert('RGBA')).astype(np.int32)
    cw, ch = A.shape[1] / 4, A.shape[0] / 5
    rel = {c['a']: c['scale_rel'] for c in AUD[kind]['cells']}
    cells = []
    for i, a in enumerate(range(-90, 91, 10)):
        row, col = divmod(i, 4)
        c = A[int(row * ch):int((row + 1) * ch), int(col * cw):int((col + 1) * cw)].copy()
        mask = c[..., 3] > 100
        lab, n = ndimage.label(mask)
        if not n: continue
        sizes = ndimage.sum(mask, lab, range(1, n + 1))
        keep = ndimage.binary_fill_holes(lab == (1 + int(np.argmax(sizes))))
        keep = ndimage.binary_dilation(keep, iterations=2) & (c[..., 3] > 0)
        ys, xs = np.nonzero(keep)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        out = c[y0:y1, x0:x1].copy(); out[..., 3] = np.where(keep[y0:y1, x0:x1], out[..., 3], 0)
        im = Image.fromarray(out.astype(np.uint8), 'RGBA')
        f = 1 / rel[a]
        im = im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), Image.LANCZOS)
        arr = np.asarray(im)
        ux, uy, L, el, px, py = measure(arr)
        ex, ey = math.cos(math.radians(a)), -EF * math.sin(math.radians(a))
        if abs(a) == 90: ex = 0.0
        if ux * ex + uy * ey < 0: ux, uy = -ux, -uy
        if a in FLIP[kind]: ux, uy = -ux, -uy
        h = math.degrees(math.atan2(-uy, ux)) % 360
        cells.append(dict(a=a, h=round(h, 1), axisPx=round(L, 1), elong=round(el, 2), cx=round(px, 1), cy=round(py, 1),
                          rel=rel[a], img=im))
    # thinning on the circle of h, mirrors included (a cell and a mirror of another can coincide)
    cells.sort(key=lambda c: abs(c['rel'] - 1))
    kept = []
    dd = lambda x, y: abs(((x - y) + 540) % 360 - 180)
    for c in cells:
        if all(dd(c['h'], k['h']) >= MIN_DH and dd(180 - c['h'], k['h']) >= MIN_DH for k in kept): kept.append(c)
    return sorted(kept, key=lambda c: c['h'])


def strip(items, k, S=130):
    """items: (img, cx, cy, label) -> one row, one scale k, pivot at cell centre"""
    im = Image.new('RGB', (max(1, len(items)) * S, S), (246, 243, 234)); dr = ImageDraw.Draw(im)
    for i, (sp, cx, cy, lab) in enumerate(items):
        sp = sp.resize((max(1, int(sp.width * k)), max(1, int(sp.height * k))))
        X, Y = i * S + S // 2, S // 2 + 6
        im.paste(sp, (int(X - cx * k), int(Y - cy * k)), sp)
        dr.line([X - 5, Y, X + 5, Y], fill=(220, 0, 0)); dr.line([X, Y - 5, X, Y + 5], fill=(220, 0, 0))
        dr.text((i * S + 3, 2), lab, fill=(0, 0, 0))
    return im


rows = []
for kind in ('tour', 'kater', 'cargo'):
    kept = cut(kind)
    OUT = os.path.join(ROOT, '_work/boats/recut', kind); os.makedirs(OUT, exist_ok=True)
    for fn in os.listdir(OUT):
        if fn.endswith('.png'): os.remove(os.path.join(OUT, fn))
    index = []
    for c in kept:
        fn = f"a{c['a']}.png"; c['img'].save(os.path.join(OUT, fn))
        index.append({k: c[k] for k in ('h', 'axisPx', 'elong', 'cx', 'cy')} | {'label': c['a'], 'file': fn})
    json.dump({'source': kind + '_a.png', 'recut': 'size per cell, pivot hull mid-point, min dh %d' % MIN_DH,
               'sprites': index}, open(os.path.join(OUT, 'index.json'), 'w'), indent=1)
    old = json.load(open(os.path.join(ROOT, 'public/sprites/boats', kind, 'index.json')))['sprites']
    before = [(Image.open(os.path.join(ROOT, 'public/sprites/boats', kind, s['file'])).convert('RGBA'), s['cx'], s['cy'], f"a{s['label']} h{s['h']:.0f}") for s in old]
    after = [(c['img'], c['cx'], c['cy'], f"a{c['a']} h{c['h']:.0f} x{1 / c['rel']:.2f}") for c in kept]
    k = 0.55 * 130 / max(max(b[0].width, b[0].height) for b in before)
    rows += [(kind + ': now (public/sprites)', strip(before, k)), (kind + ': recut', strip(after, k))]
    print(kind, len(old), '->', len(kept), 'cells; h =', [c['h'] for c in kept])
W = max(r[1].width for r in rows)
sheet = Image.new('RGB', (W, sum(r[1].height + 16 for r in rows)), (255, 255, 255)); dr = ImageDraw.Draw(sheet); y = 0
for lab, im in rows:
    dr.text((4, y + 2), lab, fill=(0, 0, 160)); sheet.paste(im, (0, y + 16)); y += im.height + 16
sheet.save(os.path.join(ROOT, 'docs/boats_recut_before_after.png'))
