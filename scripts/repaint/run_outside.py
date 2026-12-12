#!/usr/bin/env python3
"""NB3 re-render of everything outside the Singel, window by window (each window sees the finished neighbours).
Usage (repo root, GEMINI_API_KEY in env, never printed):
  python3 scripts/repaint/run_outside.py MAX_CALLS sample|all|o_tx24_ty15 ...
Skips windows already in _work/nb/west-outline/outside/out/."""
import base64, json, os, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outside_lib as L
NB = "/Users/Kos/projects/utrecht isometric map/nanobanana-test"; MODEL = "gemini-nano-banana-3"
key = os.environ.get("GEMINI_API_KEY") or sys.exit("GEMINI_API_KEY is not set in this terminal")
cap = int(sys.argv[1]); args = sys.argv[2:]
order = json.load(open(os.path.join(L.O, "order.json")))
names = order["sample"] if args == ["sample"] else order["all"] if args == ["all"] else args
os.makedirs(os.path.join(L.O, "out"), exist_ok=True); os.makedirs(os.path.join(L.O, "in"), exist_ok=True)
prompt = open(os.path.join(L.O, "PROMPT_outside.txt"), encoding="utf-8").read()
ink = open(os.path.join(L.O, "PROMPT_inktpot.txt"), encoding="utf-8").read()
b64 = lambda p: base64.b64encode(open(p, "rb").read()).decode()
img = lambda p: {"inline_data": {"mime_type": "image/png", "data": b64(p)}}
byname = {v: list(k) for k, v in L.NAME.items()}; calls = 0
for n in names:
    w = byname[n]
    if os.path.exists(L.out_path(w)): continue
    if calls >= cap: print("cap reached, stop before", n); break
    ip = os.path.join(L.O, "in", n + ".png"); L.render_input(w).save(ip)
    parts = [img(ip), img(os.path.join(NB, "3_style_reference.png"))]; p = prompt
    if w[0] <= 26 and w[0] + 4 > 24 and w[1] <= 18 and w[1] + 4 > 16:
        p += "\n\n" + ink; parts += [img(os.path.join(L.W, "nb3_v2/inktpot/ref4.png")), img(os.path.join(L.W, "nb3_v2/inktpot/ref1.png"))]
    body = {"contents": [{"parts": [{"text": p}] + parts}], "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"imageSize": "2K"}}}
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
            if d and not saved: open(L.out_path(w), "wb").write(base64.b64decode(d["data"])); saved = True
    print("saved" if saved else "no image for", n, flush=True)
print(f"requests this run: {calls} (~${calls*0.05:.2f})")
