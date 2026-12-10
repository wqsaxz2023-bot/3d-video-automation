// 上盖面板发光序列（Blender 自发光贴图）：沿用已按 UI 贴纸核对的面板图案代码（panel07.js），按 config/ad_15s.json 的 panel 时间轴逐帧绘制。
// window.PANELSEQ.print() → 关机时的暗丝印（底色贴图）；window.PANELSEQ.frame(t) → t 秒时的发光层（黑底，黑 = 不发光）。
import { drawLayers, PANEL, loadFonts } from './panel07.js';

const Q = new URLSearchParams(location.search);
const PX = +(Q.get('px') || 3072);
const cfg = await fetch(Q.get('cfg') || '../config/ad_15s.json').then((r) => r.json());
const S = cfg.panel;
await loadFonts();
const L = PANEL.sizeMM, k = PX / L;
const mk = () => { const c = document.createElement('canvas'); c.width = c.height = PX; const g = c.getContext('2d'); g.fillStyle = '#000'; g.fillRect(0, 0, PX, PX); g.setTransform(k, 0, 0, -k, PX / 2, PX / 2); return [c, g]; };
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const ease = (x) => x * x * (3 - 2 * x);

function print() {
  const [c, p] = mk();
  drawLayers(p, null, k, PANEL, { on: false });
  p.setTransform(1, 0, 0, 1, 0, 0); p.globalCompositeOperation = 'multiply'; p.fillStyle = 'rgb(40,40,42)'; p.fillRect(0, 0, PX, PX);
  return c.toDataURL('image/png');
}

function frame(t) {
  const [out, o] = mk();
  o.setTransform(1, 0, 0, 1, 0, 0);
  const on = clamp01((t - S.power_on) / S.fade_in);
  if (on <= 0) return out.toDataURL('image/png');
  // 当前数码 / 选中程序
  let digits = S.digits[0][1];
  for (const [ts, d] of S.digits) if (t >= ts) digits = d;
  const layer = (P, st, alpha) => {
    const [c, g] = mk(); drawLayers(null, g, k, P, st);
    o.globalAlpha = alpha * on; o.globalCompositeOperation = 'lighter'; o.drawImage(c, 0, 0); o.globalAlpha = 1; o.globalCompositeOperation = 'source-over';
  };
  const dry = t >= S.dry_on;
  // 圆环 + 数码 + 中间“烘干”
  layer({ ...PANEL, programs: [], buttons: [] }, { on: true, digits, active: dry ? 'dry' : null }, 1);
  // 6 个程序键依次点亮（未点亮时为待机暗度），最近点亮的一个带光圈
  S.programs.forEach(([ts, icon]) => {
    const it = PANEL.programs.find((p) => p.icon === icon);
    const sel = t >= ts && !S.programs.some(([t2]) => t2 > ts && t >= t2);
    const latest = sel && !dry;
    // select 模式（按“程序”键逐个切换）：只有当前选中的程序键全亮，其余回到待机暗度；加烘干后所选程序仍亮着
    const lit = S.select ? (sel ? ease(clamp01((t - ts) / S.step_fade)) : 0) : ease(clamp01((t - ts) / S.step_fade));
    layer({ ...PANEL, programs: [it], buttons: [], noRing: true, noDigits: true, noLabel: true, idleAlpha: S.idle + (1 - S.idle) * lit },
      { on: true, active: latest ? icon : null }, 1);
  });
  // 下方按键
  layer({ ...PANEL, programs: [], noRing: true, noDigits: true, noLabel: true, buttonAlpha: 0.75 }, { on: true }, 1);
  // 触控涟漪
  const pos = Object.fromEntries([...PANEL.programs.map((p) => [p.icon, [p.u, p.v - 4.3]]), ...PANEL.buttons.map((b) => [b.icon, [b.u, b.v]]), ['dry', [0, PANEL.digitY - PANEL.digitH / 2 - 7]]]);
  for (const [ts, key] of S.taps) {
    const ph = (t - ts) / 0.6; if (ph < 0 || ph > 1 || !pos[key]) continue;
    o.save(); o.setTransform(k, 0, 0, -k, PX / 2, PX / 2); o.globalAlpha = 1 - ph; o.filter = `blur(${0.8 * k}px)`; o.strokeStyle = '#ffffff'; o.lineWidth = 1.1;
    o.beginPath(); o.arc(pos[key][0], pos[key][1], 7 + 9 * ph, 0, Math.PI * 2); o.stroke(); o.restore();
  }
  return out.toDataURL('image/png');
}
window.PANELSEQ = { print, frame, cfg };
window.PANELSEQ_READY = true;
