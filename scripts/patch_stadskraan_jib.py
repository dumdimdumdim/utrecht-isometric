"""r14 one-off: remove the Stadskraan crane jib (boom) from the baked roof cells.

pin_landmarks.py appended the jib as WEATHER-coloured triangles reaching above the
housing top (y0 1.3 + 7.5 = 8.8 m). Housing triangles stay at or below 8.8 m, so any
WEATHER triangle with a vertex above 8.9 m is the jib. Those triangles are degenerated
(all positions set to 0) instead of deleted, so manifest vertex counts stay valid.
Idempotent: a second run finds nothing to do. Run from the repo root."""
import glob, numpy as np
WEATHER = np.array([0.66, 0.61, 0.54], np.float32)
TOP = 8.9
changed = 0
for f in sorted(glob.glob('public/data/cell_*_r.bin')):
    A = np.fromfile(f, dtype=np.float32).reshape(-1, 27)
    tris = A.reshape(-1, 3, 9)
    is_w = np.all(np.all(np.abs(tris[:, :, 6:9] - WEATHER) < 1e-3, axis=2), axis=1)
    is_jib = is_w & (tris[:, :, 1].max(axis=1) > TOP)
    n = int(is_jib.sum())
    if n:
        tris[is_jib, :, 0:6] = 0.0
        A.tofile(f)
        changed += n
        print(f, 'degenerated', n, 'jib triangles')
print('jib triangles removed:', changed)
