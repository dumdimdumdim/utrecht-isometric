// Single source of truth for the projection angles and sun direction.
// Derived from VIEWS.overview (src/config.js) and createLights (src/scene.js)
// at the base/r12 reference commit; T1/T2 must import from here instead of
// re-reading config/scene internals. No module imports this yet.

// VIEWS.overview: position [620, 640, 620], target [0, 0, -120].
// Direction target -> camera = [620, 640, 740]:
//   azimuth  = atan2(x, z)   (degrees from +Z toward +X)
//   elevation = atan2(y, hypot(x, z))
export const AZIMUTH_DEG = 39.9575;
export const ELEVATION_DEG = 33.5419;

// createLights: dir.position [380, 620, 260], dir.target [0, 0, -120].
// Unit vector from the scene toward the sun (light -> target is its negation).
// [380, 620, 380] / 820.4877 = :
export const SUN_DIR = [0.463139, 0.755648, 0.463139];
