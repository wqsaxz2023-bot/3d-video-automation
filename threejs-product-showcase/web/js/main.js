// 逐帧渲染入口。对外合同：
//   await window.video.ready                → 模型/细节层/贴图/字体/时间轴/语义映射全部就绪并校验通过；失败则 reject
//   await window.video.renderFrame(i)       → i ∈ [0,1349] 整数；时间只取 i/30；每次从基线完整复位再求值
//   window.ready / window.renderFrame       → 同一实现的兼容别名
// 渲染后端：Three.js r180 WebGLRenderer（光栅化 + PMREM 环境反射 + 阴影贴图 + MSAA/超采样），不是光线追踪。
import * as THREE from 'three';
import { loadProduct } from './lib/product.js';
import { createStage } from './stage.js';
import { ADAPTERS } from './products.js';
import { validateTimeline, buildTracks, sampleKeys, integrateRpm, shotAt, evalCamera, textAlpha, viewAt } from './timeline.js';

const q = new URLSearchParams(location.search);
const KEY = (q.get('product') || 'A').toUpperCase();
const W = +(q.get('w') || 1080), H = +(q.get('h') || 1920), SS = +(q.get('ss') || 2);
const VARIANT = q.get('layout') || (W >= H ? 'h169' : 'v916');
const CAPTURE = q.get('capture') === '1';
const AUDIT = q.get('mode') === 'audit'; // 资产对照静帧：不读时间轴，只用 video.still()
const FPS = 30;
const $ = (id) => document.getElementById(id);
const statusEl = $('status');
const say = (s) => { statusEl.textContent = s; };

document.body.classList.add(KEY);
if (CAPTURE) document.body.classList.add('capture');
const stageEl = $('stage');
stageEl.style.width = W + 'px'; stageEl.style.height = H + 'px';
stageEl.style.setProperty('--u', (Math.min(W, H * 9 / 16) / 100) + 'px'); // 字幕单位：竖版 = 画宽 1%；横版按等效竖幅宽度，不随横向拉伸

const errors = [];
window.addEventListener('error', (e) => errors.push(String(e.message)));
window.addEventListener('unhandledrejection', (e) => errors.push(String(e.reason)));

const E = { key: KEY, w: W, h: H, ss: SS, fps: FPS, variant: VARIANT };

async function init() {
  const adapter = ADAPTERS[KEY];
  if (!adapter) throw new Error('未知产品 ' + KEY);

  // 1) 字体（HTML 字幕与 Canvas 面板共用）
  say('fonts');
  const fontSpecs = ['48px "LTH-Demi"', '48px "LTH-Heavy"', '48px "DIN-Alt"'];
  const probe = '洗衣机结构示意0123456789℃kg';
  for (const f of fontSpecs) { const r = await document.fonts.load(f, probe); if (!r.length) throw new Error('字体加载失败 ' + f); }
  await document.fonts.ready;

  // 2) 渲染器
  const canvas = $('gl');
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(SS); renderer.setSize(W, H, true);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.localClippingEnabled = true;
  const gl = renderer.getContext();
  E.renderer = renderer;
  E.glInfo = { version: gl.getParameter(gl.VERSION), renderer: (() => { const x = gl.getExtension('WEBGL_debug_renderer_info'); return x ? gl.getParameter(x.UNMASKED_RENDERER_WEBGL) : 'n/a'; })(), three: THREE.REVISION, maxSamples: gl.getParameter(gl.MAX_SAMPLES) };

  // 3) 摄影棚
  const stage = createStage(renderer, AUDIT ? 'N' : KEY, { w: W, h: H });
  E.stage = stage;
  $('fade').style.background = stage.look.fade;
  // 暗角：一次性画进位图（<canvas> 2D），之后只是静态纹理的 alpha 合成。
  // （直接用 CSS radial-gradient 时，合成器对渐变的光栅化偶尔在单个像素上有 ±1 的舍入差，破坏同帧逐像素一致。）
  {
    const gc = document.createElement('canvas'); gc.width = W; gc.height = H; gc.style.cssText = 'position:absolute;left:0;top:0;width:100%;height:100%';
    const g2 = gc.getContext('2d'); const dark = KEY === 'A';
    const cx = W * 0.5, cy = H * 0.46, rx = W * (dark ? 0.85 : 0.9), ry = H * (dark ? 0.7 : 0.75);
    g2.save(); g2.translate(cx, cy); g2.scale(rx, ry);
    const gr = g2.createRadialGradient(0, 0, 0, 0, 0, 1);
    gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(dark ? 0.55 : 0.62, dark ? 'rgba(0,0,0,0)' : 'rgba(40,36,30,0)'); gr.addColorStop(1, dark ? 'rgba(0,0,0,0.42)' : 'rgba(40,36,30,0.13)');
    g2.fillStyle = gr; g2.fillRect(-cx / rx - 1, -cy / ry - 1, W / rx + 2, H / ry + 2); g2.restore();
    if (q.get('nograde') !== '1') $('grade').appendChild(gc);
  }

  // 4) 产品（真实 GLB + parts_map 装配校正；任何引用缺失都抛错，不显示代理模型）
  say('model');
  const map = await fetch(adapter.map).then((r) => { if (!r.ok) throw new Error('parts_map 读取失败 ' + adapter.map); return r.json(); });
  const urls = adapter.glb(map);
  const mapForLoad = { ...map, detail: adapter.detail ? adapter.detail(map) : (map.detail || []) };
  const P = await loadProduct(urls, mapForLoad, { useDetail: true });
  const expected = map.part_count || 240;
  if (P.parts.size !== expected) throw new Error(`零件数量不符：加载 ${P.parts.size}，parts_map 声明 ${expected}`);
  const missing = [];
  const need = (ids, where) => { for (const id of ids || []) if (!P.parts.has(id)) missing.push(`${where}:g${id}`); };
  for (const [n, d] of Object.entries(map.doors || {})) need(d.parts, 'door.' + n);
  for (const [n, d] of Object.entries(map.drums || {})) need(d.parts, 'drum.' + n);
  for (const [n, r] of Object.entries(map.roles || {})) need(r.ids, 'role.' + n);
  need(map.hidden?.ids, 'hidden');
  if (missing.length) throw new Error('parts_map 引用了不存在的零件：' + missing.join(', '));
  const skipped = (P.detailReport || []).filter((d) => d.skipped);
  E.P = P; E.map = map;

  // 展示父组：只做落地/抬升，不动产品坐标系内任何零件的相对位置
  const display = new THREE.Group(); display.name = 'DISPLAY_PARENT';
  display.add(P.root); stage.scene.add(display);
  display.updateMatrixWorld(true);
  const box0 = new THREE.Box3();
  for (const m of P.meshes) { if (!m.visible) continue; box0.expandByObject(m); }
  E.display = display; E.productBox = box0.clone();

  // 5) 产品适配器：语义角色 → 真实零件；面板、示意特效、视图预设
  say('adapter');
  const A = await adapter.setup({ THREE, E, P, map, stage, renderer, display, box0, fps: FPS, W, H });
  E.A = A;

  // 6) 时间轴
  say('timeline');
  const T = AUDIT
    ? { fps: FPS, timelineDurationFrames: 1, fadeInFrames: 0, fadeOutFrames: 0, shots: [{ id: 'AUDIT', start: 0, end: 1, durationFrames: 1, camera: { focalLengthMm: 50, keyframes: [{ frame: 0, az: 25, el: 12, dist: 2.2, target: [0, 0.2, 0] }] } }] }
    : await fetch(adapter.timeline).then((r) => { if (!r.ok) throw new Error('时间轴读取失败'); return r.json(); });
  validateTimeline(T);
  if (T.fps !== FPS) throw new Error('时间轴 fps 必须为 30');
  const tracks = buildTracks(T, A.channels);
  for (const s of T.shots) for (const v of [s.view, ...(s.views || []).map((x) => x.view)]) if (v && !A.views[v]) throw new Error(`${s.id} 引用了未定义的视图 ${v}`);
  E.T = T; E.tracks = tracks;

  // 7) 字幕 DOM（一次建好，逐帧只改 opacity/位置）
  const overlay = $('overlay');
  const texts = [];
  const fmt = (s) => s.split('\n').map((l) => l.replace(/[0-9A-Za-z.:℃]+/g, (m) => `<span class="num">${m}</span>`)).join('<br>');
  for (const s of T.shots) for (const t of s.text || []) {
    const el = document.createElement('div');
    const [px, py] = (VARIANT === 'h169' && t.positionH169) || t.positionNormalized || [0.5, 0.815];
    if (t.style === 'card') {
      el.className = 'card'; el.innerHTML = `<div class="big">${t.big}<small>${t.unit || ''}</small></div><div class="lbl">${t.value}</div>`;
      el.style.position = 'absolute'; el.style.left = `calc(${px * 100}% - 18 * var(--u))`; el.style.top = (py * 100) + '%';
    } else if (t.style === 'pin') {
      el.className = 'pin'; el.innerHTML = `<div class="line"></div><div class="dot"></div><div class="txt">${t.value}</div>`;
    } else if (t.style === 'tag') {
      el.className = 'tag' + (t.kind ? ' ' + t.kind : ''); el.textContent = t.value; el.style.left = (px * 100) + '%'; el.style.top = (py * 100) + '%';
    } else if (t.style === 'note') {
      el.className = 'note'; el.textContent = t.value; el.style.top = (py * 100) + '%';
    } else {
      el.className = 'cap title' + (t.tone ? ' tone-' + t.tone : ''); el.innerHTML = `<span class="txt">${fmt(t.value)}</span>`; el.style.top = (py * 100) + '%';
    }
    overlay.appendChild(el);
    if (t.style === 'pin' && !A.anchors?.[t.anchor]) throw new Error(`${s.id} 标注锚点未定义：${t.anchor}`);
    texts.push({ shot: s, t, el });
  }
  E.texts = texts;

  // 8) 基线快照：每帧先完整恢复，再应用本帧状态
  const baseline = [];
  for (const r of [display, ...(A.extraRoots || [])]) r.traverse((o) => baseline.push({ o, visible: o.visible, material: o.isMesh ? o.material : null, castShadow: o.castShadow, layers: o.layers.mask, renderOrder: o.renderOrder }));
  E.baseline = baseline;

  // 透视外壳：菲涅尔边缘材质 + 深度预通道（只显示最靠前的一层外壳，内部真实零件保持实体）
  const G = stage.look.ghost;
  const mkGhost = (k = 1) => new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -2,
    uniforms: { uColor: { value: new THREE.Color(G.color) }, uBase: { value: G.base * k }, uRim: { value: G.rim * k }, uPow: { value: G.pow }, uAlpha: { value: 1 } },
    vertexShader: `
      varying vec3 vN;
      varying vec3 vV;
      void main() {
        vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
        vN = normalMatrix * normal;
        vV = -mvPosition.xyz;
        gl_Position = projectionMatrix * mvPosition;
      }`,
    fragmentShader: `
      uniform vec3 uColor;
      uniform float uBase, uRim, uPow, uAlpha;
      varying vec3 vN;
      varying vec3 vV;
      void main() {
        float f = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), uPow);
        gl_FragColor = vec4(uColor, clamp((uBase + uRim * f) * uAlpha, 0.0, 1.0));
#include <colorspace_fragment>
      }`,
  });
  const ghostMats = [mkGhost(1), mkGhost(1), mkGhost(1)];
  const depthOnly = new THREE.MeshBasicMaterial({ colorWrite: false, side: THREE.DoubleSide });
  E.ghostMats = ghostMats;

  const idsOf = (names) => { const out = []; for (const n of names || []) { const g = A.groups[n]; if (!g) throw new Error('视图引用了未定义的语义组 ' + n); out.push(...g); } return out; };
  const viewCache = {};
  for (const [name, v] of Object.entries(A.views)) {
    viewCache[name] = { tiers: (v.ghost || []).map((t) => ({ ids: new Set(idsOf(t.groups)), k: t.k ?? 1 })), hide: new Set(idsOf(v.hide)), show: new Set(idsOf(v.show)) };
  }
  const meshesById = new Map();
  for (const m of P.meshes) { const id = m.userData.partId; (meshesById.get(id) || meshesById.set(id, []).get(id)).push(m); }
  E.meshesById = meshesById;

  const cam = stage.camera;
  const v3 = new THREE.Vector3();
  let activeTiers = 0;

  function applyState(S) {
    // —— 基线复位 ——
    for (const b of baseline) { const o = b.o; o.visible = b.visible; o.castShadow = b.castShadow; o.layers.mask = b.layers; o.renderOrder = b.renderOrder; if (b.material) o.material = b.material; }
    for (const d of Object.values(P.doors)) d.set(0);
    for (const d of Object.values(P.drums)) d.set(0);
    // —— 机位 ——
    const c = S.cam, az = THREE.MathUtils.degToRad(c.az), el = THREE.MathUtils.degToRad(c.el);
    cam.position.set(c.target[0] + c.dist * Math.sin(az) * Math.cos(el), c.target[1] + c.dist * Math.sin(el), c.target[2] + c.dist * Math.cos(az) * Math.cos(el));
    cam.up.set(0, 1, 0); cam.lookAt(c.target[0], c.target[1], c.target[2]);
    // 焦段按 36mm 片门：竖幅时长边（竖直方向）为 36mm；横幅时长边为水平方向
    cam.aspect = W / H;
    cam.fov = W >= H ? THREE.MathUtils.radToDeg(2 * Math.atan((18 / c.focal) / cam.aspect)) : THREE.MathUtils.radToDeg(2 * Math.atan(18 / c.focal));
    cam.near = Math.max(0.02, c.dist * 0.08); cam.far = c.dist + 14;
    cam.updateProjectionMatrix(); cam.updateMatrixWorld(true);
    // —— 灯光 ——
    stage.applyLook({ exposure: S.ch.lookExposure, key: S.ch.lookKey, rim: S.ch.lookRim, fill: S.ch.lookFill, env: S.ch.lookEnv, envRot: S.ch.lookEnvRot, blob: S.ch.lookBlob });
    // —— 视图（实体 / 结构示意）——
    const V = viewCache[S.view || 'real'];
    activeTiers = V.tiers.length;
    V.tiers.forEach((tier, i) => {
      const gm = ghostMats[i]; gm.uniforms.uAlpha.value = tier.k * (S.ch.ghostGain ?? 1);
      for (const id of tier.ids) for (const m of meshesById.get(id) || []) { if (!m.visible) continue; m.material = gm; m.castShadow = false; m.layers.set(1 + i); }
    });
    for (const id of V.hide) for (const m of meshesById.get(id) || []) m.visible = false;
    for (const id of V.show) { const p = P.parts.get(id); if (p) p.visible = true; for (const m of meshesById.get(id) || []) m.visible = true; }
    // —— 产品动作与示意特效（适配器内全部按 S 绝对求值）——
    A.apply(S);
    display.updateMatrixWorld(true);
    // —— 字幕 ——
    for (const x of texts) {
      let a = 0;
      if (S.shot && x.shot === S.shot) a = textAlpha(x.t, S.localFrame);
      x.el.style.opacity = a.toFixed(4);
      if (a > 0 && x.t.style === 'pin') {
        v3.copy(A.anchors[x.t.anchor]).project(cam);
        const sx = (v3.x * 0.5 + 0.5) * W, sy = (-v3.y * 0.5 + 0.5) * H;
        const [ox, oy] = x.t.offset || [0.12, -0.05];
        const dx = ox * W, dy = oy * H, len = Math.hypot(dx, dy), u = W / 100;
        x.el.style.left = sx.toFixed(2) + 'px'; x.el.style.top = sy.toFixed(2) + 'px';
        const line = x.el.children[0], txt = x.el.children[2];
        const gap = 1.6 * u, tl = Math.max(0, len - gap - (x.t.pad ?? 6.5) * u);
        line.style.width = tl.toFixed(2) + 'px'; line.style.left = (dx / len * gap).toFixed(2) + 'px'; line.style.top = (dy / len * gap).toFixed(2) + 'px';
        line.style.transform = `rotate(${Math.atan2(dy, dx)}rad)`;
        txt.style.left = dx.toFixed(2) + 'px'; txt.style.top = dy.toFixed(2) + 'px';
      }
    }
    $('fade').style.opacity = (S.fade || 0).toFixed(4);
  }

  function draw() {
    renderer.autoClear = true;
    cam.layers.set(0);
    renderer.render(stage.scene, cam);
    if (activeTiers) {
      const bg = stage.scene.background; stage.scene.background = null; renderer.autoClear = false;
      for (let i = activeTiers - 1; i >= 0; i--) { // 由内到外
        cam.layers.set(1 + i);
        stage.scene.overrideMaterial = depthOnly; renderer.render(stage.scene, cam);
        stage.scene.overrideMaterial = null; renderer.render(stage.scene, cam);
      }
      stage.scene.background = bg; renderer.autoClear = true; cam.layers.set(0);
    }
    gl.finish();
  }

  function stateAt(i) {
    const shot = shotAt(T, i), lf = i - shot.start;
    const ch = {}, ang = {};
    for (const [name, keys] of Object.entries(tracks)) {
      ch[name] = sampleKeys(keys, i);
      if (name.endsWith('Rpm')) ang[name.slice(0, -3)] = integrateRpm(keys, i, FPS);
    }
    const N = T.timelineDurationFrames, fi = T.fadeInFrames ?? 12, fo = T.fadeOutFrames ?? 12;
    let fade = 0;
    if (i < fi) fade = 1 - (i / fi); else if (i >= N - fo) fade = (i - (N - fo) + 1) / fo;
    return { frame: i, time: i / FPS, shot, localFrame: lf, cam: evalCamera(shot, i, VARIANT), view: viewAt(shot, lf), ch, ang, fade };
  }
  E.stateAt = stateAt; E.applyState = applyState; E.draw = draw;

  const present = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));

  async function renderFrame(i) {
    if (!Number.isInteger(i) || i < 0 || i >= T.timelineDurationFrames) throw new Error('renderFrame 只接受 0–' + (T.timelineDurationFrames - 1) + ' 的整数帧号');
    const S = stateAt(i);
    applyState(S); draw();
    await present();
    if (errors.length) throw new Error('页面错误：' + errors.join(' | '));
    { const se = shaderErrors(); if (se.length) throw new Error('着色器编译失败：' + se.join(' | ')); }
    return { frameIndex: i, timeSeconds: i / FPS, shotId: S.shot.id, width: W, height: H, ready: true };
  }

  // 审核静帧：与成片同一条 applyState/draw 路径，只是状态由调用方直接给出
  async function still(spec) {
    const ch = { ...A.channels, ...(spec.ch || {}) };
    const ang = {}; for (const k of Object.keys(ch)) if (k.endsWith('Rpm')) ang[k.slice(0, -3)] = spec.ang?.[k.slice(0, -3)] ?? 0;
    const S = { frame: -1, time: spec.time ?? 0, shot: null, localFrame: 0, cam: { focal: 50, ...spec.cam }, view: spec.view || 'real', ch, ang, fade: 0 };
    applyState(S); draw(); await present();
    if (errors.length) throw new Error('页面错误：' + errors.join(' | '));
    { const se = shaderErrors(); if (se.length) throw new Error('着色器编译失败：' + se.join(' | ')); }
    return { ok: true };
  }

  // 着色器预编译 + 预热：每个镜头起始帧都实际绘制一次（含结构示意/特效材质），再核查着色器编译状态
  say('compile');
  applyState(stateAt(0));
  await renderer.compileAsync(stage.scene, cam);
  for (const s of T.shots) { for (const f of [s.start, s.end - 1, ...(s.views || []).map((x) => s.start + x.frame)]) { applyState(stateAt(f)); draw(); } }
  const shaderErrors = () => (renderer.info.programs || []).filter((p) => p.diagnostics && !p.diagnostics.runnable).map((p) => `${p.name}: ${p.diagnostics.programLog || ''} ${p.diagnostics.fragmentShader?.log || ''} ${p.diagnostics.vertexShader?.log || ''}`);
  E.shaderErrors = shaderErrors;
  { const se = shaderErrors(); if (se.length) throw new Error('着色器编译失败：' + se.join(' | ')); }
  applyState(stateAt(0)); draw(); await present(); draw(); await present();

  E.report = {
    product: KEY, parts: P.parts.size, meshes: P.meshes.length, corrections: P.corrections, detail: P.detailReport, detailSkipped: skipped,
    triangles: P.meshes.reduce((a, m) => a + (m.geometry.index ? m.geometry.index.count : m.geometry.attributes.position.count) / 3, 0),
    box: { min: box0.min.toArray(), max: box0.max.toArray(), size: box0.getSize(new THREE.Vector3()).toArray() },
    display: display.matrix.toArray(), gl: E.glInfo, shots: T.shots.length, frames: T.timelineDurationFrames, variant: VARIANT, w: W, h: H, ss: SS,
    adapter: A.info || {},
  };
  window.video.renderFrame = renderFrame; window.renderFrame = renderFrame;
  // QA：当前帧可见字幕的屏幕矩形与计算后的颜色（供字幕对比度检查）
  window.video.textInfo = () => texts.filter((x) => +x.el.style.opacity > 0.98).map((x) => {
    const el = x.t.style === 'pin' ? x.el.children[2] : (x.el.querySelector('.txt') || x.el);
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    const plate = x.el.classList.contains('tone-plate') || x.t.style === 'tag' || x.t.style === 'card';
    return { shot: x.shot.id, style: x.t.style, value: x.t.value, tone: x.t.tone || null, plate, color: cs.color, rect: [r.left, r.top, r.width, r.height] };
  });
  window.video.still = still; window.video.report = E.report; window.video.engine = E;
  say(`ready · ${KEY} · ${P.parts.size} parts`);
  if (!CAPTURE && q.get('f')) await renderFrame(+q.get('f'));
  return E.report;
}

window.video = { ready: null, renderFrame: null, errors };
window.video.ready = init();
window.ready = window.video.ready;
window.video.ready.catch((e) => { say('ERROR ' + e.message); console.error(e); });
