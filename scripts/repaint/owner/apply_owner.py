"""Paste the owner's Gemini edits of the 4 landmark crops into the PREVIEW composite (preview_gemini/).
Each owner image is 1024 px (registered at 0 px shift), upscaled to 2048 and pasted at its crop box with a
feathered border (FEATHER px); the crop interior replaces the painted map there. Writes preview_gemini/centre_full.png."""
import json, os
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__)); NB = os.path.dirname(HERE)
PREV = os.path.join(NB, "preview_gemini")
FEATHER = 150
crops = json.load(open(os.path.join(HERE, "crops.json")))
wins = json.load(open(os.path.join(NB, "windows.json")))["windows"]
X0 = min(w["x0"] for w in wins); Y0 = min(w["y0"] for w in wins)
S = 2048
d = np.arange(S, dtype=np.float32)
edge = np.minimum(np.minimum(d[:, None], S - 1 - d[:, None]), np.minimum(d[None, :], S - 1 - d[None, :]))
alpha = (np.clip((edge + 0.5) / FEATHER, 0, 1) * 255).astype(np.uint8)
mask = Image.fromarray(alpha, "L")
full = Image.open(os.path.join(PREV, "centre_full.png")).convert("RGB")
for name in crops:
    x0, y0 = crops[name]["box_l5"][0], crops[name]["box_l5"][1]
    src = Image.open(os.path.join(HERE, "owner_edit", f"{name}_edit.jpg")).convert("RGB").resize((S, S), Image.LANCZOS)
    full.paste(src, (x0 - X0, y0 - Y0), mask)
    print(name, "pasted at canvas", x0 - X0, y0 - Y0, flush=True)
full.save(os.path.join(PREV, "centre_full.png"))
print("saved preview centre", full.size)
