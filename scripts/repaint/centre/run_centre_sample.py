#!/usr/bin/env python3
"""Centre re-render, SAMPLE run: NB3 re-paints 3 centre windows (default c08 c14 c31) from the current painting,
then the owner's kept landmark polygons are pasted back from the old painting (feathered).
Saves every version to _work/centre_sample/ (not committed):
  <name>_old.png (current painting), <name>_nb3.png (new render, raw), <name>_kept.png (new render + kept landmarks),
  <name>_before_after.jpg (side by side).
Usage (repo root; GEMINI_API_KEY in env, never printed):
  python3 scripts/repaint/centre/run_centre_sample.py [c08 c14 c31]
  python3 scripts/repaint/centre/run_centre_sample.py --dry-run     (no API calls)
Costs about $0.05 per window (estimate of the outskirts script; check the billing page)."""
import base64, json, os, sys, urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
Image.MAX_IMAGE_PIXELS = None
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
NB = "/Users/Kos/projects/utrecht isometric map/nanobanana-test"
MODEL = "gemini-nano-banana-3"
OUT = os.path.join(ROOT, "_work", "centre_sample")
PROMPT = open(os.path.join(ROOT, "scripts", "repaint", "centre", "PROMPT_centre.txt"), encoding="utf-8").read()
WIN = {x["name"]: x for x in json.load(open(os.path.join(ROOT, "repaint", "sources", "windows.json")))["windows"]}
MASKS = json.load(open(os.path.join(ROOT, "_work", "nb", "landmarks", "masks.json")))  # L5 px polygons
KEPT = ["jacobikerk"]  # sample: only landmarks that fall in these windows; the rest of the kept list needs ids first
S = 2048; FEATHER = 4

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

def nb3(n, old_path):
    key = os.environ.get("GEMINI_API_KEY") or sys.exit("GEMINI_API_KEY is not set in this terminal")
    b64 = lambda p: base64.b64encode(open(p, "rb").read()).decode()
    img = lambda p: {"inline_data": {"mime_type": "image/png", "data": b64(p)}}
    body = {"contents": [{"parts": [{"text": PROMPT}, img(old_path), img(os.path.join(NB, "3_style_reference.png"))]}],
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
    names = args or ["c08", "c14", "c31"]
    os.makedirs(OUT, exist_ok=True)
    for n in names:
        old = Image.open(window_path(n)).convert("RGB").resize((S, S), Image.LANCZOS)
        old_p = os.path.join(OUT, f"{n}_old.png"); old.save(old_p)
        if dry:
            print(n, "dry run: would call NB3 and save", os.path.join(OUT, f"{n}_nb3.png")); continue
        raw = nb3(n, old_p)
        if raw is None: print(n, "no image returned"); continue
        open(os.path.join(OUT, f"{n}_nb3.png"), "wb").write(raw)
        new = Image.open(os.path.join(OUT, f"{n}_nb3.png")).convert("RGB").resize((S, S), Image.LANCZOS)
        m, hit = kept_mask(n, S)
        kept = Image.composite(old, new, m) if hit else new
        kept.save(os.path.join(OUT, f"{n}_kept.png"))
        pair = Image.new("RGB", (2 * S + 20, S), (255, 255, 255)); pair.paste(old, (0, 0)); pair.paste(kept, (S + 20, 0))
        pair.resize((pair.width // 2, pair.height // 2), Image.LANCZOS).save(os.path.join(OUT, f"{n}_before_after.jpg"), quality=90)
        print(n, "saved; kept landmarks:", hit, flush=True)

if __name__ == "__main__":
    main()
