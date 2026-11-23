import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

// Illustrative multi-lobe crown (Amsterdam canal-map reference): a cluster of
// 5 overlapping rounded blobs with a baked two-tone vertex gradient (light top,
// darker bottom), NOT a single low-poly ball. One merged geometry is shared by
// every tree instance → still ONE draw call for all crowns. Per-instance shape
// variation comes from seeded Y-rotation + anisotropic scale jitter in trees.js;
// the asymmetric cluster reads differently from every angle.
//
// Envelope ≈ unit radius (matches the old IcosahedronGeometry(1) sizing), so the
// TREE_FORMS scale model in trees.js keeps working unchanged.
// Node-safe: no DOM, pure geometry (unit-testable).

// [x, y, z, sx, sy, sz, widthSegments, heightSegments, toneJitter]
const BLOBS = [
  [0.00, -0.10, 0.00, 0.78, 0.70, 0.78, 7, 5, 0.00],   // core
  [0.10, 0.40, -0.06, 0.55, 0.50, 0.53, 7, 5, 0.03],   // crown top
  [-0.52, 0.00, 0.20, 0.48, 0.44, 0.46, 6, 4, -0.03],  // left lobe
  [0.50, 0.06, -0.22, 0.50, 0.45, 0.48, 6, 4, 0.02],   // right lobe
  [0.06, -0.38, 0.48, 0.50, 0.44, 0.46, 6, 4, -0.04],  // front-low lobe
];

function smoothstep(a, b, x) {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
}

export function buildCrownGeometry() {
  const parts = [];
  for (const [x, y, z, sx, sy, sz, ws, hs, jit] of BLOBS) {
    const g = new THREE.SphereGeometry(1, ws, hs);
    g.scale(sx, sy, sz);
    g.translate(x, y, z);
    // baked modelling tone: darker underside, lighter top (reference two-tone),
    // plus a small per-lobe jitter so lobes read as separate painted shapes.
    const pos = g.attributes.position;
    const col = new Float32Array(pos.count * 3);
    for (let i = 0; i < pos.count; i++) {
      const t = 0.78 + 0.36 * smoothstep(-0.85, 0.90, pos.getY(i)) + jit;
      col[i * 3] = t; col[i * 3 + 1] = t; col[i * 3 + 2] = t;
    }
    g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    parts.push(g);
  }
  const merged = mergeGeometries(parts, false);
  for (const g of parts) g.dispose();
  merged.computeBoundingSphere();
  return merged;
}

// Soft radial contact-shadow decal texture (baked AO puddle under trees/buildings).
// Browser-only (canvas). White blob with alpha fade → tinted by material.color.
export function makeContactTexture(size = 64) {
  const cv = document.createElement('canvas');
  cv.width = cv.height = size;
  const ctx = cv.getContext('2d');
  const grd = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  grd.addColorStop(0.0, 'rgba(255,255,255,0.95)');
  grd.addColorStop(0.45, 'rgba(255,255,255,0.55)');
  grd.addColorStop(0.75, 'rgba(255,255,255,0.18)');
  grd.addColorStop(1.0, 'rgba(255,255,255,0)');
  ctx.fillStyle = grd;
  ctx.fillRect(0, 0, size, size);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}