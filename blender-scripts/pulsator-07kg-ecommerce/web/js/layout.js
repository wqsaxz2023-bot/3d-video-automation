// 电商图版式：按 ?page=ID 组装背景（CSS/Canvas）、3D 图层 PNG、文字、图标、标注线，供 Playwright 按 DPR 2 截图输出 3840 宽。
// ?L=layers_prev 使用预览图层目录（默认 layers）。
import { PAGES } from './pages.js';
import { drawLayers, PANEL, loadFonts } from './panel07.js';

const Q = new URLSearchParams(location.search);
const id = Q.get('page') || 'M1';
const LDIR = Q.get('L') || 'layers';
const page = document.getElementById('page');

const projCache = {};
async function proj(name) {
  if (!(name in projCache)) projCache[name] = await fetch(`${LDIR}/${name}.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  return projCache[name];
}

// 全息面板（上盖面板图案的白色发光版，黑底 + CSS screen 混合）
function holoCanvas({ px = Math.round(2048 * Math.max(1, devicePixelRatio)), digits = '8:88', ring = '#ff8fe0', glow = '#ff40c8', mono = true, buttons = true } = {}) {
  const c = document.createElement('canvas'); c.width = c.height = px;
  const g = c.getContext('2d');
  g.fillStyle = '#000'; g.fillRect(0, 0, px, px);
  const L = PANEL.sizeMM, k = px / L;
  g.setTransform(k, 0, 0, -k, px / 2, px / 2);
  const P = { ...PANEL, ringColor: ring, ringGlow: glow, idleAlpha: 1, buttonAlpha: 1,
    programs: PANEL.programs.map((p) => ({ ...p, colors: mono ? ['#ffffff', '#ffffff'] : p.colors })), labelColor: '#ffffff', buttonColor: '#ffffff', buttonRing: '#8a8a8a', buttons: buttons ? PANEL.buttons : [] };
  drawLayers(null, g, k, P, { on: true, digits, active: null });
  return c;
}

const H = {
  L: LDIR,
  img(name, x, y, w, h, extra = '') { return `<img class="layer" src="${LDIR}/${name}.png" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px;${extra}">`; },
  async pts(name, x, y, w, h) { // 图层投影点 → 页面坐标
    const j = await proj(name); if (!j) return [];
    return j.points.map(([px, py]) => [x + px * w / j.size[0], y + py * h / j.size[1]]);
  },
  holoCanvas,
};

await loadFonts();
const spec = PAGES[id];
if (!spec) throw new Error('未知页面 ' + id);
page.style.width = spec.w + 'px'; page.style.height = spec.h + 'px';
page.style.background = spec.bg || '#000';
page.innerHTML = await spec.html(H);
if (spec.after) await spec.after(page, H);
await document.fonts.ready;
await Promise.all([...page.querySelectorAll('img')].map((im) => (im.complete ? 0 : new Promise((r) => { im.onload = im.onerror = r; }))));
const missing = [...page.querySelectorAll('img')].filter((im) => !im.naturalWidth).map((im) => im.getAttribute('src'));
window.LAYOUT_READY = { w: spec.w, h: spec.h, missing };
