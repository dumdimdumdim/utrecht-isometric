// T1b: generate public/routes.json — 3D polylines whose vertex heights come from
// a downward raycast onto EACH route's OWN surface (water / werf terrace / bridge
// deck), not one flat value per canal point. Node-only: reads the baked bins and
// pilot.json, builds the same meshes as the runtime (loader + pilot modules) and
// raycasts them. No DOM, no network.
//
// Usage: node scripts/build_routes.mjs [out.json]
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import * as THREE from 'three';
import { geometryFromInterleaved } from '../src/loader.js';
import { createPilot } from '../src/pilot.js';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const DATA = path.join(ROOT, 'public', 'data');

export function buildRouteScene() {
  const pilot = JSON.parse(fs.readFileSync(path.join(DATA, 'pilot.json'), 'utf8'));
  const waterGeo = geometryFromInterleaved(new Float32Array(fs.readFileSync(path.join(DATA, 'water.bin')).buffer), false, 'surf');
  const water = new THREE.Mesh(waterGeo, new THREE.MeshBasicMaterial());
  water.name = 'water';
  water.updateMatrixWorld(true);
  const pilotLayer = createPilot(pilot);
  pilotLayer.group.updateMatrixWorld(true);
  const werf = pilotLayer.group.getObjectByName('werf');
  // BASE DEFECT (T2 territory, do not fix in src/pilot.js): the werf terrace
  // ribbons are geometrically down-wound while their attribute normals point up,
  // so FrontSide culls the terrace top from above in the live app. The surface
  // still exists at y=1.3; raycast it DoubleSide on this NODE-ONLY material copy
  // so route vertices seat on the real terrace plane.
  werf.material.side = THREE.DoubleSide;
  const bridge = pilotLayer.group.getObjectByName('bridge_Maartensbrug');
  const deck = bridge.children[0]; // deck box is the first child of createBridge
  return { pilot, water, werf, bridge, deck };
}

const downRay = new THREE.Raycaster(new THREE.Vector3(0, 60, 0), new THREE.Vector3(0, -1, 0), 0, 200);
export function surfaceY(mesh, x, z) {
  downRay.ray.origin.set(x, 60, z);
  const hits = downRay.intersectObject(mesh, false);
  if (!hits.length) throw new Error(`no surface hit at ${x.toFixed(1)},${z.toFixed(1)} on ${mesh.name || 'mesh'}`);
  return hits[0].point.y;
}

function buildRoutes() {
  const { pilot, water, werf, bridge, deck } = buildRouteScene();
  const frames = pilot.frames;
  const hw = pilot.canal_halfwidth, ww = pilot.wharf_width;

  // ---- boat: canal centerline extended >=150 m before AND after Maartensbrug ----
  // frames[0] is Maartensbrug (34,-146); the tangent there points downstream.
  const f0 = frames[0], fN = frames[frames.length - 1];
  // The canal bends on both sides of the pilot segment (NE upstream, W downstream),
  // so the extensions WALK the water: step along the current heading, slide along
  // the normal until a downward ray hits water, then adapt the heading. Keeps the
  // boat on its own surface through the bends without any axis assumption.
  const walk = (start, dir, steps, stepLen = 4) => {
    const pts = [];
    let px = start[0], pz = start[1];
    let dx = dir[0], dz = dir[1];
    for (let s = 0; s < steps; s++) {
      const nx = -dz, nz = dx;
      let hit = null;
      for (const o of [0, 2, -2, 4, -4, 6, -6, 8, -8, 10, -10]) {
        const cx = px + dx * stepLen + nx * o, cz = pz + dz * stepLen + nz * o;
        downRay.ray.origin.set(cx, 60, cz);
        const h = downRay.intersectObject(water, false);
        if (h.length) { hit = [cx, h[0].point.y, cz]; break; }
      }
      if (!hit) throw new Error(`walk lost water at step ${s} from ${px.toFixed(1)},${pz.toFixed(1)}`);
      const mx = hit[0] - px, mz = hit[2] - pz;
      const ml = Math.hypot(mx, mz) || 1;
      dx = 0.65 * dx + 0.35 * (mx / ml); dz = 0.65 * dz + 0.35 * (mz / ml);
      const dl = Math.hypot(dx, dz) || 1; dx /= dl; dz /= dl;
      px = hit[0]; pz = hit[2];
      pts.push(hit);
    }
    return pts;
  };
  const t0 = [f0.tx, f0.tz], tN = [fN.tx, fN.tz];
  const l0 = Math.hypot(...t0), lN = Math.hypot(...tN);
  const up = walk([f0.x, f0.z], [-t0[0] / l0, -t0[1] / l0], 40);
  const down = walk([fN.x, fN.z], [tN[0] / lN, tN[1] / lN], 40);
  const boat = [];
  for (let i = up.length - 1; i >= 0; i--) boat.push(up[i]);
  for (const f of frames) boat.push([f.x, surfaceY(water, f.x, f.z), f.z]);
  boat.push(...down);

  // ---- pedestrian: werf terrace mid-line on the +bank side ----
  // skip the end frames: their terrace quads start/end exactly at the frame, so a
  // ray on the boundary edge can miss by a float epsilon
  const ped = frames.slice(1, -1).map((f, k) => {
    const i = k + 1;
    const inner = pilot.banks ? pilot.banks[i][0] : hw;
    const off = inner + ww / 2;
    const x = f.x + f.nx * off, z = f.z + f.nz * off;
    return [x, surfaceY(werf, x, z), z];
  });

  // ---- cyclist: across the Maartensbrug deck (local X = span), on the deck top ----
  const span = hw * 2 + 3;
  const cyc = [];
  const local = new THREE.Vector3();
  for (let x = -span / 2 + 0.8; x <= span / 2 - 0.8; x += 0.5) {
    local.set(x, 10, 0);
    bridge.localToWorld(local);
    cyc.push([local.x, surfaceY(deck, local.x, local.z), local.z]);
  }

  return {
    note: 'Heights raycast down onto each route\'s own surface (water.bin / pilot werf / Maartensbrug deck). Boat height = sprite hull+cabin above water for clearance checks.',
    routes: [
      { id: 'boat', surface: 'water', speed: 2.0, height: 1.2, points: boat },
      { id: 'cyclist', surface: 'street', speed: 4.0, height: 1.8, points: cyc },
      { id: 'pedestrian', surface: 'werf', speed: 1.3, height: 1.7, points: ped },
    ],
  };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const out = process.argv[2] || path.join(ROOT, 'public', 'routes.json');
  const doc = buildRoutes();
  fs.writeFileSync(out, JSON.stringify(doc));
  const n = doc.routes.map(r => `${r.id}:${r.points.length}`).join(' ');
  console.log(`routes -> ${out} (${n} vertices)`);
}
