// T1 export bootstrap: builds the SAME scene as main.js (scene rig, buildings,
// water, pilot, trees, outline) but without UI, without life (people/boats) and
// without any animation. All 64 cells are loaded before the first render.
// Renders the tile pyramid deterministically: one camera (projection.js), one
// shadow map per level, zoom-dependent parameters frozen per level.
// Driven by scripts/export_tiles.mjs through window.__EXPORT.
import * as THREE from 'three';
import { createStreetMaterial } from '../paving.js';
import { loadManifest, loadPilot, loadTrees, loadBuildingsMeta, loadSurfaces } from '../loader.js';
import { createRenderer, createLights } from '../scene.js';
import { createOutlinePass } from '../outline.js';
import { createWater } from '../water.js';
import { createTrees } from '../trees.js';
import { makeContactTexture } from '../crown.js';
import { createPilot } from '../pilot.js';
import { BuildingLayer } from '../buildings.js';
import {
  computeFrame, cityBoxFromManifest, detailBoxFromPilot, buildPlan,
  levelParams, frameToManifest, TILE, FIELD, RENDER, MAX_LEVEL, DETAIL_FROM,
} from './tiles.js';
import { createExportCamera, applyLevel, applyTile, configureShadow } from './camera.js';
import { LOD } from '../config.js';
const LOD_FACADE_DEFAULT = LOD.facadeRadius;

const WEBP_QUALITY = 0.85;

async function boot() {
  const manifest = await loadManifest();
  const [pilot, trees, meta] = await Promise.all([loadPilot(), loadTrees(), loadBuildingsMeta()]);
  const surfaces = await loadSurfaces();

  const cityBox = cityBoxFromManifest(manifest);
  const detailBox = detailBoxFromPilot(pilot);
  const frame = computeFrame(cityBox);
  const plan = buildPlan(frame, detailBox);

  const scene = new THREE.Scene();
  scene.background = null;                       // transparent: paper shows through
  scene.fog = new THREE.FogExp2(0xf4f1e6, 0.00016); // identical to main.js
  const canvas = document.getElementById('export');
  const renderer = createRenderer(canvas);
  renderer.setPixelRatio(1);                     // tiles are device-independent
  renderer.setSize(RENDER, RENDER, false);
  renderer.shadowMap.autoUpdate = false;         // one map per level, on demand
  const camera = createExportCamera(frame);
  const lights = createLights(scene);
  const outline = createOutlinePass(renderer, scene, camera);
  outline.setSize(RENDER, RENDER);

  // ground / streets / green / bridges / water — same materials as main.js
  const surfMat = new THREE.MeshLambertMaterial({ vertexColors: true });
  const ground = new THREE.Mesh(surfaces.terrain, surfMat); ground.receiveShadow = true; ground.name = 'ground';
  const streets = new THREE.Mesh(surfaces.streets, createStreetMaterial()); streets.receiveShadow = true; streets.name = 'streets';
  const green = new THREE.Mesh(surfaces.green, surfMat); green.receiveShadow = true; green.name = 'green';
  const bridges = new THREE.Mesh(surfaces.bridges, surfMat); bridges.receiveShadow = true; bridges.castShadow = true; bridges.name = 'bridges';
  scene.add(ground, streets, green, bridges);
  const water = createWater(surfaces.water); scene.add(water.mesh);
  const treeLayer = createTrees(trees); scene.add(treeLayer.group);
  const pilotLayer = createPilot(pilot); scene.add(pilotLayer.group);
  const buildings = new BuildingLayer(scene, manifest, meta);

  // Baked contact AO under buildings — same decal as main.js (grounds the mass
  // at overview scale where cast shadows are off / out of frustum).
  const bContactGeo = new THREE.PlaneGeometry(1, 1);
  bContactGeo.rotateX(-Math.PI / 2);
  const bContactMat = new THREE.MeshBasicMaterial({
    map: makeContactTexture(), color: 0x4a4034, transparent: true, opacity: 0.16, depthWrite: false,
  });
  const bContacts = new THREE.InstancedMesh(bContactGeo, bContactMat, meta.length);
  bContacts.frustumCulled = false;
  bContacts.renderOrder = 1;
  scene.add(bContacts);

  // Load ALL cells before rendering (no streaming in the export).
  const center = new THREE.Vector3(frame.C[0], 0, frame.C[2]);
  window.__BUILDINGS = buildings;   // QA diagnostics
  while (buildings.cells.size < buildings.cellList.length) {
    const before = buildings.cells.size;
    await buildings.ensureAround(center, 1e9, 16);
    // stall = a whole batch finished without adding a single cell
    if (buildings.cells.size === before && buildings.loading.size === 0) {
      throw new Error('cell loading stalled at ' + buildings.cells.size);
    }
  }
  {
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3();
    let n = 0;
    for (const b of meta) {
      p.set((b.minx + b.maxx) / 2 - 1.0, b.base + 0.06, (b.minz + b.maxz) / 2 - 1.0);
      s.set((b.maxx - b.minx) + 2.5, 1, (b.maxz - b.minz) + 2.5);
      m.compose(p, q, s);
      bContacts.setMatrixAt(n++, m);
    }
    bContacts.count = n;
    bContacts.instanceMatrix.needsUpdate = true;
  }

  // ---- T1b: per-vertex building ID attribute on wall/roof shells ----
  // aId = meta index + 1 (0 = not a building). Attributed per triangle by centroid
  // inside the building bbox (tight pad for walls, eaves pad for roofs), tie-break
  // smallest bbox area — same convention as buildings.js attributeRoofs.
  {
    const byCell = new Map();
    for (let i = 0; i < meta.length; i++) {
      const b = meta[i];
      let list = byCell.get(b.cell); if (!list) { list = []; byCell.set(b.cell, list); }
      list.push({ i, b, area: (b.maxx - b.minx) * (b.maxz - b.minz) });
    }
    for (const [key, cell] of buildings.cells) {
      const list = byCell.get(key) || [];
      for (const mesh of cell.group.children) {
        const g = mesh.geometry;
        const pos = g.attributes.position;
        const n = pos.count;
        // roofs: 3 m pad (ring copy): roof triangles beyond a 0.45 m pad got id 0 and floated once walls were cut
        const pad = mesh.name === 'roofs' ? 3.0 : 0.05;
        const ids = new Float32Array(n);
        const src = pos.data ? pos.data.array : pos.array;
        const stride = pos.data ? pos.data.stride : pos.itemSize;
        const off = pos.offset || 0;
        for (let t = 0; t < n; t += 3) {
          let mx = 0, mz = 0;
          for (let v = 0; v < 3; v++) {
            const o = (t + v) * stride + off;
            mx += src[o]; mz += src[o + 2];
          }
          mx /= 3; mz /= 3;
          let best = -1, bestA = Infinity;
          for (const e of list) {
            const b = e.b;
            if (mx >= b.minx - pad && mx <= b.maxx + pad && mz >= b.minz - pad && mz <= b.maxz + pad) {
              if (e.area < bestA) { bestA = e.area; best = e.i; }
            }
          }
          const id = best + 1;
          ids[t] = id; ids[t + 1] = id; ids[t + 2] = id;
        }
        g.setAttribute('aId', new THREE.BufferAttribute(ids, 1));
      }
    }
  }

  const detailParts = ['werfkelders', 'stairs'].map(n => pilotLayer.group.getObjectByName(n)).filter(Boolean);
  const detailCenter = new THREE.Vector3((detailBox.x0 + detailBox.x1) / 2, 0, (detailBox.z0 + detailBox.z1) / 2);
  // Shadow region for levels 4..5: detail bbox + caster margin (sun from +x/+z,
  // tall casters outside the bbox still throw shadows into it).
  const detailShadowBox = {
    x0: detailBox.x0 - 220, x1: detailBox.x1 + 60, y0: 0, y1: 130,
    z0: detailBox.z0 - 220, z1: detailBox.z1 + 60,
  };

  let curLevel = -1;
  let shadowsOn = null;
  function setLevel(L) {
    if (L === curLevel) return;
    curLevel = L;
    const par = levelParams(frame, L);
    applyLevel(camera, frame, L);
    // Zoom-dependent params frozen per LEVEL (not per tile): window LOD tier,
    // outline ink strength / depth threshold, pilot micro-detail visibility.
    const target = L >= DETAIL_FROM ? detailCenter : center;
    // houses (v3): the L4/L5 tiles reach ~400 m from the detail centre; with the 260 m
    // facade radius the outer street cells only got a decimated sprinkle of windows.
    LOD.facadeRadius = L >= DETAIL_FROM ? 700 : LOD_FACADE_DEFAULT;
    buildings.update(target, par.vh);
    outline.uniforms.strength.value = par.strength;
    outline.uniforms.depthThr.value = par.depthThr;
    for (const o of detailParts) o.visible = par.detailVisible;
    if (par.shadows !== shadowsOn) {
      shadowsOn = par.shadows;
      renderer.shadowMap.enabled = shadowsOn;
      scene.traverse((o) => { if (o.material) o.material.needsUpdate = true; });
    }
    if (shadowsOn) {
      configureShadow(lights.dir, L >= DETAIL_FROM ? detailShadowBox : cityBox, 4096);
      renderer.shadowMap.needsUpdate = true;   // one map per level, reused by all its tiles
    }
  }

  // Crop canvas: 544 render -> 512 tile (16 px field discarded). drawImage runs
  // synchronously right after outline.render(), so preserveDrawingBuffer:false
  // is safe (the buffer has not been presented yet).
  const crop = document.createElement('canvas');
  crop.width = TILE; crop.height = TILE;
  const cropCtx = crop.getContext('2d', { willReadFrequently: true });

  function renderTile(L, tx, ty) {
    setLevel(L);
    applyTile(camera, frame, L, tx, ty);
    outline.render();
    cropCtx.clearRect(0, 0, TILE, TILE);
    cropCtx.drawImage(renderer.domElement, FIELD, FIELD, TILE, TILE, 0, 0, TILE, TILE);
    return crop.toDataURL('image/webp', WEBP_QUALITY);
  }

  // Same tile with the whole building layer hidden (ground, roads, trees, water only), PNG with alpha.
  // Used by the ring copy: pixels of a removed building are taken from this render.
  function renderTileNoBuildings(L, tx, ty) {
    setLevel(L);
    applyTile(camera, frame, L, tx, ty);
    const prev = buildings.group.visible;
    buildings.group.visible = false;
    outline.render();
    buildings.group.visible = prev;
    cropCtx.clearRect(0, 0, TILE, TILE);
    cropCtx.drawImage(renderer.domElement, FIELD, FIELD, TILE, TILE, 0, 0, TILE, TILE);
    return crop.toDataURL('image/png');
  }

  // Ring copy v2: same tile with trees hidden.
  function renderTileNoTrees(L, tx, ty) {
    setLevel(L);
    applyTile(camera, frame, L, tx, ty);
    const prev = treeLayer.group.visible;
    treeLayer.group.visible = false;
    outline.render();
    treeLayer.group.visible = prev;
    cropCtx.clearRect(0, 0, TILE, TILE);
    cropCtx.drawImage(renderer.domElement, FIELD, FIELD, TILE, TILE, 0, 0, TILE, TILE);
    return crop.toDataURL('image/png');
  }

  // Ring copy v2: only the given buildings (aId list), everything else hidden, PNG with alpha.
  // Other buildings' triangles are collapsed for this render and restored after; windows outside
  // the chosen buildings' bboxes are hidden. The level's shadow map is not rebuilt, so the chosen
  // buildings keep the shading they have in the normal render.
  const compCache = new Map();
  function renderTileOnlyBuildings(L, tx, ty, idList) {
    setLevel(L);
    applyTile(camera, frame, L, tx, ty);
    const keepIds = new Set(idList);
    // bbox ids are crude (overlapping bboxes): keep whole connected pieces of geometry instead.
    // A piece (triangles linked by shared vertices, walls+roofs of one cell) is kept when any of
    // its triangles carries a chosen id.
    const keepTri = new Map();   // mesh -> Uint8Array per triangle
    for (const [key, cell] of buildings.cells) {
      const meshes = cell.group.children.filter(m => m.geometry.attributes.aId);
      if (!compCache.has(key)) {
        const parent = [];
        const find = (a) => { while (parent[a] !== a) { parent[a] = parent[parent[a]]; a = parent[a]; } return a; };
        const vmap = new Map();
        const info = [];
        let base = 0;
        for (const m of meshes) {
          const pos = m.geometry.attributes.position;
          const arr = pos.data ? pos.data.array : pos.array;
          const stride = pos.data ? pos.data.stride : pos.itemSize;
          const off = pos.offset || 0;
          const nt = pos.count / 3;
          for (let t = 0; t < nt; t++) {
            const g = base + t; parent[g] = g;
            for (let v = 0; v < 3; v++) {
              const o = (t * 3 + v) * stride + off;
              const k = Math.round(arr[o] * 20) + ',' + Math.round(arr[o + 1] * 20) + ',' + Math.round(arr[o + 2] * 20);
              const h = vmap.get(k);
              if (h === undefined) vmap.set(k, g); else { const a = find(h), b = find(g); if (a !== b) parent[a] = b; }
            }
          }
          info.push({ m, base, nt });
          base += nt;
        }
        const comp = new Int32Array(base);
        for (let g = 0; g < base; g++) comp[g] = find(g);
        compCache.set(key, { info, comp });
      }
      const { info, comp } = compCache.get(key);
      const chosen = new Set();
      for (const { m, base, nt } of info) {
        const aid = m.geometry.attributes.aId.array;
        for (let t = 0; t < nt; t++) if (keepIds.has(aid[t * 3])) chosen.add(comp[base + t]);
      }
      for (const { m, base, nt } of info) {
        const kt = new Uint8Array(nt);
        for (let t = 0; t < nt; t++) kt[t] = chosen.has(comp[base + t]) ? 1 : 0;
        keepTri.set(m, kt);
      }
    }
    const hideList = [ground, streets, green, bridges, water.mesh, treeLayer.group, pilotLayer.group, bContacts];
    const prevVis = hideList.map(o => o.visible);
    hideList.forEach(o => { o.visible = false; });
    const restore = [];
    for (const [, cell] of buildings.cells) {
      for (const mesh of cell.group.children) {
        const g = mesh.geometry, pos = g.attributes.position, aid = g.attributes.aId;
        if (!aid) continue;
        const arr = pos.data ? pos.data.array : pos.array;
        const stride = pos.data ? pos.data.stride : pos.itemSize;
        const off = pos.offset || 0;
        const backup = arr.slice();
        let changed = false;
        const kt = keepTri.get(mesh);
        for (let t = 0; t < pos.count; t += 3) {
          if (kt && kt[t / 3]) continue;
          const o0 = t * stride + off;
          for (let v = 1; v < 3; v++) {
            const o = (t + v) * stride + off;
            arr[o] = arr[o0]; arr[o + 1] = arr[o0 + 1]; arr[o + 2] = arr[o0 + 2];
          }
          changed = true;
        }
        if (changed) {
          (pos.data || pos).needsUpdate = true;
          restore.push(() => { arr.set(backup); (pos.data || pos).needsUpdate = true; });
        }
      }
    }
    const win = buildings.windows;
    const wArr = win.instanceMatrix.array, wBackup = wArr.slice();
    const boxes = idList.map(i => meta[i - 1]).filter(Boolean);
    for (let n = 0; n < win.count; n++) {
      const x = wArr[n * 16 + 12], z = wArr[n * 16 + 14];
      const inside = boxes.some(b => x >= b.minx - 1 && x <= b.maxx + 1 && z >= b.minz - 1 && z <= b.maxz + 1);
      if (!inside) for (let k = 0; k < 16; k++) wArr[n * 16 + k] = 0;
    }
    win.instanceMatrix.needsUpdate = true;
    outline.render();
    cropCtx.clearRect(0, 0, TILE, TILE);
    cropCtx.drawImage(renderer.domElement, FIELD, FIELD, TILE, TILE, 0, 0, TILE, TILE);
    const url = crop.toDataURL('image/png');
    restore.forEach(f => f());
    wArr.set(wBackup); win.instanceMatrix.needsUpdate = true;
    hideList.forEach((o, k) => { o.visible = prevVis[k]; });
    return url;
  }

  // Raw RGBA of a freshly rendered tile (for the pixel-identity re-export check).
  function renderTilePixels(L, tx, ty) {
    setLevel(L);
    applyTile(camera, frame, L, tx, ty);
    outline.render();
    cropCtx.clearRect(0, 0, TILE, TILE);
    cropCtx.drawImage(renderer.domElement, FIELD, FIELD, TILE, TILE, 0, 0, TILE, TILE);
    return Array.from(cropCtx.getImageData(0, 0, TILE, TILE).data);
  }

  // ---- T1b: lossless depth + building-ID tiles from the SAME camera ----
  // Depth = metres along the camera axis (dot(P - C, d)), packed into RGB 24 bit
  // over a fixed per-region [min, max]; 16777215 (white) = no surface. ID = meta
  // index + 1 in RGB 24 bit, 0 = not a building. Both rendered with an override
  // material into a non-MSAA target (no edge blending), same grid + 16 px field.
  // Range = the whole city box (+ margin), not the pilot detail box: the style
  // windows (and every L0..5 tile) lie outside the detail box, and values outside
  // [min, max] were clamped, flattening those depth maps to a single value.
  // 24 bit over ~3 km is ~0.2 mm per step, so one shared range costs nothing.
  const depthRange = (() => {
    const DEPTH_MARGIN = 200;
    const box = {
      x0: cityBox.x0 - DEPTH_MARGIN, x1: cityBox.x1 + DEPTH_MARGIN,
      y0: Math.min(0, cityBox.y0) - 10, y1: cityBox.y1 + 10,
      z0: cityBox.z0 - DEPTH_MARGIN, z1: cityBox.z1 + DEPTH_MARGIN,
    };
    let mn = Infinity, mx = -Infinity;
    const d = frame.d;
    for (const x of [box.x0, box.x1]) for (const y of [box.y0, box.y1]) for (const z of [box.z0, box.z1]) {
      const v = (x - frame.C[0]) * d[0] + (y - frame.C[1]) * d[1] + (z - frame.C[2]) * d[2];
      mn = Math.min(mn, v); mx = Math.max(mx, v);
    }
    return { min: mn, max: mx };
  })();
  const ENC = /* glsl */`
    uniform float uMin; uniform float uRange;
    varying float vVal;
    void main() {
      float t = clamp((vVal - uMin) / uRange, 0.0, 1.0);
      float v = floor(t * 16777215.0 + 0.5);
      gl_FragColor = vec4(floor(v / 65536.0) / 255.0,
                          floor(mod(v, 65536.0) / 256.0) / 255.0,
                          mod(v, 256.0) / 255.0, 1.0);
    }`;
  const depthMat = new THREE.ShaderMaterial({
    uniforms: {
      uC: { value: new THREE.Vector3(...frame.C) },
      uD: { value: new THREE.Vector3(...frame.d) },
      uMin: { value: depthRange.min }, uRange: { value: depthRange.max - depthRange.min },
    },
    vertexShader: /* glsl */`
      uniform vec3 uC; uniform vec3 uD;
      varying float vVal;
      void main() {
        vec4 lp = vec4(position, 1.0);
        #ifdef USE_INSTANCING
          lp = instanceMatrix * lp;
        #endif
        vec4 wp = modelMatrix * lp;
        vVal = dot(wp.xyz - uC, uD);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }`,
    fragmentShader: ENC,
    side: THREE.DoubleSide,
  });
  const idMat = new THREE.ShaderMaterial({
    uniforms: { uMin: { value: 0 }, uRange: { value: 16777215 } },
    vertexShader: /* glsl */`
      attribute float aId;
      varying float vVal;
      void main() {
        vec4 lp = vec4(position, 1.0);
        #ifdef USE_INSTANCING
          lp = instanceMatrix * lp;
        #endif
        vVal = aId;
        gl_Position = projectionMatrix * viewMatrix * modelMatrix * lp;
      }`,
    fragmentShader: ENC,
    side: THREE.DoubleSide,
  });
  idMat.defaultAttributeValues = { aId: [0] };
  const auxRT = new THREE.WebGLRenderTarget(RENDER, RENDER, { samples: 0, depthBuffer: true });
  const auxBuf = new Uint8Array(RENDER * RENDER * 4);
  // Meshes participating in each pass: transparent contact decals never write
  // depth/ID; windows carry no aId and would mask the wall behind them in the ID
  // pass, so they are hidden there (depth pass keeps them: raycast sees them too).
  const depthObjects = [];
  const idObjects = [];
  scene.traverse((o) => {
    if (!o.isMesh || o.material.transparent) return;
    depthObjects.push(o);
    if (o !== buildings.windows) idObjects.push(o);
  });
  function renderAux(mat, objects, clearHex, L, tx, ty) {
    setLevel(L);
    applyTile(camera, frame, L, tx, ty);
    const hidden = [];
    for (const o of depthObjects) if (!objects.includes(o)) { o.visible = false; hidden.push(o); }
    const prevOverride = scene.overrideMaterial;
    const prevClear = renderer.getClearColor(new THREE.Color());
    const prevAlpha = renderer.getClearAlpha();
    scene.overrideMaterial = mat;
    renderer.setRenderTarget(auxRT);
    renderer.setClearColor(clearHex, 1);
    renderer.clear();
    renderer.render(scene, camera);
    renderer.readRenderTargetPixels(auxRT, 0, 0, RENDER, RENDER, auxBuf);
    renderer.setRenderTarget(null);
    renderer.setClearColor(prevClear, prevAlpha);
    scene.overrideMaterial = prevOverride;
    for (const o of hidden) o.visible = true;
    return auxBuf;
  }
  // crop 16 px field + flip Y (readRenderTargetPixels origin is bottom-left)
  function auxPng(buf) {
    const cv = document.createElement('canvas');
    cv.width = TILE; cv.height = TILE;
    const cx = cv.getContext('2d');
    const img = cx.createImageData(TILE, TILE);
    for (let y = 0; y < TILE; y++) {
      const src = ((RENDER - 1 - (y + FIELD)) * RENDER + FIELD) * 4;
      const dst = y * TILE * 4;
      for (let x = 0; x < TILE * 4; x++) img.data[dst + x] = buf[src + x];
    }
    cx.putImageData(img, 0, 0);
    return cv.toDataURL('image/png');
  }
  const renderDepth = (L, tx, ty) => auxPng(renderAux(depthMat, depthObjects, 0xffffff, L, tx, ty));
  const renderId = (L, tx, ty) => auxPng(renderAux(idMat, idObjects, 0x000000, L, tx, ty));
  function renderDepthPixels(L, tx, ty) {
    const buf = renderAux(depthMat, depthObjects, 0xffffff, L, tx, ty);
    const out = new Uint8Array(TILE * TILE * 4);
    for (let y = 0; y < TILE; y++) {
      const src = ((RENDER - 1 - (y + FIELD)) * RENDER + FIELD) * 4;
      out.set(buf.subarray(src, src + TILE * 4), y * TILE * 4);
    }
    return Array.from(out);
  }
  // QA: depth decoded from the tile vs a raycast through the same pixel/camera.
  const raycaster = new THREE.Raycaster();
  function depthCheck(L, tx, ty, pixels) {
    const raw = renderDepthPixels(L, tx, ty);
    // The depth pass renders DoubleSide (override material); raycast must model
    // the same surface set, so FrontSide materials are raycast DoubleSide here
    // (runtime-only, restored immediately — e.g. the down-wound werf ribbons).
    const sides = depthObjects.map(o => o.material.side);
    for (const o of depthObjects) o.material.side = THREE.DoubleSide;
    const out = [];
    for (const [px, py] of pixels) {
      const o = (py * TILE + px) * 4;
      const v = raw[o] * 65536 + raw[o + 1] * 256 + raw[o + 2];
      const tileDepth = v >= 16777215 ? null : depthRange.min + (v / 16777215) * (depthRange.max - depthRange.min);
      // pixel CENTRE (+0.5): the tile sample is the centre of its texel, so the
      // ray must pass through the same point, not the texel corner
      const ndc = new THREE.Vector2(((px + FIELD + 0.5) / RENDER) * 2 - 1, 1 - ((py + FIELD + 0.5) / RENDER) * 2);
      raycaster.setFromCamera(ndc, camera);
      const hits = raycaster.intersectObjects(depthObjects, false);
      const rayDepth = hits.length
        ? (hits[0].point.x - frame.C[0]) * frame.d[0] + (hits[0].point.y - frame.C[1]) * frame.d[1] + (hits[0].point.z - frame.C[2]) * frame.d[2]
        : null;
      out.push({ px, py, tileDepth, rayDepth });
    }
    depthObjects.forEach((o, i) => { o.material.side = sides[i]; });
    return out;
  }

  window.__EXPORT = {
    frame: frameToManifest(frame),
    detailBox,
    depthRange,
    plan: () => plan,
    renderTile,
    renderTileNoBuildings,
    renderTileNoTrees,
    renderTileOnlyBuildings,
    renderTilePixels,
    renderDepth,
    renderId,
    renderDepthPixels,
    depthCheck,
    cards: () => meta.map(b => ({ id: b.id, jaar: b.jaar, h: b.h, floors: b.floors })),
    stats: () => ({
      cellsLoaded: buildings.cells.size,
      windows: buildings.stats.windows,
      level: curLevel,
      drawCalls: renderer.info.render.calls,
    }),
  };
  window.__EXPORT_READY = true;
}

boot().catch((e) => {
  console.error(e);
  window.__EXPORT_ERROR = String((e && e.stack) || e);
});
