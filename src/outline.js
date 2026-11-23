import * as THREE from 'three';

// r7 illustrated-map contours: ONE fullscreen post-pass over the rendered frame.
// The reference (Amsterdam canal map) draws thin warm ink lines around objects.
// We detect screen-space boundaries (sRGB-luma difference + alpha silhouette)
// with a 3x3 neighbourhood and composite a 1-texel warm line over the frame.
// Perf: +1 draw call, no extra geometry pass, no per-object line meshes — the
// LOD/facade gates are untouched (hidden windows simply produce no edges).
// Runs inside renderNow(), so on-demand rendering stays intact (idle = 0 passes).
// The frame is rendered into a linear MSAA target; the post shader encodes sRGB
// itself and outputs premultiplied alpha so the cream CSS paper shows through.

const VERT = /* glsl */`
varying vec2 vUv;
void main() {
  vUv = uv;
  gl_Position = vec4(position.xy, 0.0, 1.0);
}`;

const FRAG = /* glsl */`
precision highp float;
varying vec2 vUv;
uniform sampler2D tScene;
uniform vec2 texel;
uniform vec3 lineColor;  // linear-space ink
uniform vec2 threshold;  // smoothstep window on sRGB-luma difference
uniform float strength;  // max ink coverage

vec3 toSRGB(vec3 c) {
  return mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}
float luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }

void main() {
  vec4 c = texture2D(tScene, vUv);
  float l0 = luma(toSRGB(c.rgb / max(c.a, 1e-4)));
  float d = 0.0;
  for (int i = -1; i <= 1; i++) {
    for (int j = -1; j <= 1; j++) {
      if (i == 0 && j == 0) continue;
      vec4 s = texture2D(tScene, vUv + vec2(float(i), float(j)) * texel);
      float l = luma(toSRGB(s.rgb / max(s.a, 1e-4)));
      d = max(d, abs(l - l0));
      d = max(d, abs(s.a - c.a));  // object silhouette against the paper
    }
  }
  float k = smoothstep(threshold.x, threshold.y, d) * strength;
  // premultiplied "over" of the ink line onto the frame (works for a<1 too)
  float a = c.a * (1.0 - k) + k;
  vec3 rgb = c.rgb * (1.0 - k) + lineColor * k;
  gl_FragColor = vec4(toSRGB(rgb / max(a, 1e-4)) * a, a);
}`;

export function createOutlinePass(renderer, scene, camera) {
  const samples = Math.min(4, renderer.capabilities.maxSamples || 0);
  const rt = new THREE.WebGLRenderTarget(4, 4, { samples, depthBuffer: true });
  // linear storage (NoColorSpace): scene renders linear into the target, the
  // post shader does the sRGB encode — avoids double conversion on screen.
  const uniforms = {
    tScene: { value: rt.texture },
    texel: { value: new THREE.Vector2(0.25, 0.25) },
    // warm dark-brown ink, like the reference (#5A4038), kept slightly soft
    lineColor: { value: new THREE.Color(0x5a4038).convertSRGBToLinear() },
    threshold: { value: new THREE.Vector2(0.035, 0.11) },
    strength: { value: 0.55 },
  };
  const mat = new THREE.ShaderMaterial({
    uniforms, vertexShader: VERT, fragmentShader: FRAG,
    depthTest: false, depthWrite: false,
  });
  const postScene = new THREE.Scene();
  const postCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  postScene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), mat));

  return {
    uniforms,
    enabled: true,
    setSize(w, h) {
      rt.setSize(Math.max(2, w), Math.max(2, h));
      uniforms.texel.value.set(1 / Math.max(2, w), 1 / Math.max(2, h));
    },
    render() {
      if (!this.enabled) { renderer.render(scene, camera); return; }
      renderer.setRenderTarget(rt);
      renderer.render(scene, camera);
      renderer.setRenderTarget(null);
      renderer.render(postScene, postCam);
    },
    dispose() {
      rt.dispose(); mat.dispose();
      postScene.children[0].geometry.dispose();
    },
  };
}