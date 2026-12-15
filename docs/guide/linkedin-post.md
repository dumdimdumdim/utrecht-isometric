# LinkedIn post (draft)

Attach: `img/03-dom-render-vs-painted.jpg` (or `img/01-painted-overview.jpg`).

---

I made a hand-painted-looking isometric map of Utrecht's historic centre. Alone, in my spare time. With the new models this path got many times easier: the open data is there, the smart models are there, the visualization tools are there.

Here is how you can do the same for your city:

1. Assign one model as the coordinator. I used Claude Opus. It plans the work, writes the scripts and hands routine jobs to cheaper models.

2. Have it send a cheaper model (DeepSeek did this for me) to build a 3D map from open data: buildings, water, streets, trees. Here's what I ended up with: https://dumdimdumdim.github.io/utrecht-isometric/
You need this to get an isometric view of the city and pick your camera angle.

3. Ask the model to slice the view into 2048×2048 px tiles, give it a style reference, and take screenshots of the same places in Google Maps 3D view.

4. Send all of it to Nano Banana 3. It is amazing at isometric images: it matches the real buildings from the screenshots to the 3D buildings on the map and brings them to life. If you redraw straight from the screenshots, you get perspective distortion and the tile edges don't line up, so the 3D map is what holds everything together. Important: the tiles need to overlap by ~256 px so the edges stitch together.

All of this can be automated now, instead of done by hand like I had to :)

That's basically it. Your coordinator model will walk you through the rest.

I also made a single PNG of the whole city and made spot fixes on it. Not everything is visible on Google Maps, so sometimes you have to go out and photograph things yourself.

Overall, with this workflow you can already get a really good result. Go for it!

Live map: https://dumdimdumdim.github.io/utrecht-isometric/painted.html
Full guide with pictures: https://github.com/dumdimdumdim/utrecht-isometric

#Utrecht #OpenData #GenerativeAI #Maps #Isometric
