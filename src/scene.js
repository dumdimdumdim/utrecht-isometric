import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { VIEWS } from './config.js';

export const FRUSTUM = 1000; // base ortho half-height; camera.zoom = FRUSTUM / desiredHalfHeight

// Projected extent of the whole city (boundary bbox) for the overview direction,
// so "Общий вид" fits width AND height on any aspect (desktop + phone), with panel margins.
const CITY_BOX = { x: [-830, 830], y: [0, 120], z: [-990, 770] };
export function setCityBox(bbox, origin) {
  // bbox = [minx, miny, maxx, maxy] in RD; origin = [ox, oy]; scene z = -(rd_y - oy)
  CITY_BOX.x = [bbox[0] - origin[0], bbox[2] - origin[0]];
  CITY_BOX.z = [-(bbox[3] - origin[1]), -(bbox[1] - origin[1])];
}
function insets() {
  const w = window.innerWidth;
  return w < 700 ? { l: 12, r: 12, t: 150, b: 130 } : { l: 380, r: 300, t: 210, b: 170 };
}
function overviewBasis() {
  const v = VIEWS.overview;
  const d = new THREE.Vector3(...v.position).sub(new THREE.Vector3(...v.target)).normalize();
  const right = new THREE.Vector3().crossVectors(d, new THREE.Vector3(0, 1, 0)).normalize();
  const up = new THREE.Vector3().crossVectors(right, d).normalize();
  const c = new THREE.Vector3((CITY_BOX.x[0] + CITY_BOX.x[1]) / 2, 60, (CITY_BOX.z[0] + CITY_BOX.z[1]) / 2);
  return { d, right, up, c };
}
export function overviewHalfHeight(aspect) {
  const { right, up, c } = overviewBasis();
  const w = window.innerWidth, h = window.innerHeight;
  const I = insets();
  const uw = Math.max(w - I.l - I.r, 240), uh = Math.max(h - I.t - I.b, 240);
  const ua = uw / uh;
  let hw = 0, hh = 0;
  for (const x of CITY_BOX.x) for (const y of CITY_BOX.y) for (const z of CITY_BOX.z) {
    const p = new THREE.Vector3(x, y, z).sub(c);
    hw = Math.max(hw, Math.abs(p.dot(right)));
    hh = Math.max(hh, Math.abs(p.dot(up)));
  }
  return Math.max(hh, hw / Math.max(ua, 0.2)) * 1.10;
}
// aim at the centre of the free (non-panel) screen region so panels never cover the city
export function overviewTarget() {
  const { right, up, c } = overviewBasis();
  const w = window.innerWidth, h = window.innerHeight;
  const half = overviewHalfHeight(w / h);
  const cx = (insets().l - insets().r) / 2, cy = (insets().t - insets().b) / 2;
  const dx = cx * (2 * half * (w / h) / w);
  const dy = -cy * (2 * half / h);
  return c.clone().addScaledVector(right, dx).addScaledVector(up, dy);
}
export function overviewPose() {
  const t = overviewTarget();
  const { d } = overviewBasis();
  return { target: t.toArray(), position: t.clone().addScaledVector(d, 1100).toArray() };
}

export function createRenderer(canvas) {
  // preserveDrawingBuffer: false — the browser can discard the drawing buffer after
  // compositing (cheaper swaps); QA hooks render synchronously before reading pixels.
  const r = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance", preserveDrawingBuffer: false });
  // Retina cap 1.5 instead of 2: ~44% fewer shaded pixels at dpr=2, MSAA keeps edges
  // clean; the isometric art style hides the small resolution drop.
  r.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
  r.shadowMap.enabled = true;
  // r8: PCF (3x3) instead of PCFSoft — the illustrated reference has flat shadows
  // with a fairly crisp edge; PCFSoft's wide blur diluted them into invisibility.
  r.shadowMap.type = THREE.PCFShadowMap;
  // On-demand shadows: the sun is static, so the 2048² map only needs re-rendering
  // when casters change (cell streaming, layer toggles, moving figures at 5 Hz).
  // main.js sets needsUpdate; autoUpdate=false removes the full shadow pass from
  // every frame (~118 extra draw calls / ~0.9M triangles per frame before).
  r.shadowMap.autoUpdate = false;
  r.shadowMap.needsUpdate = true;
  r.outputColorSpace = THREE.SRGBColorSpace;
  r.toneMapping = THREE.NoToneMapping;
  r.toneMappingExposure = 1.0;
  return r;
}

export function createCamera(aspect) {
  const c = new THREE.OrthographicCamera(-FRUSTUM * aspect, FRUSTUM * aspect, FRUSTUM, -FRUSTUM, -2000, 6000);
  c.zoom = FRUSTUM / overviewHalfHeight(aspect);
  const p = overviewPose();
  c.position.set(...p.position);
  c.updateProjectionMatrix();
  return c;
}
function poseFor(name) {
  return name === 'overview' ? overviewPose() : VIEWS[name];
}

export function createLights(scene) {
  // r8 soft-paper rig with READABLE shadows: r7's dir @0.6 vs hemi @1.6 produced
  // only ~9 luma of cast-shadow contrast (measured) — perceptually invisible.
  // Rebalanced to hemi @1.0 / dir @1.25 / fill @0.2: horizontal lit brightness is
  // nearly unchanged (factor 0.831→0.820), shaded verticals deepen (0.725→0.588)
  // and cast shadows reach ~17 luma avg / ~58 max — soft but clearly readable.
  // PALETTE albedos were rescaled by the measured per-orientation factor ratios
  // (see config.js) so lit surfaces keep their r7 pastel colour.
  const hemi = new THREE.HemisphereLight(0xf7f1e4, 0xd8cdb8, 1.0);
  scene.add(hemi);
  const dir = new THREE.DirectionalLight(0xfff6e8, 1.25);
  dir.position.set(380, 620, 260);
  dir.target.position.set(0, 0, -120);
  dir.castShadow = true;
  dir.shadow.mapSize.set(2048, 2048);
  // ±620 m covers the centre (pilot/dom) and most of the overview mass; the outer
  // overview is grounded by the baked contact-AO decals instead (static frustum =
  // zero shadow cost at idle). 2048² → 0.61 m/texel, PCF edge ≈ 1 m.
  const s = 620;
  dir.shadow.camera.left = -s; dir.shadow.camera.right = s;
  dir.shadow.camera.top = s; dir.shadow.camera.bottom = -s;
  dir.shadow.camera.near = 1; dir.shadow.camera.far = 1800;
  dir.shadow.bias = -0.0003; dir.shadow.normalBias = 0.4;
  scene.add(dir, dir.target);
  const fill = new THREE.DirectionalLight(0xece6f6, 0.2);
  fill.position.set(-300, 200, -300);
  scene.add(fill);
  return { hemi, dir, fill };
}

export function createControls(camera, dom) {
  const c = new OrbitControls(camera, dom);
  c.enableDamping = true; c.dampingFactor = 0.08;
  c.screenSpacePanning = true;
  c.minZoom = 0.35; c.maxZoom = 60;
  c.minPolarAngle = 0.15; c.maxPolarAngle = 1.32;
  c.target.set(...overviewPose().target);
  c.mouseButtons = { LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.ROTATE };
  c.update();
  return c;
}

const ease = (t) => t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;

export class ViewController {
  constructor(camera, controls, renderer) {
    this.camera = camera; this.controls = controls; this.renderer = renderer;
    this.tween = null;
    this.current = 'overview';
    controls.addEventListener('start', () => { this.tween = null; });
    this.resize();
  }
  resize() {
    const w = window.innerWidth, h = window.innerHeight;
    const aspect = w / h;
    this.renderer.setSize(w, h);
    this.camera.left = -FRUSTUM * aspect; this.camera.right = FRUSTUM * aspect;
    this.camera.top = FRUSTUM; this.camera.bottom = -FRUSTUM;
    this.camera.updateProjectionMatrix();
    if (this.current === 'overview' && !this.tween) {
      const p = overviewPose();
      this.camera.zoom = FRUSTUM / overviewHalfHeight(aspect);
      this.camera.position.set(...p.position);
      this.controls.target.set(...p.target);
      this.camera.updateProjectionMatrix();
      this.controls.update();
    }
  }
  zoomFor(name, aspect) {
    return name === 'overview' ? FRUSTUM / overviewHalfHeight(aspect) : FRUSTUM / VIEWS[name].zoom;
  }
  setView(name) {
    const v = poseFor(name); if (!v) return;
    this.current = name;
    this.tween = {
      t: 0, dur: 0.9,
      fromPos: this.camera.position.clone(), toPos: new THREE.Vector3(...v.position),
      fromTarget: this.controls.target.clone(), toTarget: new THREE.Vector3(...v.target),
      fromZoom: this.camera.zoom, toZoom: this.zoomFor(name, window.innerWidth / window.innerHeight),
    };
  }
  snap(name) {
    const v = poseFor(name); if (!v) return;
    this.current = name; this.tween = null;
    this.camera.position.set(...v.position);
    this.controls.target.set(...v.target);
    this.camera.zoom = this.zoomFor(name, window.innerWidth / window.innerHeight);
    this.camera.updateProjectionMatrix();
    this.controls.update();
  }
  update(dt) {
    if (this.tween) {
      const tw = this.tween;
      tw.t = Math.min(1, tw.t + dt / tw.dur);
      const k = ease(tw.t);
      this.camera.position.lerpVectors(tw.fromPos, tw.toPos, k);
      this.controls.target.lerpVectors(tw.fromTarget, tw.toTarget, k);
      this.camera.zoom = tw.fromZoom + (tw.toZoom - tw.fromZoom) * k;
      this.camera.updateProjectionMatrix();
      if (tw.t >= 1) this.tween = null;
    }
    this.controls.update();
  }
  get target() { return this.controls.target; }
}