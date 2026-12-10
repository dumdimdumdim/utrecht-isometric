"""Boat sprites at fixed screen headings for the painted map (Nano Banana 3).

Each request sends three images:
  1. a grey GUIDE model of the hull, drawn with the map's own camera (public/tiles_painted/manifest.json)
     at the wanted heading, so the pose and foreshortening are exact;
  2. the approved sprite of this boat (public/sprites/boats/<kind>.png), so every angle is the same boat;
  3. the style reference of the painted map.
Gemini repaints the guide as that boat on flat green; the green is keyed out.

Heading a (degrees) is measured on the ground: 0 = bow to screen right, +90 = bow away from the viewer
(up the screen), -90 = bow towards the viewer. Only -90..90 is drawn: the viewer mirrors these for the
left half (a mirrored boat at a is the boat at 180-a).

Usage:
  python3 scripts/make_boat_angles.py --guides KIND A1 A2 ...      (guides only, no API, free)
  python3 scripts/make_boat_angles.py MAX_CALLS KIND A1 A2 ...      (paid: ~$0.05 per image)
Reads GEMINI_API_KEY from the environment (never printed). Skips angles already done.
Out: public/sprites/boats/<kind>/a<A>.png ; raw + guides in _work/boats_angles/<kind>/ ; log there."""
import base64, json, math, os, sys, urllib.request
import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NB = os.path.join(os.path.dirname(ROOT), "nanobanana-test")
MODEL = "gemini-nano-banana-3"
# hull: length, beam, freeboard, cabin (start, end as fraction of length from stern, height, width fraction)
HULLS = {
    "motorboat": dict(L=8.0, B=2.4, F=0.7, cab=(0.12, 0.85, 1.6, 0.85),
                      what="the white Dutch canal tour boat with the dark green roof and seated passengers"),
    "barge": dict(L=7.0, B=2.3, F=0.9, cab=(0.05, 0.25, 1.5, 0.7),
                  what="the brown Dutch barge (tjalk) with the stack of crates"),
    "rowboat": dict(L=3.6, B=1.3, F=0.45, cab=None,
                    what="the small wooden rowing boat with one person rowing"),
}

args = sys.argv[1:]
guides_only = args[0] == "--guides"
cap = 0 if guides_only else int(args[0])
kind = args[1]
angles = [int(a) for a in args[2:]]
H = HULLS[kind]
OUT = os.path.join(ROOT, "public", "sprites", "boats", kind)
WORK = os.path.join(ROOT, "_work", "boats_angles", kind)
os.makedirs(OUT, exist_ok=True); os.makedirs(WORK, exist_ok=True)

f = json.load(open(os.path.join(ROOT, "public", "tiles_painted", "manifest.json")))["frame"]
R, U, D = np.array(f["right"]), np.array(f["up"]), np.array(f["d"])
into = -np.array([D[0], 0, D[2]]); into /= np.linalg.norm(into)      # ground direction away from the viewer
Rg = np.array([R[0], 0, R[2]]); Rg /= np.linalg.norm(Rg)


def guide(a_deg, size=1024):
    a = math.radians(a_deg)
    fwd = math.cos(a) * Rg + math.sin(a) * into
    side = np.array([-fwd[2], 0, fwd[0]])
    up = np.array([0, 1.0, 0])
    L, B = H["L"], H["B"]

    def outline(y, shrink=1.0):   # pointed bow, rounded stern, at height y
        pts = []
        for i in range(24):
            t = i / 23
            x = -L / 2 + t * L
            w = B / 2 * shrink * (math.sqrt(max(0, 1 - ((t - 0.35) / 0.65) ** 2)) if t > 0.35 else (0.8 + 0.2 * t / 0.35))
            pts.append((x, w))
        pts += [(x, -w) for x, w in reversed(pts)]
        return [fwd * x + side * w + up * y for x, w in pts]

    def box(x0, x1, y0, y1, wf):
        c = []
        for x in (x0, x1):
            for s in (-1, 1):
                for y in (y0, y1):
                    c.append(fwd * x + side * s * B / 2 * wf + up * y)
        return c

    proj = lambda P: (float(np.dot(P, R)), float(-np.dot(P, U)))
    parts = [("hull", outline(0, 0.92), outline(H["F"]))]
    allp = parts[0][1] + parts[0][2]
    if H["cab"]:
        c0, c1, ch, cw = H["cab"]
        cb = box(-L / 2 + c0 * L, -L / 2 + c1 * L, H["F"], ch, cw)
        allp += cb
    xs, ys = zip(*[proj(p) for p in allp])
    sc = 0.8 * size / max(max(xs) - min(xs), max(ys) - min(ys))
    ox, oy = size / 2 - sc * (max(xs) + min(xs)) / 2, size / 2 - sc * (max(ys) + min(ys)) / 2
    P = lambda p: (ox + sc * proj(p)[0], oy + sc * proj(p)[1])
    im = Image.new("RGB", (size, size), (0, 255, 0))
    dr = ImageDraw.Draw(im)
    bot, top = parts[0][1], parts[0][2]
    for i in range(len(top)):   # hull sides as quads
        j = (i + 1) % len(top)
        dr.polygon([P(bot[i]), P(bot[j]), P(top[j]), P(top[i])], fill=(110, 110, 115))
    dr.polygon([P(p) for p in top], fill=(175, 175, 180), outline=(40, 40, 40))
    if H["cab"]:
        faces = [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (1, 3, 7, 5), (0, 2, 6, 4)]
        view = -D
        cen = np.mean(cb, axis=0)
        for fc in faces:
            q = [cb[k] for k in fc]
            n = np.cross(q[1] - q[0], q[2] - q[0]); fcen = np.mean(q, axis=0)
            if np.dot(n, fcen - cen) < 0: n = -n
            if np.dot(n, D) <= 0: continue      # back face (d points towards the camera)
            shade = 210 if abs(n[1]) > 0.5 * np.linalg.norm(n) else 140
            dr.polygon([P(p) for p in q], fill=(shade, shade, shade + 5), outline=(40, 40, 40))
    # bow marker
    bow = fwd * (L / 2) + up * H["F"]
    bx, by = P(bow); dr.ellipse([bx - 9, by - 9, bx + 9, by + 9], fill=(220, 40, 40))
    return im


PROMPT = ("Image 1 is a plain grey 3D guide model of a boat on a flat green background; the red dot marks the bow. "
          "Image 2 shows the boat to draw: {what}. Image 3 is the style reference. "
          "Repaint the guide as exactly the boat of image 2 (same boat, same colours, same details), keeping EXACTLY "
          "the guide's position, orientation, outline, proportions and viewing angle; the bow is where the red dot is. "
          "Match the hand-painted style of image 3: soft muted gouache colours, visible brush texture, thin dark ink edges. "
          "No red dot. Background must stay a single flat pure green (#00FF00) with no shadow, no water, no text.")


def key_out_green(path_raw, path_png):
    a = np.asarray(Image.open(path_raw).convert("RGBA")).astype(np.int32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    dist = np.sqrt(r ** 2 + (g - 255) ** 2 + b ** 2)
    alpha = np.clip((dist - 60) / 60 * 255, 0, 255)
    dom = (g > r + 40) & (g > b + 40)
    alpha = np.where(dom & (dist < 140), np.minimum(alpha, 40), alpha)
    a[..., 3] = alpha
    im = Image.fromarray(a.astype(np.uint8), "RGBA")
    bb = im.getbbox()
    (im.crop(bb) if bb else im).save(path_png)


b64 = lambda p: base64.b64encode(open(p, "rb").read()).decode()
log_path = os.path.join(WORK, "log.json")
log = json.load(open(log_path)) if os.path.exists(log_path) else {"req": 0}
key = None if guides_only else (os.environ.get("GEMINI_API_KEY") or sys.exit("GEMINI_API_KEY is not set in this terminal"))
calls = 0
for a in angles:
    gp = os.path.join(WORK, f"guide_a{a}.png")
    guide(a).save(gp)
    if guides_only:
        print("guide", gp); continue
    png = os.path.join(OUT, f"a{a}.png")
    if os.path.exists(png): continue
    if calls >= cap: print("cap reached, stop before", a); break
    body = {"contents": [{"parts": [{"text": PROMPT.format(what=H["what"])},
            {"inline_data": {"mime_type": "image/png", "data": b64(gp)}},
            {"inline_data": {"mime_type": "image/png", "data": b64(os.path.join(ROOT, "public", "sprites", "boats", kind + ".png"))}},
            {"inline_data": {"mime_type": "image/png", "data": b64(os.path.join(NB, "3_style_reference.png"))}}]}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"imageSize": "1K"}}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    calls += 1; log["req"] = log.get("req", 0) + 1
    try:
        with urllib.request.urlopen(req, timeout=600) as r: resp = json.load(r)
    except Exception as e:
        print("API error", a, str(e)[:200]); json.dump(log, open(log_path, "w"), indent=1); continue
    raw = os.path.join(WORK, f"a{a}_raw.png"); saved = False
    for cand in resp.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            d = part.get("inlineData") or part.get("inline_data")
            if d and not saved:
                open(raw, "wb").write(base64.b64decode(d["data"])); key_out_green(raw, png); saved = True
    print(("saved " + png) if saved else ("no image for a" + str(a)))
    json.dump(log, open(log_path, "w"), indent=1)

# contact sheet: guide above sprite for every requested angle
cells = []
for a in angles:
    g = Image.open(os.path.join(WORK, f"guide_a{a}.png")).convert("RGB").resize((256, 256))
    c = Image.new("RGB", (256, 512), (246, 243, 234)); c.paste(g, (0, 0))
    sp = os.path.join(OUT, f"a{a}.png")
    if os.path.exists(sp):
        s = Image.open(sp).convert("RGBA"); s.thumbnail((240, 240)); c.paste(s, (8 + (240 - s.width) // 2, 264 + (240 - s.height) // 2), s)
    ImageDraw.Draw(c).text((6, 4), f"a={a}", fill=(200, 0, 0))
    cells.append(c)
sheet = Image.new("RGB", (256 * len(cells), 512), "white")
for i, c in enumerate(cells): sheet.paste(c, (256 * i, 0))
sp = os.path.join(WORK, "sheet.png"); sheet.save(sp)
print(f"sheet {sp}; requests this run: {calls} (~${calls * 0.05:.2f})")
