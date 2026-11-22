import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { VIEWS } from './config.js';

export const FRUSTUM = 1000; // base ortho half-height; camera.zoom = FRUSTUM / desiredHalfHeight

export function createRenderer(canvas) {
  const r = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance", preserveDrawingBuffer: true });
  r.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  r.shadowMap.enabled = true;
  r.shadowMap.type = THREE.PCFSoftShadowMap;
  r.outputColorSpace = THREE.SRGBColorSpace;
  r.toneMapping = THREE.NeutralToneMapping;
  r.toneMappingExposure = 1.0;
  return r;
}

export function createCamera(aspect) {
  const c = new THREE.OrthographicCamera(-FRUSTUM * aspect, FRUSTUM * aspect, FRUSTUM, -FRUSTUM, -2000, 6000);
  c.zoom = FRUSTUM / VIEWS.overview.zoom;
  c.position.set(...VIEWS.overview.position);
  c.updateProjectionMatrix();
  return c;
}

export function createLights(scene) {
  const hemi = new THREE.HemisphereLight(0xcfe0ea, 0x8a7a66, 0.7);
  scene.add(hemi);
  const dir = new THREE.DirectionalLight(0xfff1dd, 1.6);
  dir.position.set(380, 620, 260);
  dir.target.position.set(0, 0, -120);
  dir.castShadow = true;
  dir.shadow.mapSize.set(2048, 2048);
  const s = 520;
  dir.shadow.camera.left = -s; dir.shadow.camera.right = s;
  dir.shadow.camera.top = s; dir.shadow.camera.bottom = -s;
  dir.shadow.camera.near = 1; dir.shadow.camera.far = 1800;
  dir.shadow.bias = -0.0004; dir.shadow.normalBias = 0.6;
  scene.add(dir, dir.target);
  const fill = new THREE.DirectionalLight(0xdfe8ff, 0.25);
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
  c.target.set(...VIEWS.overview.target);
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
  }
  setView(name) {
    const v = VIEWS[name]; if (!v) return;
    this.current = name;
    this.tween = {
      t: 0, dur: 0.9,
      fromPos: this.camera.position.clone(), toPos: new THREE.Vector3(...v.position),
      fromTarget: this.controls.target.clone(), toTarget: new THREE.Vector3(...v.target),
      fromZoom: this.camera.zoom, toZoom: FRUSTUM / v.zoom,
    };
  }
  snap(name) {
    const v = VIEWS[name]; if (!v) return;
    this.current = name; this.tween = null;
    this.camera.position.set(...v.position);
    this.controls.target.set(...v.target);
    this.camera.zoom = FRUSTUM / v.zoom;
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