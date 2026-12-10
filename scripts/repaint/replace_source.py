#!/usr/bin/env python3
"""Replace one window source and rebuild the painted map.

Usage:
    python3 scripts/repaint/replace_source.py <new_file> [window]
    e.g. python3 scripts/repaint/replace_source.py ~/Downloads/c07_fixed.png
         python3 scripts/repaint/replace_source.py ~/Downloads/c07_fixed.png c07

The window name is taken from the file name (c07, c07_gemini.jpg, ...) unless given.

What it does:
  1. backup -> repaint/sources/_backup/<timestamp>/ : the old window file and the old centre crop
  2. copy the new file to repaint/sources/windows/<window>.<ext>  (same name, same folder)
  3. paste the new window into repaint/sources/centre_full.png (feathered edge, 128 px;
     pure-black pixels = outside the map edge are not pasted, the old centre stays)
  4. build the L5 tiles (build_painted.py), derive L4..L0 from L5 (derive_levels.py)
  5. replace public/tiles_painted with the result, bump the tile cache key in src/viewer/viewer.js
  6. git commit (no push)
"""
import datetime, glob, json, os, re, shutil, subprocess, sys
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(REPO, "repaint", "sources")
S, OVL = 2048, 128
KEEP_WHITE = False
TMP = os.path.join(REPO, "_work", "replace_tmp")


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=REPO, check=True)


def load_square(path):
    im = Image.open(path).convert("RGB")
    if im.size != (S, S):
        im = im.resize((S, S), Image.LANCZOS)
    return im


def no_invented_water(flux_img, clean_img):
    """Same filter as compose.py: where the painted window has water the clean render lacks, use the clean render."""
    def wm(im):
        a = np.asarray(im.convert("RGB"), np.int16)
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        return Image.fromarray((((g > 150) & (b > 150) & (r < 170) & (g - r > 40)) * 255).astype(np.uint8), "L")
    from PIL import ImageFilter
    cw = wm(clean_img).filter(ImageFilter.MaxFilter(9))
    bad = Image.fromarray(np.asarray(wm(flux_img)) & (255 - np.asarray(cw)), "L").filter(ImageFilter.MaxFilter(7))
    return Image.composite(clean_img.convert("RGB"), flux_img.convert("RGB"), bad)


def rebuild_and_publish(message, backup_note):
    """L5 from sources, L4..L0 from L5, publish into public/tiles_painted, bump cache key, commit (no push)."""
    out = os.path.join(TMP, "painted")
    if os.path.exists(out):
        shutil.rmtree(out)
    run([sys.executable, "scripts/repaint/build_painted.py", "repaint/sources", out])
    lev = os.path.join(TMP, "levels")
    if os.path.exists(lev):
        shutil.rmtree(lev)
    run([sys.executable, "scripts/repaint/derive_levels.py", out, lev])
    for L in range(5):
        dst = os.path.join(out, str(L))
        shutil.rmtree(dst)
        shutil.copytree(os.path.join(lev, str(L)), dst)
    dest = os.path.join(REPO, "public", "tiles_painted")
    shutil.rmtree(dest)
    shutil.move(out, dest)
    viewer = os.path.join(REPO, "src", "viewer", "viewer.js")
    v = datetime.datetime.now().strftime("%Y%m%d%H%M")
    s = open(viewer, encoding="utf-8").read()
    open(viewer, "w", encoding="utf-8").write(re.sub(r"'\?v=[^']*'", f"'?v={v}'", s, count=1))
    print("cache key:", v, flush=True)
    run(["git", "add", "public/tiles_painted", "src/viewer/viewer.js"])
    subprocess.run(["git", "commit", "-q", "-m", f"{message}\n\nBackup (not in git): {backup_note}"], cwd=REPO, check=True)
    print("committed", flush=True)


def main(argv):
    global KEEP_WHITE
    KEEP_WHITE = "--keep-white" in argv
    argv = [a for a in argv if a != "--keep-white"]
    if not argv or argv[0] in ("-h", "--help"):
        sys.exit(__doc__)
    new = os.path.abspath(os.path.expanduser(argv[0]))
    if not os.path.isfile(new):
        sys.exit(f"no such file: {new}")
    m = re.search(r"c\d\d", os.path.basename(new)) if len(argv) < 2 else None
    name = argv[1] if len(argv) > 1 else (m.group(0) if m else None)
    if not name:
        sys.exit("cannot tell the window name from the file name; give it as the second argument (c00..c40)")
    wins = {w["name"]: w for w in json.load(open(os.path.join(SRC, "windows.json")))["windows"]}
    if name not in wins:
        sys.exit(f"{name} is not a window in windows.json")
    w = wins[name]
    X0 = min(v["x0"] for v in wins.values())
    Y0 = min(v["y0"] for v in wins.values())
    lx, ly = w["x0"] - X0, w["y0"] - Y0
    ext = os.path.splitext(new)[1].lower()
    print(f"window {name} at canvas ({lx}, {ly}), new file {os.path.basename(new)}")

    # 1. backup
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    bdir = os.path.join(SRC, "_backup", stamp)
    os.makedirs(bdir, exist_ok=True)
    old = glob.glob(os.path.join(SRC, "windows", name + ".*"))
    for p in old:
        shutil.copy2(p, bdir)
    centre_path = os.path.join(SRC, "centre_full.png")
    centre = Image.open(centre_path).convert("RGB")
    centre.crop((lx, ly, lx + S, ly + S)).save(os.path.join(bdir, f"centre_{name}_before.png"))
    print("backup:", bdir)

    # 2. copy the new window source
    for p in old:
        os.remove(p)
    shutil.copy2(new, os.path.join(SRC, "windows", name + ext))

    # 3. paste into the centre with a feathered edge
    im = Image.open(new).convert("RGB")
    if im.size != (S, S):
        im = im.resize((S, S), Image.LANCZOS)
    ramp = np.clip(np.minimum(np.arange(S) + 0.5, S - np.arange(S) - 0.5) / OVL, 0.0, 1.0).astype(np.float32)
    alpha = (ramp[None, :] * ramp[:, None] * 255).astype(np.float32)
    # pure black = outside the map edge (no picture): keep the old centre there
    arr = np.asarray(im)
    black = arr.max(axis=2) < 8
    if KEEP_WHITE:  # white = empty beyond the map edge in some windows (owner's call, --keep-white)
        black = black | (arr.min(axis=2) >= 250)
    alpha[black] = 0
    alpha = alpha.astype(np.uint8)
    print(f"black (keep old) share: {black.mean():.3f}")
    centre.paste(im, (lx, ly), Image.fromarray(alpha, "L"))
    os.makedirs(TMP, exist_ok=True)
    tmp_centre = os.path.join(TMP, "centre_full.png")
    centre.save(tmp_centre)
    shutil.move(tmp_centre, centre_path)
    print("centre updated")

    # 4. rebuild: L5 from sources, L4..L0 from L5
    out = os.path.join(TMP, "painted")
    if os.path.exists(out):
        shutil.rmtree(out)
    run([sys.executable, "scripts/repaint/build_painted.py", "repaint/sources", out])
    lev = os.path.join(TMP, "levels")
    if os.path.exists(lev):
        shutil.rmtree(lev)
    run([sys.executable, "scripts/repaint/derive_levels.py", out, lev])
    for L in range(5):
        dst = os.path.join(out, str(L))
        shutil.rmtree(dst)
        shutil.copytree(os.path.join(lev, str(L)), dst)

    # 5. publish into the repo folder and bump the cache key
    dest = os.path.join(REPO, "public", "tiles_painted")
    shutil.rmtree(dest)
    shutil.move(out, dest)
    viewer = os.path.join(REPO, "src", "viewer", "viewer.js")
    v = datetime.datetime.now().strftime("%Y%m%d%H%M")
    s = open(viewer, encoding="utf-8").read()
    s2 = re.sub(r"'\?v=[^']*'", f"'?v={v}'", s, count=1)
    open(viewer, "w", encoding="utf-8").write(s2)
    print("cache key:", v)

    # 6. commit (no push)
    run(["git", "add", "public/tiles_painted", "src/viewer/viewer.js"])
    subprocess.run(["git", "commit", "-q", "-m", f"Painted map: replace source {name}, rebuild tiles L0-L5\n\n"
                    f"Backup of the previous source in repaint/sources/_backup/{stamp}/ (not in git)."],
                   cwd=REPO, check=True)
    print("committed; backup in", bdir)


if __name__ == "__main__":
    main(sys.argv[1:])
