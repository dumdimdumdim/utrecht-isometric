// Comment mode for the painted map (review aid). The 💬 button turns it on; a
// click on the map asks for a text and pins it at that world point. Comments are
// kept by scripts/serve_comments.py in comments/map_comments.json (falls back to
// localStorage when the page is served without it).
export function createComments(qa) {
  const btn = document.getElementById('commentBtn');
  const layer = document.createElement('div'); layer.id = 'pins'; document.body.appendChild(layer);
  let list = [], on = false, down = null, api = true;
  const save = async () => {
    localStorage.setItem('mapComments', JSON.stringify(list));
    if (!api) return;
    try { await fetch('/api/comments', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(list) }); }
    catch (e) { api = false; }
  };
  const load = async () => {
    try { const r = await fetch('/api/comments', { cache: 'no-store' }); if (!r.ok) throw 0; list = await r.json(); }
    catch (e) { api = false; list = JSON.parse(localStorage.getItem('mapComments') || '[]'); }
    render();
  };
  function render() {
    layer.innerHTML = '';
    list.forEach((c, i) => {
      const el = document.createElement('div'); el.className = 'pin'; el.textContent = i + 1; el.title = c.text;
      const tip = document.createElement('div'); tip.className = 'tip'; tip.textContent = c.text;
      const del = document.createElement('button'); del.textContent = '×'; del.title = 'Удалить';
      del.onclick = (e) => { e.stopPropagation(); if (confirm('Удалить комментарий ' + (i + 1) + '?')) { list.splice(i, 1); save(); render(); } };
      tip.appendChild(del); el.appendChild(tip); el._c = c; layer.appendChild(el);
    });
    place();
  }
  function place() {
    for (const el of layer.children) {
      const [x, y] = qa.worldToScreen(el._c.p);
      el.style.transform = `translate(${x}px, ${y}px)`;
    }
  }
  (function loop() { if (layer.children.length) place(); requestAnimationFrame(loop); })();
  const setOn = (v) => { on = v; btn.classList.toggle('off', !on); document.body.classList.toggle('commenting', on); };
  btn.addEventListener('click', () => setOn(!on));
  setOn(false);
  window.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; }, true);
  window.addEventListener('click', (e) => {
    if (!on || e.target.closest('#controls, #pins, #card, #attr')) return;
    if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return;   // a drag, not a click
    e.stopImmediatePropagation(); e.preventDefault();
    const text = prompt('Комментарий к этому месту:');
    if (!text) return;
    const p = qa.screenToWorld(e.clientX, e.clientY);
    list.push({ p: p.map(v => +v.toFixed(2)), text, at: new Date().toISOString(), page: location.search });
    save(); render();
  }, true);
  load();
  return { list: () => list };
}
