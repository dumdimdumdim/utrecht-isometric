// r14 colour panel for the LOCAL map only. Shown on localhost / 127.0.0.1 or with ?dev.
// Changes recolour the vertices already loaded (streets, bridges, roof cells) live.
// "Сохранить" prints the chosen values as JSON; paste them into PALETTE in src/config.js.
import * as THREE from 'three';
import { PALETTE } from './config.js';

const ROWS = [
  { key: 'street',        label: 'Тротуары и пешеходные дорожки' },
  { key: 'street2',       label: 'Парковые дорожки и тропинки' },
  { key: 'brick',         label: 'Велополосы' },
  { key: 'asphalt',       label: 'Проезжая часть (тёмная)' },
  { key: 'landmarkBrick', label: 'Кирпич: Sonnenborgh, Lauwerhof, Stadskraan' },
];

export function isDevView() {
  return /^(localhost|127\.0\.0\.1)$/.test(location.hostname) || /[?&]dev\b/.test(location.search);
}

const toHex = (c) => '#' + c.map(v => Math.round(Math.min(1, Math.max(0, v / 1.0)) * 255).toString(16).padStart(2, '0')).join('');
const fromHex = (h) => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);

// Recolour every vertex of `mesh` whose colour equals `from` (within eps) to `to`.
function recolourMesh(mesh, from, to, eps = 1e-3) {
  const attr = mesh.geometry && mesh.geometry.getAttribute('color');
  if (!attr) return 0;
  const isInter = attr.isInterleavedBufferAttribute;
  const arr = isInter ? attr.data.array : attr.array;
  const stride = isInter ? attr.data.stride : 3;
  const off = isInter ? attr.offset : 0;
  let n = 0;
  for (let i = off; i + 2 < arr.length; i += stride) {
    if (Math.abs(arr[i] - from[0]) < eps && Math.abs(arr[i + 1] - from[1]) < eps && Math.abs(arr[i + 2] - from[2]) < eps) {
      arr[i] = to[0]; arr[i + 1] = to[1]; arr[i + 2] = to[2]; n++;
    }
  }
  if (n) { if (isInter) attr.data.needsUpdate = true; else attr.needsUpdate = true; }
  return n;
}

export function initDevPanel(scene) {
  const cur = {};
  ROWS.forEach(r => { cur[r.key] = PALETTE[r.key].slice(); });
  const css = document.createElement('style');
  css.textContent = `#devpanel{position:fixed;right:12px;top:12px;z-index:50;background:rgba(255,255,255,.94);color:#222;font:12px/1.35 system-ui,sans-serif;padding:10px 12px;border-radius:8px;box-shadow:0 2px 10px rgba(0,0,0,.2);width:270px}
#devpanel h4{margin:0 0 6px;font-size:13px}#devpanel label{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:5px 0}
#devpanel input[type=color]{width:46px;height:26px;border:0;padding:0;background:none}#devpanel button{margin-top:8px;padding:5px 10px}
#devpanel textarea{width:100%;height:110px;margin-top:6px;font:11px monospace;display:none}`;
  document.head.appendChild(css);
  const box = document.createElement('div');
  box.id = 'devpanel';
  box.innerHTML = '<h4>Цвета дорог и кирпича (локально)</h4>' +
    ROWS.map(r => `<label>${r.label}<input type="color" data-k="${r.key}" value="${toHex(PALETTE[r.key])}"></label>`).join('') +
    '<button id="dp-save">Сохранить значения</button><textarea id="dp-out" readonly></textarea>';
  document.body.appendChild(box);

  const apply = (key, hex) => {
    const to = fromHex(hex), from = cur[key];
    scene.traverse(o => {
      if (!o.isMesh) return;
      recolourMesh(o, from, to);   // landmark bodies were already mapped to landmarkBrick by loader.js
    });
    cur[key] = to;
  };
  box.querySelectorAll('input[type=color]').forEach(inp => {
    inp.addEventListener('input', () => apply(inp.dataset.k, inp.value));
  });
  box.querySelector('#dp-save').addEventListener('click', () => {
    const out = {};
    ROWS.forEach(r => { out[r.key] = cur[r.key].map(v => +v.toFixed(3)); });
    const txt = JSON.stringify(out, null, 0);
    const ta = box.querySelector('#dp-out');
    ta.style.display = 'block'; ta.value = txt;
    console.log('[devpanel] chosen colours', txt);
    try { navigator.clipboard && navigator.clipboard.writeText(txt); } catch (e) { /* clipboard optional */ }
  });
}
