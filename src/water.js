import * as THREE from 'three';
import { LEVELS } from './config.js';

// Animated water: Lambert material (keeps scene lighting/shadows) with a gentle vertex ripple
// and a moving highlight injected via onBeforeCompile.
export function createWater(geometry) {
  const mat = new THREE.MeshLambertMaterial({ vertexColors: true });
  const uniforms = { uTime: { value: 0 } };
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uTime = uniforms.uTime;
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nuniform float uTime;\nvarying vec3 vWPos;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        float w1 = sin(position.x*0.35 + uTime*1.1) + cos(position.z*0.28 + uTime*0.9);
        transformed.y += w1*0.035;
        vWPos = position;`);
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform float uTime;\nvarying vec3 vWPos;')
      .replace('#include <color_fragment>', `#include <color_fragment>
        float rip = sin(vWPos.x*0.9 + uTime*1.6)*sin(vWPos.z*0.8 - uTime*1.2);
        float glint = smoothstep(0.75, 0.98, rip);
        diffuseColor.rgb += glint*0.10;
        diffuseColor.rgb += 0.02*sin(vWPos.x*0.15 + vWPos.z*0.12 + uTime*0.4);`);
  };
  const mesh = new THREE.Mesh(geometry, mat);
  mesh.name = 'water';
  mesh.position.y = 0; // geometry already at WATER_Z
  mesh.receiveShadow = true;
  return {
    mesh,
    update(t) { uniforms.uTime.value = t; },
  };
}