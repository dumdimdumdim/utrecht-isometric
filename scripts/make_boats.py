"""Boat sprites for the painted map (Nano Banana 3). Sample run = 4 requests max.
Usage: python3 make_boats.py MAX_CALLS [KIND ...]   (KIND in: rowboat motorboat sailboat barge; default all four)
Reads GEMINI_API_KEY from the environment (never printed). Skips sprites already in out/.
Each sprite is drawn on flat pure green, then keyed to transparent PNG with a tight crop.
Writes out/<kind>.png (transparent) and out/<kind>_raw.png (as returned). Log: out/log.json."""
import base64, json, os, sys, urllib.request
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
NB = "/Users/Kos/projects/utrecht isometric map/nanobanana-test"
MODEL = "gemini-nano-banana-3"
OUT = os.path.join(HERE, "out")

cap = int(sys.argv[1]) if len(sys.argv) > 1 else 4
kinds = sys.argv[2:] or ["rowboat", "motorboat", "sailboat", "barge"]
key = os.environ.get("GEMINI_API_KEY") or sys.exit("GEMINI_API_KEY is not set in this terminal")

PROMPTS = {
    "rowboat": "a small wooden rowing boat with one person rowing, seen from a high three-quarter isometric angle",
    "motorboat": "a small white Dutch canal tour boat with a dark green roof and a few seated passengers, seen from a high three-quarter isometric angle",
    "sailboat": "a small sailing boat with a white sail, seen from a high three-quarter isometric angle",
    "barge": "a flat Dutch barge (tjalk) with a brown hull and a stack of crates, seen from a high three-quarter isometric angle",
}
BASE = ("Draw ONLY one object, matching the hand-painted style of the attached style reference image: "
        "soft muted gouache colours, visible brush texture, thin dark ink edges, no photorealism. "
        "The object is {what}. It is small and clearly readable at about 40 pixels long. "
        "Background must be a single flat pure green colour (#00FF00) with no shadow, no ground, no water, no text, no border.")

style = base64.b64encode(open(os.path.join(NB, "3_style_reference.png"), "rb").read()).decode()
log_path = os.path.join(OUT, "log.json")
os.makedirs(OUT, exist_ok=True)
log = json.load(open(log_path)) if os.path.exists(log_path) else {"req": 0}


def key_out_green(path_raw, path_png):
    im = Image.open(path_raw).convert("RGBA")
    a = np.asarray(im).astype(np.int32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # distance from pure green; greenish-dominant pixels become transparent
    dist = np.sqrt((r - 0) ** 2 + (g - 255) ** 2 + (b - 0) ** 2)
    alpha = np.clip((dist - 60) / 60 * 255, 0, 255).astype(np.uint8)
    dom = (g > r + 40) & (g > b + 40)
    alpha = np.where(dom & (dist < 140), np.minimum(alpha, 40), alpha)
    a[..., 3] = alpha
    im2 = Image.fromarray(a.astype(np.uint8), "RGBA")
    bbox = im2.getbbox()
    if bbox:
        im2 = im2.crop(bbox)
    im2.save(path_png)


calls = 0
for kind in kinds:
    raw = os.path.join(OUT, f"{kind}_raw.png")
    png = os.path.join(OUT, f"{kind}.png")
    if os.path.exists(png):
        continue
    if calls >= cap:
        print("cap reached, stop before", kind)
        break
    prompt = BASE.format(what=PROMPTS[kind])
    body = {"contents": [{"parts": [{"text": prompt},
            {"inline_data": {"mime_type": "image/png", "data": style}}]}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"imageSize": "1K"}}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    calls += 1
    log["req"] = log.get("req", 0) + 1
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            resp = json.load(r)
    except Exception as e:
        print("API error", kind, str(e)[:200])
        json.dump(log, open(log_path, "w"), indent=1)
        continue
    saved = False
    for cand in resp.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            d = part.get("inlineData") or part.get("inline_data")
            if d and not saved:
                open(raw, "wb").write(base64.b64decode(d["data"]))
                key_out_green(raw, png)
                saved = True
    print(("saved " + png) if saved else ("no image for " + kind))
    json.dump(log, open(log_path, "w"), indent=1)
print(f"requests this run: {calls} (~${calls * 0.05:.2f})")
