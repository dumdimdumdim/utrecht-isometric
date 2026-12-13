#!/usr/bin/env python3
"""Centre re-render, SAMPLE run: NB3 re-paints 3 centre windows (default c08 c14 c31) from the current painting,
then the owner's kept landmark polygons are pasted back from the old painting (feathered).
Saves every version to _work/centre_sample/ (not committed):
  <name>_old.png (current painting), <name>_nb3.png (new render, raw), <name>_kept.png (new render + kept landmarks),
  <name>_before_after.jpg (side by side).
Usage (repo root; GEMINI_API_KEY in env, never printed):
  python3 scripts/repaint/centre/run_centre_sample.py [c08 c14 c31]
  python3 scripts/repaint/centre/run_centre_sample.py --dry-run     (no API calls, saves the inputs only)
  add --nowin to use the model colour tiles with the facade windows off (outskirts type), --clean for the render with windows,
  add --clean to use the flat model render as input (outskirts type), --outskirts-prompt for the outskirts prompt
Costs about $0.05 per window (estimate of the outskirts script; check the billing page)."""
import base64, json, os, sys, urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
Image.MAX_IMAGE_PIXELS = None
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
NB = "/Users/Kos/projects/utrecht isometric map/nanobanana-test"
MODEL = "gemini-nano-banana-3"
OUT = os.path.join(ROOT, "_work", "centre_sample")
DEFAULT_PROMPT = os.path.join(ROOT, "scripts", "repaint", "centre", "PROMPT_centre.txt")
OUTSKIRTS_PROMPT = os.path.join(ROOT, "_work", "nb", "west-outline", "outside", "PROMPT_outside.txt")
WIN = {x["name"]: x for x in json.load(open(os.path.join(ROOT, "repaint", "sources", "windows.json")))["windows"]}
MASKS = json.load(open(os.path.join(ROOT, "_work", "nb", "landmarks", "masks.json")))  # L5 px polygons
KEPT = ["jacobikerk"]  # sample: only landmarks that fall in these windows; the rest of the kept list needs ids first
S = 2048; FEATHER = 4

NOWIN_DIR = os.path.join(OUT, "tiles_nowin")  # L5 colour tiles exported with ?nowin=1 (facade windows off)

IDS_DIR = os.path.join(OUT, "ids_nowin")                     # building-ID tiles (export_ring_ids.mjs)
DEPTH_DIR = os.path.join(ROOT, "repaint", "sources", "tiles")  # L5 depth tiles of the current centre
LINE = (58, 48, 42); LINE_ALPHA = 0.85; DEPTH_T = 6           # outline colour, opacity, depth step (0-255) that counts as an edge

def mosaic(n, folder, pattern, fill):
    x0, y0 = WIN[n]["x0"], WIN[n]["y0"]; tx0, ty0 = x0 // 512, y0 // 512
    mos = Image.new("RGB", (6 * 512, 6 * 512), fill)
    for j in range(6):
        for i in range(6):
            p = os.path.join(folder, pattern.format(x=tx0 + i, y=ty0 + j))
            if os.path.exists(p): mos.paste(Image.open(p).convert("RGB"), (i * 512, j * 512))
    ox, oy = x0 - tx0 * 512, y0 - ty0 * 512
    return mos.crop((ox, oy, ox + S, oy + S))

def outline(img, n):
    """Dark lines where the building id changes and where the depth steps (wall/roof edges and between houses)."""
    ids = np.asarray(mosaic(n, IDS_DIR, "L5_{x}_{y}_id.png", (0, 0, 0))).astype(np.int64)
    idv = ids[..., 0] + 256 * ids[..., 1] + 65536 * ids[..., 2]
    dep = np.asarray(mosaic(n, DEPTH_DIR, "L5_{x}_{y}_depth.png", (0, 0, 0)))[..., 0].astype(np.int64)
    e = np.zeros(idv.shape, bool)
    for dy, dx in ((0, 1), (1, 0)):
        a = idv[:S - dy, :S - dx]; b = idv[dy:, dx:]
        e[:S - dy, :S - dx] |= a != b
        da = dep[:S - dy, :S - dx]; db = dep[dy:, dx:]
        e[:S - dy, :S - dx] |= np.abs(da - db) > DEPTH_T
    e = np.asarray(Image.fromarray((e * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
    a = np.asarray(img).astype(np.float32)
    a[e] = a[e] * (1 - LINE_ALPHA) + np.array(LINE, np.float32) * LINE_ALPHA
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))

def nowin_window(n):
    """Window built from the no-window L5 tiles: plain facades, exactly the outskirts input type, plus building outlines."""
    img = mosaic(n, NOWIN_DIR, "L5_{x}_{y}_color.webp", (240, 236, 226))
    if not os.path.isdir(IDS_DIR): sys.exit("no ID tiles: run export_ring_ids.mjs first")
    return outline(img, n)

def input_path(n, kind):
    """painted = current painting (old black window blobs get copied); clean = flat model render with windows;
    nowin = model colour tiles with the facade windows turned off (what the outskirts used)."""
    if kind == "nowin":
        p = os.path.join(OUT, f"{n}_nowin_window.png"); os.makedirs(OUT, exist_ok=True)
        nowin_window(n).save(p); return p
    if kind == "clean":
        p = os.path.join(ROOT, "repaint", "sources", "clean", f"{n}_render.png")
        if not os.path.exists(p): sys.exit(f"no clean render for {n}")
        return p
    return window_path(n)

def window_path(n):
    for ext in ("png", "jpg"):
        p = os.path.join(ROOT, "repaint", "sources", "windows", f"{n}.{ext}")
        if os.path.exists(p): return p
    sys.exit(f"no painted file for {n}")

def kept_mask(n, size):
    x0, y0 = WIN[n]["x0"], WIN[n]["y0"]; m = Image.new("L", (S, S), 0); d = ImageDraw.Draw(m); hit = []
    for k in KEPT:
        poly = [(x - x0, y - y0) for x, y in MASKS[k]]
        xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
        if max(xs) < 0 or min(xs) > S or max(ys) < 0 or min(ys) > S: continue
        d.polygon(poly, fill=255); hit.append(k)
    return m.filter(ImageFilter.GaussianBlur(FEATHER)), hit

def nb3(n, old_path, prompt):
    key = os.environ.get("GEMINI_API_KEY") or sys.exit("GEMINI_API_KEY is not set in this terminal")
    b64 = lambda p: base64.b64encode(open(p, "rb").read()).decode()
    img = lambda p: {"inline_data": {"mime_type": "image/png", "data": b64(p)}}
    body = {"contents": [{"parts": [{"text": prompt}, img(old_path), img(os.path.join(NB, "3_style_reference.png"))]}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"imageSize": "2K"}}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=600) as r: resp = json.load(r)
    for c in resp.get("candidates", []):
        for part in c.get("content", {}).get("parts", []):
            d = part.get("inlineData") or part.get("inline_data")
            if d: return base64.b64decode(d["data"])
    return None

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    kind = "nowin" if "--nowin" in sys.argv else "clean" if "--clean" in sys.argv else "painted"
    prompt = open(OUTSKIRTS_PROMPT if "--outskirts-prompt" in sys.argv else DEFAULT_PROMPT, encoding="utf-8").read()
    tag = "" if kind == "painted" else "_" + kind
    names = args or ["c08", "c14", "c31"]
    os.makedirs(OUT, exist_ok=True)
    for n in names:
        old = Image.open(window_path(n)).convert("RGB").resize((S, S), Image.LANCZOS)
        old_p = os.path.join(OUT, f"{n}_old.png"); old.save(old_p)
        inp = Image.open(input_path(n, kind)).convert("RGB").resize((S, S), Image.LANCZOS)
        inp_p = os.path.join(OUT, f"{n}{tag}_input.png"); inp.save(inp_p)
        if dry:
            print(n, "dry run: would call NB3 and save", os.path.join(OUT, f"{n}{tag}_nb3.png")); continue
        raw = nb3(n, inp_p, prompt)
        if raw is None: print(n, "no image returned"); continue
        open(os.path.join(OUT, f"{n}{tag}_nb3.png"), "wb").write(raw)
        new = Image.open(os.path.join(OUT, f"{n}{tag}_nb3.png")).convert("RGB").resize((S, S), Image.LANCZOS)
        m, hit = kept_mask(n, S)
        kept = Image.composite(old, new, m) if hit else new
        kept.save(os.path.join(OUT, f"{n}{tag}_kept.png"))
        pair = Image.new("RGB", (2 * S + 20, S), (255, 255, 255)); pair.paste(old, (0, 0)); pair.paste(kept, (S + 20, 0))
        pair.resize((pair.width // 2, pair.height // 2), Image.LANCZOS).save(os.path.join(OUT, f"{n}{tag}_before_after.jpg"), quality=90)
        print(n, "saved; kept landmarks:", hit, flush=True)

if __name__ == "__main__":
    main()
