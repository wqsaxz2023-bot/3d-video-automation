// 门玻璃触控显示（代码绘制）。版式依据用户提供的显示贴设计稿「戴森滚筒显示贴 2050100277」，
// 亮起效果参考用户实拍启动图；不含照片中的环境倒影。上下桶为同一套界面（用户 2026-10-09 确认）。
// 坐标：面板半径 R=1（显示贴外圆），x 右、y 上；canvas 2048²，1 单位 = 1000px。
import * as THREE from 'three';

const S = 2048, U = 1000, C = 1024;
const X = (x) => C + x * U, Y = (y) => C - y * U;
const FONT = '"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif';

// 版面（由设计稿像素量取：圆心 (640,655)，外圆半径 625px）
export const LAYOUT = {
  ring: { r: 0.87, w: 0.036, gaps: [90, 30, -30, -90, -150, 150], gapDeg: 3.6 },
  digits: { y: 0.552, h: 0.29, w: 0.14, xs: [-0.32, 0.08, 0.33], colonX: -0.13 },
  status: {
    forbid: { x: -0.496, y: 0.264, t: ['严禁', '开门'], c: '#ff3b30' },
    washing: { x: -0.256, y: 0.264, t: ['清洗', '中'], c: '#ffffff' },
    lock: { x: 0, y: 0.264, icon: 'lock', c: '#ffffff' },
    drying: { x: 0.256, y: 0.264, t: ['烘干', '中'], c: '#ffffff' },
    canopen: { x: 0.493, y: 0.264, t: ['可以', '开门'], c: '#2fd36b' },
    hosting: { x: 0.296, y: -0.568, t: ['托管', '中'], c: '#ffffff' },
    sterilizing: { x: 0.493, y: -0.568, t: ['杀菌', '中'], c: '#ffffff' },
    wifi: { x: -0.488, y: -0.576, icon: 'wifi', c: '#ffffff' },
  },
  keys: {
    standard: { x: -0.704, y: 0.048, label: '标准', icon: 'standard' },
    quick: { x: -0.42, y: 0.048, label: '快洗', icon: 'quick' },
    heat: { x: -0.14, y: 0.048, label: '加热', icon: 'heat' },
    stain: { x: 0.14, y: 0.048, label: '顽渍', icon: 'stain' },
    spin: { x: 0.422, y: 0.048, label: '单脱', icon: 'spin' },
    clean: { x: 0.704, y: 0.048, label: '洁桶', icon: 'clean' },
    program: { x: -0.576, y: -0.256, label: '程序', icon: 'program', labelDy: -0.104 },
    start: { x: -0.235, y: -0.256, label: '启动', icon: 'start', labelDy: -0.104 },
    dry: { x: 0.24, y: -0.256, label: '单烘', icon: 'dry', labelDy: -0.104 },
    adjust: { x: 0.576, y: -0.256, label: '调节', icon: 'adjust', labelDy: -0.104 },
    power: { x: 0, y: -0.632, icon: 'power' },
  },
  dots: [], // 设计稿两侧黄点：用户 2026-10-09 要求去掉（原位置 (±0.752, −0.176)）
};

const SEG = { 0: 'abcdef', 1: 'bc', 2: 'abged', 3: 'abgcd', 4: 'fgbc', 5: 'afgcd', 6: 'afgedc', 7: 'abc', 8: 'abcdefg', 9: 'abcdfg', ' ': '' };

function glow(g, color, blur) { g.shadowColor = color; g.shadowBlur = blur; }

function sphere(g, x, y, r, c0, c1) {
  const gr = g.createRadialGradient(X(x - r * 0.35), Y(y + r * 0.4), r * U * 0.08, X(x), Y(y), r * U);
  gr.addColorStop(0, c0); gr.addColorStop(1, c1);
  g.fillStyle = gr; g.beginPath(); g.arc(X(x), Y(y), r * U, 0, Math.PI * 2); g.fill();
}

function drawIcon(g, k) {
  const { x, y, icon } = k, r = 0.068, px = r * U;
  g.save();
  glow(g, 'rgba(255,255,255,0.35)', 14);
  const cx = X(x), cy = Y(y);
  const clip = () => { g.beginPath(); g.arc(cx, cy, px, 0, Math.PI * 2); g.clip(); };
  if (icon === 'standard') {
    sphere(g, x, y, r, '#ffffff', '#c9d3e6'); clip();
    const cols = ['#e8463a', '#2f7de0', '#3bbf5a', '#f5c518', '#a54bd6'];
    cols.forEach((c, i) => { g.fillStyle = c; g.beginPath(); const a = i * 1.26; g.ellipse(cx + Math.cos(a) * px * 0.35, cy + Math.sin(a) * px * 0.35, px * 0.42, px * 0.22, a + 0.6, 0, Math.PI * 2); g.fill(); });
  } else if (icon === 'quick') {
    sphere(g, x, y, r, '#f2fbff', '#6aaed8'); clip();
    g.strokeStyle = 'rgba(255,255,255,0.95)'; g.lineWidth = px * 0.12;
    for (let i = 0; i < 3; i++) { g.beginPath(); g.arc(cx - px * 0.1, cy + px * 0.15, px * (0.35 + i * 0.22), Math.PI * 1.05, Math.PI * 1.85); g.stroke(); }
  } else if (icon === 'heat') {
    sphere(g, x, y, r, '#fff1c4', '#c9780e'); clip();
    for (let i = -3; i <= 3; i++) { g.strokeStyle = 'rgba(255,250,220,0.8)'; g.lineWidth = px * 0.06; g.beginPath(); g.moveTo(cx + i * px * 0.22, cy - px); g.lineTo(cx + i * px * 0.18, cy + px * 0.1); g.stroke(); }
    const hg = g.createRadialGradient(cx, cy + px * 0.35, 1, cx, cy + px * 0.35, px * 0.7); hg.addColorStop(0, 'rgba(255,120,20,0.95)'); hg.addColorStop(1, 'rgba(255,120,20,0)');
    g.fillStyle = hg; g.fillRect(cx - px, cy - px, px * 2, px * 2);
  } else if (icon === 'stain') {
    sphere(g, x, y, r, '#ffffff', '#b9b2e6'); clip();
    g.strokeStyle = '#6c4fd0'; g.lineWidth = px * 0.06;
    for (let i = 0; i < 16; i++) { const a = i * Math.PI / 8; g.beginPath(); g.moveTo(cx, cy); g.lineTo(cx + Math.cos(a) * px * 0.78, cy + Math.sin(a) * px * 0.78); g.stroke(); }
    g.fillStyle = '#5b3fc4'; g.beginPath(); g.arc(cx, cy, px * 0.22, 0, Math.PI * 2); g.fill();
  } else if (icon === 'spin') {
    sphere(g, x, y, r, '#e6f3ff', '#3f86d6'); clip();
    g.fillStyle = 'rgba(255,120,180,0.75)'; g.beginPath(); g.arc(cx + px * 0.45, cy + px * 0.3, px * 0.5, 0, Math.PI * 2); g.fill();
    g.strokeStyle = 'rgba(255,255,255,0.95)'; g.lineWidth = px * 0.1; g.beginPath();
    for (let t = 0; t < 12; t += 0.1) { const rr = px * 0.06 * t, a = t * 1.1; const sx = cx + Math.cos(a) * rr, sy = cy + Math.sin(a) * rr; t === 0 ? g.moveTo(sx, sy) : g.lineTo(sx, sy); }
    g.stroke();
  } else if (icon === 'clean') {
    sphere(g, x, y, r, '#ffffff', '#8b9097'); clip();
    g.strokeStyle = 'rgba(70,75,82,0.85)'; g.lineWidth = px * 0.07;
    for (let i = 1; i <= 3; i++) { g.beginPath(); g.ellipse(cx, cy + px * 0.1, px * 0.28 * i, px * 0.2 * i, 0, 0, Math.PI * 2); g.stroke(); }
  } else if (icon === 'program') {
    sphere(g, x, y, r, '#bfe8ff', '#16466f'); clip();
    g.strokeStyle = 'rgba(220,245,255,0.95)'; g.lineWidth = px * 0.1; g.beginPath(); g.arc(cx, cy, px * 0.55, 0, Math.PI * 2); g.stroke();
    g.lineWidth = px * 0.05; g.beginPath(); g.arc(cx, cy, px * 0.3, 0, Math.PI * 2); g.stroke();
  } else if (icon === 'start') {
    sphere(g, x, y, r, '#8cc8ff', '#0b48b8');
    g.fillStyle = '#ffffff'; g.beginPath(); g.moveTo(cx - px * 0.42, cy - px * 0.36); g.lineTo(cx - px * 0.42, cy + px * 0.36); g.lineTo(cx + px * 0.08, cy); g.closePath(); g.fill();
    g.fillRect(cx + px * 0.16, cy - px * 0.36, px * 0.1, px * 0.72); g.fillRect(cx + px * 0.34, cy - px * 0.36, px * 0.1, px * 0.72);
  } else if (icon === 'dry') {
    sphere(g, x, y, r, '#f3faff', '#79b4dc'); clip();
    g.strokeStyle = '#1e4f86'; g.lineWidth = px * 0.08;
    for (let i = 0; i < 5; i++) { const yy = cy - px * 0.55 + i * px * 0.26, w = px * (0.62 - i * 0.12); g.beginPath(); g.moveTo(cx - w, yy); g.quadraticCurveTo(cx, yy + px * 0.12, cx + w, yy); g.stroke(); }
  } else if (icon === 'adjust') {
    g.fillStyle = '#ffffff'; g.font = `700 ${px * 1.35}px ${FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillText('+−', cx, cy - px * 0.05);
  } else if (icon === 'power') {
    g.restore(); g.save();
    glow(g, 'rgba(255,40,30,0.9)', 26);
    g.strokeStyle = '#ff2a1f'; g.lineWidth = 0.017 * U; g.lineCap = 'round';
    g.beginPath(); g.arc(cx, cy, 0.085 * U, -Math.PI / 2 + 0.55, Math.PI * 1.5 - 0.55); g.stroke();
    g.beginPath(); g.moveTo(cx, cy - 0.105 * U); g.lineTo(cx, cy - 0.02 * U); g.stroke();
  }
  g.restore();
}

function drawStatus(g, s) {
  g.save();
  glow(g, s.c, 16); g.fillStyle = s.c; g.strokeStyle = s.c;
  const cx = X(s.x), cy = Y(s.y);
  if (s.icon === 'lock') {
    g.lineWidth = 0.011 * U; g.beginPath(); g.arc(cx, cy - 0.012 * U, 0.024 * U, Math.PI, 0); g.stroke();
    g.strokeRect(cx - 0.034 * U, cy - 0.01 * U, 0.068 * U, 0.06 * U);
    g.beginPath(); g.arc(cx, cy + 0.02 * U, 0.008 * U, 0, Math.PI * 2); g.fill();
  } else if (s.icon === 'wifi') {
    g.lineWidth = 0.014 * U; g.lineCap = 'round';
    for (let i = 1; i <= 3; i++) { g.beginPath(); g.arc(cx, cy + 0.04 * U, 0.03 * i * U, -Math.PI * 0.76, -Math.PI * 0.24); g.stroke(); }
    g.beginPath(); g.arc(cx, cy + 0.04 * U, 0.012 * U, 0, Math.PI * 2); g.fill();
  } else {
    g.font = `500 ${0.05 * U}px ${FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillText(s.t[0], cx, cy - 0.036 * U); g.fillText(s.t[1], cx, cy + 0.036 * U);
  }
  g.restore();
}

function drawDigit(g, ch, x, D) {
  const segs = SEG[ch] ?? '';
  const w = D.w * U, h = D.h * U, t = 0.023 * U, cx = X(x), cy = Y(D.y), gap = t * 0.35;
  const L = (x0, y0, x1, y1) => { g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1, y1); g.stroke(); };
  g.lineWidth = t; g.lineCap = 'round';
  const l = cx - w / 2, r = cx + w / 2, tp = cy - h / 2, md = cy, bt = cy + h / 2;
  const S2 = {
    a: () => L(l + gap, tp, r - gap, tp), g: () => L(l + gap, md, r - gap, md), d: () => L(l + gap, bt, r - gap, bt),
    f: () => L(l, tp + gap, l, md - gap), b: () => L(r, tp + gap, r, md - gap), e: () => L(l, md + gap, l, bt - gap), c: () => L(r, md + gap, r, bt - gap),
  };
  for (const s of segs) S2[s]();
}

export function drawPanel(g, st, t) {
  g.clearRect(0, 0, S, S);
  if (!st) return;
  const Ly = LAYOUT;
  if (!st.on) {
    // 关机状态下长按电源键的示意：只有电源键微亮 + 一圈随按压时长展开的细环（本工程新增，时长为示意）
    if (st.press) {
      const k = Ly.keys.power;
      g.save(); g.globalAlpha = 0.85 * st.press; drawIcon(g, k); g.restore();
      g.save(); g.globalAlpha = 0.7 * st.press; glow(g, 'rgba(255,255,255,0.8)', 14); g.strokeStyle = '#ffffff'; g.lineWidth = 0.008 * U; g.lineCap = 'round';
      g.beginPath(); g.arc(X(k.x), Y(k.y) - 0.03 * U, 0.14 * U, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * Math.min(1, st.hold || 0)); g.stroke(); g.restore();
    }
    return;
  }
  // 外圈分段光环
  g.save(); glow(g, 'rgba(255,255,255,0.9)', 30); g.strokeStyle = '#ffffff'; g.lineWidth = Ly.ring.w * U; g.lineCap = 'butt';
  const gaps = Ly.ring.gaps.map((d) => d * Math.PI / 180).sort((a, b) => a - b), half = Ly.ring.gapDeg * Math.PI / 360;
  for (let i = 0; i < gaps.length; i++) {
    const a0 = gaps[i] + half, a1 = (i + 1 < gaps.length ? gaps[i + 1] : gaps[0] + Math.PI * 2) - half;
    g.beginPath(); g.arc(C, C, Ly.ring.r * U, -a1, -a0); g.stroke();
  }
  g.restore();
  // 数码管
  g.save(); glow(g, 'rgba(255,255,255,0.85)', 22); g.strokeStyle = '#ffffff';
  const ds = (st.digits || '   ').padStart(3, ' ').slice(-3);
  Ly.digits.xs.forEach((x, i) => drawDigit(g, ds[i], x, Ly.digits));
  if (st.colon) { g.fillStyle = '#fff'; for (const dy of [0.05, -0.05]) { g.beginPath(); g.arc(X(Ly.digits.colonX), Y(Ly.digits.y + dy), 0.018 * U, 0, Math.PI * 2); g.fill(); } }
  g.restore();
  // 状态指示
  for (const id of st.lit || []) if (Ly.status[id]) drawStatus(g, Ly.status[id]);
  // 程序键
  const PROGRAMS = ['standard', 'quick', 'heat', 'stain', 'spin', 'clean'];
  for (const [id, k] of Object.entries(Ly.keys)) {
    // DS05：所选程序灯亮，其余程序灯不亮 → 未选中的上排程序键压暗（保留可辨的丝印）
    const dim = st.selected && PROGRAMS.includes(id) && id !== st.selected;
    g.save(); g.globalAlpha = dim ? 0.2 : 1; drawIcon(g, k); g.restore();
    if (k.label) {
      g.save(); g.globalAlpha = dim ? 0.24 : 1; glow(g, 'rgba(255,255,255,0.5)', 10); g.fillStyle = '#ffffff';
      g.font = `400 ${0.064 * U}px ${FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle';
      g.letterSpacing = `${0.014 * U}px`; // 设计稿两字间留空
      g.fillText(k.label, X(k.x) + 0.007 * U, Y(k.y + (k.labelDy ?? -0.112))); g.restore();
    }
  }
  g.save(); glow(g, '#ffd400', 18); g.fillStyle = '#ffd60a';
  for (const [x, y] of Ly.dots) { g.beginPath(); g.arc(X(x), Y(y), 0.022 * U, 0, Math.PI * 2); g.fill(); }
  g.restore();
  // 触控反馈（按键涟漪，示意）
  if (st.ripple) {
    const k = Ly.keys[st.ripple.key]; const p = st.ripple.phase;
    if (k) {
      g.save(); g.globalAlpha = 1 - p; glow(g, '#ffffff', 20); g.strokeStyle = '#ffffff'; g.lineWidth = 0.012 * U;
      g.beginPath(); g.arc(X(k.x), Y(k.y), (0.08 + 0.09 * p) * U, 0, Math.PI * 2); g.stroke(); g.restore();
    }
  }
}

// 玻璃前表面轮廓（实测：门 75/239 黑玻璃，r→z，毫米，产品坐标）
// 默认轮廓 = 双筒门 75/239 实测；单筒由 parts_map.panel.glass_profile_mm 提供（g18/g36 实测）
let GLASS_PROFILE = [[0, 241.26], [25, 241.15], [35, 240.89], [55, 240.49], [65, 239.96], [75, 239.33], [85, 238.62], [95, 237.84], [105, 237.07]];
function glassZ(rmm) {
  for (let i = 0; i < GLASS_PROFILE.length - 1; i++) {
    const [r0, z0] = GLASS_PROFILE[i], [r1, z1] = GLASS_PROFILE[i + 1];
    if (rmm <= r1) return z0 + (z1 - z0) * Math.max(0, (rmm - r0) / (r1 - r0));
  }
  return GLASS_PROFILE[GLASS_PROFILE.length - 1][1];
}

export function createPanels(P, spec) {
  const R = spec.radius_m;
  if (spec.glass_profile_mm) GLASS_PROFILE = spec.glass_profile_mm;
  const panels = {};
  for (const [name, door] of Object.entries(P.doors)) {
    const canvas = document.createElement('canvas'); canvas.width = canvas.height = S;
    const g = canvas.getContext('2d');
    const tex = new THREE.CanvasTexture(canvas); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
    const geo = new THREE.PlaneGeometry(2 * R, 2 * R, 48, 48);
    const pos = geo.attributes.position;
    const cy = P.drums[name].spec.center[1];
    const ra = THREE.MathUtils.degToRad(spec.rotation_deg || 0), ca = Math.cos(ra), sa = Math.sin(ra);
    for (let i = 0; i < pos.count; i++) {
      const x0 = pos.getX(i), y0 = pos.getY(i);
      const x = x0 * ca - y0 * sa, y = x0 * sa + y0 * ca; // 横版：界面相对机身旋转，使文字在世界中保持正向
      pos.setXYZ(i, x + (spec.offset_m?.[0] || 0), y + cy + (spec.offset_m?.[1] || 0), glassZ(Math.hypot(x, y) * 1000) / 1000 + 0.0004);
    }
    geo.computeVertexNormals();
    const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -4 });
    const mesh = new THREE.Mesh(geo, mat); mesh.name = `PANEL_${name}`; mesh.renderOrder = 5;
    P.root.add(mesh); P.root.updateMatrixWorld(true);
    door.pivot.attach(mesh); // 随门转动
    panels[name] = { mesh, canvas, g, tex, key: '' };
  }
  return {
    panels,
    // st: {on, level, digits, colon, lit[], ripple:{key,phase}}
    set(name, st, alpha = 1) {
      const p = panels[name];
      const key = JSON.stringify({ ...st, level: undefined });
      if (key !== p.key) { drawPanel(p.g, st, 0); p.tex.needsUpdate = true; p.key = key; }
      p.mesh.material.opacity = (st?.on ? (st.level ?? 1) : (st?.press ? 1 : 0)) * alpha;
      p.mesh.visible = p.mesh.material.opacity > 0.002;
    },
  };
}

// 时间轴：steps = [{t, on, digits, colon, lit}], taps = [{t, key}]
export function panelStateAt(track, t) {
  if (!track) return { on: false };
  let st = { on: false }, onT = -1;
  for (const s of track.steps || []) {
    if (s.t > t) break;
    if (s.on && !st.on) onT = s.t;
    st = { ...st, ...s };
  }
  const out = { on: !!st.on, digits: st.digits, colon: !!st.colon, lit: st.lit || [] };
  out.level = st.on ? Math.min(1, (t - onT) / 0.45) : 0;
  const tap = (track.taps || []).find((e) => t >= e.t && t < e.t + 0.6);
  if (tap) out.ripple = { key: tap.key, phase: +((t - tap.t) / 0.6).toFixed(2) };
  out.level = +out.level.toFixed(3);
  return out;
}
