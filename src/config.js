// Pure configuration: palette, levels, camera presets. No three imports (node-testable).
// Visible build tag so a stale browser tab is immediately obvious to the user.
export const BUILD = 'r7 · 2026-11-23';
// r7 pastel-paper palette (Amsterdam illustrated-map reference): lighter, dustier
// brick-pinks/creams/powder-blues, lavender-gray + soft terracotta roofs, calm mint
// canals, warm sand streets, soft green + muted autumn crowns. Thin warm object
// contours are drawn by src/outline.js (one fullscreen post-pass, +1 draw call).
// IMPORTANT — these are LIGHT-CALIBRATED albedos, not display colours. The r7 soft rig
// (hemi f7f1e4/d8cdb8 @1.6, dir fff6e8 @0.6 from (380,620,260), fill ece6f6 @0.3,
// Lambert /PI, NoToneMapping, sRGB output) gives per-orientation light factors
// (measured with white-plane QA, __APP.lightFactors()):
//   horizontal L_h=(0.661,0.622,0.556), sunlit vertical L_vb=(0.526,0.484,0.412),
//   shaded vertical L_vd=(0.483,0.447,0.398), vertical avg≈(0.505,0.466,0.405),
//   crown avg≈(0.594,0.553,0.484). Face contrast h/vb≈1.26, vb/vd≈1.09 (soft).
// albedo = linear(targetRGB) / L(orientation), so the RENDERED pixel matches the
// reference hex below. Values >1 are intentional (vertical faces get ~76% light).
// Rendered targets documented per entry: walls bright face / shaded face ≈ 92%.
export const PALETTE = {
  // baked order w0..w7, spare accents w8..w10
  walls: [[1.098,0.668,0.569],[1.225,0.820,0.657],[0.805,1.002,1.309],[1.564,1.571,1.498],
          [1.026,0.594,0.464],[1.347,1.027,0.963],[1.475,1.193,1.192],[1.579,1.525,1.340],
          [1.252,0.831,0.773],[0.889,1.115,1.434],[1.319,1.002,1.135]],
  //   w0 #C89A85 dusty brick  w1 #D2A98E pale terracotta  w2 #AEB9C2 powder blue  w3 #EAE2CE cream
  //   w4 #C29279 muted brick  w5 #DBBBA9 blush  w6 #E4C8BA pale pink  w7 #EBDFC4 warm sand
  //   w8 #D4AA99 rose  w9 #B6C2CA blue-gray  w10 #D9B9B6 mauve
  roofs: [[0.600,0.621,0.801],[0.503,0.520,0.686],[0.699,0.716,0.904],
          [0.924,0.565,0.457],[0.816,0.476,0.363],[0.569,0.589,0.761]],
  //   r0 #A9A7B2 lavender slate  r1 #9C9AA6 mid slate  r2 #B5B2BC light slate
  //   r3 #CDA08A soft terracotta  r4 #C2947C muted terracotta  r5 #A5A3AE slate
  water: [0.503,1.058,1.050],     // renders #9CD4CC calm mint (blue lifted by waterEmissive)
  waterEmissive: [0.0,0.0,0.02],  // added in water.js: teal without runaway albedo
  waterDeep: [0.397,0.908,0.890], // renders #8CC6BE
  street: [1.050,0.982,0.841],    // renders #D9CDB6 warm sand paving
  street2: [0.924,0.847,0.723],   // renders #CDC0AA secondary paving (baked color2)
  green: [0.788,1.047,0.632],     // renders #BFD3A0 soft park green
  green2: [0.640,0.867,0.517],    // renders #AEC292 deeper park green (baked color2)
  ground: [1.221,1.186,0.993],    // renders #E8DFC4 cream terrain
  wharf: [0.854,0.613,0.472],     // renders #C6A68C brick werf terrace
  werfmuur: [0.882,0.563,0.415],  // renders #B28C72 brick quay wall (vertical)
  stone: [1.017,0.847,0.668],     // renders #D6C0A4 warm brick-stone coping/stairs/bridges
  trunk: [0.536,0.335,0.188],     // renders #8E6E4E
  crown: [[0.492,0.805,0.388],[0.601,0.931,0.431],[0.402,0.690,0.310],[0.713,1.056,0.525],
          [1.133,0.618,0.275],[1.040,0.520,0.211]],
  //   c0 #93B278  c1 #A1BE7E  c2 #86A66C  c3 #AEC98A  c4 #D69E66 autumn  c5 #CE925A autumn
  window: [0.136,0.200,0.198],    // renders #4A5650 soft dark teal glass
  windowLit: [1.760,1.700,1.332], // renders #F2E6C2 warm lit window
  door: [0.309,0.230,0.169],      // renders #6E5C4A
  boat: [[0.835,0.396,0.350],[0.397,0.597,0.993],[0.489,0.734,0.429],[1.083,1.014,0.801]],
  //   #C4887A muted red  #8CA4C4 powder blue  #9AB486 sage  #DCD0B2 cream
  person: [[1.045,0.546,0.533],[0.504,0.798,1.426],[1.600,1.537,1.184],[0.659,1.080,0.689],[0.950,0.755,1.302]],
  dom: [1.390,1.355,1.184],       // renders #DAD0B8 tower stone (vertical)
  domRoof: [0.587,0.735,1.019],   // renders #949EAC pale slate spire
};
// Baked .bin colours were written with the previous beige palette; remap them to the
// reference palette at load time (no reprocess needed). Keys = old rgb, values = new rgb.
// NOTE: wall and roof key sets OVERLAP ((0.659,0.424,0.329) and (0.847,0.784,0.659) are
// baked in both) — loader.js keeps SEPARATE maps per surface kind so walls never get
// roof colours. Order of walls/roofs entries matches the baked palette order.
export const LEGACY = {
  walls: [[0.659,0.424,0.329],[0.612,0.408,0.314],[0.706,0.659,0.659],[0.612,0.565,0.565],
          [0.847,0.784,0.565],[0.910,0.863,0.753],[0.937,0.902,0.816],[0.847,0.784,0.659],
          [0.800,0.560,0.560],[0.560,0.620,0.700],[0.760,0.600,0.620]],
  roofs: [[0.612,0.612,0.612],[0.565,0.565,0.533],[0.659,0.659,0.627],
          [0.659,0.424,0.329],[0.690,0.471,0.345],[0.847,0.800,0.659]],
  water: [0.420,0.720,0.720], waterDeep: [0.360,0.660,0.660],
  street: [0.800,0.700,0.620], street2: [0.740,0.640,0.560],
  green: [0.659,0.753,0.565], green2: [0.565,0.659,0.424],
  ground: [0.930,0.890,0.800],
  wharf: [0.800,0.753,0.659], werfmuur: [0.612,0.533,0.471], stone: [0.800,0.769,0.702],
  crown: [[0.659,0.753,0.565],[0.565,0.659,0.424],[0.518,0.612,0.424],[0.471,0.565,0.376],
          [0.850,0.550,0.250],[0.800,0.450,0.200]],
  window: [0.227,0.267,0.251], door: [0.353,0.290,0.227],
};
export const LEVELS = { water: 0.5, wharf: 1.3, street: 3.0 };
export const TRANSFORM = { origin_rd: [136680, 455680], origin_nap: 0 };
export const CELL = 250;

// Camera presets (orthographic). position = camera location, target = look-at, zoom = ortho half-height in metres.
export const VIEWS = {
  overview: { position: [620, 640, 620], target: [0, 0, -120], zoom: 760, label: "Общий вид" },
  pilot:    { position: [46, 78, -168], target: [-2, 1.2, -208], zoom: 40, label: "Oudegracht · werf" },
  dom:      { position: [255, 62, -201], target: [97.5, 7, -175], zoom: 62, label: "Domplein · passage" },
};

export const LOD = { facadeRadius: 260, treeRadius: 700, cellRadius: 1500, farCellRadius: 2600 };