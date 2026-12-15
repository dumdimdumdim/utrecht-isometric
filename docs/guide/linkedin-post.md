# LinkedIn post (draft)

Attach: `img/03-dom-render-vs-painted.jpg` (or `img/01-painted-overview.jpg`).

---

Hi! I recently made a 3D isometric map of Utrecht, and a few people asked me how to build one. So here is a short guide.

One note up front: several new models have come out, such as Astra 6.3 and Nano Banana 3, and they make this work much easier. I've taken them into account in the guide. Sadly, I did most of mine without them: they only came out at the very end of the project, and once I could use them, things sped up dramatically.

If you want to make one like mine for your city, here is how.

1. Take your smartest model and ask it to study my project: https://github.com/dumdimdumdim/utrecht-isometric
Then make it the coordinator: ask it to draw up a work plan and assign subagents. From there it will walk you through the steps.

2. Get the data. If your map is in the Netherlands, the repo already links everything you need:
• 3DBAG: every building in 3D, with roof shapes
• PDOK BGT (Kadaster): water, streets, bridges, greenery
• AHN: ground and object heights
• Municipal tree registers (Utrecht's Bomenkaart)
• OpenStreetMap for names and details

Anywhere else, ask the coordinator to send an agent to find data sources. OpenStreetMap alone is a start, but it usually has no building or tree heights. Places to look:
• Overture Maps and Microsoft's global building footprints (heights in many regions)
• Open LoD2 building models from German states, swissBUILDINGS3D in Switzerland
• National LiDAR: USGS 3DEP in the US, the Environment Agency survey in England
• Copernicus DEM for terrain almost anywhere

3. Build a 3D base map. Nano Banana will anchor its painting to it, so the geometry stays true and the tiles line up. Pick a drawing style to transfer.
My advice: make the first attempt flat, ignore the height differences. Adding the two-level canal quays cost me almost three weeks of cleaning up the model and catching bugs. The upside: I now have a multi-level Utrecht where I can place boats, pedestrians, horses and cafes on the lower terrace or the upper one.

4. Paint. Choose your camera angle, and the model prepares the tiles (2048×2048 px with ~256 px overlap) and sends them to Nano Banana 3 through the API. You get painted tiles back.

5. Polish by hand. Put the tiles together into one image in a graphics editor (for a big city, split it into a few files so they still open) and fix the doubtful spots. For references use photos, panoramas, satellite images. The 3D view in Google Maps helped me a lot. Sometimes you just go out and take a photo.

6. Publish. Name the finished image properly and hand it back to the model: it slices it into tiles, ties them to the map and publishes.

And you're brilliant.

Live map: https://dumdimdumdim.github.io/utrecht-isometric/painted.html

#Utrecht #OpenData #GenerativeAI #Maps #Isometric
