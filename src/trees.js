import * as THREE from 'three';
import { PALETTE, LEVELS } from './config.js';
import { hash01, clamp } from './geo.js';

// Stylised instanced trees from real Bomenkaart points.
export function createTrees(treeData) {
  const N = treeData.length;
  const group = new THREE.Group();
  group.name = 'trees';
  const trunkGeo = new THREE.CylinderGeometry(0.16, 0.22, 1, 5);
  trunkGeo.translate(0, 0.5, 0);
  const crownGeo = new THREE.IcosahedronGeometry(1, 0);
  const trunkMat = new THREE.MeshLambertMaterial({ color: new THREE.Color(...PALETTE.trunk) });
  const crownMat = new THREE.MeshLambertMaterial({});
  const trunks = new THREE.InstancedMesh(trunkGeo, trunkMat, N);
  const crowns = new THREE.InstancedMesh(crownGeo, crownMat, N);
  trunks.castShadow = true; crowns.castShadow = true;
  crowns.receiveShadow = true;
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3();
  const c = new THREE.Color();
  const base = LEVELS.street;
  for (let i = 0; i < N; i++) {
    const t = treeData[i];
    const h = clamp(t.h, 5, 24);
    const trunkH = h * 0.42;
    const crownR = clamp(h * 0.30, 1.4, 4.2);
    const rot = hash01(i * 7 + 3) * Math.PI;
    q.setFromEuler(new THREE.Euler(0, rot, 0));
    p.set(t.x, base, t.z); s.set(1, trunkH, 1);
    m.compose(p, q, s); trunks.setMatrixAt(i, m);
    p.set(t.x, base + trunkH + crownR * 0.55, t.z); s.set(crownR, crownR * (0.9 + hash01(i) * 0.4), crownR);
    m.compose(p, q, s); crowns.setMatrixAt(i, m);
    const cc = PALETTE.crown[Math.floor(hash01(i * 13 + 1) * PALETTE.crown.length)];
    c.setRGB(cc[0], cc[1], cc[2]); crowns.setColorAt(i, c);
  }
  trunks.instanceMatrix.needsUpdate = true;
  crowns.instanceMatrix.needsUpdate = true;
  if (crowns.instanceColor) crowns.instanceColor.needsUpdate = true;
  group.add(trunks, crowns);
  return { group, count: N };
}