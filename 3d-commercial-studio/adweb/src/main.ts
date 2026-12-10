// 30 秒家居洗护短片：浏览器内 Three.js 场景 + HTML 字卡层。window.__ad.renderAt(t) 确定性地渲染第 t 秒画面，
// adweb/render.mjs 用 Playwright 逐帧截图，再由 FFmpeg 合成。
// 产品：src/engine/product.ts（07kg-xihong OBJ + partmap + 盖铰链 + 内桶转轴 + panel07 面板），与 Studio 同一份装配代码。
// 场景：A 写实版 v3 布局（buildRoom('A3') + preview_props GLB），另加纱帘、窗口面光源与新布光（本文件）。
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { BokehPass } from 'three/addons/postprocessing/BokehPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { RectAreaLightUniformsLib } from 'three/addons/lights/RectAreaLightUniformsLib.js';
import { loadProductEngine, type ProductEngine } from '../../src/engine/product';
import { buildRoom } from '../../src/engine/scenes';
import { panelStateAt, PANEL_OPTS } from '../../src/engine/panel07';
PANEL_OPTS.isolateIconErase = true;   // 修正 95℃/45℃ 角标擦除块在圆环光晕上留下的黑色矩形（只在 adweb 打开）
PANEL_OPTS.fontsProvided = true;     // 本页自行把 LTH-Demi/LTH-Heavy 注册为 Noto Sans SC，不请求兰亭黑（商用授权未核实）
import type { ProductDef } from '../../src/shared/types';
import { Garments } from './garments';
import { loadKfHang } from './kfhang';
import { CAPTIONS, DURATION, PANEL_TRACK, SAMPLE, SHOTS, WASH_VARIANT, camAt, shotAt, type Shot } from './timeline';

const Q = new URLSearchParams(location.search);
const W = +(Q.get('w') || 540), H = +(Q.get('h') || 960);
const SHOW_CAPS = Q.get('captions') !== '0';
const PLAY = Q.get('mode') === 'play';

declare global { interface Window { __ad: any } }
const ad: any = (window.__ad = { ready: false, error: null as string | null, logs: [] as string[], duration: DURATION, wash: WASH_VARIANT });
window.addEventListener('error', (e) => { ad.logs.push('error: ' + e.message); });

const stage = document.getElementById('stage')!;
stage.style.width = W + 'px'; stage.style.height = H + 'px';
const hud = document.getElementById('hud')!;

// ---------------- 渲染器 ----------------
const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(1); renderer.setSize(W, H);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.AgXToneMapping; // 与路径追踪静帧的色调映射对齐，仍需逐镜比较
renderer.toneMappingExposure = 1.0;
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.VSMShadowMap;
stage.insertBefore(renderer.domElement, stage.firstChild);
// 黑场层（片头淡入、镜头间淡出淡入），位于 WebGL 画布之上、字卡之下
const fadeEl = document.createElement('div'); fadeEl.style.cssText = 'position:absolute;inset:0;background:#0b0a09;opacity:0';
// 静帧图层（路径追踪静帧镜头）：铺满画面，CSS 变换做 2D 缓推/缓拉；位于 WebGL 画布之上、黑场层之下
const stillEl = document.createElement('img'); stillEl.style.cssText = `position:absolute;left:0;top:0;width:${W}px;height:${H}px;object-fit:cover;transform-origin:50% 50%;visibility:hidden`;
renderer.domElement.after(stillEl, fadeEl);
const stillCache = new Map<string, string>();
RectAreaLightUniformsLib.init();

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(34, W / H, 0.01, 30);

// ---------------- 场景：A 写实版 v3 布局 + 私密感处理 ----------------
const room = buildRoom('A3');
scene.add(room.group);

// 纱帘：窗洞内侧，半透明米白，竖向褶皱；让窗光更柔、遮住窗外（私密感）。不投影，窗光照常进入
{
  const z0 = -0.16, z1 = 0.66, y0 = 0.2, y1 = 1.46;
  const geo = new THREE.PlaneGeometry(z1 - z0, y1 - y0, 160, 6), pa = geo.attributes.position as THREE.BufferAttribute;
  for (let i = 0; i < pa.count; i++) { const x = pa.getX(i); pa.setZ(i, 0.018 * Math.sin((2 * Math.PI * (x + 0.41)) / 0.075) + 0.008 * Math.sin((2 * Math.PI * x) / 0.21)); }
  geo.computeVertexNormals();
  const voile = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: '#f6f3ec', roughness: 0.95, transparent: true, opacity: 0.8, side: THREE.DoubleSide, emissive: '#fffaf0', emissiveIntensity: 0.55 }));
  voile.rotation.y = Math.PI / 2; voile.position.set(-1.16, (y0 + y1) / 2, (z0 + z1) / 2);
  voile.castShadow = false; voile.receiveShadow = false; voile.name = 'VOILE';
  room.group.add(voile);
}

// 布光：左墙窗为主光（平行光投影）+ 窗口面光源（机身柔和竖向高光）+ 天空/地面环境光 + 镜头侧弱补光
const sun = new THREE.DirectionalLight(0xfff1e2, 2.0);
sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -1.1, right: 1.1, top: 1.1, bottom: -1.1, near: 0.5, far: 6 });
sun.shadow.radius = 14; sun.shadow.blurSamples = 24; sun.shadow.bias = -0.0003; sun.shadow.normalBias = 0.004;
scene.add(sun, sun.target);
const windowLight = new THREE.RectAreaLight(Q.get('warm') === '0' ? 0xfff6ea : 0xffeedb, 3.2, 0.8, 1.2);   // v6：偏暖，向路径追踪静帧（HDRI 天光 + 暖白窗光）对齐
windowLight.position.set(-1.12, 0.82, 0.25); windowLight.lookAt(0, 0.6, 0.25); scene.add(windowLight);
const hemi = Q.get('warm') === '0' ? new THREE.HemisphereLight(0xf3f1ec, 0xb7aea2, 0.38) : new THREE.HemisphereLight(0xf6ece0, 0xb2a593, 0.38); scene.add(hemi);
const fill = new THREE.DirectionalLight(0xfff8f0, 0.05); scene.add(fill, fill.target);
// 桶内补光：只在透视镜头打开，让桶内衣物可辨（不改变机身外观）
const tubLight = new THREE.PointLight(0xfffaf2, 0, 0.45, 2); tubLight.position.set(0, 0.30, 0.02);
// 光比：窗侧主光明显强于环境光，机身有亮面、明暗交界与背光面
// v6：按路径追踪静帧（hero6 同机位）逐区校准——墙面、机身、台面平均颜色对齐（adweb/tools/look_match.mjs）；
// 平行光大幅降低并柔化（去掉硬边斜阳影），主光改由窗口面光源承担，环境光偏暖
const LOOK = {
  morning: { sun: [-2.6, 1.7, 0.7], sunColor: 0xfff4e8, sunI: 0.7, win: 3.8, hemi: 0.18, exposure: 1.0 },
  afternoon: { sun: [-2.2, 1.0, 1.25], sunColor: 0xfff1e2, sunI: 0.6, win: 3.2, hemi: 0.16, exposure: 1.0 },
} as const;

// 产品反射环境：按产品摄影布光做的代理房间——左侧大窗（主反射条）、顶部柔光、右侧弱反光板、深色地面，
// 让石墨灰漆面出现柔和竖向高光与明暗过渡（房间代理场景的均匀米色反射会让机身发灰、像塑料）
function productEnv() {
  const sc = new THREE.Scene();
  const box = new THREE.Mesh(new THREE.BoxGeometry(6, 4, 6), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.32, 0.30, 0.28), side: THREE.BackSide })); box.position.y = 1.5; sc.add(box);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(6, 6), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.10, 0.095, 0.09) })); floor.rotation.x = -Math.PI / 2; floor.position.y = -0.2; sc.add(floor);
  const panel = (w: number, h: number, I: number, col: number, pos: V3, look: V3) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(col).multiplyScalar(I), side: THREE.DoubleSide })); m.position.set(...pos); m.lookAt(...look); sc.add(m); };
  panel(1.1, 1.7, 5.5, 0xfff4e6, [-1.6, 0.9, 0.3], [0, 0.6, 0.3]);     // 左窗
  panel(1.6, 1.2, 1.4, 0xffffff, [0, 2.2, 0.2], [0, 0, 0.2]);         // 顶部柔光
  panel(0.9, 1.4, 0.7, 0xf2efe8, [1.7, 0.7, 0.6], [0, 0.5, 0.3]);      // 右侧反光板
  panel(2.4, 0.5, 0.9, 0xe9e3d8, [0, 0.4, 2.2], [0, 0.4, 0]);          // 前方墙面（漆面下部的柔和反光）
  return sc;
}
type V3 = [number, number, number];

// ---------------- 后期 ----------------
const rt = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, samples: 4 });
const composer = new EffectComposer(renderer, rt);
composer.setPixelRatio(1); composer.setSize(W, H);
composer.addPass(new RenderPass(scene, camera));
const gtao = new GTAOPass(scene, camera, W, H);
gtao.updateGtaoMaterial({ radius: 0.05, distanceExponent: 1.4, thickness: 1.0, scale: 1.0, samples: 16, distanceFallOff: 1, screenSpaceRadius: false });
gtao.blendIntensity = 0.7; composer.addPass(gtao);
const bokeh = new BokehPass(scene, camera, { focus: 0.6, aperture: 0.01, maxblur: 0.008 });
composer.addPass(bokeh);
const bloom = new UnrealBloomPass(new THREE.Vector2(W, H), 0.08, 0.3, 0.93); composer.addPass(bloom);   // v6：克制面板紫色光晕
composer.addPass(new OutputPass());

// ---------------- 字卡层（HTML） ----------------
const capEls = new Map<string, HTMLDivElement>();
const k = W / 540;
for (const c of CAPTIONS) {
  const el = document.createElement('div'); el.className = 'cap ' + c.theme; el.style.top = c.y * H + 'px'; el.style.opacity = '0';
  el.innerHTML = `<div class="plate"><div class="main" style="font-size:${Math.round(40 * k)}px">${c.main}</div>` + (c.sub ? `<div class="sub" style="font-size:${Math.round(23 * k)}px">${c.sub}</div>` : '') + '</div>';
  document.getElementById('caps')!.appendChild(el); capEls.set(c.id, el);
}
function updateCaps(t: number) {
  for (const c of CAPTIONS) {
    const el = capEls.get(c.id)!;
    const a = !SHOW_CAPS ? 0 : Math.min(1, Math.max(0, (t - c.t0) / 0.3), Math.max(0, (c.t1 - t) / 0.25));
    el.style.opacity = a.toFixed(3);
    el.style.transform = `translateY(${((1 - Math.min(1, Math.max(0, (t - c.t0) / 0.4))) * 10 * k).toFixed(2)}px)`;
  }
}

// ---------------- 产品与道具 ----------------
let eng: ProductEngine;
const garments = new Garments();
let water: THREE.Mesh;
let lidGlass: THREE.MeshPhysicalMaterial | null = null;


function waterMesh() {
  // 进水后的水面：内桶中的薄水层（缓存 WATER 物体同尺寸：半径 0.0915m、水面 y=0.225m），只做水面与轻微体积着色，无气泡
  const c = document.createElement('canvas'); c.width = c.height = 256; const g = c.getContext('2d')!; const img = g.createImageData(256, 256);
  for (let y = 0; y < 256; y++) for (let x = 0; x < 256; x++) {
    const u = x / 256 * Math.PI * 2, v = y / 256 * Math.PI * 2;
    const dx = 0.35 * Math.cos(3 * u + Math.sin(2 * v)) + 0.2 * Math.cos(5 * u - 3 * v), dy = 0.35 * Math.cos(4 * v + Math.sin(3 * u)) + 0.2 * Math.cos(2 * v + 5 * u);
    const l = Math.hypot(dx, dy, 3), i = (y * 256 + x) * 4; img.data[i] = (dx / l * 0.5 + 0.5) * 255; img.data[i + 1] = (dy / l * 0.5 + 0.5) * 255; img.data[i + 2] = (3 / l * 0.5 + 0.5) * 255; img.data[i + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  const n = new THREE.CanvasTexture(c); n.wrapS = n.wrapT = THREE.RepeatWrapping; n.colorSpace = THREE.NoColorSpace; n.repeat.set(2.5, 2.5);
  const m = new THREE.Mesh(new THREE.CircleGeometry(0.0912, 96), new THREE.MeshPhysicalMaterial({
    color: '#d6e6ee', roughness: 0.05, metalness: 0, transparent: true, opacity: 0.16, normalMap: n, normalScale: new THREE.Vector2(0.25, 0.25), depthWrite: false, envMapIntensity: 0.9,
  }));
  m.rotation.x = -Math.PI / 2; m.position.set(0, 0.225, 0); m.renderOrder = 2; m.name = 'WATER_SURFACE';
  return m;
}

// 合盖 X 光透视（示意性）：外壳零件换成只显示轮廓光边的半透明材质；盖内结构、铰链、内部零件全部隐藏；
// 内桶零件、衣物、水面照常渲染。上盖保持合着，轮廓清楚，避免误解为开盖运转
const XRAY_KEEP = new Set([61, 60, 52, 70, 71]);   // 机身、浅灰口沿、底座、上盖玻璃、上盖边框（外桶口白圈等内层隐藏，避免多层叠白）
const xrayMat = new THREE.ShaderMaterial({
  uniforms: { color: { value: new THREE.Color(0.42, 0.45, 0.5) }, strength: { value: 0 }, base: { value: 0.02 } },
  vertexShader: `varying vec3 vN; varying vec3 vV;
    void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }`,
  fragmentShader: `uniform vec3 color; uniform float strength; uniform float base; varying vec3 vN; varying vec3 vV;
    void main(){ float f = 1.0 - abs(dot(normalize(vN), normalize(vV))); float a = (base + 0.55 * pow(f, 4.0)) * strength; gl_FragColor = vec4(color * (0.5 + 0.7 * f), a); }`,
  transparent: true, depthWrite: false, side: THREE.FrontSide,
});
let xrayParts: { mesh: THREE.Mesh; keep: boolean }[] = [];
let xrayState = -1;
function setXray(a: number) {
  if (Math.abs(a - xrayState) < 1e-4) return; xrayState = a;
  (xrayMat.uniforms.strength.value as number) = a; xrayMat.uniforms.strength.value = a;
  for (const { mesh, keep } of xrayParts) {
    const base = mesh.userData.adBase as THREE.Material;
    if (a <= 0.001) { mesh.material = base; mesh.visible = true; continue; }
    if (!keep) { mesh.visible = a < 0.35; continue; }
    // 过渡：前半段原材质渐隐不可行（不透明材质），直接换成轮廓材质，强度随 a 升高
    mesh.material = xrayMat; mesh.visible = true;
  }
}

let curLook = '';
function applyLook(name: 'morning' | 'afternoon') {
  if (curLook === name) return; curLook = name;
  const L = LOOK[name];
  // 校准用查询参数（sunI / win / hemi / exp）可覆盖本组数值；成片渲染不带这些参数
  const qn = (k: string, d: number) => (Q.get(k) !== null ? +Q.get(k)! : d);
  sun.position.set(L.sun[0], L.sun[1], L.sun[2]); sun.target.position.set(0, 0.1, 0.05); sun.color.set(L.sunColor); sun.intensity = qn('sunI', L.sunI);
  windowLight.intensity = qn('win', L.win); hemi.intensity = qn('hemi', L.hemi); renderer.toneMappingExposure = qn('exp', L.exposure);
  // 午后：窗光与环境光再偏暖，与路径追踪片尾静帧（end6，暖窗光 + 转动的天光）对齐；aWin / aSky 为校准用十六进制覆盖
  const warmWin = Q.get('aWin') ? parseInt(Q.get('aWin')!, 16) : 0xffc48a, warmSky = Q.get('aSky') ? parseInt(Q.get('aSky')!, 16) : 0xf0d2b0;   // 按 end6 同机位校准
  windowLight.color.set(name === 'afternoon' ? warmWin : (Q.get('warm') === '0' ? 0xfff6ea : 0xffeedb));
  hemi.color.set(name === 'afternoon' ? warmSky : (Q.get('warm') === '0' ? 0xf3f1ec : 0xf6ece0));
}

// v9 时间流逝镜头：同一镜头内从早晨插值到午后——平行光方位从左后上方转到更低更暖的角度（墙上柔和光斑缓慢移动），
// 窗光/环境光颜色由冷白过渡到暖色，HTML 层校色同步过渡；平行光在本镜头加强到 1.6，让光的移动看得出来（阴影仍是柔边）
function applyTimelapse(u: number) {
  curLook = '';   // 下一个普通镜头重新应用整组参数
  const A = LOOK.morning, B = LOOK.afternoon, L = (a: number, b: number) => a + (b - a) * u;
  sun.position.set(L(A.sun[0], B.sun[0]), L(A.sun[1], B.sun[1]), L(A.sun[2], B.sun[2])); sun.target.position.set(0, 0.1, 0.05);
  sun.color.set(A.sunColor).lerp(new THREE.Color(0xffc48a), u); sun.intensity = 1.6;
  windowLight.intensity = L(A.win, B.win); hemi.intensity = L(A.hemi, B.hemi); renderer.toneMappingExposure = L(A.exposure, B.exposure);
  windowLight.color.set(0xffeedb).lerp(new THREE.Color(0xffc48a), u); hemi.color.set(0xf6ece0).lerp(new THREE.Color(0xf0d2b0), u);
}

let lastPanel = '';
// 按某个镜头的状态渲染第 t 秒（叠化转场时，前一镜头与当前镜头各渲染一次）
function renderShot(s: Shot, t: number) {
  const c = camAt(s, t);
  if (s.light === 'timelapse') { const u0 = (t - s.t0) / (s.t1 - s.t0); applyTimelapse(u0 * u0 * (3 - 2 * u0)); } else applyLook(s.light);
  windowLight.position.z = s.sweep ? s.sweep(t) : 0.25; windowLight.lookAt(0, 0.6, windowLight.position.z);
  if (ad._cam) { const k = ad._cam; c.pos = [k[0], k[1], k[2]]; c.target = [k[3], k[4], k[5]]; c.fov = k[6]; }   // 仅供 pose_scan 工具
  camera.position.set(...c.pos); camera.fov = c.fov; camera.aspect = W / H; camera.updateProjectionMatrix(); camera.lookAt(...c.target);
  fill.position.copy(camera.position).add(new THREE.Vector3(0.3, 0.4, 0)); fill.target.position.set(...c.target);
  fill.intensity = Q.get('fill') !== null ? +Q.get('fill')! : (s.fill ?? 0.05);
  eng.lid?.set(s.lid(t));
  eng.basket?.set(s.basket(t));
  garments.set(ad._force || s.cloth(t));   // _force：仅供 pose_scan 工具挑选缓存帧，成片渲染不设置
  setXray(s.xray(t));
  water.visible = s.water(t) > 0.01; (water.material as THREE.MeshPhysicalMaterial).normalMap!.offset.set(t * 0.03, -t * 0.02);
  tubLight.intensity = 0.035 * s.xray(t);
  const ps = panelStateAt(PANEL_TRACK, t); const pk = JSON.stringify(ps);
  if (pk !== lastPanel) { eng.panel?.set('lid', ps); lastPanel = pk; if (lidGlass) lidGlass.emissiveIntensity *= 0.7; }   // v6：面板发光压到 70%
  bokeh.enabled = !!s.dof;
  if (s.dof && c.focus) { const u = bokeh.uniforms as any; u.focus.value = c.focus; u.aperture.value = (c.aperture ?? 0.01) * 5; u.maxblur.value = 0.006; }
  composer.render();
}

async function renderAt(t: number) {
  t = Math.min(DURATION - 1e-4, Math.max(0, t));
  const s = shotAt(t), i = SHOTS.indexOf(s);
  if (s.still) {
    // 静帧镜头：不渲染 WebGL，显示预载的静帧并按时间插值缩放/平移（与镜头内机位一样用 0.75 线性 + 0.25 smoothstep）
    const u0 = (t - s.t0) / (s.t1 - s.t0), u = 0.75 * u0 + 0.25 * u0 * u0 * (3 - 2 * u0);
    const [s0, x0, y0] = s.still.from, [s1, x1, y1] = s.still.to;
    const src = stillCache.get(s.still.src)!;
    if (stillEl.src !== src) stillEl.src = src;
    stillEl.style.transform = `translate(${(x0 + (x1 - x0) * u).toFixed(3)}%, ${(y0 + (y1 - y0) * u).toFixed(3)}%) scale(${(s0 + (s1 - s0) * u).toFixed(4)})`;
    stillEl.style.visibility = 'visible'; renderer.domElement.style.visibility = 'hidden';
    await stillEl.decode().catch(() => undefined);
  } else {
    stillEl.style.visibility = 'hidden'; renderer.domElement.style.visibility = 'visible';
    // 午后实时镜头：HTML 层统一校色，补上光栅化缺少的暖光多次反弹，向路径追踪片尾静帧（end6）对齐；grade 为校准用覆盖
    if (s.light === 'timelapse') { const u0 = (t - s.t0) / (s.t1 - s.t0), u = u0 * u0 * (3 - 2 * u0); renderer.domElement.style.filter = `sepia(${(0.14 * u).toFixed(3)}) saturate(${(1 + 0.08 * u).toFixed(3)}) brightness(${(1 + 0.03 * u).toFixed(3)})`; }
    else renderer.domElement.style.filter = s.light === 'afternoon' ? (Q.get('grade') ?? 'sepia(0.14) saturate(1.08) brightness(1.03)') : 'none';
    renderShot(s, t);
  }
  // 片头从黑场淡入 0.5 s；带 dip 的镜头交界处：前一镜头最后 dip 秒淡到暗、本镜头开头 dip 秒淡入
  // 镜头间轻微压暗；片头仍从全黑淡入
  let dark = SAMPLE ? 0 : Math.max(0, 1 - t / 0.5);   // 小样不做片头淡入
  const nx = SHOTS[i + 1], DIP_PEAK = 0.35;
  if (s.dip && t < s.t0 + s.dip) dark = Math.max(dark, DIP_PEAK * (1 - (t - s.t0) / s.dip));
  if (nx?.dip && t > nx.t0 - nx.dip) dark = Math.max(dark, DIP_PEAK * (1 - (nx.t0 - t) / nx.dip));
  fadeEl.style.opacity = dark.toFixed(3);
  updateCaps(t);
  renderer.getContext().finish();
  await new Promise((r) => requestAnimationFrame(() => r(null)));
  hud.textContent = PLAY ? `${t.toFixed(2)}s  ${s.id} ${s.name}` : '';
  return { shot: s.id, name: s.name };
}

async function main() {
  const def: ProductDef = await fetch('/library/products/07kg-xihong/product.json').then((r) => r.json());
  // 字体：字卡用 AdSans（index.html）。panel07 写死了 'LTH-Demi'/'LTH-Heavy' 两个字体名（PANEL_OPTS.fontsProvided 已关闭它自己的兰亭黑加载），
  // 这里把这两个名字注册为 Noto Sans SC 的别名（Demibold≈600、Heavy≈900），面板丝印也就用 OFL 字体绘制，不改 Studio 共用引擎代码
  const NOTO = "url('/library/fonts/noto_sans_sc/NotoSansSC-wght.ttf') format('truetype')";
  for (const [name, w] of [['LTH-Demi', '600'], ['LTH-Heavy', '900']] as const) document.fonts.add(await new FontFace(name, NOTO, { weight: w }).load());
  await document.fonts.load('800 40px AdSans'); await document.fonts.load('500 20px AdSans');
  if (!document.fonts.check('800 40px AdSans', '洗烘')) throw new Error('字卡字体 AdSans 未加载');
  eng = await loadProductEngine(def, (p) => { hud.textContent = `${p.stage} ${p.loaded}/${p.total}`; });
  scene.add(eng.turntable);
  // 环境反射：房间代理场景拍 PMREM（同 Studio 做法），供不锈钢、黑玻璃、漆面反射
  const pm = new THREE.PMREMGenerator(renderer);
  const env = pm.fromScene(productEnv(), 0.015, 0.05, 30).texture;
  scene.environment = env; scene.environmentIntensity = Q.get('envI') !== null ? +Q.get('envI')! : 0.7;
  // 机身漆面：按 A v3 实拍校准（缎面金属漆），清漆提高一点让高光边缘更利落（不改颜色 #6b6d71）
  const bg = (eng.materials as any).bodyGraphite as THREE.MeshPhysicalMaterial;
  // three r180：材质未指定 envMap 时 envMapIntensity 会被 scene.environmentIntensity 覆盖，所以显式指定环境贴图，机身反射强度才可单独控制
  if (bg) Object.assign(bg, { envMap: env, metalness: 0.42, roughness: 0.33, clearcoat: Q.get('coat') !== null ? +Q.get('coat')! : 0.1, clearcoatRoughness: 0.1, envMapIntensity: Q.get('bodyEnv') !== null ? +Q.get('bodyEnv')! : 0.45 });
  const m = eng.materials as any;
  for (const [key, I] of Object.entries(def.steelEnvIntensity || {})) if (m[key]) m[key].envMapIntensity = I;
  const panelMat = def.panel ? eng.parts.get(def.panel.glassPart)?.userData.panelMat : null;
  if (panelMat) { panelMat.envMap = env; panelMat.envMapIntensity = 0.3; }
  // X 光透视：记录各零件原材质；内桶零件不参与
  const basketIds = new Set(def.rig!.basket!.parts);
  for (const [id, m] of eng.parts) {
    if (basketIds.has(id)) continue;
    for (const mm of [m, ...((m.userData.subs || []) as THREE.Mesh[])]) { mm.userData.adBase = mm.material; xrayParts.push({ mesh: mm, keep: XRAY_KEEP.has(id) }); }
  }
  // 挂起内裤 + 衣架 + 横杆（与路径追踪静帧同一套现成物体，原位）
  scene.add(await loadKfHang());
  // 上盖黑玻璃：与静帧一致——关机不显示丝印（去掉丝印贴图），近黑底色、低粗糙度；反射强度压低，避免俯拍时映出顶部柔光而发灰。
  // 开机时的图标/数码由发光层（emissiveMap）显示，不受影响
  lidGlass = panelMat || null;
  if (panelMat) { Object.assign(panelMat, { map: null, color: new THREE.Color('#050506'), roughness: 0.015, envMapIntensity: +(Q.get('lidenv') || 0.18) }); panelMat.needsUpdate = true; }
  // 预载静帧（确定成功后才 ready；失败直接报错，不渲染缺图的帧）
  for (const sh of SHOTS) if (sh.still && !stillCache.has(sh.still.src)) {
    const r = await fetch(sh.still.src); if (!r.ok || !(r.headers.get('content-type') || '').startsWith('image/')) throw new Error('静帧加载失败：' + sh.still.src);
    stillCache.set(sh.still.src, URL.createObjectURL(await r.blob()));
  }
  await garments.load();
  eng.root.add(garments.group);
  water = waterMesh(); eng.root.add(water);
  eng.root.add(tubLight);
  // 等预览道具 GLB（编织篮、绿植、毛巾等）明确加载成功；30 s 内未成功按失败中止，不在道具缺失时渲染
  for (let i = 0; !room.group.userData.propsSource; i++) { if (i > 600) throw new Error('预览道具 GLB 30 秒内未加载成功，中止'); await new Promise((r) => setTimeout(r, 50)); }
  ad.info = { dims: eng.dims, validation: eng.validation, garments: garments.info, props: room.group.userData.propsSource || null, shots: SHOTS.map((s) => [s.id, s.t0, s.t1, s.name]) };
  ad.renderAt = renderAt;
  ad.dbg = { eng, garments, THREE, PANEL_OPTS };
  await renderAt(+(Q.get('t') || 0));
  ad.ready = true;
  if (PLAY) {
    const t0 = performance.now(), off = +(Q.get('t') || 0);
    const loop = async () => { await renderAt((off + (performance.now() - t0) / 1000) % DURATION); requestAnimationFrame(loop); };
    loop();
  }
}
main().catch((e) => { ad.error = String(e?.stack || e); hud.textContent = '出错：' + ad.error; console.error(e); });
