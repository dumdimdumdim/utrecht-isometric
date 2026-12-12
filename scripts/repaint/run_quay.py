#!/usr/bin/env python3
"""NB3 for the 5 owner-marked Singel quays (6 windows): repaint the masked strip as a green grass slope.
Usage (repo root, GEMINI_API_KEY in env): python3 scripts/repaint/run_quay.py MAX_CALLS all|q01_... ; skips existing."""
import base64, glob, json, os, sys, urllib.request
Q = "/Users/Kos/projects/utrecht isometric map/utrecht-isometric/_work/nb/west-outline/nb3_v2/quay"
NB = "/Users/Kos/projects/utrecht isometric map/nanobanana-test"; MODEL = "gemini-nano-banana-3"
key = os.environ.get("GEMINI_API_KEY") or sys.exit("GEMINI_API_KEY is not set in this terminal")
cap = int(sys.argv[1]); names = sys.argv[2:]
if names == ["all"]: names = [w["name"] for w in json.load(open(Q + "/index.json"))]
os.makedirs(Q + "/out", exist_ok=True)
prompt = open(Q + "/PROMPT_quay.txt", encoding="utf-8").read()
b64 = lambda p: base64.b64encode(open(p, "rb").read()).decode()
img = lambda p: {"inline_data": {"mime_type": "image/png", "data": b64(p)}}
calls = 0
for n in names:
    out = f"{Q}/out/{n}.png"
    if os.path.exists(out): continue
    if calls >= cap: print("cap reached, stop before", n); break
    parts = [img(f"{Q}/big/{n}_render.png"), img(f"{Q}/big/{n}_mask.png"), img(os.path.join(NB, "3_style_reference.png"))]
    body = {"contents": [{"parts": [{"text": prompt}] + parts}], "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"imageSize": "2K"}}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    calls += 1
    try:
        with urllib.request.urlopen(req, timeout=600) as r: resp = json.load(r)
    except Exception as e:
        print("API error", n, str(e)[:200]); continue
    saved = False
    for c in resp.get("candidates", []):
        for part in c.get("content", {}).get("parts", []):
            d = part.get("inlineData") or part.get("inline_data")
            if d and not saved: open(out, "wb").write(base64.b64decode(d["data"])); saved = True
    print("saved" if saved else "no image for", n, flush=True)
print(f"requests this run: {calls} (~${calls*0.05:.2f})")
