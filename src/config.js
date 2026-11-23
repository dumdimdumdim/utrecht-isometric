// Pure configuration: palette, levels, camera presets. No three imports (node-testable).
export const PALETTE = {
  walls: [[0.659,0.424,0.329],[0.612,0.408,0.314],[0.706,0.659,0.659],[0.612,0.565,0.565],
          [0.847,0.784,0.565],[0.910,0.863,0.753],[0.937,0.902,0.816],[0.847,0.784,0.659],
          [0.800,0.560,0.560],[0.560,0.620,0.700],[0.760,0.600,0.620]],
  roofs: [[0.612,0.612,0.612],[0.565,0.565,0.533],[0.659,0.659,0.627],
          [0.659,0.424,0.329],[0.690,0.471,0.345],[0.847,0.800,0.659]],
  water: [0.420,0.720,0.720],
  waterDeep: [0.360,0.660,0.660],
  street: [0.800,0.700,0.620],
  green: [0.659,0.753,0.565],
  ground: [0.930,0.890,0.800],
  wharf: [0.800,0.753,0.659],
  werfmuur: [0.612,0.533,0.471],
  stone: [0.800,0.769,0.702],
  trunk: [0.478,0.353,0.227],
  crown: [[0.659,0.753,0.565],[0.565,0.659,0.424],[0.518,0.612,0.424],[0.471,0.565,0.376],
          [0.850,0.550,0.250],[0.800,0.450,0.200]],
  window: [0.227,0.267,0.251],
  windowLit: [0.941,0.878,0.690],
  door: [0.353,0.290,0.227],
  boat: [[0.659,0.345,0.282],[0.345,0.471,0.627],[0.471,0.565,0.424],[0.847,0.784,0.659]],
  person: [[0.66,0.42,0.38],[0.42,0.50,0.60],[0.78,0.70,0.48],[0.52,0.58,0.46],[0.60,0.48,0.56]],
  dom: [0.780,0.722,0.620],
  domRoof: [0.416,0.455,0.502],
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