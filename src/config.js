// Pure configuration: palette, levels, camera presets. No three imports (node-testable).
// Visible build tag so a stale browser tab is immediately obvious to the user.
export const BUILD = 'r6.1 · 2026-11-23';
// Reference palette (Amsterdam-style muted brick illustration): brick reds/pinks/blues,
// continuous slate + terracotta roofs, turquoise canals, brick quays, cream ground,
// green + autumn crowns.
// IMPORTANT — these are LIGHT-CALIBRATED albedos, not display colours. The scene rig
// (hemi f2ead8/b8a888 @1.15, dir fff4e0 @0.7 from (380,620,260), fill e8e0f0 @0.35,
// Lambert /PI, NoToneMapping, sRGB output) gives per-orientation light factors:
//   horizontal L_h=(0.532,0.489,0.418), sunlit vertical L_vb=(0.353,0.316,0.248),
//   shaded vertical L_vd=(0.308,0.275,0.233).
// albedo = linear(targetRGB) / L(orientation), so the RENDERED pixel matches the
// reference hex below. Values >1 are intentional (vertical faces get ~35% light).
// Rendered targets documented per entry: walls bright face / shaded face ≈ 86%.
export const PALETTE = {
  // baked order w0..w7, spare accents w8..w10
  walls: [[0.995,0.466,0.341],[1.228,0.617,0.452],[0.765,1.039,1.419],[1.943,1.934,1.843],
          [0.941,0.457,0.324],[1.616,1.024,0.947],[1.823,1.241,1.231],[2.046,1.851,1.581],
          [1.457,0.805,0.758],[0.914,1.241,1.753],[1.653,1.114,1.419]],
  //   w0 #A06B52 brick   w1 #B07A5E terracotta  w2 #8E9BA0 slate-blue  w3 #D8CDB4 cream
  //   w4 #9C6A50 deep brick  w5 #C79A85 dusty pink  w6 #D2A896 pale pink  w7 #DDC9A8 warm sand
  //   w8 #BE8A78 rose  w9 #9AA8B0 blue  w10 #C9A0A0 mauve
  roofs: [[0.341,0.344,0.373],[0.260,0.261,0.280],[0.420,0.419,0.433],
          [0.869,0.371,0.256],[0.736,0.319,0.212],[0.316,0.319,0.324]],
  //   r0 #76726E warm slate  r1 #686460 dark slate  r2 #827D76 light slate
  //   r3 #B5765C terracotta  r4 #A86E54 deep terracotta  r5 #726E67 slate
  water: [0.478,0.992,1.0],       // renders #8AB9B2 (blue channel lifted by waterEmissive)
  waterEmissive: [0.0,0.0,0.027], // added in water.js: teal without >1 albedo
  waterDeep: [0.353,0.844,0.912], // renders #78ACA6
  street: [1.038,0.934,0.795],    // renders #C4B49C warm paving
  street2: [0.891,0.790,0.657],   // renders #B7A78F secondary paving (baked color2)
  green: [0.746,0.992,0.647],     // renders #A9B98E park green
  green2: [0.557,0.801,0.482],    // renders #94A87C darker park green (baked color2)
  ground: [1.291,1.235,0.936],    // renders #D8CCA8 cream terrain
  wharf: [0.816,0.520,0.373],     // renders #B08A6E brick werf terrace
  werfmuur: [0.977,0.548,0.406],  // renders #9A7058 brick quay wall (vertical)
  stone: [1.038,0.801,0.589],     // renders #C4A888 warm brick-stone coping/stairs/bridges
  trunk: [0.589,0.346,0.176],     // renders #7A5A3A
  crown: [[0.282,0.564,0.288],[0.372,0.692,0.268],[0.206,0.420,0.203],[0.494,0.869,0.329],
          [1.166,0.452,0.144],[1.061,0.375,0.111]],
  //   c0 #64855A  c1 #729257  c2 #56744C  c3 #82A260  c4 #C07840 autumn  c5 #B86E38 autumn
  window: [0.128,0.196,0.213],    // renders #3A4440 dark teal glass
  windowLit: [2.441,2.324,1.630], // renders #E8D8A8 warm lit window
  door: [0.309,0.232,0.176],      // renders #5A4A3A
  boat: [[0.736,0.200,0.155],[0.184,0.384,0.840],[0.293,0.504,0.233],[1.086,0.980,0.751]],
  //   #A85848 red  #5878A0 blue  #6E8858 green  #C8B898 cream
  person: [[0.769,0.346,0.334],[0.309,0.528,1.025],[1.450,1.325,0.782],[0.472,0.706,0.487],[0.745,0.548,0.898]],
  dom: [1.728,1.622,1.423],       // renders #C7B89E tower stone (vertical)
  domRoof: [0.436,0.591,0.898],   // renders #6A7480 slate spire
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
  dom:      { position: [250, 150, 165], target: [97, 42, -175], zoom: 150, label: "Domplein" },
};

export const LOD = { facadeRadius: 260, treeRadius: 700, cellRadius: 1500, farCellRadius: 2600 };