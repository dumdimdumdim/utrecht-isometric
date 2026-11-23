import * as THREE from 'three';
import { PALETTE, LEVELS } from './config.js';
import { hash01, clamp } from './geo.js';

// Stylised instanced trees from real Bomenkaart points.
// Reference look: chunky low-poly crowns (flat-shaded icosahedra), mostly muted greens
// with ~1/3 autumn orange, slight per-tree colour jitter for an organic canopy.
export function createTrees(treeData) {
  const N = treeData.length;
  const group = new THREE.Group();
  group.name = 'trees';
  const trunkGeo = new THREE.CylinderGeometry(0.16, 0.24, 1, 5);
  trunkGeo.translate(0, 0.5, 0);
  const crownGeo = new THREE.IcosahedronGeometry(1, 1);
  const trunkMat = new THREE.MeshLambertMaterial({ color: new THREE.Color(...PALETTE.trunk) });
  const crownMat = new THREE.MeshLambertMaterial({ flatShading: true });
  const trunks = new THREE.InstancedMesh(trunkGeo, trunkMat, N);
  const crowns = new THREE.InstancedMesh(crownGeo, crownMat, N);
  trunks.castShadow = true; crowns.castShadow = true;
  crowns.receiveShadow = true;
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3();
  const c = new THREE.Color();
  const base = LEVELS.street;
  const nCrown = PALETTE.crown.length;
  const nAutumn = 2; // last two palette entries are autumn orange
  for (let i = 0; i < N; i++) {
    const t = treeData[i];
    // Bomenkaart export carries an age-based scale `s` (0.7..1.6), not height;
    // map it to metres (~12 m at s=1). Older exports used `h` directly.
    const h = clamp(t.h != null ? t.h : (t.s != null ? t.s * 12 : 10), 5, 24);
    const trunkH = h * 0.38;
    const crownR = clamp(h * 0.37, 1.7, 5.0);
    const rot = hash01(i * 7 + 3) * Math.PI;
    q.setFromEuler(new THREE.Euler(0, rot, 0));
    p.set(t.x, base, t.z); s.set(1, trunkH, 1);
    m.compose(p, q, s); trunks.setMatrixAt(i, m);
    p.set(t.x, base + trunkH + crownR * 0.62, t.z);
    s.set(crownR, crownR * (0.82 + hash01(i) * 0.3), crownR);
    m.compose(p, q, s); crowns.setMatrixAt(i, m);
    // ~1/3 autumn crowns (reference has a strong orange accent), rest greens;
    // jitter ±8% so the canopy is not uniform
    const autumn = hash01(i * 13 + 1) < 0.34;
    const idx = autumn
      ? nCrown - nAutumn + Math.floor(hash01(i * 19 + 5) * nAutumn)
      : Math.floor(hash01(i * 13 + 1) * (nCrown - nAutumn));
    const cc = PALETTE.crown[idx];
    const j = 0.92 + hash01(i * 29 + 7) * 0.16;
    c.setRGB(cc[0] * j, cc[1] * j, cc[2] * j); crowns.setColorAt(i, c);
  }
  trunks.instanceMatrix.needsUpdate = true;
  crowns.instanceMatrix.needsUpdate = true;
  if (crowns.instanceColor) crowns.instanceColor.needsUpdate = true;
  group.add(trunks, crowns);
  return { group, count: N };
}