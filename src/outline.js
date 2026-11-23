import * as THREE from 'three';

// r8 illustrated-map contours: ONE fullscreen post-pass over the rendered frame.
// The reference (Amsterdam canal map) draws thin warm ink lines around objects.
// r7 used a symmetric 3x3 max-diff which inked BOTH pixels of every boundary →
// 2-texel strokes + halos. r8 detects SINGLE-SIDED edges: ink only the pixel on
// the darker side of a luma step (up > 1.5*down), plus object-side alpha
// silhouettes, plus a DEPTH discontinuity term (r8.1) so objects get a clean ink
// contour even where adjacent tones match (cream tower vs cream wall) — the luma
// term alone missed those. Depth ink lands on the NEARER surface's boundary pixel
// (one texel, no halo on the far side / paper). Soft shading gradients (PCF shadow
// edges, crown modelling) stay below the raised threshold window → no ink inside
// shadows; the depth threshold is zoom-adaptive (metres) so roof slopes never
// self-ink at city scale.
// Perf: +1 draw call, no extra geometry pass, no per-object line meshes — the
// LOD/facade gates are untouched (hidden windows simply produce no edges).
// Runs inside renderNow(), so on-demand rendering stays intact (idle = 0 passes).
// The frame is rendered into a linear MSAA target (+ resolved depth texture); the
// post shader encodes sRGB itself and outputs premultiplied alpha so the cream CSS
// paper shows through.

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
uniform sampler2D tDepth;
uniform vec2 texel;
uniform vec2 nearFar;    // camera near/far (ortho depth is linear in [0,1])
uniform float depthThr;  // min depth jump (metres) that counts as an object edge
uniform vec3 lineColor;  // linear-space ink
uniform vec2 threshold;  // smoothstep window on sRGB-luma difference
uniform float strength;  // max ink coverage

vec3 toSRGB(vec3 c) {
  return mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}
float luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
float viewZ(vec2 uv) {
  float d = texture2D(tDepth, uv).x;
  return nearFar.x + d * (nearFar.y - nearFar.x);
}

void main() {
  vec4 c = texture2D(tScene, vUv);
  float l0 = luma(toSRGB(c.rgb / max(c.a, 1e-4)));
  float up = 0.0;    // brightest brighter neighbour (luma step up)
  float dn = 0.0;    // brightest darker neighbour (luma step down)
  float aMin = 1.0;  // most transparent neighbour alpha
  for (int i = -1; i <= 1; i++) {
    for (int j = -1; j <= 1; j++) {
      if (i == 0 && j == 0) continue;
      vec4 s = texture2D(tScene, vUv + vec2(float(i), float(j)) * texel);
      float l = luma(toSRGB(s.rgb / max(s.a, 1e-4)));
      up = max(up, l - l0);
      dn = max(dn, l0 - l);
      aMin = min(aMin, s.a);
    }
  }
  // single-sided rule: only the darker-side pixel of a boundary gets ink, so a
  // boundary is ONE texel wide (r7's symmetric max inked both sides → doubles).
  float lumEdge = (up > dn * 1.5) ? up : 0.0;
  // silhouette against the paper: ink the object-side pixel (more opaque centre),
  // never the paper side → no cream halo around the map
  float silEdge = (c.a > 0.5 && aMin < c.a - 0.3) ? (c.a - aMin) * 0.45 : 0.0;
  // depth discontinuity: ink the nearer surface's boundary pixel (4-neighbour).
  // Paper (a≈0) never gets ink; jumps below depthThr (roof slope per texel,
  // window insets) are ignored. Normalised into the luma threshold window.
  float z0 = viewZ(vUv);
  float jump = 0.0;
  jump = max(jump, viewZ(vUv + vec2(texel.x, 0.0)) - z0);
  jump = max(jump, viewZ(vUv - vec2(texel.x, 0.0)) - z0);
  jump = max(jump, viewZ(vUv + vec2(0.0, texel.y)) - z0);
  jump = max(jump, viewZ(vUv - vec2(0.0, texel.y)) - z0);
  float depthEdge = (c.a > 0.5) ? smoothstep(depthThr, depthThr * 2.5, jump) * 0.16 : 0.0;
  float d = max(max(lumEdge, silEdge), depthEdge);
  float k = smoothstep(threshold.x, threshold.y, d) * strength;
  // premultiplied "over" of the ink line onto the frame (works for a<1 too)
  float a = c.a * (1.0 - k) + k;
  vec3 rgb = c.rgb * (1.0 - k) + lineColor * k;
  gl_FragColor = vec4(toSRGB(rgb / max(a, 1e-4)) * a, a);
}`;

export function createOutlinePass(renderer, scene, camera) {
  const samples = Math.min(4, renderer.capabilities.maxSamples || 0);
  const rt = new THREE.WebGLRenderTarget(4, 4, { samples, depthBuffer: true });
  // resolved depth texture (r8.1): object-boundary ink even where tones match.
  // Multisample colour + depth resolve in one blit — no extra geometry pass.
  rt.depthTexture = new THREE.DepthTexture(4, 4);
  rt.depthTexture.type = THREE.UnsignedIntType;
  // linear storage (NoColorSpace): scene renders linear into the target, the
  // post shader does the sRGB encode — avoids double conversion on screen.
  const uniforms = {
    tScene: { value: rt.texture },
    tDepth: { value: rt.depthTexture },
    texel: { value: new THREE.Vector2(0.25, 0.25) },
    nearFar: { value: new THREE.Vector2(camera.near, camera.far) },
    depthThr: { value: 0.6 },
    // warm dark-brown ink, like the reference (#5A4038), kept slightly soft
    lineColor: { value: new THREE.Color(0x5a4038).convertSRGBToLinear() },
    // raised window: skips soft PCF-shadow gradients and gentle crown modelling,
    // inks only real object boundaries (thin, even, warm)
    threshold: { value: new THREE.Vector2(0.05, 0.14) },
    strength: { value: 0.5 },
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
      if (rt.depthTexture) {
        rt.depthTexture.image.width = Math.max(2, w);
        rt.depthTexture.image.height = Math.max(2, h);
        rt.depthTexture.needsUpdate = true;
      }
      uniforms.texel.value.set(1 / Math.max(2, w), 1 / Math.max(2, h));
    },
    render() {
      if (!this.enabled) { renderer.render(scene, camera); return; }
      uniforms.nearFar.value.set(camera.near, camera.far);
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