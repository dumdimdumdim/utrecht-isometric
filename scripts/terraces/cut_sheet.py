"""Cut the owner's café sprite sheet into transparent PNG sprites, keeping the sheet's own alpha.

Input:  sprites_src/terraces/sheet.png   (owner's RGBA sheet, 2304x1728; ~69% transparent)
Output: public/sprites/terraces/t_NNN.png  (straight RGBA, original pixels and alpha, no resize)
        public/sprites/terraces/index.json
        review/terraces_cut_check.png    (contact sheet on white)
        review/terraces_cut_check_map.png (contact sheet on the painted map colour)

No background removal: the owner's alpha is used as is (soft shadows included).
Only the four section headings are cleared by position, and components are grouped by
alpha connectivity (closing) so one table with its chairs and people stays one sprite.
Run: python3 scripts/terraces/cut_sheet.py   (needs numpy, PIL, scipy)
"""
import json, os
import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
OUT = 'public/sprites/terraces'
os.makedirs(OUT, exist_ok=True)

src = Image.open('sprites_src/terraces/sheet.png').convert('RGBA')
rgba = np.asarray(src).copy()
H, W, _ = rgba.shape
alpha = rgba[..., 3].astype(np.float32) / 255.0

# section headings sit in fixed bands of the sheet: remove them from the mask only
for y0b, y1b in [(60, 96), (310, 345), (850, 886), (1478, 1520)]:
    alpha[y0b:y1b, :] = 0.0

mask = alpha > 0.04
grp = ndimage.binary_closing(mask, iterations=4)      # join parts of one object (chairs, people)
lab, n = ndimage.label(grp)
objs = ndimage.find_objects(lab)

MIN_H, MIN_W = 90, 60   # sprites are at least this big on the sheet; headings and text are not
entries = []
for i, sl in enumerate(objs, start=1):
    if sl is None:
        continue
    y0, y1 = sl[0].start, sl[0].stop
    x0, x1 = sl[1].start, sl[1].stop
    if (y1 - y0) < MIN_H or (x1 - x0) < MIN_W:
        continue
    pad = 4
    y0p, x0p = max(0, y0 - pad), max(0, x0 - pad)
    y1p, x1p = min(H, y1 + pad), min(W, x1 + pad)
    crop = rgba[y0p:y1p, x0p:x1p].copy()
    # keep the owner's pixels only where this group owns them; neighbours' pixels are cleared
    own = lab[y0p:y1p, x0p:x1p] == i
    alpha_crop = crop[..., 3].copy()
    alpha_crop[~own] = 0
    crop[..., 3] = alpha_crop
    entries.append({'bbox_sheet': [int(x0p), int(y0p), int(x1p), int(y1p)], 'arr': crop})

entries.sort(key=lambda e: (round(e['bbox_sheet'][1] / 120), e['bbox_sheet'][0]))
index = []
for k, e in enumerate(entries):
    name = f't_{k:03d}.png'
    Image.fromarray(e['arr'], 'RGBA').save(os.path.join(OUT, name))
    x0, y0, x1, y1 = e['bbox_sheet']
    index.append({'file': name, 'bbox_sheet': e['bbox_sheet'], 'w': x1 - x0, 'h': y1 - y0})
json.dump(index, open(os.path.join(OUT, 'index.json'), 'w'), indent=1)
print('sprites cut:', len(index))

cols, cell = 12, 150
rows = (len(index) + cols - 1) // cols
os.makedirs('review', exist_ok=True)
for name, bg in [('review/terraces_cut_check.png', (255, 255, 255)),
                 ('review/terraces_cut_check_map.png', (226, 218, 198))]:
    sheet = Image.new('RGB', (cols * cell, rows * cell), bg)
    for k, e in enumerate(entries):
        sp = Image.fromarray(e['arr'], 'RGBA')
        sp.thumbnail((cell - 10, cell - 10), Image.LANCZOS)
        sheet.paste(sp, ((k % cols) * cell + 5, (k // cols) * cell + 5), sp)
    sheet.save(name)
