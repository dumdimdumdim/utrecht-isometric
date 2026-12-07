// Pure configuration: palette, levels, camera presets. No three imports (node-testable).
import { AZIMUTH_DEG, ELEVATION_DEG } from './projection.js';
// Visible build tag so a stale browser tab is immediately obvious to the user.
export const BUILD = 'r10 · 2026-11-23';
// r8 pastel-paper palette (Amsterdam illustrated-map reference): lighter, dustier
// brick-pinks/creams/powder-blues, lavender-gray + soft terracotta roofs, calm mint
// canals, warm sand streets, soft green + muted autumn crowns. Thin warm object
// contours are drawn by src/outline.js (one fullscreen post-pass, +1 draw call).
// IMPORTANT — these are LIGHT-CALIBRATED albedos, not display colours. The r8 rig
// (hemi f7f1e4/d8cdb8 @1.0, dir fff6e8 @1.25 from (380,620,260), fill ece6f6 @0.2,
// Lambert /PI, NoToneMapping, sRGB output) keeps the soft-paper lit look but lets
// the sun carry readable soft shadows (r7's dir @0.6 gave only ~9 luma of shadow
// contrast — invisible). Per-orientation factors measured with white-plane/sphere
// QA (__APP.lightFactors()), r7→r8:
//   horizontal 0.831→0.820, sunlit vertical 0.753→0.733, shaded vertical 0.725→0.588,
//   roof45 0.824→0.843, sphere(crown) 0.718→0.648 (sRGB, red channel).
// Every r7 albedo was rescaled by linear(oldFactor/newFactor) for its orientation
// class (h / vertical-avg / roof45 / sphere), so LIT pixels keep their r7 colour
// while shaded faces and cast shadows gain depth. Values >1 are intentional.
export const PALETTE = {
  // baked order w0..w7, spare accents w8..w10
  walls: [[1.409,0.854,0.728],[1.572,1.048,0.841],[1.033,1.281,1.675],[2.007,2.008,1.916],
          [1.317,0.759,0.594],[1.729,1.313,1.232],[1.893,1.525,1.525],[2.027,1.949,1.714],
          [1.607,1.062,0.989],[1.141,1.425,1.835],[1.693,1.281,1.452]],
  //   w0 #C89A85 dusty brick  w1 #D2A98E pale terracotta  w2 #AEB9C2 powder blue  w3 #EAE2CE cream
  //   w4 #C29279 muted brick  w5 #DBBBA9 blush  w6 #E4C8BA pale pink  w7 #EBDFC4 warm sand
  //   w8 #D4AA99 rose  w9 #B6C2CA blue-gray  w10 #D9B9B6 mauve
  roofs: [[0.569,0.594,0.765],[0.477,0.498,0.655],[0.663,0.685,0.863],
          [0.876,0.541,0.436],[0.774,0.456,0.347],[0.540,0.564,0.727]],
  //   r0 #A9A7B2 lavender slate  r1 #9C9AA6 mid slate  r2 #B5B2BC light slate
  //   r3 #CDA08A soft terracotta  r4 #C2947C muted terracotta  r5 #A5A3AE slate
  water: [0.519,1.105,1.112],     // renders #9CD4CC calm mint (blue lifted by waterEmissive)
  waterEmissive: [0.0,0.0,0.02],  // added in water.js: teal without runaway albedo
  waterDeep: [0.410,0.949,0.943], // renders #8CC6BE
  street: [0.796,0.518,0.486],    // footpaths and sidewalks: red-pink brick (r14, was warm sand #D9CDB6)
  street2: [0.741,0.494,0.478],   // park paths and trails: slightly deeper brick (r14)
  brick: [0.498,0.235,0.224],     // bike lanes: red-pink brick (r14 owner request; was 0.710,0.140,0.110)
  landmarkBrick: [0.620,0.340,0.260], // r14: Sonnenborgh turrets, Lauwerhof cornice, Stadskraan house = brick (metal domes stay grey)
  asphalt: [0.604,0.455,0.455],   // round 3: flat dark grey asphalt, from your reference photo
  green: [0.814,1.094,0.669],     // renders #BFD3A0 soft park green
  green2: [0.661,0.906,0.548],    // renders #AEC292 deeper park green (baked color2)
  ground: [1.261,1.239,1.052],    // renders #E8DFC4 cream terrain
  wharf: [0.882,0.640,0.500],     // renders #C6A68C brick werf terrace
  werfmuur: [1.132,0.720,0.531],  // renders #B28C72 brick quay wall (vertical)
  stone: [1.050,0.885,0.708],     // renders #D6C0A4 warm brick-stone coping/stairs/bridges
  trunk: [0.688,0.428,0.241],     // renders #8E6E4E
  crown: [[0.618,1.012,0.485],[0.755,1.170,0.539],[0.505,0.867,0.388],[0.896,1.327,0.657],
          [1.423,0.777,0.344],[1.306,0.654,0.264]],
  //   c0 #93B278  c1 #A1BE7E  c2 #86A66C  c3 #AEC98A  c4 #D69E66 autumn  c5 #CE925A autumn
  window: [0.175,0.256,0.253],    // renders #4A5650 soft dark teal glass
  windowLit: [2.259,2.173,1.704], // renders #F2E6C2 warm lit window
  door: [0.397,0.294,0.216],      // renders #6E5C4A
  shop: [0.70,0.52,0.33],         // T2 shopfront / ground-floor glazing: warm ochre, not the dark upper glass
  boat: [[1.072,0.506,0.448],[0.510,0.763,1.270],[0.628,0.938,0.549],[1.390,1.296,1.025]],
  //   #C4887A muted red  #8CA4C4 powder blue  #9AB486 sage  #DCD0B2 cream
  person: [[1.341,0.698,0.682],[0.647,1.020,1.824],[2.054,1.964,1.515],[0.846,1.380,0.881],[1.219,0.965,1.666]],
  dom: [1.784,1.732,1.515],       // renders #DAD0B8 tower stone (vertical)
  domRoof: [0.557,0.704,0.973],   // renders #949EAC pale slate spire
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
  street: [0.800,0.700,0.620], street2: [0.740,0.640,0.560], brick: [0.700,0.330,0.280], asphalt: [0.400,0.400,0.420],
  lmPlaster: [0.860,0.840,0.800], lmWeather: [0.660,0.610,0.540], lmCornice: [0.800,0.620,0.520], // landmark bodies (pin_landmarks.py)
  green: [0.659,0.753,0.565], green2: [0.565,0.659,0.424],
  ground: [0.930,0.890,0.800],
  wharf: [0.800,0.753,0.659], werfmuur: [0.612,0.533,0.471], stone: [0.800,0.769,0.702],
  crown: [[0.659,0.753,0.565],[0.565,0.659,0.424],[0.518,0.612,0.424],[0.471,0.565,0.376],
          [0.850,0.550,0.250],[0.800,0.450,0.200]],
  window: [0.227,0.267,0.251], door: [0.353,0.290,0.227],
};
export const LEVELS = { water: 0.8, wharf: 1.3, street: 3.0 };   // pin fixes: water 0.5 m below the werf
export const TRANSFORM = { origin_rd: [136680, 455680], origin_nap: 0 };
export const CELL = 250;

// Camera presets (orthographic). position = camera location, target = look-at, zoom = ortho half-height in metres.
// camera position = target + distance along the shared view direction (projection.js)
function viewPosition(target, dist) {
  const az = AZIMUTH_DEG * Math.PI / 180, el = ELEVATION_DEG * Math.PI / 180;
  return [
    target[0] + Math.sin(az) * Math.cos(el) * dist,
    target[1] + Math.sin(el) * dist,
    target[2] + Math.cos(az) * Math.cos(el) * dist,
  ];
}

export const VIEWS = {
  overview: { position: [620, 640, 620], target: [0, 0, -120], zoom: 760, label: "Overview" },
  // pilot: azimuth/elevation from projection.js (shared with the T1 prerender); only
  // the target and the distance (99 m, as before) are local.
  pilot:    { position: viewPosition([5.71, 1.2, -198.80], 99), target: [5.71, 1.2, -198.80], zoom: 52, label: "Oudegracht · werf" },
  dom:      { position: viewPosition([97.5, 59, -175], 170), target: [97.5, 59, -175], zoom: 62, label: "Domplein · passage" },
};

export const LOD = { facadeRadius: 260, treeRadius: 700, cellRadius: 1500, farCellRadius: 2600 };