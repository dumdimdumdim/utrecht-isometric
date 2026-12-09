import * as THREE from 'three';
import { sampleCurve, smoothCurve, hash01, clamp } from './geo.js';
import { PALETTE, LEVELS } from './config.js';

// ---- small geometry accumulator (pos/normal/color -> BufferGeometry) ----
class Acc {
  constructor() { this.p = []; this.n = []; this.c = []; }
  tri(a, b, c, n, col) {
    for (const v of [a, b, c]) { this.p.push(v[0], v[1], v[2]); this.n.push(n[0], n[1], n[2]); this.c.push(col[0], col[1], col[2]); }
  }
  quad(a, b, c, d, n, col) { this.tri(a, b, c, n, col); this.tri(a, c, d, n, col); }
  build() {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(this.p, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(this.n, 3));
    g.setAttribute('color', new THREE.Float32BufferAttribute(this.c, 3));
    g.computeBoundingSphere();
    return g;
  }
}
const pt = (f, o, y) => [f.x + f.nx * o, y, f.z + f.nz * o];

// horizontal ribbon between offsets o0..o1 at height y
function ribbon(acc, frames, o0, o1, y, col) {
  const n = [0, 1, 0];
  for (let i = 0; i < frames.length - 1; i++) {
    const a = frames[i], b = frames[i + 1];
    acc.quad(pt(a, o0, y), pt(b, o0, y), pt(b, o1, y), pt(a, o1, y), n, col);
  }
}
// vertical wall at offset o from y0..y1, facing sign*normal
function wall(acc, frames, o, y0, y1, col, sign) {
  for (let i = 0; i < frames.length - 1; i++) {
    const a = frames[i], b = frames[i + 1];
    const n = [a.nx * sign, 0, a.nz * sign];
    const p0 = pt(a, o, y0), p1 = pt(b, o, y0), p2 = pt(b, o, y1), p3 = pt(a, o, y1);
    if (sign > 0) acc.quad(p0, p1, p2, p3, n, col);
    else acc.quad(p1, p0, p3, p2, [-n[0], 0, -n[2]], col);
  }
}

// per-frame-offset ribbon/wall (real BGT banks): offsets may be arrays indexed by frame
function ribbonVar(acc, frames, o0, o1, y, col) {
  const n = [0, 1, 0];
  const A = Array.isArray(o0) ? o0 : null, B = Array.isArray(o1) ? o1 : null;
  for (let i = 0; i < frames.length - 1; i++) {
    const a = frames[i], b = frames[i + 1];
    const a0 = A ? o0[i] : o0, b0 = A ? o0[i + 1] : o0, a1 = B ? o1[i] : o1, b1 = B ? o1[i + 1] : o1;
    acc.quad(pt(a, a0, y), pt(b, b0, y), pt(b, b1, y), pt(a, a1, y), n, col);
  }
}
function wallVar(acc, frames, o, y0, y1, col, sign) {
  const Arr = Array.isArray(o);
  for (let i = 0; i < frames.length - 1; i++) {
    const a = frames[i], b = frames[i + 1];
    const oa = Arr ? o[i] : o, ob = Arr ? o[i + 1] : o;
    const n = [a.nx * sign, 0, a.nz * sign];
    const p0 = pt(a, oa, y0), p1 = pt(b, ob, y0), p2 = pt(b, ob, y1), p3 = pt(a, oa, y1);
    if (sign > 0) acc.quad(p0, p1, p2, p3, n, col);
    else acc.quad(p1, p0, p3, p2, [-n[0], 0, -n[2]], col);
  }
}

function archGeometry(w, h) {
  const s = new THREE.Shape();
  const r = w / 2, straight = h - r;
  s.moveTo(-r, 0); s.lineTo(-r, straight);
  s.absarc(0, straight, r, Math.PI, 0, true);
  s.lineTo(r, 0); s.lineTo(-r, 0);
  return new THREE.ShapeGeometry(s, 8);
}

function stairGeometry(width, rise, run, steps) {
  const geos = [];
  const sh = rise / steps, sd = run / steps;
  for (let i = 0; i < steps; i++) {
    const g = new THREE.BoxGeometry(width, sh, sd);
    g.translate(0, rise - sh * (i + 0.5), -sd * (i + 0.5));
    geos.push(g);
  }
  return mergeGeos(geos);
}
export function mergeGeos(geos) {
  // BoxGeometry/CylinderGeometry are INDEXED in three r170; reading position.array
  // directly yields only unique verts and destroys the triangle list (black shards).
  // Expand to non-indexed first so every triangle's 3 verts are present in order.
  const flat = geos.map(g => g.index ? g.toNonIndexed() : g);
  let vc = 0; for (const g of flat) vc += g.attributes.position.count;
  const p = new Float32Array(vc * 3), n = new Float32Array(vc * 3);
  let o = 0;
  for (const g of flat) {
    p.set(g.attributes.position.array, o * 3);
    n.set(g.attributes.normal.array, o * 3);
    o += g.attributes.position.count;
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute('position', new THREE.BufferAttribute(p, 3));
  out.setAttribute('normal', new THREE.BufferAttribute(n, 3));
  return out;
}

export function createPilot(pilot) {
  const group = new THREE.Group();
  group.name = 'pilot';
  const hw = pilot.canal_halfwidth, ww = pilot.wharf_width;
  const wy = pilot.levels.wharf, sy = pilot.levels.street;
  // Build the wharf only along the validated pilot segment (Maartensbrug..Stadhuisbrug).
  // The stylized centerline does not track the real BGT water polygon outside it, so a
  // full-length wharf would float on open water. People/bikes (life.js) use the same range.
  const seg = pilot.pilot_segment || [0, pilot.centerline.length - 1];
  const pilotLine = pilot.centerline.slice(seg[0], seg[1] + 1);
  const frames = (pilot.frames && pilot.frames.length) ? pilot.frames : sampleCurve(smoothCurve(pilotLine, 10), 1.6);
  if (!frames.total) frames.total = frames[frames.length - 1].s;
  const banks = pilot.banks || null;   // per-frame [left,right] distance to REAL water edge
  const innerAt = (i, sign) => sign * (banks ? banks[i][sign > 0 ? 0 : 1] : hw);
  const outerAt = (i, sign) => innerAt(i, sign) + sign * ww;
  const acc = new Acc();
  const wharfCol = PALETTE.wharf, muurCol = PALETTE.werfmuur, stone = PALETTE.stone;
  // r13: when the werf comes from AHN (pilot.werf_source === 'ahn'), the terrace, quay walls
  // and werfmuur along the WHOLE Oudegracht are baked into terrain.bin by scripts/water.py.
  // The hand-built pilot ribbons/stairs/bollards are then skipped and the werfkelder doors
  // are placed from pilot.werf_arches (x, z, rotY) along the real werfmuur.
  const ahn = pilot.werf_source === 'ahn' && Array.isArray(pilot.werf_arches);
  for (const sign of (ahn ? [] : [1, -1])) {
    const inner = frames.map((_, i) => innerAt(i, sign));
    const outer = frames.map((_, i) => outerAt(i, sign));
    const o0 = inner.map((v, i) => Math.min(v, outer[i])), o1 = inner.map((v, i) => Math.max(v, outer[i]));
    ribbonVar(acc, frames, o0, o1, wy, wharfCol);                       // werf terrace (follows real bank)
    ribbonVar(acc, frames, inner.map(v => v - sign * 0.35), inner, wy + 0.06, stone); // canal-edge coping
    wallVar(acc, frames, outer, wy, sy, muurCol, -sign);                // werfmuur facing canal
    ribbonVar(acc, frames, outer, outer.map(v => v + sign * 0.7), sy, stone); // quay cap
    wallVar(acc, frames, outer.map(v => v + sign * 0.7), sy - 0.5, sy, stone, sign); // quay edge face
  }
  const terrMat = new THREE.MeshLambertMaterial({ vertexColors: true });
  const terrMesh = new THREE.Mesh(acc.build(), terrMat);
  terrMesh.castShadow = true; terrMesh.receiveShadow = true;
  terrMesh.name = 'werf';
  group.add(terrMesh);

  // ---- instanced werfkelder arches on the werfmuur ----
  const archGeo = archGeometry(1.7, 1.6);
  const archMat = new THREE.MeshLambertMaterial({ color: 0x6b5646, side: THREE.DoubleSide }); // r13: deep brick, not a black hole
  const archPositions = [];
  for (const sign of (ahn ? [] : [1, -1])) {
    for (let s = 4; s < frames.total - 4; s += 6.5) {
      const idx = Math.min(frames.length - 1, Math.round(s / frames.total * (frames.length - 1)));
      const f = frames[idx];
      archPositions.push({ f, sign, outer: outerAt(idx, sign) });
    }
  }
  const nArch = ahn ? pilot.werf_arches.length : archPositions.length;
  const arches = new THREE.InstancedMesh(archGeo, archMat, nArch);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), sc = new THREE.Vector3(1, 1, 1);
  if (ahn) pilot.werf_arches.forEach(([x, z, ry], i) => {
    p.set(x, wy + 0.05, z); q.setFromEuler(new THREE.Euler(0, ry, 0));
    m.compose(p, q, sc); arches.setMatrixAt(i, m);
  });
  archPositions.forEach((a, i) => {
    const face = a.outer - a.sign * 0.06;
    p.set(a.f.x + a.f.nx * face, wy + 0.05, a.f.z + a.f.nz * face);
    const ry = Math.atan2(-a.sign * a.f.nx, -a.sign * a.f.nz);
    q.setFromEuler(new THREE.Euler(0, ry, 0));
    m.compose(p, q, sc); arches.setMatrixAt(i, m);
  });
  arches.instanceMatrix.needsUpdate = true;
  arches.name = 'werfkelders';
  group.add(arches);

  // ---- instanced stairs (street -> werf) ----
  const stairGeo = stairGeometry(2.2, sy - wy, 3.0, 7);
  const stairMat = new THREE.MeshLambertMaterial({ color: new THREE.Color(...stone) });
  const stairPos = [];
  for (const sign of (ahn ? [] : [1, -1])) {
    for (let s = 12; s < frames.total - 8; s += 34) {
      const idx = Math.min(frames.length - 1, Math.round(s / frames.total * (frames.length - 1)));
      const f = frames[idx];
      stairPos.push({ f, sign, outer: outerAt(idx, sign) });
    }
  }
  const stairs = new THREE.InstancedMesh(stairGeo, stairMat, stairPos.length);
  stairPos.forEach((a, i) => {
    p.set(a.f.x + a.f.nx * a.outer, wy, a.f.z + a.f.nz * a.outer);
    const ry = Math.atan2(a.sign * a.f.nx, a.sign * a.f.nz);
    q.setFromEuler(new THREE.Euler(0, ry, 0));
    m.compose(p, q, sc); stairs.setMatrixAt(i, m);
  });
  stairs.instanceMatrix.needsUpdate = true;
  stairs.castShadow = true; stairs.name = 'stairs';
  group.add(stairs);

  // ---- bollards along the quay ----
  const bolGeo = new THREE.CylinderGeometry(0.12, 0.14, 0.7, 6);
  bolGeo.translate(0, 0.35, 0);
  const bolMat = new THREE.MeshLambertMaterial({ color: 0x3a3a3a });
  const bolPos = [];
  for (const sign of (ahn ? [] : [1, -1])) {
    for (let s = 3; s < frames.total - 3; s += 7) {
      const idx = Math.min(frames.length - 1, Math.round(s / frames.total * (frames.length - 1)));
      const f = frames[idx];
      bolPos.push(pt(f, outerAt(idx, sign) + sign * 0.5, sy));
    }
  }
  const bollards = new THREE.InstancedMesh(bolGeo, bolMat, bolPos.length);
  bolPos.forEach((pp, i) => { p.set(pp[0], pp[1], pp[2]); m.compose(p, q.identity(), sc); bollards.setMatrixAt(i, m); });
  bollards.instanceMatrix.needsUpdate = true; bollards.castShadow = true;
  group.add(bollards);

  group.add(createDomtoren(pilot.domtoren));
  for (const b of pilot.bridges) group.add(createBridge(b, frames, hw, sy));

  return { group, frames, stats: { arches: nArch, stairs: stairPos.length, bollards: bolPos.length } };
}

export function createBridge(b, frames, hw, sy) {
  const g = new THREE.Group();
  g.name = 'bridge_' + b.name;
  // local tangent at bridge position
  let best = frames[0], bd = 1e9;
  for (const f of frames) { const d = Math.hypot(f.x - b.pos[0], f.z - b.pos[1]); if (d < bd) { bd = d; best = f; } }
  const ry = Math.atan2(best.tx, best.tz);
  const stone = new THREE.MeshLambertMaterial({ color: new THREE.Color(...PALETTE.stone) });
  const brick = new THREE.MeshLambertMaterial({ color: new THREE.Color(...PALETTE.werfmuur), side: THREE.DoubleSide });
  // local +Z = canal tangent, +X = across canal. Deck long axis = X (span), width = Z.
  const span = hw * 2 + 3, deckW = 7;
  const deck = new THREE.Mesh(new THREE.BoxGeometry(span, 0.5, deckW), stone);
  deck.position.set(0, sy + 0.25, 0); deck.castShadow = true; deck.receiveShadow = true;
  g.add(deck);
  // shallow brick arch shell under the deck, opening downward at water level
  const archGeo = new THREE.CylinderGeometry(hw * 0.92, hw * 0.92, deckW, 24, 1, true, 0, Math.PI);
  archGeo.rotateX(Math.PI / 2);   // axis Y -> Z (along canal)
  archGeo.rotateZ(Math.PI / 2);   // half-shell -> upper semicircle in XY
  archGeo.scale(1, 0.5, 1);       // flatten rise to fit under deck
  const arch = new THREE.Mesh(archGeo, brick);
  arch.position.set(0, 0.6, 0); arch.castShadow = true;
  g.add(arch);
  // railings run across the canal (X) at the two along-canal edges (z = ±deckW/2)
  for (const side of [-1, 1]) {
    const rail = new THREE.Mesh(new THREE.BoxGeometry(span, 0.9, 0.25), stone);
    rail.position.set(0, sy + 0.95, side * (deckW / 2 - 0.2)); rail.castShadow = true;
    g.add(rail);
    for (let x = -span / 2 + 0.6; x < span / 2; x += 1.4) {
      const post = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.8, 0.18), stone);
      post.position.set(x, sy + 0.85, side * (deckW / 2 - 0.2));
      g.add(post);
    }
  }
  g.position.set(b.pos[0], 0, b.pos[1]);
  g.rotation.y = ry;
  return g;
}

// Cross-section of the tower's lower block with a real through-arch hole
// (extruded along local Z = passage axis). Outer rect w x h, arch opening of
// width pw with vertical jambs up to `spring` and a semicircular vault above.
function passageBlockGeometry(w, d, h, pw, spring) {
  const s = new THREE.Shape();
  s.moveTo(-w / 2, 0); s.lineTo(w / 2, 0); s.lineTo(w / 2, h); s.lineTo(-w / 2, h); s.closePath();
  const r = pw / 2;
  const hole = new THREE.Path();
  hole.moveTo(-r, 0); hole.lineTo(-r, spring);
  hole.absarc(0, spring, r, Math.PI, 0, true);
  hole.lineTo(r, 0); hole.closePath();
  s.holes.push(hole);
  const geo = new THREE.ExtrudeGeometry(s, { depth: d, bevelEnabled: false, curveSegments: 12 });
  geo.translate(0, 0, -d / 2);
  return geo;
}
// Archivolt ring (outer arch minus the opening) proud of the face, so the arch
// reads in isometric and top views.
function archivoltGeometry(pw, spring, t) {
  const r = pw / 2, R = r + t;
  const s = new THREE.Shape();
  s.moveTo(-R, 0); s.lineTo(-R, spring);
  s.absarc(0, spring, R, Math.PI, 0, true);
  s.lineTo(R, 0); s.closePath();
  const hole = new THREE.Path();
  hole.moveTo(-r, 0); hole.lineTo(-r, spring);
  hole.absarc(0, spring, r, Math.PI, 0, true);
  hole.lineTo(r, 0); hole.closePath();
  s.holes.push(hole);
  return new THREE.ExtrudeGeometry(s, { depth: 0.5, bevelEnabled: false, curveSegments: 12 });
}

export function createDomtoren(dom) {
  const g = new THREE.Group();
  g.name = 'domtoren';
  const stone = new THREE.MeshLambertMaterial({ color: new THREE.Color(...PALETTE.dom) });
  const stoneDark = new THREE.MeshLambertMaterial({ color: new THREE.Color(PALETTE.dom[0] * 0.85, PALETTE.dom[1] * 0.85, PALETTE.dom[2] * 0.85) });
  const roof = new THREE.MeshLambertMaterial({ color: new THREE.Color(...PALETTE.domRoof) });
  const dark = new THREE.MeshLambertMaterial({ color: 0x2c2a26 });
  const H = dom.height, base = dom.base;
  // Passage axis Domplein -> Pandhof (scene XZ unit vector). Local +Z is aligned to
  // it, so the tower faces are parallel/perpendicular to the nearest bridge deck and
  // the wharf street (axis is perpendicular to the canal tangent at that bridge).
  const ax = dom.axis ? dom.axis[0] : 1, az = dom.axis ? dom.axis[1] : 0;
  const ry = Math.atan2(ax, az);
  const P = Object.assign({ width: 6.8, spring: 4.0, apex: 7.4, block_h: 12 }, dom.passage || {});
  const add = (mesh, y) => { mesh.position.y = base + y; mesh.castShadow = true; mesh.receiveShadow = true; g.add(mesh); return mesh; };
  // r13 massing from the 3DBAG LoD2.2 tower (pand 0344100000039864): ~19.5 m square
  // footprint, two square stages, an open octagonal lantern and a crown to 112.5 m.
  const W1 = 19.0, W2 = 16.0, H1 = 50, H2 = 70, H3 = 96;
  // lower block (0..block_h) with the THROUGH-ARCH: Domplein side -> Pandhof side.
  // DoubleSide guards the vault faces against winding surprises; the hole is open at
  // both ends (no caps), so the passage is genuinely walkable/visible through.
  const passageMat = new THREE.MeshLambertMaterial({ color: new THREE.Color(...PALETTE.dom), side: THREE.DoubleSide });
  const block = add(new THREE.Mesh(passageBlockGeometry(W1, W1, P.block_h, P.width, P.spring), passageMat), 0);
  block.name = 'domtoren_passage';
  // paved floor inside the passage
  // passage paving: same red-pink brick as the street footpaths (PALETTE.street), not the tower stone
  const brickFloor = new THREE.MeshLambertMaterial({ color: new THREE.Color(...PALETTE.street) });
  const floor = add(new THREE.Mesh(new THREE.BoxGeometry(P.width - 0.04, 0.12, W1), brickFloor), 0.06);
  floor.name = 'domtoren_passage_floor';
  // archivolt rings on both faces — thick, proud and DARK so the opening reads
  // clearly against the light tower stone.
  const archivoltMat = new THREE.MeshLambertMaterial({ color: 0x3a332b });
  const ringGeo = archivoltGeometry(P.width, P.spring, 0.9);
  for (const side of [1, -1]) {
    const ring = new THREE.Mesh(ringGeo, archivoltMat);
    ring.position.set(0, base, side > 0 ? W1 / 2 - 0.1 : -W1 / 2 - 0.4);
    ring.castShadow = true; ring.name = 'domtoren_archivolt';
    g.add(ring);
  }
  // recessed lancet panel on all four faces of a square stage (dark = window depth)
  const lancet = (w, h) => {
    const sh = new THREE.Shape(); const r = w / 2;
    sh.moveTo(-r, 0); sh.lineTo(-r, h - r * 1.6); sh.quadraticCurveTo(-r, h - r * 0.4, 0, h);
    sh.quadraticCurveTo(r, h - r * 0.4, r, h - r * 1.6); sh.lineTo(r, 0); sh.closePath();
    return new THREE.ShapeGeometry(sh, 6);
  };
  const facePanels = (half, y0, w, h, xs) => {
    const geo = lancet(w, h);
    for (let k = 0; k < 4; k++) {
      const a = k * Math.PI / 2;
      for (const x of xs) {
        const m = new THREE.Mesh(geo, dark);
        m.position.set(Math.cos(a) * x + Math.sin(a) * (half + 0.03), base + y0, -Math.sin(a) * x + Math.cos(a) * (half + 0.03));
        m.rotation.y = a; g.add(m);
      }
    }
  };
  // stage 1 (block_h..H1): 19 m square, corner buttresses, two tall lancets per face
  add(new THREE.Mesh(new THREE.BoxGeometry(W1, H1 - P.block_h, W1), stone), P.block_h + (H1 - P.block_h) / 2);
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    add(new THREE.Mesh(new THREE.BoxGeometry(2.2, H1, 2.2), stoneDark), H1 / 2).position.set(sx * (W1 / 2 - 0.6), base + H1 / 2, sz * (W1 / 2 - 0.6));
  }
  facePanels(W1 / 2, 26, 2.6, 20, [-3.6, 3.6]);
  facePanels(W1 / 2, 14, 1.4, 6, [-5.2, 5.2]);
  // stage 2 (H1..H2): 16 m square set back, three tall lancets per face, clock
  add(new THREE.Mesh(new THREE.BoxGeometry(W2, H2 - H1, W2), stone), H1 + (H2 - H1) / 2);
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    add(new THREE.Mesh(new THREE.BoxGeometry(1.8, H2 - H1 + 4, 1.8), stoneDark), H1 + (H2 - H1 + 4) / 2).position.set(sx * (W2 / 2 - 0.4), base + H1 + (H2 - H1 + 4) / 2, sz * (W2 / 2 - 0.4));
  }
  facePanels(W2 / 2, 53, 2.2, 15, [-4.2, 0, 4.2]);
  const clock = new THREE.Mesh(new THREE.CircleGeometry(1.6, 20), new THREE.MeshLambertMaterial({ color: 0xe8e2d0 }));
  clock.position.set(0, base + 50.5 - 0.2, W1 / 2 + 0.05); clock.position.y = base + 47; g.add(clock);
  // cornices
  for (const [y, w] of [[P.block_h, W1 + 0.6], [H1, W1 + 0.8], [H2, W2 + 0.8]]) add(new THREE.Mesh(new THREE.BoxGeometry(w, 0.9, w), stoneDark), y);
  // corner pinnacles on stage 2 (the four little spires around the lantern)
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    const pin = add(new THREE.Mesh(new THREE.ConeGeometry(0.9, 9, 4), stone), H2 + 4 + 4.5);
    pin.position.set(sx * (W2 / 2 - 0.4), base + H2 + 4 + 4.5, sz * (W2 / 2 - 0.4)); pin.rotation.y = Math.PI / 4;
  }
  // open octagonal lantern H2..H3: plinth, 8 piers with tall openings between them, pinnacles
  const R3 = 6.6;
  add(new THREE.Mesh(new THREE.CylinderGeometry(R3 + 0.4, R3 + 0.4, 2, 8), stoneDark), H2 + 1).rotation.y = Math.PI / 8;
  const core = add(new THREE.Mesh(new THREE.CylinderGeometry(R3 - 1.2, R3 - 1.2, H3 - H2 - 2, 8), dark), H2 + 2 + (H3 - H2 - 2) / 2);
  core.rotation.y = Math.PI / 8;
  for (let i = 0; i < 8; i++) {
    const a = i / 8 * Math.PI * 2;
    const pier = add(new THREE.Mesh(new THREE.BoxGeometry(1.5, H3 - H2 - 2, 1.5), stone), H2 + 2 + (H3 - H2 - 2) / 2);
    pier.position.set(Math.cos(a) * R3, pier.position.y, Math.sin(a) * R3); pier.rotation.y = -a;
    const pn = add(new THREE.Mesh(new THREE.ConeGeometry(0.6, 5, 4), stone), H3 + 2.5);
    pn.position.set(Math.cos(a) * R3, pn.position.y, Math.sin(a) * R3);
  }
  // lantern tracery heads + top ring
  add(new THREE.Mesh(new THREE.CylinderGeometry(R3 + 0.3, R3 + 0.3, 3, 8, 1, true), stone), H3 - 1.5).rotation.y = Math.PI / 8;
  add(new THREE.Mesh(new THREE.CylinderGeometry(R3 + 0.6, R3 + 0.6, 0.8, 8), stoneDark), H3).rotation.y = Math.PI / 8;
  // crown H3..104: smaller octagon with openings, then the ogee roof and finial to 112.5
  add(new THREE.Mesh(new THREE.CylinderGeometry(4.0, 4.4, 8, 8), stone), H3 + 4).rotation.y = Math.PI / 8;
  for (let i = 0; i < 8; i++) {
    const a = i / 8 * Math.PI * 2;
    const open = new THREE.Mesh(new THREE.PlaneGeometry(1.4, 4.5), dark);
    open.position.set(Math.cos(a) * 4.25, base + H3 + 4.2, Math.sin(a) * 4.25);
    open.rotation.y = -a + Math.PI / 2; g.add(open);
  }
  add(new THREE.Mesh(new THREE.CylinderGeometry(4.6, 4.6, 0.6, 8), stoneDark), H3 + 8.3).rotation.y = Math.PI / 8;
  add(new THREE.Mesh(new THREE.SphereGeometry(3.6, 8, 6, 0, Math.PI * 2, 0, Math.PI / 2), roof), H3 + 8.6);
  add(new THREE.Mesh(new THREE.ConeGeometry(1.2, 4.6, 8), roof), H3 + 8.6 + 3.6 + 2.0 - 1.4);
  add(new THREE.Mesh(new THREE.SphereGeometry(0.4, 8, 6), roof), H - 0.4);
  g.position.set(dom.pos[0], 0, dom.pos[1]);
  g.rotation.y = ry;
  g.userData.passage = { axis: [ax, az], ry, width: P.width, spring: P.spring, apex: P.spring + P.width / 2, blockH: P.block_h };
  return g;
}