// T1 export bootstrap: builds the SAME scene as main.js (scene rig, buildings,
// water, pilot, trees, outline) but without UI, without life (people/boats) and
// without any animation. All 64 cells are loaded before the first render.
// Renders the tile pyramid deterministically: one camera (projection.js), one
// shadow map per level, zoom-dependent parameters frozen per level.
// Driven by scripts/export_tiles.mjs through window.__EXPORT.
import * as THREE from 'three';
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
  const streets = new THREE.Mesh(surfaces.streets, surfMat); streets.receiveShadow = true; streets.name = 'streets';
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

  // Raw RGBA of a freshly rendered tile (for the pixel-identity re-export check).
  function renderTilePixels(L, tx, ty) {
    setLevel(L);
    applyTile(camera, frame, L, tx, ty);
    outline.render();
    cropCtx.clearRect(0, 0, TILE, TILE);
    cropCtx.drawImage(renderer.domElement, FIELD, FIELD, TILE, TILE, 0, 0, TILE, TILE);
    return Array.from(cropCtx.getImageData(0, 0, TILE, TILE).data);
  }

  window.__EXPORT = {
    frame: frameToManifest(frame),
    detailBox,
    plan: () => plan,
    renderTile,
    renderTilePixels,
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
