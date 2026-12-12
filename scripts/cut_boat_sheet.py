"""Cut an owner-drawn 6x6 boat sprite sheet (labels 0..350 under each cell) into sprites for the viewer.

Per cell: background removed (alpha if the sheet has it, else near-white flood fill from the cell border),
label dropped (largest connected blob only), cropped. Then the hull is MEASURED, not read from the label:
long axis = principal component of the alpha mask; stern = side of the Dutch flag (saturated red+blue
pixels), bow = the other end. Screen heading h (degrees, 0 = bow to screen right, 90 = bow up the screen).
Near-duplicate headings (within 4 deg) keep the longer hull.

Usage: python3 scripts/cut_boat_sheet.py <sheet> <kind>
Out: public/sprites/boats/<kind>/c<NN>.png + index.json ; check sheet _work/boat_sheets/<kind>_cut.png"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

src, kind = sys.argv[1], sys.argv[2]
# optional reference kind: the owner's sheets share one cell layout, so the bow of
# cell i points the same way as the bow of cell i on the reference sheet (the sloep,
# whose flag reads cleanly). Only the bow SIDE is taken from it; the axis is measured.
ref = None
if len(sys.argv) > 3:
    ref = {c["idx"]: c["h"] for c in json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_work", "boat_sheets", sys.argv[3] + "_cells.json")))}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "public", "sprites", "boats", kind)
os.makedirs(OUT, exist_ok=True)
for fn in os.listdir(OUT):
    if fn.startswith("c") and fn.endswith(".png"): os.remove(os.path.join(OUT, fn))
im = Image.open(src)
has_alpha = im.mode == "RGBA" and np.asarray(im)[..., 3].min() < 50
a = np.asarray(im.convert("RGBA")).astype(np.int32)
N = 6; cw = a.shape[1] / N; ch = a.shape[0] / N
cells = []
for row in range(N):
    for col in range(N):
        c = a[int(row * ch):int((row + 1) * ch), int(col * cw):int((col + 1) * cw)].copy()
        rgb = c[..., :3]
        if has_alpha:
            mask = c[..., 3] > 100
        else:
            white = (rgb.min(axis=2) > 225) & (rgb.max(axis=2) - rgb.min(axis=2) < 25)
            lab, _ = ndimage.label(white)
            border = set(np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])) - {0}
            mask = ~np.isin(lab, list(border))
        lab, n = ndimage.label(mask)
        if not n: continue
        sizes = ndimage.sum(mask, lab, range(1, n + 1))
        keep = lab == (1 + int(np.argmax(sizes)))
        keep = ndimage.binary_fill_holes(keep)
        ys, xs = np.nonzero(keep)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        out = c[y0:y1, x0:x1].copy()
        alpha = (keep[y0:y1, x0:x1] * 255)
        if has_alpha: alpha = np.minimum(alpha, c[y0:y1, x0:x1, 3])
        else:  # soften the white fringe
            alpha = ndimage.grey_erosion(alpha, size=2)
        out[..., 3] = alpha
        k = keep[y0:y1, x0:x1]
        yy, xx = np.nonzero(k)
        mx, my = xx.mean(), yy.mean()
        cov = np.cov(np.vstack([xx - mx, yy - my]))
        ev, evec = np.linalg.eigh(cov)
        ux, uy = evec[:, 1]
        t = (xx - mx) * ux + (yy - my) * uy
        axis_px = float(t.max() - t.min())
        elong = float(math.sqrt(ev[1] / max(ev[0], 1e-6)))
        o = out[..., :3]
        r, g, b = o[..., 0], o[..., 1], o[..., 2]
        # Dutch flag at the stern: muted red with g ~= b (wood and crates have g > b)
        red = k & (r > g + 35) & (r > b + 30) & (np.abs(g - b) < 18)
        ry, rx = np.nonzero(red)
        rt = (rx - mx) * ux + (ry - my) * uy
        outer = np.abs(rt) > 0.3 * (t.max() - t.min()) / 2
        npos, nneg = int((rt[outer] > 0).sum()), int((rt[outer] < 0).sum())
        idx = row * N + col
        if os.environ.get("BOW") == "taper":
            # bow = the narrower (pointed) end: mask width across the axis near each end
            vv = -(xx - mx) * uy + (yy - my) * ux
            half = (t.max() - t.min()) / 2
            def width(sign):
                sel = (sign * t > 0.78 * half) & (sign * t < 0.95 * half)
                return np.ptp(vv[sel]) if sel.sum() > 5 else 1e9
            bx, by = (ux, uy) if width(1) < width(-1) else (-ux, -uy)
        elif ref is not None and idx in ref:
            hr = math.radians(ref[idx]); rx_, ry_ = math.cos(hr), -math.sin(hr)
            bx, by = (ux, uy) if ux * rx_ + uy * ry_ > 0 else (-ux, -uy)
        else:
            if npos + nneg < 3:
                if abs(uy) > 0.9:     # top-down cells (sheet 170-190): stern at the bottom, bow up
                    bx, by = (ux, uy) if uy < 0 else (-ux, -uy)
                else:
                    print("no flag in cell", row * N + col); continue
            else:
                bx, by = (-ux, -uy) if npos > nneg else (ux, uy)    # bow away from the flag
        h = math.degrees(math.atan2(-by, bx)) % 360         # screen y down -> up positive
        cells.append(dict(idx=row * N + col, label=(row * N + col) * 10, h=round(h, 1), axisPx=round(axis_px, 1),
                          elong=round(elong, 2), cx=round(float(mx), 1), cy=round(float(my), 1), img=out))
json.dump([{k: c[k] for k in ('idx', 'h')} for c in cells], open(os.path.join(ROOT, '_work', 'boat_sheets', f'{kind}_cells.json'), 'w'))
# drop near-duplicates: keep the most elongated (clearest side view) within 4 deg
cells.sort(key=lambda c: c["h"])
kept = []
for c in cells:
    if kept and abs(c["h"] - kept[-1]["h"]) < 4:
        if c["elong"] > kept[-1]["elong"]: kept[-1] = c
        continue
    kept.append(c)
if len(kept) > 1 and (kept[0]["h"] + 360 - kept[-1]["h"]) < 4: kept.pop()
index = []
for c in kept:
    fn = f"c{c['idx']:02d}.png"
    Image.fromarray(c["img"].astype(np.uint8), "RGBA").save(os.path.join(OUT, fn))
    index.append({k: c[k] for k in ("h", "axisPx", "elong", "cx", "cy", "label")} | {"file": fn})
json.dump({"source": os.path.basename(src), "sprites": index}, open(os.path.join(OUT, "index.json"), "w"), indent=1)
# check sheet: each kept sprite with its measured bow arrow
S = 180; cols = 8; rows = math.ceil(len(kept) / cols)
sheet = Image.new("RGB", (cols * S, rows * S), (246, 243, 234)); dr = ImageDraw.Draw(sheet)
for i, c in enumerate(kept):
    sp = Image.fromarray(c["img"].astype(np.uint8), "RGBA"); sc = min(1, (S - 30) / max(sp.size))
    sp = sp.resize((max(1, int(sp.width * sc)), max(1, int(sp.height * sc))))
    ox, oy = (i % cols) * S + (S - sp.width) // 2, (i // cols) * S + 20 + (S - 20 - sp.height) // 2
    sheet.paste(sp, (ox, oy), sp)
    cx, cy = (i % cols) * S + S / 2, (i // cols) * S + S / 2 + 10
    hr = math.radians(c["h"]); dr.line([cx, cy, cx + 50 * math.cos(hr), cy - 50 * math.sin(hr)], fill=(220, 0, 0), width=3)
    dr.text(((i % cols) * S + 4, (i // cols) * S + 4), f"lbl {c['label']}  h {c['h']:.0f}", fill=(0, 0, 0))
chk = os.path.join(ROOT, "_work", "boat_sheets", f"{kind}_cut.png"); sheet.save(chk)
hs = sorted(c["h"] for c in kept)
gaps = [(round(hs[i]), round(hs[(i + 1) % len(hs)])) for i in range(len(hs))
        if ((hs[(i + 1) % len(hs)] - hs[i]) % 360) > 25]
print(f"{kind}: {len(cells)} cells measured, {len(kept)} kept; gaps >25 deg: {gaps}; check {chk}")
