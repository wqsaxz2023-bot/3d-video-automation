// 双桶洗衣机 · 功能演示预览（Three.js r180，本地运行，无云服务/生成式模型）
// 交互：播放/暂停、时间轴拖动、镜头选择、自由视角、审核着色
// 导出：?capture=1 时不自动播放，由 window.DEMO.seek(t) 逐帧求值，供 Playwright 截帧 → FFmpeg
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { SMAAPass } from 'three/addons/postprocessing/SMAAPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { loadProduct } from './product.js';
import { createPanels, panelStateAt } from './panel.js';
import { createFunctions } from './functions.js';
import { createGarments } from './garments.js';
import { sampleTrack, integrateRpm, rpmAt, evalCamera, shotAt, fadeWindow } from './timeline.js';

const Q = new URLSearchParams(location.search);
const CAPTURE = Q.has('capture');
const W = +Q.get('w') || 0, H = +Q.get('h') || 0;
const VARIANT = Q.get('variant') || 'vertical'; // vertical 竖版 | horizontal 横版
const START_T = +(Q.get('t') || 0);
const QUALITY = Q.get('quality') || 'high'; // high | fast
const $ = (s) => document.querySelector(s);

const stage = $('#stage');
if (W && H) { stage.style.width = W + 'px'; stage.style.height = H + 'px'; document.body.classList.add('fixed-size'); }
if (CAPTURE || Q.get('ui') === '0') document.body.classList.add('no-ui');

const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(+Q.get('dpr') || (W ? 1 : Math.min(window.devicePixelRatio, 2)));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.NeutralToneMapping; // 保持白色机身/黑玻璃的真实色相
renderer.toneMappingExposure = 1.12;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.VSMShadowMap;
stage.prepend(renderer.domElement);

const scene = new THREE.Scene();
// 无缝摄影棚背景：竖向渐变（屏幕空间）+ 仅接收阴影的地面，避免地平线接缝
function gradientTexture(top, bottom) {
  const c = document.createElement('canvas'); c.width = 4; c.height = 512;
  const g = c.getContext('2d'); const gr = g.createLinearGradient(0, 0, 0, 512);
  gr.addColorStop(0, top); gr.addColorStop(1, bottom); g.fillStyle = gr; g.fillRect(0, 0, 4, 512);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
scene.background = gradientTexture('#efedea', '#d9d5ce');
const camera = new THREE.PerspectiveCamera(28, 16 / 9, 0.01, 30);

// ---------- 摄影棚环境（程序化软箱，供不锈钢/镀铬/黑玻璃反射） ----------
function studioEnvironment() {
  const s = new THREE.Scene();
  const room = new THREE.Mesh(new THREE.BoxGeometry(14, 8, 14), new THREE.MeshBasicMaterial({ color: 0x8c8a86, side: THREE.BackSide }));
  room.position.y = 3.5; s.add(room);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), new THREE.MeshBasicMaterial({ color: 0x4a4846 }));
  floor.rotation.x = -Math.PI / 2; floor.position.y = -0.45; s.add(floor);
  const box = (w, h, p, look, k) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color().setScalar(k), side: THREE.DoubleSide }));
    m.position.set(...p); m.lookAt(...look); s.add(m);
  };
  box(5, 2.2, [0, 6.5, 0.5], [0, 0, 0], 7.5);       // 顶部大柔光
  box(1.2, 4, [-5.5, 2.5, 2.5], [0, 0.5, 0], 5.0);  // 左前条灯
  box(1.2, 4, [5.5, 2.0, -1.5], [0, 0.5, 0], 3.2);  // 右后条灯
  box(4, 2.5, [0.5, 2.0, 6.5], [0, 0.5, 0], 1.8);   // 正面补光
  box(3, 0.8, [-2, 1.2, -6], [0, 0.5, 0], 4.0);     // 背轮廓
  const pm = new THREE.PMREMGenerator(renderer);
  const tex = pm.fromScene(s, 0.035).texture;
  pm.dispose();
  return tex;
}
scene.environment = studioEnvironment();
scene.environmentIntensity = 0.95;

const floor = new THREE.Mesh(new THREE.CircleGeometry(2.2, 96), new THREE.ShadowMaterial({ color: 0x3a3226, opacity: 0.22 }));
floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);

const key = new THREE.DirectionalLight(0xfff6ec, 2.4);
key.position.set(-0.9, 3.0, 1.5); key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
Object.assign(key.shadow.camera, { left: -0.7, right: 0.7, top: 0.9, bottom: -0.4, near: 0.5, far: 6 });
key.shadow.bias = -0.0004; key.shadow.normalBias = 0.002; key.shadow.radius = 14; key.shadow.blurSamples = 20;
scene.add(key, key.target);
const rim = new THREE.DirectionalLight(0xeef3ff, 0.9); rim.position.set(1.6, 1.4, -1.8); scene.add(rim);
scene.add(new THREE.HemisphereLight(0xffffff, 0xd9d2c7, 0.35));
// 镜头随动补光：内桶特写时照亮桶内
const camLight = new THREE.SpotLight(0xffffff, 0, 3, THREE.MathUtils.degToRad(28), 0.6, 1.2);
scene.add(camLight, camLight.target);

// ---------- 后期：GTAO 接触阴影 + SMAA ----------
const rt = new THREE.WebGLRenderTarget(16, 16, { type: THREE.HalfFloatType, samples: QUALITY === 'fast' ? 0 : 4 });
const composer = new EffectComposer(renderer, rt);
composer.addPass(new RenderPass(scene, camera));
const gtao = new GTAOPass(scene, camera, 16, 16);
gtao.updateGtaoMaterial({ radius: 0.035, distanceExponent: 1.4, thickness: 1.0, scale: 1.0, samples: 16, distanceFallOff: 1, screenSpaceRadius: false });
gtao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, rings: 2, samples: 16 });
gtao.blendIntensity = 0.85;
if (QUALITY !== 'fast') composer.addPass(gtao);
composer.addPass(new OutputPass());
const smaa = new SMAAPass(16, 16);
composer.addPass(smaa);

function resize() {
  const w = W || stage.clientWidth, h = H || stage.clientHeight;
  renderer.setSize(w, h, false);
  renderer.domElement.style.width = w + 'px'; renderer.domElement.style.height = h + 'px';
  composer.setSize(w, h);
  camera.aspect = w / h; camera.updateProjectionMatrix();
}
window.addEventListener('resize', resize);

// ---------- 加载 ----------
const loadEl = $('#loading');
const map = await fetch('config/parts_map.json').then((r) => r.json());
const BOARD_URL = Q.get('board') || map.variants?.[VARIANT]?.storyboard || 'config/storyboard.json';
const board = await fetch(BOARD_URL).then((r) => r.json());
const P = await loadProduct(map.glb, map, {
  useDetail: Q.get('detail') !== '0', variant: VARIANT,
  onProgress: (e) => { if (e.total) loadEl.textContent = `加载产品模型 ${(e.loaded / e.total * 100).toFixed(0)}%`; },
});
const PANEL = createPanels(P, P.variant.panel); // 门玻璃触控显示（代码绘制，上下桶同款）
const turntable = new THREE.Group(); turntable.name = 'TURNTABLE';
const FX = createFunctions(P, board); // 烘干 / 加热洗 功能动画
const GARMENTS = await createGarments(P, board); // 内桶衣物（仅分镜含 garments 时加载）
// 整机姿态框架：竖版为单位变换；横版绕正面轴 −90°（CAD 顶 → 观者右）并落地居中
const frame = new THREE.Group(); frame.name = 'VARIANT_FRAME';
if (P.variant.frame) { frame.rotation.z = THREE.MathUtils.degToRad(P.variant.frame.rotate_z_deg); frame.position.set(...P.variant.frame.position); }
turntable.add(frame); frame.add(P.root);
P.root.position.set(...(board.productOffset || [0, 0, 0])); // 让产品体积中心落在转台轴上
scene.add(turntable);
// 柔和接触阴影（产品底面投影，随转台转动）
{
  const c = document.createElement('canvas'); c.width = c.height = 256;
  const g = c.getContext('2d'); const gr = g.createRadialGradient(128, 128, 20, 128, 128, 128);
  gr.addColorStop(0, 'rgba(0,0,0,0.85)'); gr.addColorStop(0.55, 'rgba(0,0,0,0.35)'); gr.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 256, 256);
  const tex = new THREE.CanvasTexture(c);
  const cs = new THREE.Mesh(new THREE.PlaneGeometry(...P.variant.shadow_size), new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: 0.55, depthWrite: false, toneMapped: false }));
  cs.rotation.x = -Math.PI / 2; cs.position.set(0, 0.0008, 0.0); cs.renderOrder = -1;
  turntable.add(cs);
}
loadEl.remove();
resize();

// ---------- 叠加层 ----------
const ov = $('#overlay');
const capEl = $('#caption'), capT = capEl.querySelector('.t'), capS = capEl.querySelector('.s');
const badgeEls = new Map();
for (const B of board.badges || []) {
  const el = document.createElement('div'); el.className = 'badge ' + (B.kind || ''); el.textContent = B.text;
  $('#overlay').appendChild(el); badgeEls.set(B, el);
}
const pipEl = $('#pip');
const svg = $('#arrows');
const labelEls = new Map();
for (const L of board.labels || []) {
  const el = document.createElement('div');
  el.className = 'label'; el.innerHTML = `<i></i><span>${L.text}</span>`;
  ov.appendChild(el); labelEls.set(L, el);
}
const tmpV = new THREE.Vector3();
function anchorWorld(a) {
  if (Array.isArray(a)) return P.root.localToWorld(tmpV.set(...a));
  if (typeof a === 'string' && a.startsWith('part:')) {
    const o = P.parts.get(+a.slice(5));
    const b = new THREE.Box3().setFromObject(o);
    return b.getCenter(tmpV);
  }
  if (typeof a === 'string' && a.startsWith('drum:')) return P.drums[a.slice(5)].pivot.getWorldPosition(tmpV);
  return tmpV.set(0, 0, 0);
}
function toScreen(v) {
  const p = v.clone().project(camera);
  const r = renderer.domElement.getBoundingClientRect();
  return { x: (p.x * 0.5 + 0.5) * r.width, y: (-p.y * 0.5 + 0.5) * r.height, behind: p.z > 1 };
}

// ---------- 状态求值 ----------
const tracks = board.tracks;
let state = { t: 0, freeCam: false, labels: true, review: 'normal' };
const controls = new OrbitControls(camera, renderer.domElement);
controls.enabled = false; controls.enableDamping = true; controls.target.set(0, 0.34, 0.05);

function applyTime(t, ov = {}) {
  state.t = t;
  turntable.rotation.y = THREE.MathUtils.degToRad(ov.yaw ?? sampleTrack(tracks.productYaw, t));
  P.doors.upper.set(sampleTrack(tracks.doorUpper, t));
  P.doors.lower.set(sampleTrack(tracks.doorLower, t));
  P.drums.upper.set(integrateRpm(tracks.drumUpperRpm, t));
  P.drums.lower.set(integrateRpm(tracks.drumLowerRpm, t));
  if (ov.doors) { P.doors.upper.set(ov.doors[0]); P.doors.lower.set(ov.doors[1]); }
  if (ov.drums) { P.drums.upper.set(ov.drums[0]); P.drums.lower.set(ov.drums[1]); }
  const ghostA = ov.ghost ?? sampleTrack(tracks.doorGhost, t);
  if (state.review === 'normal') P.setDoorGhost(ghostA); else P.setDoorGhost(1);
  for (const name of ['upper', 'lower']) {
    const st = ov.panels?.[name] ?? panelStateAt(board.panels?.[name], t);
    PANEL.set(name, st, state.review === 'normal' ? ghostA * ghostA : 0);
  }
  FX.update(t, state.review);
  GARMENTS.update(t);
  const shot = shotAt(board, t);
  if (!state.freeCam) {
    const c = evalCamera(shot, t);
    camera.position.copy(c.pos); camera.lookAt(c.target);
    const aspect = camera.aspect;
    // 竖屏时保持短边取景范围一致
    camera.fov = aspect < 1 ? THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(c.fov) / 2) / aspect)) : c.fov;
    camera.updateProjectionMatrix();
    controls.target.copy(c.target);
  }
  if (ov.camera) { // 审核静帧：指定机位
    camera.position.set(...ov.camera.pos); camera.lookAt(...ov.camera.target);
    camera.fov = ov.camera.fov || camera.fov; camera.updateProjectionMatrix(); controls.target.set(...ov.camera.target);
  }
  camera.updateMatrixWorld(true); // 叠加层投影必须使用本帧机位
  const cl = sampleTrack(tracks.camLight || [[0, 0]], t);
  camLight.intensity = cl;
  camLight.position.copy(camera.position).add(new THREE.Vector3(0.05, 0.08, 0));
  camLight.target.position.copy(controls.target);
  turntable.updateMatrixWorld(true);

  // 字幕
  const cap = (board.captions || []).find((c) => t >= c.t0 && t <= c.t1);
  if (cap) {
    capT.textContent = cap.text; capS.textContent = cap.sub || '';
    capEl.style.opacity = fadeWindow(t, cap.t0, cap.t1, 0.3);
  } else capEl.style.opacity = 0;
  for (const [B, el] of badgeEls) el.style.opacity = fadeWindow(t, B.t0, B.t1, 0.25);
  capEl.style.display = ov.captions === false ? 'none' : '';
  const pip = (board.pips || []).find((c) => t >= c.t0 && t <= c.t1);
  pipEl.style.opacity = pip ? fadeWindow(t, pip.t0, pip.t1, 0.3) : 0;
  if (pip && pipEl.dataset.src !== pip.src) { pipEl.querySelector('img').src = pip.src; pipEl.querySelector('span').textContent = pip.text; pipEl.dataset.src = pip.src; }
  // 3D 标注
  for (const [L, el] of labelEls) {
    const a = state.labels ? fadeWindow(t, L.t0, L.t1, 0.3) : 0;
    el.style.opacity = a;
    if (a > 0) {
      const s = toScreen(anchorWorld(L.anchor));
      el.style.transform = `translate(${s.x}px, ${s.y}px)`;
      el.classList.toggle('left', !!L.left);
    }
  }
  // 旋转方向示意：在开口前平面（产品坐标 z≈0.19m）取 3D 圆弧逐点投影，
  // 与透视下的开口椭圆完全贴合（旧版用桶底中心+前沿半径画正圆，透视时会偏心）
  svg.innerHTML = '';
  const v3 = new THREE.Vector3();
  const proj = (x, y, z) => toScreen(P.root.localToWorld(v3.set(x, y, z)));
  const DEG = Math.PI / 180;
  for (const name of ['upper', 'lower']) {
    const key = name === 'upper' ? 'drumUpperRpm' : 'drumLowerRpm';
    const rpm = rpmAt(tracks[key], t);
    const win = (board.arrows || []).find((w) => w.drum === name && t >= w.t0 && t <= w.t1);
    if (!win || Math.abs(rpm) < 2) continue;
    const cy = P.drums[name].spec.center[1];
    const R = win.radius || 0.108, Z = win.z || 0.19;
    const spin = integrateRpm(tracks[key], t) * (board.arrowSpinFactor || 0);
    const op = Math.min(1, Math.abs(rpm) / 20) * fadeWindow(t, win.t0, win.t1, 0.3);
    let g = `<g opacity="${op.toFixed(3)}">`;
    const a = proj(0, cy, 0.0), b = proj(0, cy, Z + 0.09); // 转轴：桶底中心 → 门前方
    g += `<line class="axis" x1="${a.x.toFixed(1)}" y1="${a.y.toFixed(1)}" x2="${b.x.toFixed(1)}" y2="${b.y.toFixed(1)}" />`;
    for (let k = 0; k < 3; k++) {
      const a0 = (k * 120 + 15) * DEG + spin, a1 = (k * 120 + 95) * DEG + spin;
      const pts = [];
      for (let i = 0; i <= 24; i++) {
        const th = rpm > 0 ? a0 + (a1 - a0) * i / 24 : a1 - (a1 - a0) * i / 24; // 正转 = 正面看逆时针
        pts.push(proj(Math.cos(th) * R, cy + Math.sin(th) * R, Z));
      }
      g += `<path d="M${pts.map((p) => `${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' L')}" />`;
      const p1 = pts[pts.length - 1], p0 = pts[pts.length - 3];
      const L = Math.hypot(p1.x - p0.x, p1.y - p0.y) || 1, ux = (p1.x - p0.x) / L, uy = (p1.y - p0.y) / L, sz = 15;
      g += `<polygon points="${p1.x + ux * sz} ${p1.y + uy * sz} ${p1.x - uy * sz * 0.55} ${p1.y + ux * sz * 0.55} ${p1.x + uy * sz * 0.55} ${p1.y - ux * sz * 0.55}" />`;
    }
    svg.insertAdjacentHTML('beforeend', g + '</g>');
  }
  updateUI(shot);
}

function render() { composer.render(); }

// ---------- UI ----------
const btnPlay = $('#play'), scrub = $('#scrub'), timeEl = $('#time'), shotsEl = $('#shots');
scrub.max = board.duration; scrub.step = 1 / board.fps;
for (const s of board.shots) {
  const b = document.createElement('button');
  b.textContent = s.name; b.title = `${s.start.toFixed(1)}–${s.end.toFixed(1)} 秒`;
  b.onclick = () => { seekUI(s.start + 0.001); };
  b.dataset.id = s.id; shotsEl.appendChild(b);
}
let playing = !CAPTURE && Q.get('autoplay') !== '0';
let lastNow = performance.now();
function updateUI(shot) {
  if (CAPTURE) return;
  scrub.value = state.t;
  timeEl.textContent = `${state.t.toFixed(1)} / ${board.duration.toFixed(0)} 秒 · ${shot.name}`;
  for (const b of shotsEl.children) b.classList.toggle('on', b.dataset.id === shot.id);
  btnPlay.textContent = playing ? '❚❚ 暂停' : '▶ 播放';
}
function seekUI(t) { applyTime(Math.min(board.duration, Math.max(0, t))); }
btnPlay.onclick = () => { playing = !playing; if (state.t >= board.duration - 1e-3) seekUI(0); };
scrub.oninput = () => { playing = false; seekUI(+scrub.value); };
$('#variant').value = P.variant.name;
$('#variant').onchange = (e) => { const u = new URL(location.href); u.searchParams.set('variant', e.target.value); u.searchParams.delete('board'); location.href = u.toString(); };
$('#freecam').onchange = (e) => { state.freeCam = e.target.checked; controls.enabled = state.freeCam; };
$('#labels').onchange = (e) => { state.labels = e.target.checked; seekUI(state.t); };
$('#review').onchange = (e) => {
  state.review = e.target.value; P.setReview(state.review);
  if (state.review === 'normal') P.setDoorGhost(sampleTrack(tracks.doorGhost, state.t)); else P.setDoorGhost(1);
  $('#legend').style.display = state.review === 'roles' ? 'block' : 'none';
  if (state.review !== 'normal') P.setReview(state.review);
};
window.addEventListener('keydown', (e) => {
  if (e.code === 'Space') { e.preventDefault(); btnPlay.click(); }
  const i = board.shots.indexOf(shotAt(board, state.t));
  if (e.code === 'ArrowRight') seekUI(board.shots[Math.min(board.shots.length - 1, i + 1)].start + 0.001);
  if (e.code === 'ArrowLeft') seekUI(board.shots[Math.max(0, i - 1)].start + 0.001);
});

applyTime(START_T);
if (!CAPTURE) {
  renderer.setAnimationLoop(() => {
    const now = performance.now();
    const dt = Math.min(0.1, (now - lastNow) / 1000); lastNow = now;
    if (playing) {
      let t = state.t + dt;
      if (t >= board.duration) { t = board.duration; playing = false; }
      applyTime(t);
    } else if (state.freeCam) controls.update();
    render();
  });
}

// ---------- 导出 / 自动化接口 ----------
window.DEMO = {
  board, map, product: P, camera, scene, renderer, panel: PANEL,
  duration: board.duration, fps: board.fps,
  async seek(t, opts = {}) {
    if (opts.review) { state.review = opts.review; P.setReview(opts.review); $('#legend').style.display = opts.review === 'roles' ? 'block' : 'none'; }
    if (opts.labels !== undefined) state.labels = opts.labels;
    applyTime(t, opts);
    if (opts.hideParts) for (const id of opts.hideParts) P.parts.get(id).visible = false;
    if (opts.showAll) for (const o of P.parts.values()) o.visible = true;
    render();
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
    return state.t;
  },
  info() {
    return { parts: P.parts.size, meshes: P.meshes.length, corrections: P.corrections, detail: P.detailReport, tris: renderer.info.render.triangles, calls: renderer.info.render.calls };
  },
};
window.DEMO_READY = true;
document.body.classList.add('ready');
