# LinkedIn post (draft)

Attach: `img/03-dom-render-vs-painted.jpg` (or `img/01-painted-overview.jpg`).

---

I made a hand-painted-looking isometric map of Utrecht's historic centre. Alone, in my spare time.

A few years ago this would have needed a GIS specialist, a 3D artist, an illustrator and a front-end developer. This time it needed:

🗺️ Open data: 3DBAG buildings, PDOK topography, AHN heights, OpenStreetMap, the city's tree register.
🤖 Smart models: Claude to coordinate and fix code, DeepSeek for long runs, Nano Banana 3 to paint the tiles (about $2–3 for the final painting).
🎨 Visualization tools: three.js for the model, Pixelmator Pro for the hand finish, GitHub Pages to publish.

If I started again today, this is the workflow I would follow:

1️⃣ Fix the format first. One isometric camera, 2048 px tiles with overlap, one coordinate system. Changing it later means repainting everything.
2️⃣ Data through one script. Every manual fix becomes a small patch script, so a rebuild never loses it.
3️⃣ Finish the grey 3D model before painting. A wrong bridge found after painting costs you twice: fix the model, then repaint.
4️⃣ Paint one or two tiles, look, then run the whole map. Skipping this cost me $12.7 on a repaint I threw away.
5️⃣ One loop for hand edits: cut a piece of the map, fix it in Nano Banana with reference photos, paste it back, let a script slice and publish only what changed.
6️⃣ Publish from main, tag every release, check that old fixes survived before each push.
7️⃣ Treat AI like a team: one conversation per task, a cheap model for routine work, a strong one for review, scripts instead of reading huge files.

With the new models this path got many times easier. The databases are there, the smart models are there, the visualization tools are there. Go for it, people!

Live map: https://dumdimdumdim.github.io/utrecht-isometric/painted.html
The full guide with pictures: https://github.com/dumdimdumdim/utrecht-isometric

Next: the same streets around 1550–1570, from an old map.

#Utrecht #OpenData #GenerativeAI #Maps #Isometric
