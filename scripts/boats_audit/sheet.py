# contact sheet of shots_at.mjs output; a green line marks the course (from the _a<deg> tag)
import glob, math, sys, re
from PIL import Image, ImageDraw
src, dst = sys.argv[1], sys.argv[2]; cols = int(sys.argv[3]) if len(sys.argv) > 3 else 8
fs = sorted(glob.glob(src + '/*.png')); T = 200; rows = (len(fs) + cols - 1) // cols
S = Image.new('RGB', (cols * T, rows * (T + 12)), 'white'); d = ImageDraw.Draw(S)
for i, f in enumerate(fs):
    x, y = (i % cols) * T, (i // cols) * (T + 12); im = Image.open(f).convert('RGB'); di = ImageDraw.Draw(im)
    m = re.search(r'_a(-?\d+)\.png$', f)
    if m:
        a = math.radians(int(m.group(1))); di.line([(100 - 70 * math.cos(a), 100 + 70 * math.sin(a)), (100 + 70 * math.cos(a), 100 - 70 * math.sin(a))], fill=(0, 220, 0), width=1)
    S.paste(im, (x, y + 12)); d.text((x + 2, y), f.split('/')[-1][4:-4], fill='black')
S.save(dst)
