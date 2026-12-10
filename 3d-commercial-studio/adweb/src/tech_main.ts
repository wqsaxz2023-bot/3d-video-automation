// 0.7kg 科技感短片（分镜 v6）：沿用 A3 洗护角与现有 OBJ，科技感只靠局部灯光、镜头与信息图形。
// window.__ad.renderAt(t) 确定性地渲染第 t 秒画面，adweb/render.mjs --page tech.html 逐帧截图，再由 FFmpeg 合成。
// 爆炸组装：外壳总成（上盖枢轴整体 + g87/g60/g61/g50/g51）→ 桶口圈 g77 → 内桶本体（g36/g34/g38/g35）竖直上移，逆序归位；
// 只改对象平移，最后一帧位移严格为 0（回到原始变换）。几何核查见 output/0.7kg科技感脚本/爆炸组装核查/。
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { RectAreaLightUniformsLib } from 'three/addons/lights/RectAreaLightUniformsLib.js';
import { loadProductEngine, type ProductEngine } from '../../src/engine/product';
import { buildRoom } from '../../src/engine/scenes';
import { panelStateAt, PANEL_OPTS } from '../../src/engine/panel07';
PANEL_OPTS.isolateIconErase = true;
PANEL_OPTS.fontsProvided = true;
import type { ProductDef } from '../../src/shared/types';
import { loadKfHang } from './kfhang';
import * as TL from './tech_timeline';

const Q = new URLSearchParams(location.search);
const W = +(Q.get('w') || 540), H = +(Q.get('h') || 960);
const SHOW_CAPS = Q.get('captions') !== '0';
const PLAY = Q.get('mode') === 'play';
declare global { interface Window { __ad: any } }
const ad: any = (window.__ad = { ready: false, error: null as string | null, duration: TL.DURATION });
const stage = document.getElementById('stage')!; stage.style.width = W + 'px'; stage.style.height = H + 'px';
const hud = document.getElementById('hud')!;
const k = W / 540;

// ---------------- 渲染器与后期 ----------------
const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(1); renderer.setSize(W, H);
renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.AgXToneMapping; renderer.toneMappingExposure = 1.0;
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.VSMShadowMap;
stage.insertBefore(renderer.domElement, stage.firstChild);
const blurEl = document.createElement('canvas'); blurEl.width = W; blurEl.height = H; blurEl.style.cssText = 'position:absolute;left:0;top:0;visibility:hidden';
const fadeEl = document.createElement('div'); fadeEl.style.cssText = 'position:absolute;inset:0;background:#06070a;opacity:0';
renderer.domElement.after(blurEl, fadeEl);
RectAreaLightUniformsLib.init();
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(34, W / H, 0.01, 30);
const rt = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, samples: 4 });
const composer = new EffectComposer(renderer, rt); composer.setPixelRatio(1); composer.setSize(W, H);
composer.addPass(new RenderPass(scene, camera));
const gtao = new GTAOPass(scene, camera, W, H);
gtao.updateGtaoMaterial({ radius: 0.05, distanceExponent: 1.4, thickness: 1.0, scale: 1.0, samples: 16, distanceFallOff: 1, screenSpaceRadius: false });
gtao.blendIntensity = 0.6; composer.addPass(gtao);
composer.addPass(new UnrealBloomPass(new THREE.Vector2(W, H), 0.12, 0.35, 0.9));
composer.addPass(new OutputPass());

// ---------------- 场景：A3 洗护角（现有）+ 纱帘 ----------------
const room = buildRoom('A3'); scene.add(room.group);
{
  const z0 = -0.16, z1 = 0.66, y0 = 0.2, y1 = 1.46;
  const geo = new THREE.PlaneGeometry(z1 - z0, y1 - y0, 160, 6), pa = geo.attributes.position as THREE.BufferAttribute;
  for (let i = 0; i < pa.count; i++) { const x = pa.getX(i); pa.setZ(i, 0.018 * Math.sin((2 * Math.PI * (x + 0.41)) / 0.075) + 0.008 * Math.sin((2 * Math.PI * x) / 0.21)); }
  geo.computeVertexNormals();
  const voile = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: '#f6f3ec', roughness: 0.95, transparent: true, opacity: 0.8, side: THREE.DoubleSide, emissive: '#fffaf0', emissiveIntensity: 0.55 }));
  voile.rotation.y = Math.PI / 2; voile.position.set(-1.16, (y0 + y1) / 2, (z0 + z1) / 2); room.group.add(voile);
  ad.voile = voile;
}

// ---------------- 灯光：家居基础光（同 v9 早晨）× 环境压暗系数 + 局部冷光 ----------------
const sun = new THREE.DirectionalLight(0xfff4e8, 0.7); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -1.1, right: 1.1, top: 1.1, bottom: -1.1, near: 0.5, far: 6 });
sun.shadow.radius = 14; sun.shadow.blurSamples = 24; sun.shadow.bias = -0.0003; sun.shadow.normalBias = 0.004;
sun.position.set(-2.6, 1.7, 0.7); sun.target.position.set(0, 0.1, 0.05); scene.add(sun, sun.target);
const windowLight = new THREE.RectAreaLight(0xffeedb, 3.8, 0.8, 1.2); windowLight.position.set(-1.12, 0.82, 0.25); windowLight.lookAt(0, 0.6, 0.25); scene.add(windowLight);
const hemi = new THREE.HemisphereLight(0xf6ece0, 0xb2a593, 0.18); scene.add(hemi);
// 局部冷光：顶部柔光 + 左后/右后冷白轮廓光（约 7000K）+ S1 扫光
const COLD = 0xdde8ff;
const top = new THREE.RectAreaLight(0xf2f5ff, 0, 0.45, 0.45); top.position.set(0, 0.95, 0.08); top.lookAt(0, 0, 0.02); scene.add(top);
// 轮廓光与扫光都投影：否则光会穿过机器照亮前方台面，勾不出机身边缘
const mkSpot = (pos: TL.V3, I: number) => { const s = new THREE.SpotLight(COLD, I, 3.0, 0.42, 0.6, 2); s.position.set(...pos); s.target.position.set(0, 0.22, 0); s.castShadow = true; s.shadow.mapSize.set(1024, 1024); s.shadow.bias = -0.0004; s.shadow.radius = 4; scene.add(s, s.target); return s; };
const rimL = mkSpot([-0.62, 0.62, -0.5], 0), rimR = mkSpot([0.66, 0.58, -0.46], 0);
const sweep = new THREE.SpotLight(COLD, 0, 3.0, 0.16, 0.5, 2); sweep.target.position.set(0, 0.3, 0); sweep.castShadow = true; sweep.shadow.mapSize.set(1024, 1024); sweep.shadow.bias = -0.0004; scene.add(sweep, sweep.target);
const RIM_I = +(Q.get('rimI') || 2.6), TOP_I = +(Q.get('topI') || 4.5), SWEEP_I = +(Q.get('sweepI') || 5), DIM = +(Q.get('dim') || 0.12);
function applyLight(t: number) {
  const tech = TL.techAt(t), s1 = t < 2.0 ? 1 - TL.ss((t - 1.4) / 0.6) : 0;          // S1 额外更暗，只靠扫光勾轮廓
  const env = 1 - (1 - DIM) * tech - 0.18 * s1;
  windowLight.intensity = 3.8 * env; hemi.intensity = 0.18 * env; sun.intensity = 0.7 * env;
  ad.voile.material.emissiveIntensity = 0.55 * env;
  top.intensity = TOP_I * tech * (1 - s1);
  const rim = RIM_I * tech * TL.rimAt(t);   // 收尾回到家居光时轮廓光完全熄灭（避免黑玻璃上的点状反光）
  rimL.intensity = rim; rimR.intensity = rim;
  const sw = TL.sweepAt(t); sweep.intensity = SWEEP_I * sw.on * (t < 2.2 ? 1 - TL.ss((t - 1.9) / 0.3) : 0);
  sweep.position.set(sw.x, 0.62, -0.55);
  renderer.toneMappingExposure = 1.0 + 0.08 * tech;
  // 环境反射照亮房间：产品材质已显式指定 envMap（不受此值影响），这里只压暗房间与道具
  scene.environmentIntensity = 0.7 * Math.max(0.12, env);
}

// ---------------- 字卡、卡片、标注、箭头、尺寸线（HTML/SVG 层） ----------------
const caps = document.getElementById('caps')!;
const capEls = new Map<string, HTMLDivElement>();
for (const c of TL.CAPTIONS) {
  const el = document.createElement('div'); el.className = 'cap light'; el.style.top = c.y * H + 'px'; el.style.opacity = '0';
  el.innerHTML = `<div class="plate"><div class="main" style="font-size:${Math.round(38 * k)}px">${c.main}</div>` + (c.sub ? `<div class="sub" style="font-size:${Math.round(21 * k)}px">${c.sub}</div>` : '') + (c.small ? `<div class="sub" style="font-size:${Math.round(17 * k)}px;opacity:.75;margin-top:.4em">${c.small}</div>` : '') + '</div>';
  caps.appendChild(el); capEls.set(c.id, el);
}
const cardEl = document.createElement('div'); cardEl.className = 'cards'; cardEl.style.top = 0.075 * H + 'px';
cardEl.innerHTML = `<div class="row">${TL.CARDS.items.map((s) => `<div class="card" style="font-size:${Math.round(27 * k)}px">${s}</div>`).join('')}</div><div class="note" style="font-size:${Math.round(18 * k)}px">${TL.CARDS.note}</div>`;
caps.appendChild(cardEl);
const tagEl = document.createElement('div'); tagEl.className = 'tag'; tagEl.textContent = TL.TAG.text; tagEl.style.fontSize = Math.round(15 * k) + 'px'; caps.appendChild(tagEl);
const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); svg.setAttribute('width', String(W)); svg.setAttribute('height', String(H)); svg.style.cssText = 'position:absolute;left:0;top:0';
caps.prepend(svg);
const labelEls = TL.LABELS.map((L) => { const d = document.createElement('div'); d.className = 'lbl' + (L.warm ? ' warm' : ''); d.textContent = L.text; d.style.fontSize = Math.round(17 * k) + 'px'; caps.appendChild(d); return d; });

function project(p: THREE.Vector3) { const v = p.clone().project(camera); return [(v.x * 0.5 + 0.5) * W, (-v.y * 0.5 + 0.5) * H] as [number, number]; }
const fade = (t: number, a: number, b: number) => Math.min(1, Math.max(0, (t - a) / 0.3), Math.max(0, (b - t) / 0.25));
function updateOverlay(t: number) {
  for (const c of TL.CAPTIONS) {
    const el = capEls.get(c.id)!, a = SHOW_CAPS ? fade(t, c.t0, c.t1) : 0;
    el.style.opacity = a.toFixed(3); el.style.transform = `translateY(${((1 - Math.min(1, Math.max(0, (t - c.t0) / 0.4))) * 10 * k).toFixed(2)}px)`;
  }
  cardEl.style.opacity = (SHOW_CAPS ? fade(t, TL.CARDS.t0, TL.CARDS.t1) : 0).toFixed(3);
  tagEl.style.opacity = (SHOW_CAPS ? 0.85 * fade(t, TL.TAG.t0, TL.TAG.t1) : 0).toFixed(3);
  let s = '';
  // 尺寸线：v6 有两条细引线，预览中浅色线压在白台面上看不清、竖线悬空易误读，按视觉优先去掉，尺寸只保留在字幕副标题
  // 洗涤弧形箭头（S5）：桶口圆周投影，左右各一段弧，箭头指向转向
  const wa = TL.washArrow(t);
  if (wa.a > 0) {
    const pts: [number, number][] = []; const n = 64, r = 0.118, y = 0.335;
    for (let i = 0; i <= n; i++) { const th = (i / n) * 2 * Math.PI; pts.push(project(new THREE.Vector3(r * Math.cos(th), y, r * Math.sin(th)))); }
    const arc = (i0: number, i1: number) => { let p = ''; const st = i1 > i0 ? 1 : -1; for (let i = i0; i !== i1 + st; i += st) p += (p ? ' L ' : 'M ') + pts[((i % n) + n) % n].join(' '); return p; };
    const head = (i: number, st: number) => { const a = pts[((i % n) + n) % n], b = pts[(((i - st) % n) + n) % n]; const dx = a[0] - b[0], dy = a[1] - b[1], l = Math.hypot(dx, dy) || 1, ux = dx / l, uy = dy / l, s2 = 8 * k;
      return `M ${a[0] + ux * s2} ${a[1] + uy * s2} L ${a[0] - uy * s2 * 0.6} ${a[1] + ux * s2 * 0.6} L ${a[0] + uy * s2 * 0.6} ${a[1] - ux * s2 * 0.6} Z`; };
    const segs = [[8, 24], [40, 56]];
    s += `<g opacity="${wa.a.toFixed(3)}">`;
    for (const [a, b] of segs) {
      const [i0, i1] = wa.dir > 0 ? [a, b] : [b, a]; const st = i1 > i0 ? 1 : -1;
      s += `<path d="${arc(i0, i1)}" fill="none" stroke="#a8d4ff" stroke-width="${3.2 * k}" stroke-linecap="round"/><path d="${head(i1, st)}" fill="#a8d4ff"/>`;
    }
    s += '</g>';
  }
  // 部件标注（S8）
  TL.LABELS.forEach((L, i) => {
    const a = SHOW_CAPS ? TL.labelAlpha(L.t0, t) : 0, el = labelEls[i];
    el.style.opacity = a.toFixed(3); if (a <= 0) return;
    const c = new THREE.Vector3(); let nn = 0;
    for (const id of L.parts) { const m = eng.parts.get(id); if (!m) continue; c.add(eng.partCenter(id).applyMatrix4(m.matrixWorld)); nn++; }
    c.multiplyScalar(1 / Math.max(1, nn));
    const [x, y] = project(c); const tx = L.side < 0 ? 0.07 * W : 0.93 * W;
    const col = L.warm ? '#ffc79a' : '#cfe2ff';
    s += `<g opacity="${a.toFixed(3)}" stroke="${col}" fill="${col}"><circle cx="${x}" cy="${y}" r="${3.2 * k}" stroke="none"/><polyline points="${x},${y} ${x + (tx - x) * 0.55},${y - 22 * k} ${tx},${y - 22 * k}" fill="none" stroke-width="${1.3 * k}"/></g>`;
    el.style.top = (y - 22 * k - 26 * k) + 'px';
    if (L.side < 0) { el.style.left = tx + 'px'; el.style.right = ''; } else { el.style.right = (W - tx) + 'px'; el.style.left = ''; }
  });
  svg.innerHTML = s;
}

// ---------------- 产品：剖视材质、发光、爆炸 ----------------
let eng: ProductEngine;
const GHOST_BODY: [number, number][] = [[61, 0.3], [0, 0.45]];                 // 机身 30%、外桶 45%（底座保持不透明）
const GHOST_LID: [number, number][] = [[70, 0.32], [71, 0.32], [79, 0.3]];       // 上盖玻璃、外壳、内衬
interface Gh { mesh: THREE.Mesh; base: THREE.Material | THREE.Material[]; ghost: THREE.Material | THREE.Material[]; min: number }
const ghosts = new Map<number, Gh[]>();
function makeGhost(id: number, min: number) {
  const m = eng.parts.get(id)!; const arr: Gh[] = [];
  for (const mm of [m, ...((m.userData.subs || []) as THREE.Mesh[])]) {
    const conv = (x: THREE.Material) => { const g = x.clone(); Object.assign(g, { transparent: true, depthWrite: false, opacity: 1 }); return g; };
    const ghost = Array.isArray(mm.material) ? mm.material.map(conv) : conv(mm.material);
    arr.push({ mesh: mm, base: mm.material, ghost, min }); mm.renderOrder = 5;
  }
  ghosts.set(id, arr);
}
function setGhost(id: number, a: number) {
  for (const g of ghosts.get(id) || []) {
    if (a <= 0.001) { g.mesh.material = g.base; g.mesh.castShadow = true; continue; }
    g.mesh.material = g.ghost; g.mesh.castShadow = a < 0.5;
    const op = 1 - a * (1 - g.min);
    for (const x of Array.isArray(g.ghost) ? g.ghost : [g.ghost]) (x as any).opacity = op;
  }
}
const glowMats: { mat: THREE.MeshStandardMaterial; color: THREE.Color; I: number }[] = [];
function makeGlow(id: number, color: number, I: number) {
  const m = eng.parts.get(id); if (!m) return;
  const g = (m.material as THREE.MeshStandardMaterial).clone(); g.emissive = new THREE.Color(color); g.emissiveIntensity = 0; m.material = g;
  glowMats.push({ mat: g, color: new THREE.Color(color), I });
  for (const gh of ghosts.get(id) || []) gh.base = g;
}
// 爆炸：记录原始位置；每帧按“原始 + 偏移”赋值（不累加），偏移为 0 时严格回到原始变换
const orig = new Map<THREE.Object3D, THREE.Vector3>();
const shellObjs: THREE.Object3D[] = [], ringObjs: THREE.Object3D[] = [], basketObjs: THREE.Object3D[] = [];
function collect(ids: number[], into: THREE.Object3D[]) {
  for (const id of ids) { const m = eng.parts.get(id); if (!m) throw new Error('缺少零件 g' + id); for (const o of [m, ...((m.userData.subs || []) as THREE.Object3D[])]) { into.push(o); orig.set(o, o.position.clone()); } }
}
function applyExplode(t: number) {
  const e = TL.explodeAt(t);
  for (const [objs, d] of [[shellObjs, e.S], [ringObjs, e.C], [basketObjs, e.D]] as const) for (const o of objs) { const p = orig.get(o)!; o.position.set(p.x, p.y + d, p.z); }
  return e;
}

let lastPanel = '', lidGlass: any = null;
// camT：机位与灯光所用时间。脱水运动模糊的多次采样只让产品状态（内桶转角）变化，机位与灯光固定在本帧，避免整幅画面重影（4K 成片 v1 审看发现）
function renderScene(t: number, camT = t) {
  const c = TL.camAt(camT);
  camera.position.set(...c.pos); camera.fov = c.fov; camera.aspect = W / H; camera.updateProjectionMatrix(); camera.lookAt(...c.target);
  applyLight(camT);
  eng.lid?.set(0);
  eng.basket?.set(TL.basketAt(t));
  applyExplode(t);
  const gb = TL.bodyGhostAt(t), gl = TL.lidGhostAt(t);
  for (const [id] of GHOST_BODY) setGhost(id, gb);
  for (const [id] of GHOST_LID) setGhost(id, gl);
  const hg = TL.heatGlowAt(t); for (const g of glowMats) g.mat.emissiveIntensity = g.I * hg;
  const ps = panelStateAt(TL.PANEL_TRACK, t); const pk = JSON.stringify(ps);
  if (pk !== lastPanel) { eng.panel?.set('lid', ps); lastPanel = pk; if (lidGlass) lidGlass.emissiveIntensity *= 0.7; }
  composer.render();
}

async function renderAt(t: number) {
  t = Math.min(TL.DURATION - 1e-4, Math.max(0, t));
  if (TL.spinning(t)) {
    // 脱水：快门 1/48 s 内 8 次采样逐帧平均，表现高速转动的运动模糊（只在这一段）
    const ctx = blurEl.getContext('2d')!; const K = 8;
    for (let i = 0; i < K; i++) { renderScene(t + (i / K - 0.5) / 48, t); renderer.getContext().finish(); ctx.globalAlpha = 1 / (i + 1); ctx.drawImage(renderer.domElement, 0, 0); }
    renderScene(t);   // 恢复本帧状态（标注投影用）
    blurEl.style.visibility = 'visible'; renderer.domElement.style.visibility = 'hidden';
  } else {
    renderScene(t); blurEl.style.visibility = 'hidden'; renderer.domElement.style.visibility = 'visible';
  }
  fadeEl.style.opacity = TL.fadeAt(t).toFixed(3);
  updateOverlay(t);
  renderer.getContext().finish();
  await new Promise((r) => requestAnimationFrame(() => r(null)));
  hud.textContent = PLAY ? `${t.toFixed(2)}s` : '';
  return { t };
}

function productEnv() {
  const sc = new THREE.Scene();
  const box = new THREE.Mesh(new THREE.BoxGeometry(6, 4, 6), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.32, 0.30, 0.28), side: THREE.BackSide })); box.position.y = 1.5; sc.add(box);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(6, 6), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.10, 0.095, 0.09) })); floor.rotation.x = -Math.PI / 2; floor.position.y = -0.2; sc.add(floor);
  const panel = (w: number, h: number, I: number, col: number, pos: TL.V3, look: TL.V3) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(col).multiplyScalar(I), side: THREE.DoubleSide })); m.position.set(...pos); m.lookAt(...look); sc.add(m); };
  panel(1.1, 1.7, 5.5, 0xfff4e6, [-1.6, 0.9, 0.3], [0, 0.6, 0.3]);
  panel(1.6, 1.2, 1.4, 0xffffff, [0, 2.2, 0.2], [0, 0, 0.2]);
  panel(0.9, 1.4, 0.7, 0xf2efe8, [1.7, 0.7, 0.6], [0, 0.5, 0.3]);
  panel(2.4, 0.5, 0.9, 0xe9e3d8, [0, 0.4, 2.2], [0, 0.4, 0]);
  return sc;
}

async function main() {
  const def: ProductDef = await fetch('/library/products/07kg-xihong/product.json').then((r) => r.json());
  const NOTO = "url('/library/fonts/noto_sans_sc/NotoSansSC-wght.ttf') format('truetype')";
  for (const [name, w] of [['LTH-Demi', '600'], ['LTH-Heavy', '900']] as const) document.fonts.add(await new FontFace(name, NOTO, { weight: w }).load());
  await document.fonts.load('800 40px AdSans'); await document.fonts.load('500 20px AdSans');
  if (!document.fonts.check('800 40px AdSans', '洗烘')) throw new Error('字卡字体 AdSans 未加载');
  eng = await loadProductEngine(def, (p) => { hud.textContent = `${p.stage} ${p.loaded}/${p.total}`; });
  scene.add(eng.turntable);
  const pm = new THREE.PMREMGenerator(renderer); const env = pm.fromScene(productEnv(), 0.015, 0.05, 30).texture;
  scene.environment = env; scene.environmentIntensity = 0.7;
  const bg = (eng.materials as any).bodyGraphite as THREE.MeshPhysicalMaterial;
  if (bg) Object.assign(bg, { envMap: env, metalness: 0.42, roughness: 0.33, clearcoat: 0.1, clearcoatRoughness: 0.1, envMapIntensity: 0.45 });
  const mm = eng.materials as any; for (const [key, I] of Object.entries(def.steelEnvIntensity || {})) if (mm[key]) mm[key].envMapIntensity = I;
  // three r180：未指定 envMap 的材质用 scene.environmentIntensity 覆盖 envMapIntensity；产品材质全部显式指定，房间压暗时产品反射不变
  for (const m of Object.values(mm) as any[]) if (m && (m.isMeshStandardMaterial || m.isMeshPhysicalMaterial) && !m.envMap) { const I = m.envMapIntensity ?? 1; m.envMap = env; m.envMapIntensity = I * 0.7; m.needsUpdate = true; }
  const panelMat = def.panel ? eng.parts.get(def.panel.glassPart)?.userData.panelMat : null;
  lidGlass = panelMat || null;
  if (panelMat) { Object.assign(panelMat, { envMap: env, map: null, color: new THREE.Color('#050506'), roughness: 0.015, envMapIntensity: 0.18 }); panelMat.needsUpdate = true; }
  // 导线：g81 温度传感器、g82 PTC 的导线段会穿出上盖内衬（模型审查报告 2b），与既往成片一致隐藏；PTC 用罩 g84/g85 表示并标注
  for (const id of [81, 82]) { const m = eng.parts.get(id); if (m) m.visible = false; }
  for (const [id, min] of [...GHOST_BODY, ...GHOST_LID]) makeGhost(id, min);
  makeGlow(3, 0xff8a3c, 5.0); makeGlow(84, 0xff9a50, 1.4); makeGlow(85, 0xff9a50, 1.4);
  // 爆炸分组：外壳总成 = 上盖铰链枢轴（rig.lid 22 件）+ g87/g60/g61/g50/g51；桶口圈 g77；内桶本体 g36/g34/g38/g35
  if (!eng.lid) throw new Error('缺少上盖铰链枢轴');
  shellObjs.push(eng.lid.pivot); orig.set(eng.lid.pivot, eng.lid.pivot.position.clone());
  collect(TL.SHELL_EXTRA, shellObjs); collect(TL.RING, ringObjs); collect(TL.BASKET_BODY, basketObjs);
  scene.add(await loadKfHang());
  for (let i = 0; !room.group.userData.propsSource; i++) { if (i > 600) throw new Error('预览道具 GLB 30 秒内未加载成功，中止'); await new Promise((r) => setTimeout(r, 50)); }
  // 自检：t=0 与 t=30 时所有移动对象都在原始位置（偏移严格为 0）
  for (const tt of [0, 23.0, 29.99]) { applyExplode(tt); for (const [o, p] of orig) if (!o.position.equals(p)) throw new Error(`t=${tt} 时 ${o.name} 未回到原始位置`); }
  ad.info = { dims: eng.dims, validation: eng.validation, props: room.group.userData.propsSource || null, page: 'tech', design: 'design_v5.json + v6 机位' };
  ad.renderAt = renderAt; ad.dbg = { eng, THREE, TL, camera };
  await renderAt(+(Q.get('t') || 0));
  ad.ready = true;
  if (PLAY) { const t0 = performance.now(), o = +(Q.get('t') || 0); const loop = async () => { await renderAt((o + (performance.now() - t0) / 1000) % TL.DURATION); requestAnimationFrame(loop); }; loop(); }
}
main().catch((e) => { ad.error = String(e?.stack || e); hud.textContent = '出错：' + ad.error; console.error(e); });
