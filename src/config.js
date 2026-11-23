// Pure configuration: palette, levels, camera presets. No three imports (node-testable).
// Visible build tag so a stale browser tab is immediately obvious to the user.
export const BUILD = 'r5 · 2026-11-23';
// Reference palette: muted brick reds/pinks/blues, continuous slate roofs, turquoise
// canals, brick quays, cream ground, green + autumn crowns (Amsterdam-style illustration).
export const PALETTE = {
  walls: [[0.66,0.34,0.29],[0.79,0.55,0.50],[0.49,0.58,0.66],[0.91,0.86,0.78],
          [0.69,0.42,0.31],[0.60,0.66,0.53],[0.85,0.70,0.42],[0.56,0.64,0.68],
          [0.77,0.56,0.56],[0.56,0.31,0.26],[0.88,0.80,0.66]],
  roofs: [[0.35,0.38,0.42],[0.48,0.29,0.25],[0.42,0.44,0.47],
          [0.31,0.33,0.36],[0.54,0.35,0.28],[0.40,0.42,0.45]],
  water: [0.27,0.72,0.67],
  waterDeep: [0.18,0.64,0.59],
  street: [0.79,0.63,0.52],
  green: [0.56,0.75,0.44],
  ground: [0.96,0.93,0.85],
  wharf: [0.66,0.40,0.31],
  werfmuur: [0.54,0.35,0.28],
  stone: [0.85,0.80,0.72],
  trunk: [0.478,0.353,0.227],
  crown: [[0.42,0.68,0.35],[0.35,0.60,0.30],[0.50,0.72,0.38],[0.30,0.55,0.28],
          [0.85,0.55,0.25],[0.80,0.45,0.20]],
  window: [0.16,0.20,0.20],
  windowLit: [0.941,0.878,0.690],
  door: [0.30,0.24,0.20],
  boat: [[0.659,0.345,0.282],[0.345,0.471,0.627],[0.471,0.565,0.424],[0.847,0.784,0.659]],
  person: [[0.66,0.42,0.38],[0.42,0.50,0.60],[0.78,0.70,0.48],[0.52,0.58,0.46],[0.60,0.48,0.56]],
  dom: [0.780,0.722,0.620],
  domRoof: [0.416,0.455,0.502],
};
// Baked .bin colours were written with the previous beige palette; remap them to the
// reference palette at load time (no reprocess needed). Keys = old rgb, values = new rgb.
export const LEGACY = {
  walls: [[0.659,0.424,0.329],[0.612,0.408,0.314],[0.706,0.659,0.659],[0.612,0.565,0.565],
          [0.847,0.784,0.565],[0.910,0.863,0.753],[0.937,0.902,0.816],[0.847,0.784,0.659],
          [0.800,0.560,0.560],[0.560,0.620,0.700],[0.760,0.600,0.620]],
  roofs: [[0.612,0.612,0.612],[0.565,0.565,0.533],[0.659,0.659,0.627],
          [0.659,0.424,0.329],[0.690,0.471,0.345],[0.847,0.800,0.659]],
  water: [0.420,0.720,0.720], waterDeep: [0.360,0.660,0.660],
  street: [0.800,0.700,0.620], green: [0.659,0.753,0.565], ground: [0.930,0.890,0.800],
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