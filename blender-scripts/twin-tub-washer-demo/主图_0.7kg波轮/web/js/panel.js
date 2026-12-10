// 上盖玻璃面板，Canvas 代码绘制。功能键（名称、图标、图标配色、位置）按用户提供的 UI 贴纸
// reference/UI贴纸_功能键.webp 核对（贴纸外圆标注 Ø183mm，按此换算 mm）；圆环颜色与 8:88 数码按参考主图。
// 坐标单位 mm，原点 = 圆环中心，u 向右、v 向上（站在出水嘴一侧看）。
// 输出两张贴图：print（丝印，作漫反射颜色）与 glow（数码管/圆环发光，作自发光）。

export const PANEL = {
  sizeMM: 240,         // 贴图覆盖 240×240mm（上盖约 230×220mm）
  px: 2048,
  ringR: 44, ringW: 3.0, ringGapDeg: 5,
  ringColor: '#c77be6', ringGlow: '#9c3fd6',
  digits: '8:88', digitH: 19, digitW: 10.5, digitStroke: 2.3, digitY: 3,
  centerLabel: '烘干',   // 面板中间文字（UI 贴纸同为“烘干”）
  // 上方程序键：贴纸从左到右；u,v = 键位中心，图标在其下 4.3mm、名称在其上 8.5mm；colors = 图标左下→右上渐变
  programs: [
    { label: '标准洗', icon: 'std', u: -59.5, v: 3.0, colors: ['#8cc485', '#e6ece1'] },
    { label: '快速洗', icon: 'fast', u: -48.1, v: 39.7, colors: ['#98c98e', '#e7ece0'] },
    { label: '浸泡洗', icon: 'soak', u: -18.2, v: 60.8, colors: ['#7c80c4', '#d8d3df'] },
    { label: '加热洗', icon: 'heat45', u: 18.3, v: 60.8, colors: ['#b277a5', '#e1d6db'] },
    { label: '除菌洗', icon: 'heat95', u: 48.9, v: 38.3, colors: ['#6f86c0', '#cdd1de'] },
    { label: '脱水', icon: 'spin', u: 59.9, v: 3.0, colors: ['#6a83c0', '#d3d1df'] },
  ],
  programIcon: 16.5, programLabel: 5.2,
  // 下方按键：图标中心 u,v；名称在其下 16mm
  buttons: [
    { label: '程序', icon: 'clover', u: -40.8, v: -43.4 },
    { label: '电源', icon: 'power', u: 0, v: -60.3 },
    { label: '启动/暂停', icon: 'playPause', u: 40.6, v: -43.4 },
  ],
  buttonLabel: 5.9,
  labelColor: '#eceae7',
  buttonColor: '#f2f1ee',
  buttonRing: '#3f423d',
  printColor: '#c4c8ce',   // 中间“烘干”等其余丝印
  labelFont: 'LTH-Demi',
};

const SEG = { // 七段：a 上 b 右上 c 右下 d 下 e 左下 f 左上 g 中
  '0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd', '6': 'afgedc', '7': 'abc', '8': 'abcdefg', '9': 'abcfgd',
};

export function makePanelTextures(THREE, P = PANEL) {
  const N = P.px, k = N / P.sizeMM;
  const mk = () => { const c = document.createElement('canvas'); c.width = c.height = N; const x = c.getContext('2d'); x.translate(N / 2, N / 2); x.scale(k, -k); return [c, x]; };
  const [pc, p] = mk();   // 丝印
  const [gc, g] = mk();   // 发光
  p.fillStyle = '#000'; p.fillRect(-P.sizeMM, -P.sizeMM, P.sizeMM * 2, P.sizeMM * 2);
  g.fillStyle = '#000'; g.fillRect(-P.sizeMM, -P.sizeMM, P.sizeMM * 2, P.sizeMM * 2);

  // 文字（画布坐标 y 翻转了，写字时局部翻回来）
  const text = (ctx, s, x, y, size, color, align = 'center') => {
    ctx.save(); ctx.translate(x, y); ctx.scale(1, -1);
    ctx.font = `${size}px ${P.labelFont}`; ctx.textAlign = align; ctx.textBaseline = 'middle';
    ctx.fillStyle = color; ctx.fillText(s, 0, 0); ctx.restore();
  };

  // 圆环：四段弧，缝在 0/90/180/270°
  const ring = (ctx, color, width, blur) => {
    ctx.save(); ctx.filter = blur ? `blur(${blur * k}px)` : 'none';
    ctx.strokeStyle = color; ctx.lineWidth = width; ctx.lineCap = 'butt';
    for (let q = 0; q < 4; q++) {
      const a0 = (q * 90 + P.ringGapDeg / 2) * Math.PI / 180, a1 = ((q + 1) * 90 - P.ringGapDeg / 2) * Math.PI / 180;
      ctx.beginPath(); ctx.arc(0, 0, P.ringR, a0, a1); ctx.stroke();
    }
    ctx.restore();
  };
  ring(g, P.ringGlow, P.ringW * 3.2, 3.2);
  ring(g, P.ringColor, P.ringW, 0);
  ring(g, 'rgba(255,235,255,0.55)', P.ringW * 0.35, 0.3);
  ring(p, '#2a1f30', P.ringW, 0);

  // 七段数码 8:88（发光白），未点亮段作暗印
  const segPath = (ctx, x, y, w, h, t, seg) => {
    const hw = t / 2, m = t * 0.18;
    const H = (cx, cy, L) => { ctx.beginPath(); ctx.moveTo(cx - L / 2, cy); ctx.lineTo(cx - L / 2 + hw, cy + hw); ctx.lineTo(cx + L / 2 - hw, cy + hw); ctx.lineTo(cx + L / 2, cy); ctx.lineTo(cx + L / 2 - hw, cy - hw); ctx.lineTo(cx - L / 2 + hw, cy - hw); ctx.closePath(); ctx.fill(); };
    const V = (cx, cy, L) => { ctx.beginPath(); ctx.moveTo(cx, cy - L / 2); ctx.lineTo(cx + hw, cy - L / 2 + hw); ctx.lineTo(cx + hw, cy + L / 2 - hw); ctx.lineTo(cx, cy + L / 2); ctx.lineTo(cx - hw, cy + L / 2 - hw); ctx.lineTo(cx - hw, cy - L / 2 + hw); ctx.closePath(); ctx.fill(); };
    const L = w - 2 * m, Lv = h / 2 - 2 * m;
    const S = { a: () => H(x, y + h / 2, L), g: () => H(x, y, L), d: () => H(x, y - h / 2, L),
      f: () => V(x - w / 2, y + h / 4, Lv), b: () => V(x + w / 2, y + h / 4, Lv), e: () => V(x - w / 2, y - h / 4, Lv), c: () => V(x + w / 2, y - h / 4, Lv) };
    for (const s of seg) S[s]();
  };
  const chars = [...P.digits];
  const pitch = P.digitW + 4.6, colonW = 4.2;
  let total = 0; for (const c of chars) total += c === ':' ? colonW : pitch;
  let x = -total / 2;
  for (const c of chars) {
    if (c === ':') {
      for (const yy of [P.digitY + P.digitH * 0.2, P.digitY - P.digitH * 0.2]) {
        for (const [ctx, col, bl] of [[g, 'rgba(255,255,255,0.35)', 1.2], [g, '#f4f6fb', 0]]) {
          ctx.save(); ctx.filter = bl ? `blur(${bl * k}px)` : 'none'; ctx.fillStyle = col; ctx.beginPath(); ctx.arc(x + colonW / 2, yy, 1.15, 0, Math.PI * 2); ctx.fill(); ctx.restore();
        }
      }
      x += colonW; continue;
    }
    const cx = x + pitch / 2;
    p.save(); p.fillStyle = '#1b1d21'; p.transform(1, 0, 0.12, 1, 0, 0); segPath(p, cx - 0.12 * P.digitY, P.digitY, P.digitW, P.digitH, P.digitStroke, 'abcdefg'); p.restore();
    for (const [col, bl] of [['rgba(255,255,255,0.32)', 1.4], ['#f5f7fc', 0]]) {
      g.save(); g.filter = bl ? `blur(${bl * k}px)` : 'none'; g.fillStyle = col; g.transform(1, 0, 0.12, 1, 0, 0);
      segPath(g, cx - 0.12 * P.digitY, P.digitY, P.digitW, P.digitH, P.digitStroke, SEG[c]); g.restore();
    }
    x += pitch;
  }
  text(p, P.centerLabel, 0, P.digitY - P.digitH / 2 - 7, 4.6, P.printColor);
  text(g, P.centerLabel, 0, P.digitY - P.digitH / 2 - 7, 4.6, 'rgba(210,214,222,0.35)');

  // ---- 功能键图标（按 UI 贴纸线稿重画；局部坐标单位约 1mm，宽 ±8、y 向上）----
  const ERASE = '#000';
  const shirtPath = (ctx) => {
    ctx.beginPath();
    ctx.moveTo(-2.3, 6.0); ctx.quadraticCurveTo(0, 4.2, 2.3, 6.0);
    ctx.lineTo(5.2, 5.2); ctx.lineTo(8.0, 2.4); ctx.lineTo(6.1, 0.5); ctx.lineTo(4.6, 1.6);
    ctx.lineTo(4.6, -6.0); ctx.lineTo(-4.6, -6.0); ctx.lineTo(-4.6, 1.6);
    ctx.lineTo(-6.1, 0.5); ctx.lineTo(-8.0, 2.4); ctx.lineTo(-5.2, 5.2); ctx.closePath();
  };
  const erase = (ctx, fn) => { ctx.save(); ctx.fillStyle = ERASE; ctx.strokeStyle = ERASE; fn(); ctx.restore(); };
  const wave = (ctx, x0, x1, y, amp, len) => { ctx.beginPath(); for (let x = x0; x <= x1 + 1e-6; x += 0.1) { const yy = y + amp * Math.sin((x - x0) / len * Math.PI * 2); x === x0 ? ctx.moveTo(x, yy) : ctx.lineTo(x, yy); } ctx.stroke(); };
  const badgeText = (ctx, str, x, y, size, fill) => { ctx.save(); ctx.translate(x, y); ctx.scale(1, -1); ctx.font = `${size}px LTH-Heavy`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillStyle = fill; ctx.fillText(str, 0, 0); ctx.restore(); };

  const programIcon = (ctx, it, cx, cy, size) => {
    ctx.save(); ctx.translate(cx, cy); ctx.scale(size / 16, size / 16);
    const gr = ctx.createLinearGradient(-8, -6, 8, 6);
    gr.addColorStop(0, it.colors[0]); gr.addColorStop(0.55, it.colors[0]); gr.addColorStop(1, it.colors[1]);
    ctx.strokeStyle = gr; ctx.fillStyle = gr; ctx.lineWidth = 1.0; ctx.lineJoin = 'round'; ctx.lineCap = 'round';
    if (it.icon !== 'soak') { shirtPath(ctx); ctx.stroke(); }
    if (it.icon === 'std') {          // 标准洗：衣服 + 左下三道水波
      erase(ctx, () => ctx.fillRect(-9, -7, 7.6, 7.4));
      for (const y of [-1.2, -3.2, -5.2]) wave(ctx, -8.4, -2.4, y, 0.55, 2.0);
    }
    if (it.icon === 'fast') {         // 快速洗：衣服 + 闪电 + 速度线
      erase(ctx, () => ctx.fillRect(-9.2, -7, 11.4, 8.2));
      ctx.beginPath(); ctx.moveTo(1.2, 0.6); ctx.lineTo(-2.2, -2.9); ctx.lineTo(-0.2, -2.9); ctx.lineTo(-1.8, -6.3); ctx.lineTo(1.9, -2.2); ctx.lineTo(-0.1, -2.2); ctx.closePath(); ctx.stroke();
      for (const [y, x0] of [[-1.4, -8.2], [-3.2, -8.9], [-5.0, -8.2]]) { ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(-3.6, y); ctx.stroke(); }
    }
    if (it.icon === 'soak') {         // 浸泡洗：盆 + 衣物 + 气泡
      ctx.beginPath(); ctx.moveTo(-6.4, 1.0); ctx.lineTo(-4.6, -5.6); ctx.quadraticCurveTo(-4.4, -6.2, -3.8, -6.2); ctx.lineTo(3.8, -6.2); ctx.quadraticCurveTo(4.4, -6.2, 4.6, -5.6); ctx.lineTo(6.4, 1.0); ctx.closePath(); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(-5.4, 1.0); ctx.quadraticCurveTo(-5.0, 4.4, -3.0, 4.4); ctx.quadraticCurveTo(-1.4, 4.4, -0.8, 3.4); ctx.quadraticCurveTo(0, 2.8, 0.8, 3.4); ctx.quadraticCurveTo(1.4, 4.4, 3.0, 4.4); ctx.quadraticCurveTo(5.0, 4.4, 5.4, 1.0); ctx.stroke();
      wave(ctx, -5.2, 5.2, -1.2, 0.4, 3.5);
      for (const [x, y, r] of [[-6.9, 4.3, 0.95], [-5.6, 6.2, 0.65], [6.6, 3.4, 0.9], [7.4, 5.2, 0.55], [5.4, 5.6, 0.5]]) { ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke(); }
    }
    if (it.icon === 'heat45' || it.icon === 'heat95') {  // 加热洗 45℃ / 除菌洗 95℃
      erase(ctx, () => ctx.fillRect(-9.4, -7.2, 11.6, 6.6));
      badgeText(ctx, it.icon === 'heat45' ? '45℃' : '95℃', -3.4, -3.7, 5.6, gr);
    }
    if (it.icon === 'spin') {         // 脱水：衣服 + 右下螺旋
      erase(ctx, () => { ctx.beginPath(); ctx.arc(4.5, -3.9, 3.5, 0, Math.PI * 2); ctx.fill(); });
      ctx.beginPath();
      for (let t = 0; t <= 1; t += 0.005) { const a = t * Math.PI * 2 * 2.4, r = 0.25 + 2.55 * t; const x = 4.5 + r * Math.cos(a), y = -3.9 + r * Math.sin(a); t === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y); }
      ctx.stroke();
    }
    ctx.restore();
  };

  const buttonIcon = (ctx, kind, cx, cy) => {
    ctx.save(); ctx.translate(cx, cy);
    ctx.lineJoin = 'round'; ctx.lineCap = 'round';
    ctx.strokeStyle = P.buttonRing; ctx.lineWidth = 0.3; ctx.beginPath(); ctx.arc(0, 0, 10, 0, Math.PI * 2); ctx.stroke();
    ctx.strokeStyle = P.buttonColor; ctx.lineWidth = 0.85; ctx.beginPath(); ctx.arc(0, 0, 7.4, 0, Math.PI * 2); ctx.stroke();
    if (kind === 'clover') {          // 程序：四瓣
      ctx.lineWidth = 0.8;
      // 每瓣为水滴形：尖端朝圆心，圆头朝四角
      const d = 2.9, r = 2.0, phi = Math.acos(r / d);
      for (const ang of [45, 135, 225, 315]) {
        ctx.save(); ctx.rotate(ang * Math.PI / 180);
        ctx.beginPath(); ctx.moveTo(0.45, 0);
        ctx.arc(d, 0, r, Math.PI + phi, Math.PI - phi + Math.PI * 2);
        ctx.closePath(); ctx.stroke();
        ctx.restore();
      }
    }
    if (kind === 'power') {           // 电源
      ctx.lineWidth = 0.9;
      ctx.beginPath(); ctx.arc(0, -0.3, 4.6, (90 + 36) * Math.PI / 180, (90 - 36 + 360) * Math.PI / 180); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, 5.2); ctx.lineTo(0, 0.9); ctx.stroke();
    }
    if (kind === 'playPause') {       // 启动/暂停 II▷
      ctx.lineWidth = 0.85;
      for (const x of [-4.0, -2.4]) { ctx.beginPath(); ctx.moveTo(x, 3.1); ctx.lineTo(x, -3.1); ctx.stroke(); }
      ctx.beginPath(); ctx.moveTo(-0.6, 3.4); ctx.lineTo(4.4, 0); ctx.lineTo(-0.6, -3.4); ctx.closePath(); ctx.stroke();
    }
    ctx.restore();
  };

  for (const it of P.programs) {
    programIcon(p, it, it.u, it.v - 4.3, P.programIcon);
    text(p, it.label, it.u, it.v + 8.5, P.programLabel, P.labelColor);
  }
  for (const it of P.buttons) {
    buttonIcon(p, it.icon, it.u, it.v);
    text(p, it.label, it.u, it.v - 16, P.buttonLabel, P.labelColor);
  }

  const mkTex = (c, srgb) => { const t = new THREE.CanvasTexture(c); t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; t.anisotropy = 16; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; return t; };
  return { print: mkTex(pc, true), glow: mkTex(gc, true), canvases: [pc, gc] };
}
