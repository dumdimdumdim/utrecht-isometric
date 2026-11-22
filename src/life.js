import * as THREE from 'three';
import { sampleCurve, smoothCurve, hash01, clamp } from './geo.js';
import { PALETTE, LEVELS } from './config.js';

// Animated, clearly stylised scale figures: boats on the Oudegracht, people + bikes on the werf/quay.
export class Life {
  constructor(scene, pilot) {
    this.group = new THREE.Group();
    this.group.name = 'life';
    scene.add(this.group);
    this.pilot = pilot;
    this.hw = pilot.canal_halfwidth; this.ww = pilot.wharf_width;
    this.wy = pilot.levels.wharf; this.sy = pilot.levels.street; this.waterY = pilot.levels.water;
    // People/bikes walk only the built pilot wharf/quay (same segment as pilot.js),
    // never the full canal — outside the pilot there is no terrace, so figures would
    // stand on open water. Boats stay on the full boat_route (they belong on the water).
    const seg = pilot.pilot_segment || [0, pilot.centerline.length - 1];
    const pilotLine = pilot.centerline.slice(seg[0], seg[1] + 1);
    this.frames = sampleCurve(smoothCurve(pilotLine, 10), 1.6);
    this.total = this.frames.total;
    this.route = sampleCurve(smoothCurve(pilot.boat_route, 10), 2);
    this.routeTotal = this.route.total;
    this._m = new THREE.Matrix4(); this._q = new THREE.Quaternion();
    this._p = new THREE.Vector3(); this._s = new THREE.Vector3(1, 1, 1);
    this._e = new THREE.Euler(); this._c = new THREE.Color();
    this.enabled = true;
    this.motion = true;
    this._buildPeople();
    this._buildBikes();
    this._buildBoats();
  }
  frameAt(s, frames, total) {
    s = ((s % total) + total) % total;
    const i = clamp(Math.round(s / total * (frames.length - 1)), 0, frames.length - 1);
    return frames[i];
  }
  _buildPeople() {
    const N = 56;
    const geo = new THREE.CapsuleGeometry(0.22, 1.0, 3, 6);
    geo.translate(0, 0.72, 0);
    const mat = new THREE.MeshLambertMaterial({});
    this.people = new THREE.InstancedMesh(geo, mat, N);
    this.people.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.people.castShadow = true; this.people.frustumCulled = false;
    this.peopleData = [];
    for (let i = 0; i < N; i++) {
      const onWharf = hash01(i * 3 + 1) < 0.55;
      const side = hash01(i * 5 + 2) < 0.5 ? 1 : -1;
      const level = onWharf ? this.wy : this.sy;
      const offset = side * (onWharf ? this.hw + this.ww * 0.5 : this.hw + this.ww + 1.6);
      this.peopleData.push({ s0: hash01(i) * this.total, speed: (0.7 + hash01(i * 7) * 0.9) * (hash01(i * 11) < 0.5 ? 1 : -1), offset, level, bob: hash01(i * 13) * 6 });
      const cc = PALETTE.person[Math.floor(hash01(i * 17) * PALETTE.person.length)];
      this._c.setRGB(cc[0], cc[1], cc[2]); this.people.setColorAt(i, this._c);
    }
    this.group.add(this.people);
  }
  _buildBikes() {
    const N = 10;
    const geos = [];
    const frame = new THREE.BoxGeometry(0.18, 0.5, 1.5); frame.translate(0, 0.55, 0); geos.push(frame);
    for (const zz of [-0.6, 0.6]) { const w = new THREE.CylinderGeometry(0.32, 0.32, 0.08, 10); w.rotateZ(Math.PI / 2); w.translate(0, 0.32, zz); geos.push(w); }
    const rider = new THREE.CapsuleGeometry(0.2, 0.6, 3, 6); rider.translate(0, 1.15, -0.1); geos.push(rider);
    const geo = mergeGeos(geos);
    const mat = new THREE.MeshLambertMaterial({ color: 0x33383d });
    this.bikes = new THREE.InstancedMesh(geo, mat, N);
    this.bikes.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.bikes.castShadow = true; this.bikes.frustumCulled = false;
    this.bikeData = [];
    for (let i = 0; i < N; i++) {
      const side = hash01(i * 5 + 9) < 0.5 ? 1 : -1;
      this.bikeData.push({ s0: hash01(i * 2) * this.total, speed: (3 + hash01(i * 3) * 2) * (side > 0 ? 1 : -1), offset: side * (this.hw + this.ww + 2.4), level: this.sy });
    }
    this.group.add(this.bikes);
  }
  _buildBoats() {
    this.boats = [];
    const N = 5;
    for (let i = 0; i < N; i++) {
      const g = new THREE.Group();
      const cc = PALETTE.boat[i % PALETTE.boat.length];
      const hullMat = new THREE.MeshLambertMaterial({ color: new THREE.Color(cc[0], cc[1], cc[2]) });
      const hull = new THREE.Mesh(new THREE.BoxGeometry(1.7, 0.5, 6), hullMat);
      hull.position.y = 0.25; hull.castShadow = true; g.add(hull);
      const bow = new THREE.Mesh(new THREE.ConeGeometry(0.85, 1.6, 4), hullMat);
      bow.rotation.x = Math.PI / 2; bow.rotation.y = Math.PI / 4; bow.position.set(0, 0.25, 3.6); g.add(bow);
      const cabin = new THREE.Mesh(new THREE.BoxGeometry(1.3, 0.7, 2.4), new THREE.MeshLambertMaterial({ color: 0xd8d2c4 }));
      cabin.position.set(0, 0.85, -0.6); cabin.castShadow = true; g.add(cabin);
      this.group.add(g);
      this.boats.push({ g, s0: hash01(i * 4) * this.routeTotal, speed: (1.8 + hash01(i * 6) * 1.4), dir: i % 2 ? 1 : -1, lane: (hash01(i * 8) - 0.5) * (this.hw * 0.9) });
    }
  }
  // Fewer active figures when zoomed out (overview); full detail near the pilot.
  setActivity(zoom) {
    const act = clamp((zoom - 1) / 20, 0.2, 1);
    this.people.count = Math.round(this.peopleData.length * act);
    this.bikes.count = Math.round(this.bikeData.length * act);
  }
  update(t) {
    if (!this.enabled) { this.group.visible = false; return; }
    this.group.visible = true;
    const tt = this.motion ? t : 0; // motion off → freeze figures in place (still visible)
    // people
    for (let i = 0; i < this.peopleData.length; i++) {
      const d = this.peopleData[i];
      const f = this.frameAt(d.s0 + d.speed * tt, this.frames, this.total);
      const bob = Math.sin(tt * 6 + d.bob) * 0.04;
      this._p.set(f.x + f.nx * d.offset, d.level + bob, f.z + f.nz * d.offset);
      this._e.set(0, Math.atan2(f.tx * Math.sign(d.speed), f.tz * Math.sign(d.speed)), 0);
      this._q.setFromEuler(this._e);
      this._m.compose(this._p, this._q, this._s); this.people.setMatrixAt(i, this._m);
    }
    this.people.instanceMatrix.needsUpdate = true;
    // bikes
    for (let i = 0; i < this.bikeData.length; i++) {
      const d = this.bikeData[i];
      const f = this.frameAt(d.s0 + d.speed * tt, this.frames, this.total);
      this._p.set(f.x + f.nx * d.offset, d.level, f.z + f.nz * d.offset);
      this._e.set(0, Math.atan2(f.tx * Math.sign(d.speed), f.tz * Math.sign(d.speed)), 0);
      this._q.setFromEuler(this._e);
      this._m.compose(this._p, this._q, this._s); this.bikes.setMatrixAt(i, this._m);
    }
    this.bikes.instanceMatrix.needsUpdate = true;
    // boats (ping-pong along route)
    for (const b of this.boats) {
      const span = this.routeTotal;
      let s = (b.s0 + b.speed * tt * b.dir) % (2 * span);
      if (s < 0) s += 2 * span;
      const forward = s < span;
      const ss = forward ? s : 2 * span - s;
      const f = this.frameAt(ss, this.route, this.routeTotal);
      const dir = forward ? b.dir : -b.dir;
      this._p.set(f.x + f.nx * b.lane, this.waterY + 0.05 + Math.sin(tt * 1.5 + b.s0) * 0.03, f.z + f.nz * b.lane);
      this._e.set(0, Math.atan2(f.tx * dir, f.tz * dir), 0);
      this._q.setFromEuler(this._e);
      b.g.position.copy(this._p); b.g.quaternion.copy(this._q);
    }
  }
}

function mergeGeos(geos) {
  let vc = 0; for (const g of geos) vc += g.attributes.position.count;
  const p = new Float32Array(vc * 3), n = new Float32Array(vc * 3);
  let o = 0;
  for (const g of geos) { p.set(g.attributes.position.array, o * 3); n.set(g.attributes.normal.array, o * 3); o += g.attributes.position.count; }
  const out = new THREE.BufferGeometry();
  out.setAttribute('position', new THREE.BufferAttribute(p, 3));
  out.setAttribute('normal', new THREE.BufferAttribute(n, 3));
  return out;
}