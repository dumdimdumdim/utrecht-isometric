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
GARDEN = ("\n\nAdd one small green garden in the courtyard in the upper-middle part of image 1 (about one third from the left, "
          "one fifth from the top): a grass lawn with a zigzag paved path and a few small square paved spots, with a few trees. "
          "Do not add anything else there.")
# Photo buildings from the owner's photos. Window and position from rd_to_l5.py (c00 exact; c23/c27 on the edge of both;
# the glass bridge: exact point from the full plus code, in c33, which the owner hand-edited).
PHOTO = {
 "potter": ("\n\nIn the {pos} part of image 1 is a narrow tower building: a tan-brick facade with two tall vertical glass strips "
            "and a glass lantern tower on top. Paint it that way; keep its position, footprint and height."),
 "louis": ("\n\nIn the {pos} part of image 1, on the canal bank, is the Louis Hartlooper Complex: dark red brick, a tower, "
           "a crenellated parapet along the roof, green awnings at street level. Paint it that way; keep its footprint and height."),
 "bridge": ("\n\nIn the {pos} part of image 1 is a bridge over the water into the shopping mall: it must be glass "
            "(a modern glass-walled bridge), not classical stone. Keep its position and footprint."),
}
EXTRA = {
 "c00": PHOTO["potter"].format(pos="lower-right"),
 "c23": PHOTO["louis"].format(pos="bottom-left, along the bottom edge"),
 "c27": PHOTO["louis"].format(pos="top-left, along the top edge"),
 "c33": PHOTO["bridge"].format(pos="upper-middle"),  # exact: plus code 9F4734R7+F7 = 52.0911875, 5.1131875; c33 is owner hand-edited: decide before the full run
}
KEPT = ["jacobikerk"]  # sample: only landmarks that fall in these windows; the rest of the kept list needs ids first
S = 2048; FEATHER = 4

NOWIN_DIR = os.path.join(OUT, "tiles_nowin")  # L5 colour tiles exported with ?nowin=1 (facade windows off)
PALE_DIR = os.path.join(OUT, "tiles_pale")    # L5 colour tiles exported with ?nowin=pale (pale window hints)
WINDOW_LINE = ("\n\nEvery wall gets rows of tall Dutch windows with frames: no blank facades, "
               "every wall of every building is covered with windows.")  # --windowline: prompt test on the plain input

IDS_DIR = os.path.join(OUT, "ids_nowin")                     # building-ID tiles (export_ring_ids.mjs)
DEPTH_DIR = os.path.join(ROOT, "repaint", "sources", "tiles")  # L5 depth tiles of the current centre

def mosaic(n, folder, pattern, fill):
    """7x7 tiles starting one tile before the window: a context margin of up to 512 px on every side."""
    x0, y0 = WIN[n]["x0"], WIN[n]["y0"]; tx0, ty0 = x0 // 512 - 1, y0 // 512 - 1
    mos = Image.new("RGB", (7 * 512, 7 * 512), fill)
    for j in range(7):
        for i in range(7):
            p = os.path.join(folder, pattern.format(x=tx0 + i, y=ty0 + j))
            if os.path.exists(p): mos.paste(Image.open(p).convert("RGB"), (i * 512, j * 512))
    ox, oy = x0 - tx0 * 512, y0 - ty0 * 512
    return mos, ox, oy

def window_crop(mos, ox, oy, m):
    return mos.crop((ox - m, oy - m, ox + S + m, oy + S + m))

def tint_buildings(img, n, m=0):
    """Each building gets a slightly different shade (+-5 % brightness, from its id), so neighbouring houses read as separate.
    No lines: the outlines made triangle artefacts. Ground and water (id 0) stay as they are."""
    mos, ox, oy = mosaic(n, IDS_DIR, "L5_{x}_{y}_id.png", (0, 0, 0))
    ids = np.asarray(window_crop(mos, ox, oy, m)).astype(np.int64)
    idv = ids[..., 0] + 256 * ids[..., 1] + 65536 * ids[..., 2]
    uniq = np.unique(idv); lut = {}
    rng = np.random.default_rng(12345)
    for u in uniq:
        lut[int(u)] = rng.uniform(0.95, 1.05) if u > 0 else 1.0  # one brightness factor per building: keeps the hue
    fac = np.ones(idv.shape, np.float32)
    for u, f in lut.items():
        if u > 0: fac[idv == u] = f
    fac = fac[..., None]
    a = np.asarray(img).astype(np.float32) * fac
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))

def nowin_window(n, m=0):
    """Window built from the no-window L5 tiles: plain facades, exactly the outskirts input type, each building tinted."""
    mos, ox, oy = mosaic(n, NOWIN_DIR, "L5_{x}_{y}_color.webp", (240, 236, 226))
    img = window_crop(mos, ox, oy, m)
    if not os.path.isdir(IDS_DIR): sys.exit("no ID tiles: run export_ring_ids.mjs first")
    return tint_buildings(img, n, m)

def input_path(n, kind, m=0):
    """painted = current painting (old black window blobs get copied); clean = flat model render with windows;
    nowin = model colour tiles with the facade windows turned off (what the outskirts used)."""
    if kind == "nowin":
        p = os.path.join(OUT, f"{n}_nowin_window.png"); os.makedirs(OUT, exist_ok=True)
        nowin_window(n, m).save(p); return p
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
    if "--pale" in sys.argv:
        global NOWIN_DIR
        NOWIN_DIR = PALE_DIR
    m = int(next((a.split("=")[1] for a in sys.argv if a.startswith("--margin=")), 0))
    tag = ("" if kind == "painted" else "_" + kind) + ("_pale" if "--pale" in sys.argv else "") + ("_wl" if "--windowline" in sys.argv else "") + (f"_m{m}" if m else "")
    names = args or ["c08", "c14", "c31"]
    os.makedirs(OUT, exist_ok=True)
    D = os.path.join(OUT, "dry") if dry else OUT   # dry run writes here only; a real run never touches the dry folder
    os.makedirs(D, exist_ok=True)
    force = "--force" in sys.argv
    for n in names:
        if not dry and not force and os.path.exists(os.path.join(OUT, f"{n}{tag}_kept.png")):
            print(n, "already done, skipped (use --force to redo)", flush=True); continue
        old = Image.open(window_path(n)).convert("RGB").resize((S, S), Image.LANCZOS)
        old_p = os.path.join(D, f"{n}_old.png"); old.save(old_p)
        inp = Image.open(input_path(n, kind, m)).convert("RGB")
        inp_p = os.path.join(D, f"{n}{tag}_input.png"); inp.save(inp_p)
        extra = (GARDEN if n == "c24" else "") + EXTRA.get(n, "")  # garden in the courtyard (c24); photo buildings per window
        if dry:
            raw = open(inp_p, "rb").read()   # stand-in for NB3: the same code path runs (resize, crop, kept mask, before/after)
        else:
            raw = nb3(n, inp_p, prompt + extra + (WINDOW_LINE if "--windowline" in sys.argv else ""))  # input may be larger than S (margin): output is scaled back
        if raw is None: print(n, "no image returned"); continue
        open(os.path.join(D, f"{n}{tag}_nb3.png"), "wb").write(raw)
        full = Image.open(os.path.join(D, f"{n}{tag}_nb3.png")).convert("RGB").resize(inp.size, Image.LANCZOS)
        new = full.crop((m, m, m + S, m + S)) if m else full
        km, hit = kept_mask(n, S)
        kept = Image.composite(old, new, km) if hit else new
        kept.save(os.path.join(D, f"{n}{tag}_kept.png"))
        pair = Image.new("RGB", (2 * S + 20, S), (255, 255, 255)); pair.paste(old, (0, 0)); pair.paste(kept, (S + 20, 0))
        pair.resize((pair.width // 2, pair.height // 2), Image.LANCZOS).save(os.path.join(D, f"{n}{tag}_before_after.jpg"), quality=90)
        print(n, "dry" if dry else "saved", "; kept landmarks:", hit, flush=True)

if __name__ == "__main__":
    main()
