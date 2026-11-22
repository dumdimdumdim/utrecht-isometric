// Pure configuration: palette, levels, camera presets. No three imports (node-testable).
export const PALETTE = {
  walls: [[0.71,0.40,0.29],[0.66,0.35,0.26],[0.75,0.44,0.31],[0.61,0.34,0.22],
          [0.91,0.86,0.78],[0.87,0.82,0.72],[0.94,0.90,0.83],[0.85,0.79,0.68]],
  roofs: [[0.35,0.42,0.47],[0.31,0.38,0.43],[0.40,0.46,0.50],
          [0.72,0.42,0.29],[0.77,0.48,0.32],[0.66,0.37,0.25]],
  water: [0.29,0.48,0.55],
  waterDeep: [0.20,0.36,0.44],
  street: [0.79,0.75,0.68],
  green: [0.48,0.61,0.43],
  ground: [0.82,0.78,0.71],
  wharf: [0.74,0.68,0.60],
  werfmuur: [0.60,0.47,0.39],
  stone: [0.80,0.77,0.70],
  trunk: [0.42,0.32,0.24],
  crown: [[0.40,0.55,0.36],[0.46,0.60,0.40],[0.36,0.50,0.33],[0.52,0.62,0.42]],
  window: [0.22,0.26,0.30],
  windowLit: [0.95,0.85,0.60],
  door: [0.35,0.28,0.22],
  boat: [[0.55,0.30,0.22],[0.30,0.42,0.50],[0.62,0.55,0.35],[0.40,0.30,0.35]],
  person: [[0.70,0.35,0.30],[0.35,0.45,0.60],[0.55,0.50,0.35],[0.40,0.55,0.45],[0.60,0.40,0.55]],
  dom: [0.78,0.72,0.62],
  domRoof: [0.30,0.36,0.42],
};
export const LEVELS = { water: 0.5, wharf: 1.3, street: 3.0 };
export const TRANSFORM = { origin_rd: [136680, 455680], origin_nap: 0 };
export const CELL = 250;

// Camera presets (orthographic). position = camera location, target = look-at, zoom = ortho half-height in metres.
export const VIEWS = {
  overview: { position: [620, 640, 620], target: [0, 0, -120], zoom: 760, label: "Общий вид" },
  pilot:    { position: [13, 15, -214], target: [-3, 1.2, -250], zoom: 17, label: "Oudegracht · werf" },
  dom:      { position: [270, 150, 210], target: [117, 42, -130], zoom: 150, label: "Domplein" },
};

export const LOD = { facadeRadius: 260, treeRadius: 700, cellRadius: 1500, farCellRadius: 2600 };