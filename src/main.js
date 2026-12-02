import * as THREE from 'three';
// paving.js (red-black paver shader) is kept but no longer used: roads are flat colours (round 3 v2)
import { loadManifest, loadPilot, loadTrees, loadBuildingsMeta, loadSurfaces } from './loader.js';
import { initDevPanel, isDevView } from './devpanel.js';
import { createRenderer, createCamera, createLights, createControls, ViewController, setCityBox } from './scene.js';
import { createOutlinePass } from './outline.js';
import { createWater } from './water.js';
import { createTrees } from './trees.js';
import { makeContactTexture } from './crown.js';
import { createPilot } from './pilot.js';
import { BuildingLayer } from './buildings.js';
import { Life } from './life.js';
import { VIEWS, BUILD } from './config.js';

const $ = (id) => document.getElementById(id);
const surfMat = new THREE.MeshLambertMaterial({ vertexColors: true });

async function boot() {
  const canvas = $('scene');
  const setProgress = (p, label) => {
    $('bar').style.width = Math.round(p * 100) + '%';
    if (label) $('loadlabel').textContent = label;
  };
  setProgress(0.02, 'Loading manifest…');
  const manifest = await loadManifest();
  if (manifest.boundary_bbox && manifest.origin_rd) {
    setCityBox(manifest.boundary_bbox, manifest.origin_rd);
    const b = manifest.boundary_bbox, o = manifest.origin_rd;
    const cx = (b[0] + b[2]) / 2 - o[0], cz = -((b[1] + b[3]) / 2 - o[1]);
    VIEWS.overview.target = [cx, 0, cz];
    VIEWS.overview.position = [cx + 620, 640, cz + 620];
  }
  const [pilot, trees, meta] = await Promise.all([loadPilot(), loadTrees(), loadBuildingsMeta()]);
  setProgress(0.1, 'Loading surfaces…');
  const surfaces = await loadSurfaces((p, name) => setProgress(0.1 + p * 0.3, 'Layer: ' + name));

  const scene = new THREE.Scene();
  scene.background = null;   // transparent: dotted cream paper shows around the city (reference style)
  scene.fog = new THREE.FogExp2(0xf4f1e6, 0.00016);
  const renderer = createRenderer(canvas);
  // accumulate draw calls across the scene pass + outline post-pass per frame
  renderer.info.autoReset = false;
  const camera = createCamera(window.innerWidth / window.innerHeight);
  const lights = createLights(scene);
  const controls = createControls(camera, renderer.domElement);
  const vc = new ViewController(camera, controls, renderer);
  const outline = createOutlinePass(renderer, scene, camera);
  { const sz = renderer.getDrawingBufferSize(new THREE.Vector2()); outline.setSize(sz.x, sz.y); }

  // ground / streets / green / bridges
  const ground = new THREE.Mesh(surfaces.terrain, surfMat); ground.receiveShadow = true; ground.name = 'ground';
  const streets = new THREE.Mesh(surfaces.streets, surfMat); streets.receiveShadow = true; streets.name = 'streets';
  const green = new THREE.Mesh(surfaces.green, surfMat); green.receiveShadow = true; green.name = 'green';
  const bridges = new THREE.Mesh(surfaces.bridges, surfMat); bridges.receiveShadow = true; bridges.castShadow = true; bridges.name = 'bridges';
  scene.add(ground, streets, green, bridges);
  const water = createWater(surfaces.water); scene.add(water.mesh);

  const treeLayer = createTrees(trees); scene.add(treeLayer.group);
  const pilotLayer = createPilot(pilot); scene.add(pilotLayer.group);
  const buildings = new BuildingLayer(scene, manifest, meta);
  const life = new Life(scene, pilot);
  if (isDevView()) initDevPanel(scene);   // r14: local colour panel (localhost or ?dev)

  const layers = {
    buildings: buildings.group, water: water.mesh, trees: treeLayer.group,
    green, bridges, pilot: pilotLayer.group, life: life.group,
    facades: buildings.windows,
  };

  // ---- perf counters (QA hooks; cheap ring buffer, no per-frame allocations) ----
  const perf = { count: 0, ms: [], rebuilds: 0, heavyRebuilds: 0, heavyMs: 0, ensures: 0, shadows: 0, t0: performance.now() };
  const _rf = buildings.rebuildFacades.bind(buildings);
  buildings.rebuildFacades = (t, v) => {
    const t0 = performance.now();
    const out = _rf(t, v);
    const ms = performance.now() - t0;
    perf.rebuilds++;
    if (ms > 0.2) { perf.heavyRebuilds++; perf.heavyMs += ms; }
    return out;
  };
  const _ea = buildings.ensureAround.bind(buildings);
  buildings.ensureAround = (t, r, b) => { perf.ensures++; return _ea(t, r, b); };

  // ---- on-demand rendering state ----
  // The scene is static except for life figures; render only when something
  // actually changed (controls/tween/animation tick/streaming/UI), never blindly
  // every rAF. Shadows are on-demand too (static light): refreshed on caster
  // changes and at 5 Hz while figures move.
  let dirty = true;          // a redraw is pending
  let lifeDirty = true;      // life poses need (re)upload
  const invalidate = () => { dirty = true; };
  const markShadowDirty = () => { renderer.shadowMap.needsUpdate = true; perf.shadows++; };
  controls.addEventListener('change', invalidate);

  // UI: views
  const viewBtns = $('views');
  for (const [key, v] of Object.entries(VIEWS)) {
    const b = document.createElement('button');
    b.textContent = v.label; b.dataset.view = key;
    b.onclick = () => { vc.setView(key); markView(key); invalidate(); };
    viewBtns.appendChild(b);
  }
  function markView(key) { [...viewBtns.children].forEach(b => b.classList.toggle('active', b.dataset.view === key)); }
  markView('overview');
  $('reset').onclick = () => { vc.setView('overview'); markView('overview'); invalidate(); };

  // Motion toggle + prefers-reduced-motion (figures freeze in place, water ripple stays ambient).
  const motionBtn = $('motion');
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  life.motion = !reduce;
  const markMotion = () => { motionBtn.textContent = life.motion ? '⏸ Motion' : '▶ Motion'; motionBtn.classList.toggle('active', life.motion); };
  motionBtn.onclick = () => { life.motion = !life.motion; lifeDirty = true; invalidate(); markMotion(); };
  markMotion();

  // UI: layer toggles
  const layerBox = $('layers');
  const layerLabels = { buildings: 'Buildings', facades: 'Windows/doors', water: 'Water', trees: 'Trees', green: 'Greenery', bridges: 'Bridges', pilot: 'Werf/Dom', life: 'People/boats' };
  for (const key of Object.keys(layers)) {
    const lab = document.createElement('label');
    const cb = document.createElement('input');
    cb.type = 'checkbox'; cb.checked = true;
    cb.onchange = () => {
      layers[key].visible = cb.checked;
      if (key === 'life') { life.enabled = cb.checked; lifeDirty = true; }
      markShadowDirty();   // caster set changed
      invalidate();
    };
    lab.appendChild(cb); lab.appendChild(document.createTextNode(' ' + layerLabels[key]));
    layerBox.appendChild(lab);
  }

  // info panel
  const c = manifest.counts;
  $('info').innerHTML =
    `<b>Buildings:</b> ${c.buildings.toLocaleString('en')} (LoD2.2 ${c.lod['2.2']}, LoD1.3 ${c.lod['1.3']})<br>` +
    `<b>Trees:</b> ${c.trees.toLocaleString('en')} · <b>cells:</b> ${c.cells}<br>` +
    `<b>Data:</b> 3DBAG ${manifest.buildings_version || 'v2025.09.03'} · BGT · Bomenkaart<br>` +
    `<span class="dim">3DBAG © CC BY 4.0 · BGT © CC0 · trees © gemeente Utrecht</span>`;

  setProgress(0.45, 'Loading buildings…');
  await buildings.ensureAround(vc.target, 3000, 10);
  buildings.update(vc.target, (camera.top - camera.bottom) / camera.zoom);

  // Baked contact AO under buildings: soft warm puddles at each footprint base
  // (reference grounds every block; also carries the overview where the static
  // shadow frustum doesn't reach). ONE instanced draw call, 2 tris/building,
  // rebuilt only when the streamed cell set changes.
  const bContactGeo = new THREE.PlaneGeometry(1, 1);
  bContactGeo.rotateX(-Math.PI / 2);
  const bContactMat = new THREE.MeshBasicMaterial({
    map: makeContactTexture(), color: 0x4a4034, transparent: true, opacity: 0.16, depthWrite: false,
  });
  const bContacts = new THREE.InstancedMesh(bContactGeo, bContactMat, meta.length);
  bContacts.frustumCulled = false;
  bContacts.renderOrder = 1;
  scene.add(bContacts);
  const _cm = new THREE.Matrix4(), _cq = new THREE.Quaternion(), _cp = new THREE.Vector3(), _cs = new THREE.Vector3();
  function fillBuildingContacts() {
    let n = 0;
    for (const b of meta) {
      if (!buildings.cells.has(b.cell)) continue;
      // offset toward the shadow side (sun from +x/+z) so the puddle reads as a
      // flat cast shadow, not just an AO rim — grounds blocks at overview scale
      _cp.set((b.minx + b.maxx) / 2 - 1.0, b.base + 0.06, (b.minz + b.maxz) / 2 - 1.0);
      _cs.set((b.maxx - b.minx) + 2.5, 1, (b.maxz - b.minz) + 2.5);
      _cm.compose(_cp, _cq, _cs);
      bContacts.setMatrixAt(n++, _cm);
    }
    bContacts.count = n;
    bContacts.instanceMatrix.needsUpdate = true;
  }
  fillBuildingContacts();
  setProgress(0.7, 'Preparing scene…');

  // ---- render loop: on-demand, animation throttled to 30 fps ----
  const clock = new THREE.Clock();
  let ready = false;
  const ANIM_STEP = 1 / 30;   // life animation tick (30 fps)
  const SHADOW_STEP = 0.2;    // moving-figure shadow refresh (5 Hz)
  const BLD_STEP = 0.1;       // building LOD/facade check (10 Hz)
  let animAcc = 0, loadAcc = 0, bldAcc = BLD_STEP, lastShadowT = -1;
  let lastCells = -1, lastVh = -1, detailVisible = null;
  const lastBldTarget = new THREE.Vector3(1e9, 0, 1e9);
  // Cached pilot micro-detail refs: no per-frame getObjectByName/traverse.
  const detailParts = ['werfkelders', 'stairs'].map(n => pilotLayer.group.getObjectByName(n)).filter(Boolean);
  const viewHeight = () => (camera.top - camera.bottom) / camera.zoom;

  function renderNow() {
    const t0 = performance.now();
    renderer.info.reset();
    // Zoom-adaptive ink: full contours at street scale (pilot/dom), faded at city
    // scale where objects are only a few pixels and 1px lines would muddy the mass.
    // Ortho zoom lives in camera.zoom (frustum bounds stay ±FRUSTUM), so the true
    // half-height = (top-bottom)/(2*zoom).
    const halfH = (camera.top - camera.bottom) / (2 * camera.zoom);
    const fade = Math.min(1, Math.max(0, (350 - halfH) / 250));
    outline.uniforms.strength.value = 0.12 + 0.43 * fade;
    // depth-edge threshold in metres: above the per-texel roof-slope step AND
    // above small overhang jumps (tree crowns over ground ≈1–1.5 m) so the ink
    // ring lands on object boundaries, not as blotches on the ground under trees.
    outline.uniforms.depthThr.value = Math.min(3.0, Math.max(1.5, halfH * 0.006));
    outline.render();
    const ms = performance.now() - t0;
    perf.count++; perf.ms.push(ms);
    if (perf.ms.length > 240) perf.ms.shift();
    if (!ready) {
      ready = true;
      window.__READY = true;
      $('loading').classList.add('hidden');
    }
  }

  function frame() {
    requestAnimationFrame(frame);
    if (document.hidden) { clock.getDelta(); return; }   // background tab: zero work
    const dt = Math.min(clock.getDelta(), 0.1);
    const t = clock.elapsedTime;
    vc.update(dt);                       // damping/tween; fires 'change' → invalidate
    if (vc.tween) dirty = true;

    // stream cells (throttled; skipped entirely once the city is loaded)
    loadAcc += dt;
    if (loadAcc > 0.3 && buildings.cells.size < buildings.cellList.length) {
      loadAcc = 0;
      buildings.ensureAround(vc.target, 3000, 6);
    }
    const vh = viewHeight();
    if (buildings.cells.size !== lastCells) {
      lastCells = buildings.cells.size;
      markShadowDirty();                 // new casters
      fillBuildingContacts();            // contact AO follows the streamed set
      lifeDirty = true;
      dirty = true;
      buildings.update(vc.target, vh);
      lastBldTarget.copy(vc.target); lastVh = vh; bldAcc = 0;
    }

    // building LOD / facades: only on real camera change, at most 10 Hz
    bldAcc += dt;
    if (bldAcc >= BLD_STEP &&
        (vc.target.distanceToSquared(lastBldTarget) > 1 || Math.abs(vh - lastVh) > 0.5)) {
      bldAcc = 0;
      lastBldTarget.copy(vc.target); lastVh = vh;
      buildings.update(vc.target, vh);
      if (!life.motion) lifeDirty = true;   // activity counts follow zoom
    }

    // Pilot micro-detail (kelder arches, stairs) only reads at close range; hide at
    // city scale so it never appears as detached dark dashes floating over the canal.
    // Toggle only when crossing the threshold, not every frame.
    const dv = vh <= 210;
    if (dv !== detailVisible) {
      detailVisible = dv;
      for (const o of detailParts) o.visible = dv;
      markShadowDirty();
      dirty = true;
    }

    // life: 30 fps animation while moving; frozen figures cost nothing
    if (life.enabled && life.motion) {
      animAcc += dt;
      if (animAcc >= ANIM_STEP) {
        animAcc %= ANIM_STEP;
        life.setActivity(camera.zoom);
        life.update(t);
        dirty = true;
        if (t - lastShadowT >= SHADOW_STEP) { lastShadowT = t; markShadowDirty(); }
      }
    } else if (lifeDirty) {
      lifeDirty = false;
      life.setActivity(camera.zoom);
      life.update(t);
      markShadowDirty();
      dirty = true;
    }

    water.update(t);   // ambient hook (flat water: no-op)

    if (dirty) { dirty = false; renderNow(); }
  }
  window.addEventListener('resize', () => {
    vc.resize();
    const sz = renderer.getDrawingBufferSize(new THREE.Vector2());
    outline.setSize(sz.x, sz.y);
    invalidate();
  });
  setProgress(1, 'Ready');
  frame();

  // hooks for automated QA
  window.__APP = {
    scene, camera, renderer, vc, buildings, life, water, pilot: pilotLayer, trees: treeLayer, lights, outline,
    invalidate,
    // Measure the light rig empirically: white Lambert planes (horizontal, sun-facing
    // vertical, shaded vertical) rendered in an isolated shadow-free scene. Returns
    // sRGB-encoded factors; linear factor = s2l(value). Used to calibrate PALETTE.
    lightFactors: () => {
      const cal = new THREE.Scene();
      cal.add(new THREE.HemisphereLight(lights.hemi.color, lights.hemi.groundColor, lights.hemi.intensity));
      const d = new THREE.DirectionalLight(lights.dir.color, lights.dir.intensity);
      d.position.copy(lights.dir.position);
      const f = new THREE.DirectionalLight(lights.fill.color, lights.fill.intensity);
      f.position.copy(lights.fill.position);
      cal.add(d, f);
      const geo = new THREE.PlaneGeometry(10, 10);
      const mat = new THREE.MeshLambertMaterial({ color: 0xffffff });
      const az = new THREE.Vector3(lights.dir.position.x, 0, lights.dir.position.z).normalize();
      const mk = (n) => {
        const m = new THREE.Mesh(geo, mat);
        m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), n);
        cal.add(m); return m;
      };
      const planes = { h: mk(new THREE.Vector3(0, 1, 0)), vb: mk(az), vd: mk(az.clone().negate()),
        roof: mk(az.clone().add(new THREE.Vector3(0, 1, 0)).normalize()) };
      const cam = new THREE.OrthographicCamera(-5, 5, 5, -5, 0.1, 100);
      const out = {};
      for (const [k, m] of Object.entries(planes)) {
        for (const [k2, m2] of Object.entries(planes)) m2.visible = (k2 === k);
        const n = new THREE.Vector3(0, 0, 1).applyQuaternion(m.quaternion);
        cam.position.copy(n).multiplyScalar(20);
        cam.lookAt(0, 0, 0); cam.updateProjectionMatrix();
        renderer.render(cal, cam);
        const gl = renderer.getContext();
        const px = new Uint8Array(4);
        gl.readPixels(gl.drawingBufferWidth >> 1, gl.drawingBufferHeight >> 1, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
        out[k] = [px[0] / 255, px[1] / 255, px[2] / 255];
      }
      // sphere average = proxy for multi-lobe crowns (all normals, like a canopy)
      for (const m of Object.values(planes)) m.visible = false;
      const sph = new THREE.Mesh(new THREE.SphereGeometry(1, 24, 16), mat);
      cal.add(sph);
      const sc = new THREE.OrthographicCamera(-1.2, 1.2, 1.2, -1.2, 0.1, 100);
      sc.position.set(0, 0, 20); sc.lookAt(0, 0, 0); sc.updateProjectionMatrix();
      renderer.render(cal, sc);
      {
        const gl = renderer.getContext();
        const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight;
        const buf = new Uint8Array(w * h * 4);
        gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, buf);
        let r = 0, g = 0, b = 0, n = 0;
        for (let i = 0; i < buf.length; i += 4) {
          if (buf[i + 3] > 128) { r += buf[i]; g += buf[i + 1]; b += buf[i + 2]; n++; }
        }
        out.sphere = n ? [r / n / 255, g / n / 255, b / n / 255] : [0, 0, 0];
      }
      sph.geometry.dispose();
      geo.dispose(); mat.dispose();
      invalidate();
      return out;
    },
    setView: (k) => { vc.setView(k); markView(k); invalidate(); },
    snapView: (k) => {
      vc.snap(k); markView(k);
      const vh = viewHeight();
      buildings.update(vc.target, vh);
      life.setActivity(camera.zoom); life.update(clock.elapsedTime);
      const dv = vh <= 210;
      for (const o of detailParts) o.visible = dv;
      detailVisible = dv;
      markShadowDirty();
      renderNow();
    },
    renderOnce: () => renderNow(),
    perf: () => {
      const a = perf.ms;
      const avg = a.length ? a.reduce((x, y) => x + y, 0) / a.length : 0;
      const s = [...a].sort((x, y) => x - y);
      const med = s.length ? s[s.length >> 1] : 0;
      return {
        renders: perf.count, avgFrameMs: +avg.toFixed(2), medFrameMs: +med.toFixed(2),
        rebuildFacades: perf.rebuilds, heavyRebuilds: perf.heavyRebuilds,
        heavyRebuildMs: +perf.heavyMs.toFixed(1), ensureAround: perf.ensures,
        shadowUpdates: perf.shadows, seconds: +((performance.now() - perf.t0) / 1000).toFixed(1),
      };
    },
    perfReset: () => { perf.count = 0; perf.ms.length = 0; perf.rebuilds = 0; perf.heavyRebuilds = 0; perf.heavyMs = 0; perf.ensures = 0; perf.shadows = 0; perf.t0 = performance.now(); },
    stats: () => ({
      cellsLoaded: buildings.stats.cellsLoaded, windows: buildings.stats.windows,
      trees: treeLayer.count, pilot: pilotLayer.stats,
      buildings: c.buildings, lod: c.lod,
      drawCalls: renderer.info.render.calls, triangles: renderer.info.render.triangles,
      geometries: renderer.info.memory.geometries,
      pixelRatio: renderer.getPixelRatio(),
      shadow: {
        enabled: renderer.shadowMap.enabled, autoUpdate: renderer.shadowMap.autoUpdate,
        type: renderer.shadowMap.type, mapSize: lights.dir.shadow.mapSize.toArray(),
      },
    }),
    target: () => vc.target.toArray(),
    cameraZoom: () => camera.zoom,
    layerVisible: (k) => layers[k] ? layers[k].visible : null,
    hideUI: (v = true) => document.body.classList.toggle('clean', v),
    samplePixels: (x, y, w, h) => new Promise((res) => {
      requestAnimationFrame(() => {
        renderNow();
        const gl = renderer.getContext();
        const buf = new Uint8Array(w * h * 4);
        gl.readPixels(x, gl.drawingBufferHeight - y - h, w, h, gl.RGBA, gl.UNSIGNED_BYTE, buf);
        let r = 0, g = 0, b = 0, nonbg = 0;
        for (let i = 0; i < buf.length; i += 4) {
          r += buf[i]; g += buf[i + 1]; b += buf[i + 2];
          if (Math.abs(buf[i] - 230) > 12 || Math.abs(buf[i + 1] - 221) > 12 || Math.abs(buf[i + 2] - 200) > 12) nonbg++;
        }
        const n = w * h;
        res({ avg: [r / n, g / n, b / n], nonbg, n });
      });
    }),
  };
  // Visible build tag: lets the user confirm at a glance which bundle is loaded.
  const badge = document.createElement('div');
  badge.id = 'buildbadge';
  badge.textContent = 'build ' + BUILD;
  badge.style.cssText = 'position:fixed;left:50%;transform:translateX(-50%);bottom:6px;z-index:60;' +
    'font:11px/1.4 ui-monospace,monospace;color:#7a6f5c;background:rgba(250,246,236,.85);' +
    'padding:2px 10px;border-radius:10px;border:1px solid rgba(122,111,92,.25);pointer-events:none;';
  document.body.appendChild(badge);
}

boot().catch((e) => {
  console.error(e);
  const el = $('loadlabel'); if (el) el.textContent = 'Error: ' + e.message;
  window.__ERROR = String(e && e.stack || e);
});