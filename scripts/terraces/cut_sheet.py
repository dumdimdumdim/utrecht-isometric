"""Cut the owner's café sprite sheet into transparent PNG sprites.

Input:  sprites_src/terraces/sheet.png   (owner's sheet, 2304x1728, grey background)
Output: public/sprites/terraces/t_NNN.png  (one per object, transparent background, soft shadows kept)
        public/sprites/terraces/index.json  (per sprite: file, row, bbox on the sheet, width, height)
        review/terraces_cut_check.png        (contact sheet of all cut sprites on a light background)

Background: estimated per pixel as the median of the sheet border colour.
Alpha: colour distance from background, ramped (soft shadows stay as low alpha).
Section headings are dropped by height (text is short, sprites are tall).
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

img = np.asarray(Image.open('sprites_src/terraces/sheet.png').convert('RGB')).astype(np.float32)
H, W, _ = img.shape
border = np.concatenate([img[:20].reshape(-1, 3), img[-20:].reshape(-1, 3),
                         img[:, :20].reshape(-1, 3), img[:, -20:].reshape(-1, 3)])
bg = np.median(border, axis=0)
dist = np.linalg.norm(img - bg, axis=2)
alpha = np.clip((dist - 28.0) / 40.0, 0.0, 1.0)          # ramp: <28 transparent, >68 opaque (drops the grey halo)
# section headings sit in fixed bands of the sheet: blank them out before labelling
for y0b, y1b in [(55, 100), (305, 350), (845, 890), (1470, 1525)]:
    alpha[y0b:y1b, :] = 0.0
mask = alpha > 0.3
mask = ndimage.binary_closing(mask, iterations=2)
mask = ndimage.binary_fill_holes(mask)
lab, n = ndimage.label(mask)
objs = ndimage.find_objects(lab)

MIN_H, MIN_W = 90, 60   # sprites are at least this big on the sheet; headings and text are not
entries = []
for i, sl in enumerate(objs, start=1):
    if sl is None:
        continue
    y0, y1 = sl[0].start, sl[0].stop
    x0, x1 = sl[1].start, sl[1].stop
    h, w = y1 - y0, x1 - x0
    if h < MIN_H or w < MIN_W:
        continue
    pad = 6
    y0p, x0p = max(0, y0 - pad), max(0, x0 - pad)
    y1p, x1p = min(H, y1 + pad), min(W, x1 + pad)
    rgba = np.zeros((y1p - y0p, x1p - x0p, 4), np.uint8)
    rgba[..., :3] = img[y0p:y1p, x0p:x1p].astype(np.uint8)
    a = alpha[y0p:y1p, x0p:x1p].copy()
    # keep only this object's own pixels (drop neighbours that touched it)
    own = lab[y0p:y1p, x0p:x1p] == i
    a = np.where(own | (a < 0.3), a, 0.0)
    rgba[..., 3] = (a * 255).astype(np.uint8)
    entries.append({'bbox_sheet': [int(x0p), int(y0p), int(x1p), int(y1p)], 'arr': rgba})

# order: by sheet row (top to bottom), then left to right
entries.sort(key=lambda e: (round(e['bbox_sheet'][1] / 120), e['bbox_sheet'][0]))
index = []
for k, e in enumerate(entries):
    name = f't_{k:03d}.png'
    Image.fromarray(e['arr'], 'RGBA').save(os.path.join(OUT, name))
    x0, y0, x1, y1 = e['bbox_sheet']
    index.append({'file': name, 'bbox_sheet': e['bbox_sheet'], 'w': x1 - x0, 'h': y1 - y0})
json.dump(index, open(os.path.join(OUT, 'index.json'), 'w'), indent=1)
print('sprites cut:', len(index))

# contact sheet for review
cols = 12
cell = 150
rows = (len(index) + cols - 1) // cols
sheet = Image.new('RGB', (cols * cell, rows * cell), (235, 232, 222))
for k, e in enumerate(entries):
    sp = Image.fromarray(e['arr'], 'RGBA')
    sp.thumbnail((cell - 10, cell - 10))
    sheet.paste(sp, ((k % cols) * cell + 5, (k // cols) * cell + 5), sp)
os.makedirs('review', exist_ok=True)
sheet.save('review/terraces_cut_check.png')
