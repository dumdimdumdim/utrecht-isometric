// Export camera rig (T1): ONE orthographic camera for the whole tile pyramid,
// built strictly from src/projection.js angles. The frustum always covers the
// whole level frame in metres; per-tile framing is done with setViewOffset on
// the level's pixel grid (544 px render rect = 512 tile + 16 px field).
// Zoom-dependent scene parameters are frozen PER LEVEL (tiles.js levelParams).
import * as THREE from 'three';
import { SUN_DIR } from '../projection.js';
import { levelDims, tileRenderRect, levelParams, RENDER } from './tiles.js';

export function createExportCamera(frame) {
  const cam = new THREE.OrthographicCamera(
    -frame.fw / 2, frame.fw / 2, frame.fh / 2, -frame.fh / 2, -2000, 6000);
  cam.up.set(0, 1, 0);
  return cam;
}

// Place the camera for a level: same orientation everywhere, distance chosen so
// fog matches the live app (overview ~1100 m, close views ~300 m; ortho projection
// is distance-independent, only FogExp2 and clipping care).
export function applyLevel(cam, frame, L) {
  const { camDist } = levelParams(frame, L);
  cam.position.set(
    frame.C[0] + frame.d[0] * camDist,
    frame.C[1] + frame.d[1] * camDist,
    frame.C[2] + frame.d[2] * camDist);
  cam.lookAt(frame.C[0], frame.C[1], frame.C[2]);
  cam.zoom = 1;
  cam.clearViewOffset();
  cam.updateProjectionMatrix();
}

export function applyTile(cam, frame, L, tx, ty) {
  const dims = levelDims(frame, L);
  const r = tileRenderRect(L, tx, ty);
  cam.setViewOffset(dims.w, dims.h, r.x, r.y, RENDER, RENDER);
}

// One shadow map per level covering the whole level frame (levels 2..3: city;
// 4..5: detail bbox + caster margin). The sun direction is SUN_DIR from
// projection.js; the light is pushed far back along it so the ortho shadow
// frustum never clips casters behind the camera. Lighting is unchanged
// (directional light depends on direction only).
export function configureShadow(dir, box, mapSize = 4096) {
  const ld = new THREE.Vector3(...SUN_DIR).normalize();
  const lright = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 1, 0), ld).normalize();
  const lup = new THREE.Vector3().crossVectors(ld, lright).normalize();
  const c = new THREE.Vector3((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2, (box.z0 + box.z1) / 2);
  let hw = 0, hh = 0;
  const p = new THREE.Vector3();
  for (const x of [box.x0, box.x1]) for (const y of [box.y0, box.y1]) for (const z of [box.z0, box.z1]) {
    p.set(x - c.x, y - c.y, z - c.z);
    hw = Math.max(hw, Math.abs(p.dot(lright)));
    hh = Math.max(hh, Math.abs(p.dot(lup)));
  }
  const pad = 30; // metres of slack so edge casters keep their full shadow
  dir.target.position.copy(c);
  dir.position.copy(c).addScaledVector(ld, 2500);
  dir.target.updateMatrixWorld();
  dir.shadow.mapSize.set(mapSize, mapSize);
  const sc = dir.shadow.camera;
  sc.left = -(hw + pad); sc.right = hw + pad;
  sc.top = hh + pad; sc.bottom = -(hh + pad);
  sc.near = 100; sc.far = 5000;
  sc.updateProjectionMatrix();
  dir.shadow.bias = -0.0003;
  dir.shadow.normalBias = 0.4;
}
