# LinkedIn post (draft)

Attach: `img/03-dom-render-vs-painted.jpg` (or `img/01-painted-overview.jpg`).

---

Hi! I recently made a 3D isometric map of Utrecht, and a few people asked me how to build one. So here's a short guide.

Quick note up front: a few new models came out, like Astra 6.3 and Nano Banana 3, and they make this whole thing so much easier. I've taken them into account here. Sadly, I did most of my map without them: they only showed up at the very end, and the moment I could use them, the project suddenly flew.

So, if you want to make one like mine, here's what to do.

First, take your smartest model and ask it to study my project: https://github.com/dumdimdumdim/utrecht-isometric
Then make it your coordinator. Ask it to put together a work plan and assign subagents. From there it'll walk you through it step by step.

If you're doing a map of the Netherlands, everything is already in there: links to 3DBAG (all the buildings in 3D, roofs included), PDOK BGT from the Kadaster (water, streets, bridges, greenery), AHN heights, the city's tree register and OpenStreetMap.

If you're somewhere else, ask it to send an agent to find data sources. You could just go with OpenStreetMap, of course, but it usually has no heights for buildings, trees or terrain. A few places worth checking: Overture Maps and Microsoft's building footprints (with heights in many regions), open LoD2 building models from the German states, swissBUILDINGS3D, national LiDAR like USGS 3DEP in the US or the Environment Agency's in England, and Copernicus DEM for terrain pretty much anywhere.

Next, you need a 3D map. That's what Nano Banana will hook its painting onto. And pick the drawing style you want to transfer.

My advice: on your first try, make the map flat. Don't bother with height differences. In my case, adding them cost me almost 3 weeks of whipping the model into shape and hunting down bugs. The upside? Now I have a multi-level Utrecht, and I can put boats, pedestrians, horses and cafes on the lower terrace or the upper one, wherever I like.

Base map's ready. Pick your angle, and the model will cut it into tiles (2048×2048 px, overlapping by ~256 px), send them to Nano Banana 3 through the API and get painted tiles back.

I'd recommend putting them together into one picture in a graphics editor. If it's a big city, you'll have to split it into a few pieces so the file actually opens. Then fix the questionable spots one by one. For references, use photos, panoramas, satellite images. The 3D view in Google Maps helped me a ton. And sometimes you just have to go out and take the photo yourself.

Once the picture is done, give it a proper name and hand it back to the model. It cuts it into pieces, ties them to the map and publishes.

And you're awesome.

Here's my map: https://dumdimdumdim.github.io/utrecht-isometric/painted.html

#Utrecht #OpenData #GenerativeAI #Maps #Isometric
