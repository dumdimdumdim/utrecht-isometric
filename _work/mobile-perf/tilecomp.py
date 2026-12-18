# Scratch: re-encode a 20-tile sample of public/tiles_painted_ring locally (no upload) and compare sizes and PSNR.
import glob, io, json, math, os, random, sys
from PIL import Image
import pillow_avif  # local AVIF encoder, no upload
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
SRC = os.path.join(ROOT, 'public/tiles_painted_ring')
OUT = os.path.join(os.path.dirname(__file__), 'tilecomp')
files = sorted(glob.glob(os.path.join(SRC, '4/*.webp')) + glob.glob(os.path.join(SRC, '5/*.webp')))
sample = random.Random(1).sample(files, 20)
variants = {
    'webp_q80_m6': ('WEBP', dict(quality=80, method=6)),
    'webp_q70_m6': ('WEBP', dict(quality=70, method=6)),
    'webp_lossless_m6': ('WEBP', dict(lossless=True, method=6)),
    'avif_q60': ('AVIF', dict(quality=60)),
    'avif_q50': ('AVIF', dict(quality=50)),
}
def psnr(a, b):
    se = sum((x - y) ** 2 for x, y in zip(a.tobytes(), b.tobytes()))
    mse = se / len(a.tobytes())
    return 99.0 if mse == 0 else 10 * math.log10(255 * 255 / mse)
orig_total = 0; rows = {k: {'bytes': 0, 'psnr': []} for k in variants}; rows['original'] = {'bytes': 0, 'psnr': []}
samples_for_view = {}
for f in sample:
    im = Image.open(f).convert('RGB')
    orig_total += os.path.getsize(f)
    rows['original']['bytes'] += os.path.getsize(f)
    rows['original']['psnr'].append(99.0)
    for name, (fmt, kw) in variants.items():
        buf = io.BytesIO(); im.save(buf, fmt, **kw); data = buf.getvalue()
        dec = Image.open(io.BytesIO(data)).convert('RGB')
        rows[name]['bytes'] += len(data)
        rows[name]['psnr'].append(psnr(im, dec))
        if os.path.basename(f) in ('43_12.webp', '38_15.webp') and f.endswith(('5/43_12.webp', '5/38_15.webp')):
            samples_for_view.setdefault(os.path.basename(f), {})[name] = dec
            samples_for_view[os.path.basename(f)]['orig'] = im
print(json.dumps({'sample_files': [os.path.relpath(f, SRC) for f in sample]}))
summary = []
for name, r in rows.items():
    p = sorted(r['psnr'])
    summary.append({'variant': name, 'total_kb': round(r['bytes'] / 1024), 'pct_of_original': round(100 * r['bytes'] / orig_total, 1), 'psnr_mean': round(sum(p) / len(p), 1), 'psnr_min': round(p[0], 1)})
print(json.dumps(summary, indent=1))
# side-by-side for visual check: original | webp q80 | avif q60 of tile 5/43_12
for key, views in samples_for_view.items():
    names = ['orig', 'webp_q80_m6', 'avif_q60']
    W = 512 * 3; strip = Image.new('RGB', (W, 512), (255, 255, 255))
    for i, n in enumerate(names):
        strip.paste(views[n], (512 * i, 0))
    strip.save(os.path.join(OUT, 'compare_' + key.replace('.webp', '.png')))
print('views saved')
