import * as THREE from 'three';
import { LEVELS } from './config.js';

// Animated water: Lambert material (keeps scene lighting/shadows) with a gentle vertex ripple
// and a moving highlight injected via onBeforeCompile.
export function createWater(geometry) {
  // Pocket City: flat opaque teal water — no ripple, no glint, no gradient.
  const mat = new THREE.MeshLambertMaterial({ vertexColors: true });
  const mesh = new THREE.Mesh(geometry, mat);
  mesh.name = 'water';
  mesh.position.y = 0; // geometry already at WATER_Z
  mesh.receiveShadow = true;
  return {
    mesh,
    update() {},
  };
}