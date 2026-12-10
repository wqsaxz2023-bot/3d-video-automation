// 20 张电商图版式（CSS 像素，宽 1920；输出时 DPR 2 → 3840 宽）。
// 文案只使用已核实的产品信息：产品图配置表（高温洗烘款：0.7kg / 自动进排水 / 独立脱水 / 45℃ 加热洗 / 95℃ 高温洗 / 烘干），
// UI 贴纸功能键，CAD 结构（上开盖、盖内风机+PTC、不锈钢内桶、四角弹簧），用户确认（烘干 2.5 小时、菱形压纹内桶），产品图尺寸 33×33×35cm。
import { icon } from './icons.js';

const NAVY = '#16243a';
const T = (x, y, txt, { size = 120, color = '#fff', grad = null, align = 'left', w = null, shadow = '', ls = '0.02em', font = 'h1', lh = 1.1 } = {}) => {
  const al = align === 'center' ? `left:0;width:1920px;text-align:center;` : align === 'right' ? `right:${x}px;text-align:right;` : `left:${x}px;`;
  const g = grad ? `background-image:${grad};` : `color:${color};`;
  return `<div class="abs ${font} ${grad ? 'grad-text' : ''}" style="${al}top:${y}px;font-size:${size}px;${g}letter-spacing:${ls};line-height:${lh};${w ? `width:${w}px;white-space:normal;` : ''}${shadow ? `text-shadow:${shadow};` : ''}">${txt}</div>`;
};
const S = (x, y, txt, { size = 44, color = 'rgba(255,255,255,.9)', align = 'left', w = null, weight = 500, ls = '0.06em' } = {}) => {
  const al = align === 'center' ? `left:0;width:1920px;text-align:center;` : `left:${x}px;`;
  return `<div class="abs sub" style="${al}top:${y}px;font-size:${size}px;color:${color};font-weight:${weight};letter-spacing:${ls};${w ? `width:${w}px;` : 'white-space:nowrap;'}">${txt}</div>`;
};
const pill = (x, y, w, h, txt, { bg = 'linear-gradient(90deg,#f6e7d2,#d9b98f)', color = '#3b2a17', size = 50, extra = '' } = {}) =>
  `<div class="abs pill" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px;background:${bg};color:${color};font-size:${size}px;${extra}">${txt}</div>`;
const glow = (cx, cy, r, color, op = 1, blend = 'screen') => `<div class="abs" style="left:${cx - r}px;top:${cy - r}px;width:${2 * r}px;height:${2 * r}px;border-radius:50%;background:radial-gradient(circle, ${color} 0%, transparent 70%);opacity:${op};mix-blend-mode:${blend}"></div>`;
const shafts = (list, color = 'rgba(255,255,255,.16)', blur = 34) => list.map(([pts]) =>
  `<div class="abs" style="inset:0;background:${color};clip-path:polygon(${pts});filter:blur(${blur}px)"></div>`).join('');
const iconCircle = (cx, cy, r, name, label, { ring = 'rgba(255,255,255,.75)', fill = 'rgba(255,255,255,.12)', color = '#fff', size = 40, sub = '' } = {}) => `
  <div class="abs" style="left:${cx - r}px;top:${cy - r}px;width:${2 * r}px;height:${2 * r}px;border-radius:50%;border:3px solid ${ring};background:${fill};display:flex;align-items:center;justify-content:center;backdrop-filter:blur(6px)">${icon(name, { size: r * 1.05, color, stroke: 2.4 })}</div>
  <div class="abs demi" style="left:${cx - 300}px;width:600px;text-align:center;top:${cy + r + 26}px;font-size:${size}px;color:${color};letter-spacing:.06em">${label}</div>
  ${sub ? `<div class="abs sub" style="left:${cx - 300}px;width:600px;text-align:center;top:${cy + r + 26 + size * 1.45}px;font-size:${size * 0.66}px;color:${color};opacity:.78">${sub}</div>` : ''}`;
const divider = (y, w = 140, c = 'rgba(255,255,255,.8)') => `<div class="abs" style="left:${960 - w / 2}px;top:${y}px;width:${w}px;height:6px;border-radius:3px;background:${c}"></div>`;
// 标注：圆点 + 折线 + 文字
function callouts(pts, labels, { side = [], len = 220, color = '#fff', size = 40, dotC = '#fff', W = 1920, H = 4000, elbow = [] } = {}) {
  let svg = `<svg class="ov" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`;
  let html = '';
  pts.forEach(([x, y], i) => {
    const s = side[i] ?? (x > W / 2 ? 1 : -1), e = elbow[i] ?? 0;
    const x1 = x + s * 60, y1 = y + e, x2 = x1 + s * len;
    svg += `<circle cx="${x}" cy="${y}" r="13" fill="${dotC}" opacity=".95"/><circle cx="${x}" cy="${y}" r="26" fill="none" stroke="${dotC}" stroke-width="3" opacity=".55"/>`;
    svg += `<polyline points="${x},${y} ${x1},${y1} ${x2},${y1}" fill="none" stroke="${color}" stroke-width="3.5" opacity=".9"/>`;
    html += `<div class="callout" style="top:${y1 - size * 0.72}px;${s > 0 ? `left:${x2 + 18}px` : `right:${W - x2 + 18}px`};font-size:${size}px;color:${color}">${labels[i]}</div>`;
  });
  return svg + '</svg>' + html;
}
const card = (x, y, w, h, bg, inner, extra = '') => `<div class="card" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px;background:${bg};${extra}">${inner}</div>`;
const cimg = (src, x, y, w, h, extra = '') => `<img src="${src}" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px;${extra}">`;
const bottomBar = (left, leftSmall, right) => `
  <div class="abs" style="left:0;top:1690px;width:1920px;height:230px;background:linear-gradient(180deg,#141518,#050506)"></div>
  <div class="abs demi" style="left:80px;top:1712px;font-size:40px;color:#fff;letter-spacing:.1em">${leftSmall}</div>
  <div class="abs h1" style="left:80px;top:1772px;font-size:104px;color:#fff;letter-spacing:.08em">${left}</div>
  <div class="abs" style="left:700px;top:1740px;width:3px;height:130px;background:rgba(255,255,255,.55)"></div>
  <div class="abs h1" style="left:760px;top:1772px;font-size:104px;color:#fff;letter-spacing:.06em">${right}</div>`;

export const PAGES = {
  // ======================= 主图 =======================
  M1: { w: 1920, h: 1920, bg: '#7d9fc4', async html(H) {
    return H.img('M1_scene', 0, 0, 1920, 1920) +
      `<div class="full" style="background:linear-gradient(100deg, rgba(10,30,60,.45) 0%, rgba(10,30,60,.18) 38%, rgba(0,0,0,0) 58%)"></div>` +
      T(80, 140, '高温煮洗', { size: 200, grad: 'linear-gradient(180deg,#ff5a2a,#ff2f1a)', shadow: '' }) +
      T(80, 365, '一键烘干', { size: 200, grad: 'linear-gradient(180deg,#ff5a2a,#ff2f1a)' }) +
      pill(84, 670, 540, 104, '95℃ 除菌洗') + pill(84, 800, 540, 104, '45℃ 加热洗') + pill(84, 930, 540, 104, '0.7kg 内裤袜子专用') +
      bottomBar('洗烘一体', '触控面板 · 自动进排水', '高温洗烘款 内裤专用');
  } },
  M2: { w: 1920, h: 1920, bg: 'radial-gradient(ellipse at 50% 60%, #ffb46a 0%, #f2883a 38%, #c4581f 78%, #9a3e14 100%)', async html(H) {
    return glow(960, 1060, 760, 'rgba(255,214,150,.9)', 0.75) +
      `<div class="abs" style="left:260px;top:1500px;width:1400px;height:220px;border-radius:50%;background:radial-gradient(ellipse, rgba(255,230,190,.55), transparent 70%);filter:blur(10px)"></div>` +
      H.img('M2_hot', 0, 0, 1920, 1920) +
      T(0, 92, '95℃ 高温煮洗', { size: 156, align: 'center', shadow: '0 6px 30px rgba(120,40,0,.35)' }) +
      S(0, 292, '除菌洗程序 · 水温加热至 95℃ · 内裤袜子高温洗护', { size: 50, align: 'center', color: 'rgba(255,255,255,.95)' }) +
      iconCircle(330, 1650, 80, 'thermo', '45℃ 加热洗', { size: 42 }) + iconCircle(1590, 1650, 80, 'basket', '不锈钢内桶', { size: 42 }) +
      iconCircle(330, 1330, 80, 'heat', '95℃ 除菌洗', { size: 42 }) + iconCircle(1590, 1330, 80, 'drop', '自动进排水', { size: 42 });
  } },
  M3: { w: 1920, h: 1920, bg: 'linear-gradient(180deg, #f8d2ae 0%, #f1b07c 60%, #e7965c 100%)', async html(H) {
    return glow(1150, 1050, 820, 'rgba(255,240,220,.9)', 0.7) +
      H.img('M3_dry', 0, 0, 1920, 1920) +
      T(84, 120, '洗完直接烘', { size: 150, color: '#ffffff', shadow: '0 6px 26px rgba(150,70,20,.25)' }) +
      T(84, 300, '一键烘干', { size: 150, grad: 'linear-gradient(180deg,#d4501c,#a8360c)' }) +
      pill(84, 500, 660, 96, '6种程序都能加烘干', { bg: 'linear-gradient(90deg,#c2410c,#e8692a)', color: '#fff', size: 46 }) +
      pill(84, 616, 660, 96, '也可单独烘干', { bg: 'rgba(255,255,255,.55)', color: '#7a2e08', size: 46, extra: 'border:3px solid rgba(194,65,12,.55);' }) +
      S(90, 750, '上盖内置风机 + PTC 加热<br>热风直接送入内桶', { size: 42, color: '#5a2c0e', w: 760 }) +
      `<div class="abs" style="left:84px;top:1250px;width:520px;height:520px;border-radius:50%;overflow:hidden;border:8px solid rgba(255,255,255,.85);box-shadow:0 20px 60px rgba(120,50,10,.35)">${cimg(`${H.L}/D07_panel.png`, -40, -40, 600, 600, 'position:absolute')}</div>` +
      S(84, 1800, '烘干程序 · 约 2.5 小时', { size: 46, color: '#4a2408', weight: 600 });
  } },
  M4: { w: 1920, h: 1920, bg: 'linear-gradient(165deg, #4f5c69 0%, #8695a3 48%, #6a7783 100%)', async html(H) {
    const holo = H.holoCanvas({ digits: '8:88', buttons: false });
    window.__holo = holo;
    return shafts([['58% 0%, 100% 0%, 100% 30%, 20% 100%, 0% 100%, 0% 78%'], ['80% 0%, 92% 0%, 40% 100%, 28% 100%']], 'rgba(255,255,255,.10)', 40) +
      H.img('M4_top', 0, 620, 1920, 1300) +
      `<div id="holo" class="holo" style="left:230px;top:150px;width:1460px;height:1460px;transform:perspective(2600px) rotateX(32deg)"></div>` +
      T(84, 96, '6种洗涤程序', { size: 140 }) + T(84, 250, '分类洗护更专业', { size: 100, color: 'rgba(255,255,255,.92)' }) +
      S(90, 390, '标准洗 · 快速洗 · 浸泡洗 · 加热洗 · 除菌洗 · 脱水', { size: 42, color: 'rgba(255,255,255,.88)' }) +
      pill(1200, 110, 640, 96, '每种程序都能加烘干', { bg: 'linear-gradient(90deg,#ff7ad9,#b46bff)', color: '#fff', size: 44 }) +
      pill(1200, 226, 640, 96, '也可单独烘干', { bg: 'rgba(255,255,255,.18)', color: '#fff', size: 44, extra: 'border:2px solid rgba(255,255,255,.6);' });
  }, async after(page) { const h = page.querySelector('#holo'); const c = window.__holo; c.style.width = c.style.height = '100%'; h.appendChild(c); } },
  M5: { w: 1920, h: 1920, bg: 'linear-gradient(180deg, #f2f4f7 0%, #dde3ea 70%, #cfd6df 100%)', async html(H) {
    return H.img('M5_open', 0, 0, 1920, 1920) +
      T(84, 110, '上开盖', { size: 150, color: NAVY }) + T(84, 290, '不锈钢内桶', { size: 150, color: NAVY }) +
      S(90, 492, '菱形压纹桶壁 · 取放衣物更方便', { size: 46, color: '#3a4a60' }) +
      pill(84, 640, 420, 96, '0.7kg 容量', { bg: 'linear-gradient(90deg,#1f3b63,#3b6aa3)', color: '#fff', size: 46 }) +
      pill(84, 760, 420, 96, '独立脱水', { bg: 'linear-gradient(90deg,#1f3b63,#3b6aa3)', color: '#fff', size: 46 }) +
      pill(84, 880, 420, 96, '自动进排水', { bg: 'linear-gradient(90deg,#1f3b63,#3b6aa3)', color: '#fff', size: 46 }) +
      `<div class="abs" style="left:84px;top:1290px;width:480px;height:480px;border-radius:50%;overflow:hidden;border:8px solid #fff;box-shadow:0 20px 50px rgba(30,50,80,.25)">${cimg(`${H.L}/D08_macro.png`, -300, -120, 1080, 1012, 'position:absolute')}</div>` +
      S(84, 1795, '菱形压纹 不锈钢桶壁', { size: 40, color: '#2b3a50', weight: 600 });
  } },

  // ======================= 详情 =======================
  D01: { w: 1920, h: 3600, bg: '#8fb0d0', async html(H) {
    return H.img('D01_scene', 0, 0, 1920, 3600) +
      `<div class="abs" style="left:0;top:0;width:1920px;height:1500px;background:linear-gradient(180deg, rgba(20,45,80,.35), rgba(0,0,0,0))"></div>` +
      T(0, 300, '· 内裤袜子 单独洗护 ·', { size: 64, align: 'center', font: 'demi', ls: '0.12em', color: '#ffffff' }) +
      T(0, 430, '洗烘一体', { size: 250, align: 'center', grad: 'linear-gradient(90deg,#ff7ad9,#b46bff)', shadow: '' }) +
      T(0, 720, '一机搞定内裤袜子', { size: 150, align: 'center', color: '#ffffff', shadow: '0 6px 30px rgba(10,30,60,.35)' }) +
      divider(940, 160) +
      S(0, 1000, '0.7kg 小身材 ｜ 95℃ 除菌洗 ｜ 一键烘干', { size: 54, align: 'center', color: '#ffffff', weight: 600 });
  } },
  D02: { w: 1920, h: 4200, bg: 'linear-gradient(180deg, #eaf2fb 0%, #dde7f2 100%)', async html(H) {
    const L = H.L, cw = 850;
    const title = (x, y, t, s, c = '#fff') => `<div class="t" style="left:${x}px;top:${y}px;font-size:76px;color:${c}">${t}</div><div class="s" style="left:${x + 4}px;top:${y + 104}px;font-size:36px;color:${c};opacity:.85">${s}</div>`;
    return T(0, 140, '8大实用功能', { size: 150, align: 'center', color: NAVY }) +
      S(0, 330, '内裤袜子洗护 一台就够', { size: 52, align: 'center', color: '#3b4c66' }) +
      card(90, 480, 1740, 760, 'radial-gradient(ellipse at 70% 60%, #ffb46a, #e1773a 60%, #b84f1c)', cimg(`${L}/M2_hot.png`, 760, -40, 1060, 1060) + title(80, 90, '95℃ 除菌洗', '高温煮洗 · 内裤袜子专属护理')) +
      card(90, 1280, cw, 760, 'linear-gradient(160deg, #ffd29e, #f0a35c)', cimg(`${L}/D05_warm.png`, 60, 150, 730, 836) + title(60, 60, '45℃ 加热洗', '温水洗涤 · 日常内裤袜子', '#5a2a08')) +
      card(980, 1280, cw, 760, 'linear-gradient(160deg, #fbe0c6, #eeae78)', cimg(`${L}/D07_dry.png`, 60, 150, 730, 836) + title(60, 60, '一键烘干', '6种程序可加烘干 · 也可单独烘', '#5a2a08')) +
      card(90, 2080, 1740, 700, 'linear-gradient(120deg, #2d3a49, #5b6b7d)', cimg(`${L}/D07_panel.png`, 1020, 0, 700, 700) + title(80, 90, '6种洗涤程序', '标准洗 快速洗 浸泡洗 加热洗 除菌洗 脱水') + `<div class="s" style="left:84px;top:330px;font-size:36px;color:#fff;opacity:.85">中间一键：烘干</div>`) +
      card(90, 2820, cw, 640, '#15181d', cimg(`${L}/D08_macro.png`, -120, 120, 1090, 1022) + `<div class="full" style="background:linear-gradient(180deg, rgba(10,12,16,.9) 0%, rgba(10,12,16,.2) 40%, rgba(0,0,0,0) 60%)"></div>` + title(60, 60, '不锈钢内桶', '菱形压纹桶壁')) +
      card(980, 2820, cw, 640, '#1b2433', cimg(`${L}/D10_spin.png`, -60, 80, 970, 808) + `<div class="full" style="background:linear-gradient(180deg, rgba(15,22,34,.92) 0%, rgba(15,22,34,.2) 42%, rgba(0,0,0,0) 60%)"></div>` + title(60, 60, '独立脱水', '手洗衣物也可单独甩干')) +
      card(90, 3500, cw, 640, '#121316', cimg(`${L}/D11_rear.png`, -150, -40, 1150, 898) + `<div class="full" style="background:linear-gradient(180deg, rgba(10,10,12,.92) 0%, rgba(10,10,12,.3) 40%, rgba(0,0,0,0) 60%)"></div>` + title(60, 60, '自动进排水', '背面进水口 · 排水口')) +
      card(980, 3500, cw, 640, '#0f1824', cimg(`${L}/D13_springs.png`, 120, 140, 610, 604) + title(60, 60, '四角减振', '外桶四角弹簧悬挂'));
  } },
  D03: { w: 1920, h: 3200, bg: 'linear-gradient(180deg, #0c1524 0%, #18263f 55%, #22365a 100%)', async html(H) {
    const items = [['brief', '内裤'], ['socks', '袜子'], ['baby', '宝宝衣物']];   // 不放文胸等带海绵的衣物（用户 2026-10-16）
    return T(0, 150, '身材小 容量够用', { size: 150, align: 'center' }) +
      S(0, 350, '0.7kg 内裤袜子专属洗护 · 不和外衣混洗', { size: 52, align: 'center' }) +
      H.img('D03_basket', 0, 520, 1920, 1700, '-webkit-mask-image:linear-gradient(180deg,#000 80%,transparent);') +
      `<div class="abs" style="left:110px;top:2300px;width:1700px;height:520px;border-radius:48px;background:linear-gradient(180deg, rgba(200,220,255,.22), rgba(160,190,240,.08));border:2px solid rgba(255,255,255,.18)"></div>` +
      T(0, 2350, '<span class="num">0.7</span>kg 黄金容量', { size: 76, align: 'center', grad: 'linear-gradient(90deg,#ff8ee0,#a98bff)' }) +
      items.map(([n, l], i) => `<div class="abs" style="left:${960 - 100 + (i - (items.length - 1) / 2) * 480}px;top:2500px;width:200px;text-align:center">${icon(n, { size: 150, color: '#cfe0ff', stroke: 2.2 })}<div class="demi" style="font-size:44px;color:#fff;margin-top:14px">${l}</div></div>`).join('') +
      S(0, 2960, '机身 宽33 × 深33 × 高35cm · 小巧不占地', { size: 48, align: 'center', color: 'rgba(255,255,255,.9)' });
  } },
  D04: { w: 1920, h: 3520, bg: 'linear-gradient(165deg, #4b5866 0%, #84939f 45%, #66727e 100%)', async html(H) {
    const holo = H.holoCanvas({ digits: '8:88', buttons: false }); window.__holo = holo;
    const chips = ['标准洗', '快速洗', '浸泡洗', '加热洗 45℃', '除菌洗 95℃', '脱水'];
    return shafts([['55% 0%, 100% 0%, 100% 24%, 15% 100%, 0% 100%, 0% 80%'], ['78% 0%, 90% 0%, 38% 100%, 26% 100%']], 'rgba(255,255,255,.10)', 40) +
      T(84, 140, '6种程序', { size: 150 }) + T(84, 310, '分类洗护更专业', { size: 110, color: 'rgba(255,255,255,.92)' }) +
      S(90, 470, '不同衣物 · 不同需求 · 按需选择', { size: 48 }) +
      H.img('D04_top', 0, 1650, 1920, 1500) +
      `<div id="holo" class="holo" style="left:110px;top:560px;width:1700px;height:1700px;transform:perspective(2800px) rotateX(30deg)"></div>` +
      `<div class="abs" style="left:0;top:3180px;width:1920px;display:flex;justify-content:center;gap:22px">${chips.map((c) => `<div class="pill" style="height:92px;padding:0 34px;background:rgba(255,255,255,.16);border:2px solid rgba(255,255,255,.5);color:#fff;font-size:40px">${c}</div>`).join('')}</div>` +
      S(0, 3320, '每种程序都能加烘干 · 也可单独烘干', { size: 50, align: 'center', color: '#ffffff', weight: 600 });
  }, async after(page) { const h = page.querySelector('#holo'); const c = window.__holo; c.style.width = c.style.height = '100%'; h.appendChild(c); } },
  D05: { w: 1920, h: 3400, bg: 'linear-gradient(180deg, #fbd9a8 0%, #f2ad62 55%, #e08d3c 100%)', async html(H) {
    return glow(960, 1700, 900, 'rgba(255,245,225,.85)', 0.75) +
      T(84, 150, '45℃ 加热洗', { size: 160, color: '#fff', shadow: '0 6px 26px rgba(150,70,20,.25)' }) +
      S(90, 360, '温水洗涤 · 内裤袜子温和洗护', { size: 52, color: '#5a2c0e' }) +
      H.img('D05_warm', 0, 620, 1920, 2200) +
      `<div class="abs" style="left:1500px;top:900px;width:260px;height:640px;border-radius:130px;background:rgba(255,255,255,.35);border:3px solid rgba(255,255,255,.8);backdrop-filter:blur(8px)"></div>` +
      `<div class="abs" style="left:1590px;top:960px;width:80px;height:420px;border-radius:40px;background:rgba(255,255,255,.55)"><div style="position:absolute;left:0;right:0;bottom:0;height:52%;border-radius:40px;background:linear-gradient(0deg,#ff6a1a,#ffb060)"></div></div>` +
      `<div class="abs num" style="left:1500px;width:260px;text-align:center;top:1410px;font-size:96px;color:#fff">45℃</div>` +
      `<div class="abs" style="left:0;top:2960px;width:1920px;display:flex;justify-content:center;gap:40px">` +
      [['加热洗', '45℃ 温水'], ['除菌洗', '95℃ 高温'], ['两档加热', '按需选择']].map(([a, b]) => `<div style="width:500px;height:230px;border-radius:40px;background:rgba(255,255,255,.28);border:2px solid rgba(255,255,255,.7);text-align:center;padding-top:40px"><div class="demi" style="font-size:52px;color:#4a2408">${a}</div><div class="sub" style="font-size:40px;color:#5a2c0e;margin-top:14px">${b}</div></div>`).join('') + `</div>`;
  } },
  D06: { w: 1920, h: 3400, bg: 'radial-gradient(ellipse at 50% 55%, #ffad5e 0%, #e9732f 40%, #b8461a 75%, #7e2a0c 100%)', async html(H) {
    return glow(960, 1700, 950, 'rgba(255,220,160,.85)', 0.7) +
      T(0, 150, '95℃ 高温煮洗', { size: 170, align: 'center', shadow: '0 6px 30px rgba(120,40,0,.35)' }) +
      S(0, 375, '除菌洗程序 · 水温加热至 95℃', { size: 54, align: 'center' }) +
      H.img('D06_hot', 0, 620, 1920, 2200) + glow(960, 1640, 420, 'rgba(255,120,40,.5)', 0.6) +
      `<div class="abs" style="left:0;top:2930px;width:1920px;display:flex;justify-content:center;gap:40px">` +
      [['heat', '95℃ 高温', '内裤袜子高温洗护'], ['basket', '不锈钢内桶', '耐高温 易清洁'], ['thermo', '两档温度', '45℃ 加热洗 · 95℃ 除菌洗']].map(([n, a, b]) =>
        `<div style="width:520px;height:330px;border-radius:40px;background:rgba(255,255,255,.16);border:2px solid rgba(255,255,255,.55);text-align:center;padding-top:34px">${icon(n, { size: 110, color: '#fff', stroke: 2.4 })}<div class="demi" style="font-size:50px;color:#fff;margin-top:8px">${a}</div><div class="sub" style="font-size:36px;color:#fff;opacity:.85;margin-top:6px">${b}</div></div>`).join('') + `</div>`;
  } },
  D07: { w: 1920, h: 4720, bg: 'linear-gradient(180deg, #f9dcc0 0%, #f2b583 55%, #e99a63 100%)', async html(H) {
    const pts = await H.pts('D07_dry', 0, 600, 1920, 2200);
    return glow(960, 1700, 950, 'rgba(255,245,230,.9)', 0.7) +
      T(84, 150, '洗烘一体', { size: 170, color: '#fff', shadow: '0 6px 26px rgba(150,70,20,.25)' }) +
      T(84, 350, '一键烘干', { size: 170, grad: 'linear-gradient(180deg,#d4501c,#a8360c)' }) +
      S(90, 580, '洗完直接烘干 · 不用等晾晒', { size: 52, color: '#5a2c0e' }) +
      H.img('D07_dry', 0, 600, 1920, 2200) +
      callouts(pts, ['① 风机送风', '② PTC 加热', '③ 热风送入内桶'], { side: [-1, 1, 1], len: 200, color: '#5a2408', dotC: '#ffffff', size: 46, W: 1920, H: 3800, elbow: [-120, -160, 120] }) +
      `<div class="abs" style="left:110px;top:2900px;width:1700px;height:760px;border-radius:48px;background:rgba(255,255,255,.3);border:2px solid rgba(255,255,255,.7)"></div>` +
      `<div class="abs" style="left:170px;top:2960px;width:640px;height:640px;border-radius:50%;overflow:hidden;box-shadow:0 20px 50px rgba(120,50,10,.35)">${cimg(`${H.L}/D07_panel.png`, -30, -30, 700, 700, 'position:absolute')}</div>` +
      T(900, 3060, '烘干程序', { size: 92, color: '#4a2408' }) +
      `<div class="abs num" style="left:900px;top:3190px;font-size:190px;color:#c2410c;line-height:1">2:30</div>` +
      S(906, 3420, '面板显示 2 小时 30 分 · 约 2.5 小时', { size: 42, color: '#5a2c0e' }) +
      `<div class="abs" style="left:110px;top:3740px;width:1700px;height:860px;border-radius:48px;background:rgba(255,255,255,.3);border:2px solid rgba(255,255,255,.7)"></div>` +
      T(0, 3800, '洗烘随心组合', { size: 92, align: 'center', color: '#4a2408' }) +
      S(0, 3925, '6种程序都能加烘干，洗完接着烘 · 也可以单独烘干', { size: 44, align: 'center', color: '#5a2c0e' }) +
      `<div class="abs" style="left:170px;top:4030px;width:1580px;display:grid;grid-template-columns:repeat(3,1fr);gap:24px">` +
      ['标准洗', '快速洗', '浸泡洗', '加热洗', '除菌洗', '脱水'].map((p) => `<div class="pill" style="height:112px;background:rgba(255,255,255,.7);color:#4a2408;font-size:44px">${p}<span style="color:#c2410c;margin:0 .35em">＋</span>烘干</div>`).join('') + `</div>` +
      `<div class="abs pill" style="left:170px;top:4320px;width:1580px;height:130px;background:linear-gradient(90deg,#c2410c,#e8692a);color:#fff;font-size:52px">单独烘干 · 不洗也能直接烘</div>`;
  } },
  D08: { w: 1920, h: 3000, bg: 'linear-gradient(180deg, #0f1114 0%, #1b1e23 100%)', async html(H) {
    return T(0, 150, '不锈钢内桶', { size: 160, align: 'center' }) +
      S(0, 360, '菱形压纹桶壁 · 耐高温 · 易清洁', { size: 54, align: 'center', color: 'rgba(255,255,255,.88)' }) +
      `<div class="abs" style="left:90px;top:540px;width:1740px;height:1740px;border-radius:60px;overflow:hidden">${cimg(`${H.L}/D08_macro.png`, -90, -20, 1920, 1800, 'position:absolute')}</div>` +
      `<div class="abs" style="left:0;top:2440px;width:1920px;display:flex;justify-content:center;gap:40px">` +
      [['steel', '不锈钢材质', '耐高温 不怕 95℃ 煮洗'], ['basket', '菱形压纹', '桶壁立体压纹'], ['drop', '密布排水孔', '洗涤脱水 排水顺畅']].map(([n, a, b]) =>
        `<div style="width:520px;height:400px;border-radius:40px;background:linear-gradient(180deg,#262a31,#1a1d22);border:2px solid rgba(255,255,255,.12);text-align:center;padding-top:44px">${icon(n, { size: 120, color: '#d9dee6', stroke: 2.2 })}<div class="demi" style="font-size:50px;color:#fff;margin-top:14px">${a}</div><div class="sub" style="font-size:36px;color:#fff;opacity:.7;margin-top:8px">${b}</div></div>`).join('') + `</div>`;
  } },
  D09: { w: 1920, h: 3200, bg: 'linear-gradient(180deg, #5b6977 0%, #8a98a6 50%, #6c7a88 100%)', async html(H) {
    const steps = [['inlet', '自动进水'], ['wave', '正反转洗涤'], ['drain', '自动排水'], ['spin', '脱水']];
    return T(84, 140, '全自动洗涤', { size: 160 }) +
      S(90, 350, '自动进水 · 内桶正反转洗涤 · 自动排水', { size: 52 }) +
      `<div class="abs" style="left:90px;top:520px;width:1740px;height:1700px;border-radius:60px;overflow:hidden">${cimg(`${H.L}/D09_wash.png`, -90, -40, 1920, 1800, 'position:absolute')}</div>` +
      `<div class="abs" style="left:0;top:2380px;width:1920px;display:flex;justify-content:center;align-items:flex-start;gap:0">` +
      steps.map(([n, l], i) => `<div style="width:300px;text-align:center"><div style="width:200px;height:200px;margin:0 auto;border-radius:50%;background:rgba(255,255,255,.18);border:3px solid rgba(255,255,255,.7);display:flex;align-items:center;justify-content:center">${icon(n, { size: 120, color: '#fff', stroke: 2.4 })}</div><div class="demi" style="font-size:46px;margin-top:26px">${l}</div></div>${i < 3 ? `<div style="width:120px;height:200px;display:flex;align-items:center;justify-content:center;font-size:70px;opacity:.7">›</div>` : ''}`).join('') + `</div>` +
      S(0, 2860, '选好程序 一键启动 · 洗涤过程自动完成', { size: 48, align: 'center' });
  } },
  D10: { w: 1920, h: 2800, bg: 'linear-gradient(180deg, #0f1725 0%, #1b2433 100%)', async html(H) {
    return T(0, 140, '独立脱水', { size: 160, align: 'center' }) +
      S(0, 350, '可单独选择脱水 · 手洗衣物也能甩干', { size: 54, align: 'center' }) +
      `<div class="abs" style="left:90px;top:520px;width:1740px;height:1600px;border-radius:60px;overflow:hidden">${cimg(`${H.L}/D10_spin.png`, -90, 0, 1920, 1600, 'position:absolute')}</div>` +
      `<div class="abs" style="left:0;top:2260px;width:1920px;display:flex;justify-content:center;gap:40px">` +
      [['spin', '脱水程序', '面板一键选择'], ['steel', '不锈钢内桶', '高速旋转甩水'], ['drain', '自动排水', '甩出的水自动排走']].map(([n, a, b]) =>
        `<div style="width:520px;height:380px;border-radius:40px;background:rgba(255,255,255,.07);border:2px solid rgba(255,255,255,.14);text-align:center;padding-top:40px">${icon(n, { size: 110, color: '#cfe0ff', stroke: 2.2 })}<div class="demi" style="font-size:48px;margin-top:14px">${a}</div><div class="sub" style="font-size:36px;opacity:.7;margin-top:8px">${b}</div></div>`).join('') + `</div>`;
  } },
  D11: { w: 1920, h: 3000, bg: 'linear-gradient(180deg, #1a1c20 0%, #0d0e10 100%)', async html(H) {
    const pts = await H.pts('D11_rear', 0, 620, 1920, 1500);
    return T(0, 150, '自动进排水', { size: 160, align: 'center' }) +
      S(0, 360, '进水口 · 排水口 · 电源线 集中在机身背面', { size: 52, align: 'center' }) +
      H.img('D11_rear', 0, 620, 1920, 1500) +
      callouts(pts.map(([x, y]) => [x, y]), ['排水口', '电源线', '进水口'], { side: [-1, 1, 1], len: 160, color: '#fff', size: 46, W: 1920, H: 3000, elbow: [200, 260, 200] }) +
      `<div class="abs" style="left:0;top:2320px;width:1920px;display:flex;justify-content:center;gap:40px">` +
      [['inlet', '自动进水', '接好进水管'], ['drain', '自动排水', '接好排水管'], ['check', '一键启动', '洗涤全程自动']].map(([n, a, b]) =>
        `<div style="width:520px;height:380px;border-radius:40px;background:rgba(255,255,255,.06);border:2px solid rgba(255,255,255,.14);text-align:center;padding-top:40px">${icon(n, { size: 110, color: '#e6e9ee', stroke: 2.2 })}<div class="demi" style="font-size:48px;margin-top:14px">${a}</div><div class="sub" style="font-size:36px;opacity:.7;margin-top:8px">${b}</div></div>`).join('') + `</div>`;
  } },
  D12: { w: 1920, h: 3400, bg: 'linear-gradient(180deg, #f3f5f8 0%, #dfe5ec 100%)', async html(H) {
    const pts = await H.pts('D12_open', 0, 560, 1920, 2000);
    return T(84, 150, '上开盖设计', { size: 160, color: NAVY }) +
      S(90, 360, '掀盖即放 · 取放衣物更方便', { size: 52, color: '#3a4a60' }) +
      H.img('D12_open', 0, 560, 1920, 2000) +
      callouts(pts, ['烘干出风口', '白色上盖内衬', '不锈钢内桶'], { side: [1, -1, 1], len: 180, color: NAVY, dotC: '#2f6bff', size: 46, W: 1920, H: 3400, elbow: [-80, -60, 140] }) +
      `<div class="abs" style="left:0;top:2700px;width:1920px;display:flex;justify-content:center;gap:40px">` +
      [['lid', '上开盖', '开盖约 95°'], ['wind', '盖内出风口', '烘干热风从上往下吹'], ['touch', '玻璃盖面', '面板触控操作']].map(([n, a, b]) =>
        `<div style="width:520px;height:380px;border-radius:40px;background:#fff;box-shadow:0 14px 40px rgba(30,50,80,.10);text-align:center;padding-top:40px">${icon(n, { size: 110, color: NAVY, stroke: 2.4 })}<div class="demi" style="font-size:48px;color:${NAVY};margin-top:14px">${a}</div><div class="sub" style="font-size:36px;color:#4a5a70;margin-top:8px">${b}</div></div>`).join('') + `</div>`;
  } },
  D13: { w: 1920, h: 3200, bg: '#0f1824', async html(H) {
    return glow(960, 1500, 800, 'rgba(60,150,255,.35)', 0.8) +
      T(0, 150, '四角减振', { size: 160, align: 'center' }) +
      S(0, 360, '外桶四角弹簧悬挂 · 运转更平稳', { size: 54, align: 'center' }) +
      H.img('D13_springs', 0, 560, 1920, 1900) +
      `<div class="abs" style="left:0;top:2560px;width:1920px;display:flex;justify-content:center;gap:40px">` +
      [['spring', '四角弹簧', '外桶悬挂支撑'], ['spin', '洗涤脱水', '缓冲内桶转动'], ['check', '平稳运行', '桌面摆放更安心']].map(([n, a, b]) =>
        `<div style="width:520px;height:380px;border-radius:40px;background:rgba(80,160,255,.08);border:2px solid rgba(120,190,255,.25);text-align:center;padding-top:40px">${icon(n, { size: 110, color: '#9fd3ff', stroke: 2.2 })}<div class="demi" style="font-size:48px;margin-top:14px">${a}</div><div class="sub" style="font-size:36px;opacity:.7;margin-top:8px">${b}</div></div>`).join('') + `</div>`;
  } },
  D14: { w: 1920, h: 3500, bg: 'linear-gradient(180deg, #1c1d20 0%, #101113 100%)', async html(H) {
    const L = H.L;
    const lab = (x, y, t, s) => `<div class="full" style="background:linear-gradient(180deg, rgba(12,13,15,.88) 0%, rgba(12,13,15,.45) 22%, rgba(0,0,0,0) 40%)"></div><div class="t" style="left:${x}px;top:${y}px;font-size:66px;color:#e8c99a">${t}</div><div class="s" style="left:${x + 4}px;top:${y + 92}px;font-size:36px;color:#fff;opacity:.85">${s}</div>`;
    const bd = 'border:2px solid rgba(232,201,154,.35);';
    return T(0, 140, '品质细节', { size: 150, align: 'center' }) +
      S(0, 330, '看得见的用心', { size: 52, align: 'center', color: 'rgba(255,255,255,.8)' }) +
      card(110, 480, 1700, 1100, '#141518', cimg(`${L}/D14_panel.png`, 0, 0, 1700, 1100) + lab(70, 70, '玻璃触控面板', '紫色光圈 · 数码显示'), bd) +
      card(110, 1630, 830, 830, '#141518', cimg(`${L}/D14_spout.png`, 0, 0, 830, 830) + lab(56, 56, '前端凹口', '浅灰口沿 · 开盖顺手'), bd) +
      card(980, 1630, 830, 830, '#141518', cimg(`${L}/D14_edge.png`, 0, 0, 830, 830) + lab(56, 56, '圆润机身', '石墨灰 · 金属质感'), bd) +
      card(110, 2510, 1700, 800, '#141518', cimg(`${L}/D14_base.png`, 0, 0, 1700, 800) + lab(70, 70, '黑色底座', '四角支脚 · 稳稳落地'), bd);
  } },
  D15: { w: 1920, h: 3600, bg: 'linear-gradient(180deg, #232427 0%, #141517 100%)', async html(H) {
    const p = await H.pts('D15_front', 310, 420, 1300, 1400);
    let dims = '';
    if (p.length >= 5) {
      const [lb, rb, lt, rt, rbb] = p;
      const yb = Math.max(lb[1], rb[1]) + 70, xl = lb[0] - 80;
      dims = `<svg class="ov" width="1920" height="3600" viewBox="0 0 1920 3600"><g stroke="#fff" stroke-width="3" fill="#fff">
        <line x1="${lb[0]}" y1="${yb}" x2="${rb[0]}" y2="${yb}"/><circle cx="${lb[0]}" cy="${yb}" r="8"/><circle cx="${rb[0]}" cy="${yb}" r="8"/>
        <line x1="${xl}" y1="${lt[1]}" x2="${xl}" y2="${lb[1]}"/><circle cx="${xl}" cy="${lt[1]}" r="8"/><circle cx="${xl}" cy="${lb[1]}" r="8"/>
        <line x1="${rb[0] + 70}" y1="${rb[1]}" x2="${rbb[0] + 150}" y2="${rbb[1] - 40}"/><circle cx="${rb[0] + 70}" cy="${rb[1]}" r="8"/><circle cx="${rbb[0] + 150}" cy="${rbb[1] - 40}" r="8"/></g></svg>
        <div class="abs num" style="left:${(lb[0] + rb[0]) / 2 - 150}px;width:300px;text-align:center;top:${yb + 22}px;font-size:56px">33cm</div>
        <div class="abs num" style="left:${xl - 220}px;width:190px;text-align:right;top:${(lt[1] + lb[1]) / 2 - 34}px;font-size:56px">35cm</div>
        <div class="abs num" style="left:${rbb[0] + 175}px;top:${rbb[1] - 110}px;font-size:56px">33cm</div>`;
    }
    const rows = [['产品名称', '小型洗衣机', '配置', '高温洗烘款'], ['洗涤容量', '0.7kg', '开盖方式', '上开盖'], ['加热温度', '45℃ 加热洗 / 95℃ 除菌洗', '脱水', '独立脱水'],
      ['进排水', '自动进排水', '内盖', '无'], ['内桶', '不锈钢（菱形压纹）', '', ''], ['洗涤程序', '标准洗 / 快速洗 / 浸泡洗 / 加热洗 / 除菌洗 / 脱水', '', ''],
      ['烘干', '6种程序都能加烘干，也可单独烘干（烘干约 2.5 小时）', '', ''], ['机身尺寸', '宽33cm × 深33cm × 高35cm', '', '']];
    return T(0, 140, '产品参数', { size: 150, align: 'center' }) +
      H.img('D15_front', 310, 420, 1300, 1400) + dims +
      `<div class="abs" style="left:110px;top:2000px;width:1700px">` + rows.map(([a, b, c, d]) => `<div style="display:flex;border-bottom:2px solid rgba(255,255,255,.16);padding:34px 10px;font-size:42px">
        <div style="width:${c ? 850 : 1700}px;display:flex"><span style="color:rgba(255,255,255,.6);width:220px;flex:none">${a}</span><span style="color:#fff">${b}</span></div>
        ${c ? `<div style="width:850px;display:flex"><span style="color:rgba(255,255,255,.6);width:200px;flex:none">${c}</span><span style="color:#fff">${d}</span></div>` : ''}</div>`).join('') + `</div>`;
  } },
};
