import * as THREE from 'three';
import { PALETTE, LEVELS } from './config.js';
import { hash01, clamp } from './geo.js';
import { buildCrownGeometry, makeContactTexture } from './crown.js';

// Stylised instanced trees from real Bomenkaart points.
// Reference look (Amsterdam illustrated canal map): HAND-DRAWN crowns — a cluster
// of 5 overlapping rounded lobes with baked two-tone modelling (light top, dark
// underside), thin warm contours from the outline post-pass. One merged crown
// geometry shared by all instances → 1 draw call for every crown; per-tree shape
// variation comes from seeded rotation + anisotropic scale jitter, colour from
// seeded palette pick + jitter (~1/3 autumn orange).
//
// SIZE MODEL: Bomenkaart has species (Legenda/Nederlands) + Plantjaar but no height
// or crown fields, so scripts/process.py bakes per-tree size from a species table of
// typical mature heights/crown radii × an age growth factor, with caps:
//   h = nominal stylized height (m), r = crown radius (m), form = round|column|globe.
// Rendered total height ≈ trunkFrac*h + 1.62*sy (sy = vertical crown semi-axis).
// Caps keep crowns small vs the buildings (old bug: r up to 5 m, h up to 24 m).
export const TREE_CAPS = { hMin: 3.5, hMax: 12.0, rMin: 0.9, rMax: 2.6 };
// crown aspect + trunk fraction per form (columnar cultivars: tall narrow crown;
// globe cultivars: ball on a short trunk)
export const TREE_FORMS = {
  round:  { trunk: 0.38, sx: 1.00, sy: 0.92 },
  column: { trunk: 0.30, sx: 0.62, sy: 1.90 },
  globe:  { trunk: 0.50, sx: 1.00, sy: 0.95 },
};

// Resolve a tree record to capped scene size. Legacy exports carried only an age
// scale s (0.7..1.6) and no h/r — fall back to a small capped size, never the old
// 24 m / 5 m giants.
export function treeSize(t) {
  const h = clamp(t.h != null ? t.h : (t.s != null ? t.s * 12 : 8), TREE_CAPS.hMin, TREE_CAPS.hMax);
  const r = clamp(t.r != null ? t.r : h * 0.21, TREE_CAPS.rMin, TREE_CAPS.rMax);
  const form = TREE_FORMS[t.form] ? t.form : 'round';
  return { h, r, form };
}

export function createTrees(treeData) {
  const N = treeData.length;
  const group = new THREE.Group();
  group.name = 'trees';
  const trunkGeo = new THREE.CylinderGeometry(0.16, 0.24, 1, 5);
  trunkGeo.translate(0, 0.5, 0);
  // multi-lobe illustrated crown (src/crown.js), smooth-shaded with baked tone
  const crownGeo = buildCrownGeometry();
  const trunkMat = new THREE.MeshLambertMaterial({ color: new THREE.Color(...PALETTE.trunk) });
  const crownMat = new THREE.MeshLambertMaterial({ vertexColors: true });
  const trunks = new THREE.InstancedMesh(trunkGeo, trunkMat, N);
  const crowns = new THREE.InstancedMesh(crownGeo, crownMat, N);
  trunks.castShadow = true; crowns.castShadow = true;
  crowns.receiveShadow = true;
  // baked contact shadow: soft AO puddle at each trunk base (reference grounds
  // every tree with a small grey ellipse). 1 instanced draw call, 2 tris/tree.
  // Browser-only (canvas texture); node tests get trunks+crowns without it.
  const hasDom = typeof document !== 'undefined';
  let contacts = null;
  if (hasDom) {
    const contactGeo = new THREE.PlaneGeometry(1, 1);
    contactGeo.rotateX(-Math.PI / 2);
    const contactMat = new THREE.MeshBasicMaterial({
      map: makeContactTexture(), color: 0x4a4034, transparent: true, opacity: 0.22,
      depthWrite: false,
    });
    contacts = new THREE.InstancedMesh(contactGeo, contactMat, N);
    contacts.frustumCulled = false;
    contacts.renderOrder = 1;
  }
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3();
  const c = new THREE.Color();
  const base = LEVELS.street;
  const nCrown = PALETTE.crown.length;
  const nAutumn = 2; // last two palette entries are autumn orange
  for (let i = 0; i < N; i++) {
    const t = treeData[i];
    const { h, r, form } = treeSize(t);
    const F = TREE_FORMS[form];
    const trunkH = h * F.trunk;
    const trunkK = clamp(h / 10, 0.6, 1.15); // thinner trunks on small trees
    // seeded shape variation: anisotropic jitter (≤ r, keeps the size cap) + random
    // yaw so the asymmetric silhouette never repeats visibly
    const jx = 0.88 + hash01(i * 3 + 11) * 0.12;
    const jz = 0.88 + hash01(i * 5 + 17) * 0.12;
    const sx = r * F.sx * jx;
    const sz = r * F.sx * jz;
    const sy = r * F.sy * (0.92 + hash01(i) * 0.16); // ±8% organic jitter
    const rot = hash01(i * 7 + 3) * Math.PI * 2;
    q.setFromEuler(new THREE.Euler(0, rot, 0));
    const b0 = t.lv === 'wharf' ? LEVELS.wharf : (t.y ?? base);   // round 2: real ground height per tree
    p.set(t.x, b0, t.z); s.set(trunkK, trunkH, trunkK);
    m.compose(p, q, s); trunks.setMatrixAt(i, m);
    p.set(t.x, b0 + trunkH + sy * 0.62, t.z);
    s.set(sx, sy, sz);
    m.compose(p, q, s); crowns.setMatrixAt(i, m);
    // contact puddle ≈ crown footprint, slightly wider
    if (contacts) {
      const cw = Math.max(sx, sz) * 2.6;
      p.set(t.x, b0 + 0.05, t.z); s.set(cw, 1, cw);
      m.compose(p, q, s); contacts.setMatrixAt(i, m);
    }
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
  if (contacts) {
    contacts.instanceMatrix.needsUpdate = true;
    group.add(trunks, crowns, contacts);
  } else {
    group.add(trunks, crowns);
  }
  return { group, count: N };
}