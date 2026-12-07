// Round 2 (item 6): brick-red paving and red cycle lanes get a red-black noisy texture, computed
// in the shader from world position (0.22 x 0.11 m pavers, running bond), no texture files.
// Only fragments whose vertex colour is the red 'brick' paving are touched.
import * as THREE from 'three';
export const PAVER_TEXTURE = false;   // round 3: flat colours only (no markings, no pattern)
export function createStreetMaterial() {
  const m = new THREE.MeshLambertMaterial({ vertexColors: true });
  if (!PAVER_TEXTURE) return m;
  m.onBeforeCompile = (sh) => {
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vPavePos;')
      .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\nvPavePos = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', `#include <common>
varying vec3 vPavePos;
float paveHash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
if (diffuseColor.r > diffuseColor.g * 1.7 && diffuseColor.r > diffuseColor.b * 2.0) {
  vec2 q = vPavePos.xz / vec2(0.22, 0.11);
  q.x += mod(floor(q.y), 2.0) * 0.5;                     // running bond
  vec2 cell = floor(q); vec2 f = fract(q);
  float n = paveHash(cell);
  vec3 c = diffuseColor.rgb * (0.78 + 0.32 * n);         // red pavers, each a slightly different tone
  if (n > 0.86) c = diffuseColor.rgb * vec3(0.30, 0.24, 0.24);   // scattered near-black pavers
  float joint = step(0.92, f.x) + step(0.88, f.y);
  c = mix(c, diffuseColor.rgb * 0.55, clamp(joint, 0.0, 1.0) * 0.6);
  diffuseColor.rgb = c;
}`);
  };
  return m;
}
