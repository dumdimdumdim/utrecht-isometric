"""Read-only audit of the owner's boat sheets (assets/boat_sheets/<kind>_a.png, a=-90..90 step 10).

Cuts every cell the way scripts/cut_boat_sheet_a.py does and measures, per cell:
  h      screen heading of the bow, as the cutter assigns it (PCA long axis, bow by label)
  h_exp  screen heading heading a should have for this camera: atan2(EF sin a, cos a)
  L, W   hull length along the long axis / width across it (sheet px)
  scale  L / foreshortening(h): sheet px per metre-equivalent. One sheet = one scale,
         so scale/median is the size jump the runtime shows when it switches to this cell
  piv    centroid (the runtime pivot) minus hull mid-point, along / across the axis, % of L
  taper  which end is narrower (the 15 % tip): +1 bow end, -1 stern end per the cutter's bow
Then lists the heading coverage of the kept cells (with mirrors 180-h) and the gaps.
Out: docs/boats_sprite_audit.json, docs/boats_sprite_contact.png
Usage: python3 scripts/boats_audit/sprite_audit.py"""
import json, math, os
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EF = 0.553
# drawn stern-first vs the label; the cutter was run with FLIP for these (index.json h confirms)
REVERSED = {'tour': {10, 20, 30, 40, 50, 60, 70}, 'kater': set(), 'cargo': {-40, -30, -20}}
SHEETS = {'tour': (4, 5), 'kater': (4, 5), 'cargo': (4, 5)}   # cols, rows


def fs(h):   # screen length of a unit ground length drawn at screen heading h (deg)
    a = math.atan2(math.tan(math.radians(h)) / EF, 1) if abs(math.cos(math.radians(h))) > 1e-6 else math.pi / 2
    return math.hypot(math.cos(a), EF * math.sin(a))


def cut(kind, NC, NR):
    A = np.asarray(Image.open(os.path.join(ROOT, 'assets/boat_sheets', kind + '_a.png')).convert('RGBA')).astype(np.int32)
    cw, ch = A.shape[1] / NC, A.shape[0] / NR
    kept = {int(s['label']) for s in json.load(open(os.path.join(ROOT, 'public/sprites/boats', kind, 'index.json')))['sprites']}
    out = []
    for i, a in enumerate(range(-90, 91, 10)):
        row, col = divmod(i, NC)
        c = A[int(row * ch):int((row + 1) * ch), int(col * cw):int((col + 1) * cw)].copy()
        mask = c[..., 3] > 100
        lab, n = ndimage.label(mask)
        if not n:
            out.append(dict(a=a, empty=True)); continue
        sizes = ndimage.sum(mask, lab, range(1, n + 1))
        keep = ndimage.binary_fill_holes(lab == (1 + int(np.argmax(sizes))))
        ys, xs = np.nonzero(keep)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        img = c[y0:y1, x0:x1].copy(); img[..., 3] = np.where(keep[y0:y1, x0:x1], img[..., 3], 0)
        yy, xx = np.nonzero(keep[y0:y1, x0:x1]); mx, my = xx.mean(), yy.mean()
        ev, evec = np.linalg.eigh(np.cov(np.vstack([xx - mx, yy - my])))
        ux, uy = evec[:, 1]
        ex, ey = math.cos(math.radians(a)), -EF * math.sin(math.radians(a))
        if abs(a) == 90: ex = 0.0
        if ux * ex + uy * ey < 0: ux, uy = -ux, -uy
        if a in REVERSED[kind]: ux, uy = -ux, -uy
        t = (xx - mx) * ux + (yy - my) * uy; s = -(xx - mx) * uy + (yy - my) * ux
        L, W = t.max() - t.min(), s.max() - s.min()
        h = math.degrees(math.atan2(-uy, ux)) % 360
        he = math.degrees(math.atan2(EF * math.sin(math.radians(a)), math.cos(math.radians(a)))) % 360
        tip = 0.15 * L
        wb = np.ptp(s[t > t.max() - tip]) if (t > t.max() - tip).sum() > 3 else 0
        ws = np.ptp(s[t < t.min() + tip]) if (t < t.min() + tip).sum() > 3 else 0
        out.append(dict(a=a, kept=a in kept, reversed=a in REVERSED[kind], bw=int(x1 - x0), bh=int(y1 - y0), h=round(h, 1), h_exp=round(he, 1),
                        dh=round(((h - he + 540) % 360) - 180, 1), L=round(float(L), 1), W=round(float(W), 1),
                        elong=round(float(L / W), 2), scale=round(float(L / fs(h)), 1),
                        piv_along=round(float(-(t.max() + t.min()) / 2 / L * 100), 1),
                        piv_across=round(float(-(s.max() + s.min()) / 2 / L * 100), 1),
                        tip_bow=round(float(wb), 1), tip_stern=round(float(ws), 1),
                        taper=0 if abs(wb - ws) < 0.1 * W else (1 if wb < ws else -1),
                        _img=img, _c=(mx, my), _u=(ux, uy)))
    return out


report, rows = {}, []
for kind, (NC, NR) in SHEETS.items():
    cells = [c for c in cut(kind, NC, NR) if not c.get('empty')]
    med = float(np.median([c['scale'] for c in cells if c['kept']]))
    # box model: hull len l, beam b, height z (sheet px, one scale for the sheet). Screen bbox at
    # ground heading g: width |l cos g|+|b sin g|, height EF(|l sin g|+|b cos g|)+0.83 z.
    # g from the measured screen heading. Per cell: drawn size / model size = its own scale.
    from scipy.optimize import least_squares
    g = [math.atan2(math.sin(math.radians(c['h'])) / EF, math.cos(math.radians(c['h']))) for c in cells]
    def model(p, gi):
        l, b, z = p; cg, sg = abs(math.cos(gi)), abs(math.sin(gi))
        return l * cg + b * sg, EF * (l * sg + b * cg) + 0.83 * z
    def res(p):
        r = []
        for c, gi in zip(cells, g):
            mw, mh = model(p, gi); r += [math.log(c['bw'] / mw), math.log(c['bh'] / mh)]
        return r
    p = least_squares(res, [200, 70, 40], bounds=([20, 10, 0], [600, 300, 300]), loss='soft_l1').x
    for c, gi in zip(cells, g):
        mw, mh = model(p, gi); c['scale_rel'] = round(math.sqrt(c['bw'] / mw * c['bh'] / mh), 3)
        c['fit_w'], c['fit_h'] = round(c['bw'] / mw, 2), round(c['bh'] / mh, 2)
    box = [round(float(v), 1) for v in p]
    hs = sorted({round(x % 360, 1) for c in cells if c['kept'] for x in (c['h'], 180 - c['h'])})
    gaps = [(hs[i], hs[(i + 1) % len(hs)], round((hs[(i + 1) % len(hs)] - hs[i]) % 360, 1)) for i in range(len(hs))]
    rel = [c['scale_rel'] for c in cells if c['kept']]
    report[kind] = dict(box_lbz_px=box, median_scale=round(med, 1), scale_rel_min=min(rel), scale_rel_max=max(rel),
                        coverage_h=hs, gaps_over_30=[g for g in gaps if g[2] > 30],
                        cells=[{k: v for k, v in c.items() if not k.startswith('_')} for c in cells])
    rows.append((kind, cells, med))
json.dump(report, open(os.path.join(ROOT, 'docs/boats_sprite_audit.json'), 'w'), indent=1)

# contact sheet: every cell at the set's single scale (as the runtime draws it), pivot at the
# cell centre (cross), red arrow = bow as assigned, green bar = length it should have at the
# median scale, grey label = cell not used by the runtime
S, PAD = 150, 18
W_ = 19 * S
sheet = Image.new('RGB', (W_, len(rows) * (S + PAD) + 10), (246, 243, 234)); dr = ImageDraw.Draw(sheet)
for r, (kind, cells, med) in enumerate(rows):
    k = 0.55 * S / max(c['L'] for c in cells)
    y0 = r * (S + PAD) + PAD
    dr.text((4, y0 - 15), f'{kind}: one scale per sheet; scale/median per cell', fill=(0, 0, 0))
    for i, c in enumerate(cells):
        im = Image.fromarray(c['_img'].astype(np.uint8), 'RGBA')
        im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))))
        cx, cy = i * S + S / 2, y0 + S / 2 + 6
        sheet.paste(im, (int(cx - c['_c'][0] * k), int(cy - c['_c'][1] * k)), im)
        hr = math.radians(c['h']); want = med * fs(c['h']) * k / 2
        dr.line([cx - want * math.cos(hr), cy + want * math.sin(hr) + 0, cx + want * math.cos(hr), cy - want * math.sin(hr)], fill=(0, 160, 0), width=2)
        dr.line([cx, cy, cx + 0.45 * S * math.cos(hr), cy - 0.45 * S * math.sin(hr)], fill=(220, 0, 0), width=2)
        dr.line([cx - 4, cy, cx + 4, cy], fill=(0, 0, 0)); dr.line([cx, cy - 4, cx, cy + 4], fill=(0, 0, 0))
        bad = abs(c['scale_rel'] - 1) > 0.1
        col = (0, 0, 0) if c['kept'] else (150, 150, 150)
        dr.text((i * S + 3, y0 - 2), f"a{c['a']} h{c['h']:.0f} dh{c['dh']:+.0f}", fill=col)
        dr.text((i * S + 3, y0 + S - 8), f"x{c['scale_rel']:.2f}" + (' T?' if c['taper'] == -1 else ''), fill=(200, 0, 0) if bad else col)
        if c['reversed']: dr.text((i * S + S - 40, y0 + S - 8), 'FLIP', fill=(0, 0, 200))
sheet.save(os.path.join(ROOT, 'docs/boats_sprite_contact.png'))
for kind, v in report.items():
    print(kind, 'scale_rel', v['scale_rel_min'], '..', v['scale_rel_max'], 'gaps>30', v['gaps_over_30'])
    for c in v['cells']:
        print(f"  a{c['a']:4d} {'K' if c['kept'] else '-'} h{c['h']:6.1f} exp{c['h_exp']:6.1f} dh{c['dh']:+6.1f} L{c['L']:6.1f} W{c['W']:5.1f} el{c['elong']:4.2f} sc{c['scale_rel']:5.2f} w{c['fit_w']:.2f} h{c['fit_h']:.2f} piv{c['piv_along']:+5.1f}/{c['piv_across']:+5.1f} taper{c['taper']:+d}")
