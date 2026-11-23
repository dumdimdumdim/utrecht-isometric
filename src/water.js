import * as THREE from 'three';
import { PALETTE } from './config.js';

// Pocket City style: flat opaque turquoise water — no ripple, no glint, no gradient.
// The baked vertex albedo is light-calibrated (config.js); a tiny blue emissive lifts
// the teal to the r7 reference #9CD4CC without needing a runaway blue albedo channel.
export function createWater(geometry) {
  const mat = new THREE.MeshLambertMaterial({ vertexColors: true });
  mat.emissive.setRGB(...PALETTE.waterEmissive);
  const mesh = new THREE.Mesh(geometry, mat);
  mesh.name = 'water';
  mesh.position.y = 0; // geometry already at WATER_Z
  mesh.receiveShadow = true;
  return {
    mesh,
    update() {},
  };
}