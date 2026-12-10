// 0.9kg 单滚筒 · 白色外观预览（用户 2026-11-03）：沿用 A3 洗护角与家居早晨光，产品用单筒工程已拆件抽稀的 GLB（60 个零件）。
// 模型来源：素材库 0.9kg单滚筒/03_参数资料/洗衣机_stp_2.obj（SHA256 83ee55d3…）→ 单筒洗衣机_功能演示 拆件/抽稀 → library/products/09kg-single/。
// 只改机身色（drum09/materials09.js）；零件角色、门铰链、滚筒转轴、隐藏件、蓝光模块搬移都按原工程 parts_map.json。
// window.__ad.renderAt(t)：0–10 s 为预览短片；t ≥ 100 为命名静帧（STILLS），供 adweb/render.mjs --times 使用。
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { BokehPass } from 'three/addons/postprocessing/BokehPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { RectAreaLightUniformsLib } from 'three/addons/lights/RectAreaLightUniformsLib.js';
import { buildRoom } from '../../src/engine/scenes';
import { loadKfHang } from './kfhang';
// @ts-ignore 复制自单筒工程的 JS 加载器
import { loadProduct } from './drum09/product09.js';

type V3 = [number, number, number];
const Q = new URLSearchParams(location.search);
const W = +(Q.get('w') || 540), H = +(Q.get('h') || 960);
const PLAY = Q.get('mode') === 'play';
const DURATION = 10;
// v3（用户 11-03“换木桌场景”）：默认 G 木质家居台面；?room=A3 回到 v1/v2 的洗护角
const ROOM = (Q.get('room') || 'G') as 'G' | 'A3';
declare global { interface Window { __ad: any } }
const ad: any = (window.__ad = { ready: false, error: null as string | null, duration: DURATION });
const stage = document.getElementById('stage')!; stage.style.width = W + 'px'; stage.style.height = H + 'px';
const hud = document.getElementById('hud')!;

// ---------------- 渲染器与后期（同 tech 页，去掉辉光） ----------------
const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(1); renderer.setSize(W, H);
renderer.outputColorSpace = THREE.SRGBColorSpace; // v2（用户 11-03 发实拍：“不够真实，像模型”）：AgX 把白机身各面压成一样的浅灰，改 Neutral，保留顶面/正面/侧面的明暗差
renderer.toneMapping = Q.get('tm') === 'agx' ? THREE.AgXToneMapping : THREE.NeutralToneMapping; renderer.toneMappingExposure = +(Q.get('exp') || (ROOM === 'G' ? 1.1 : 0.95));
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.VSMShadowMap;
stage.insertBefore(renderer.domElement, stage.firstChild);
const fadeEl = document.createElement('div'); fadeEl.style.cssText = 'position:absolute;inset:0;background:#06070a;opacity:0';
renderer.domElement.after(fadeEl);
RectAreaLightUniformsLib.init();
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(34, W / H, 0.01, 30);
const rt = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, samples: 4 });
const composer = new EffectComposer(renderer, rt); composer.setPixelRatio(1); composer.setSize(W, H);
composer.addPass(new RenderPass(scene, camera));
const gtao = new GTAOPass(scene, camera, W, H);
gtao.updateGtaoMaterial({ radius: +(Q.get('aoR') || 0.08), distanceExponent: 1.4, thickness: 1.0, scale: 1.0, samples: 16, distanceFallOff: 1, screenSpaceRadius: false });
// 机身与台面、脚垫处的接触阴影（实拍底部明显压暗）。v3 修正：v2 时本行误把 addPass 写进了注释，v2 实际没有 GTAO
gtao.blendIntensity = +(Q.get('aoI') || 0.9); composer.addPass(gtao);
// v2 实拍感：浅景深（对焦机身正面）+ 输出后加轻微颗粒与暗角；颗粒按帧时间取种子，逐帧渲染结果确定
const bokeh = new BokehPass(scene, camera, { focus: 1.5, aperture: +(Q.get('ap') || 0.0035), maxblur: 0.006 }); if (Q.get('dof') !== '0') composer.addPass(bokeh);
composer.addPass(new OutputPass());
const grain = new ShaderPass({
  uniforms: { tDiffuse: { value: null }, seed: { value: 0 }, amount: { value: +(Q.get('grain') || 0.022) }, vig: { value: +(Q.get('vig') || 0.22) } },
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: `uniform sampler2D tDiffuse; uniform float seed, amount, vig; varying vec2 vUv;
    float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233)) + seed) * 43758.5453); }
    void main(){ vec4 c = texture2D(tDiffuse, vUv); vec2 d = vUv - 0.5; c.rgb *= 1.0 - vig * smoothstep(0.25, 0.85, length(d * vec2(1.0, 0.75)));
      float n = h(gl_FragCoord.xy) + h(gl_FragCoord.xy + 17.0) - 1.0; c.rgb += n * amount * (0.6 + 0.4 * (1.0 - dot(c.rgb, vec3(0.333)))); gl_FragColor = c; }`,
});
composer.addPass(grain);

// ---------------- 场景 ----------------
// G 木质家居台面（场景库现有：桌面 y=0、虚化客厅背景、左侧大窗）
const room = buildRoom(ROOM); scene.add(room.group);
if (ROOM === 'G') {
  // 桌面：场景库是深胡桃木；用户实拍是浅橡木色桌面（受光处约 RGB 175/141/118），只在本页换成橡木纹（不改场景库）
  const cv = document.createElement('canvas'); cv.width = cv.height = 1024; const g = cv.getContext('2d')!;
  let sd = 7; const r = () => ((sd = (sd * 16807) % 2147483647) / 2147483647);
  g.fillStyle = '#9e7c60'; g.fillRect(0, 0, 1024, 1024);   // v3 测试：#b08a68 在顶灯下偏亮偏橙，调深
  for (let i = 0; i < 220; i++) {   // 顺长方向的木纹（贴图 U 沿桌长）
    g.strokeStyle = `rgba(${r() < 0.3 ? '230,205,175' : '96,64,40'},${0.04 + r() * 0.08})`; g.lineWidth = 0.6 + r() * 2.2;
    g.beginPath(); const y = r() * 1024; g.moveTo(0, y); for (let x = 0; x <= 1024; x += 32) g.lineTo(x, y + Math.sin(x / (180 + r() * 160) + i) * (1 + r() * 3)); g.stroke();
  }
  const oakTex = new THREE.CanvasTexture(cv); oakTex.colorSpace = THREE.SRGBColorSpace; oakTex.wrapS = oakTex.wrapT = THREE.RepeatWrapping; oakTex.anisotropy = 8;
  const oak = new THREE.MeshPhysicalMaterial({ name: 'desk_oak', map: oakTex, roughness: 0.42, clearcoat: 0.25, clearcoatRoughness: 0.35 });
  let walnut: THREE.Material | null = null;
  room.group.traverse((o: any) => { if (!o.isMesh || walnut) return; const b = new THREE.Box3().setFromObject(o).getSize(new THREE.Vector3()); if (Math.abs(b.x - 1.5) < 0.02 && Math.abs(b.y - 0.035) < 0.01 && Math.abs(b.z - 0.76) < 0.02) walnut = o.material; });
  if (!walnut) throw new Error('G 场景里没找到桌面');
  room.group.traverse((o: any) => { if (o.isMesh && o.material === walnut) o.material = oak; });
  // 桌上绿植在窗光下把叶影投到机身左侧，柔化后看不出叶形，像一块污渍（v3 测试）：绿植不投影
  for (const pl of room.props.plant) pl.traverse((o: any) => { if (o.isMesh) o.castShadow = false; });
  // 场景库 G 只有后墙（z=−2.4）和左墙（x=−2.62）：背面、侧面机位会拍到空白。补前墙与右墙（同墙色，景深下虚化）
  const wall = new THREE.MeshStandardMaterial({ color: '#e6dfd4', roughness: 0.93 });
  const fw = new THREE.Mesh(new THREE.PlaneGeometry(8, 3.2), wall); fw.position.set(0, 0.85, 3.2); fw.rotation.y = Math.PI; room.group.add(fw);
  const rw = new THREE.Mesh(new THREE.PlaneGeometry(8, 3.2), wall); rw.position.set(2.8, 0.85, 0.4); rw.rotation.y = -Math.PI / 2; room.group.add(rw);
}
if (ROOM === 'A3') {
  const z0 = -0.16, z1 = 0.66, y0 = 0.2, y1 = 1.46;
  const geo = new THREE.PlaneGeometry(z1 - z0, y1 - y0, 160, 6), pa = geo.attributes.position as THREE.BufferAttribute;
  for (let i = 0; i < pa.count; i++) { const x = pa.getX(i); pa.setZ(i, 0.018 * Math.sin((2 * Math.PI * (x + 0.41)) / 0.075) + 0.008 * Math.sin((2 * Math.PI * x) / 0.21)); }
  geo.computeVertexNormals();
  const voile = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: '#f6f3ec', roughness: 0.95, transparent: true, opacity: 0.8, side: THREE.DoubleSide, emissive: '#fffaf0', emissiveIntensity: 0.55 }));
  voile.rotation.y = Math.PI / 2; voile.position.set(-1.16, (y0 + y1) / 2, (z0 + z1) / 2); room.group.add(voile);
}

// ---------------- 灯光：家居早晨光（A3 同 v9 / tech 收尾段 tech=0）；G 按其窗位（x=−2.6）重新摆窗光 ----------------
const sun = new THREE.DirectionalLight(0xfff4e8, 0.7); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -1.1, right: 1.1, top: 1.1, bottom: -1.1, near: 0.5, far: 6 });
sun.shadow.radius = 14; sun.shadow.blurSamples = 24; sun.shadow.bias = -0.0003; sun.shadow.normalBias = 0.004;
sun.position.set(-2.6, 1.7, 0.7); sun.target.position.set(0, 0.1, 0.05); scene.add(sun, sun.target);
const windowLight = new THREE.RectAreaLight(0xffeedb, 3.8, 0.8, 1.2); windowLight.position.set(-1.12, 0.82, 0.25); windowLight.lookAt(0, 0.6, 0.25); scene.add(windowLight);
if (ROOM === 'G') {
  sun.position.set(-2.4, 1.6, -0.2); sun.intensity = +(Q.get('sunI') || 0.9);
  windowLight.width = 1.2; windowLight.height = 2.0; windowLight.intensity = +(Q.get('winI') || 2.2); windowLight.position.set(-2.5, 0.55, -0.6); windowLight.lookAt(0, 0.2, 0);
}
const hemi = new THREE.HemisphereLight(0xf6ece0, 0xb2a593, +(Q.get('hemiI') || 0.12)); scene.add(hemi);
// 实拍：顶面最亮（约 218）> 正面（183–211）> 侧面（约 135）。顶部加天花板柔光，右前补光减弱，让各面拉开明暗
const ceil = new THREE.RectAreaLight(0xfbfaf8, +(Q.get('topI') || 6.0), 1.2, 1.0); ceil.position.set(0.1, 1.55, 0.35); ceil.lookAt(0.1, 0, 0.3); scene.add(ceil);
const fill = new THREE.RectAreaLight(0xfff8f0, +(Q.get('fillI') || 0.0), 0.9, 0.9); fill.position.set(1.0, 0.7, 1.1); fill.lookAt(0, 0.17, 0); scene.add(fill);

// ---------------- 机位与时间线 ----------------
interface Cam { az: number; el: number; dist: number; ty: number; fov: number; tx?: number }
const ss = (x: number) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const lerpC = (a: Cam, b: Cam, w: number): Cam => ({ az: a.az + (b.az - a.az) * w, el: a.el + (b.el - a.el) * w, dist: a.dist + (b.dist - a.dist) * w, ty: a.ty + (b.ty - a.ty) * w, fov: a.fov + (b.fov - a.fov) * w, tx: (a.tx || 0) + ((b.tx || 0) - (a.tx || 0)) * w });
function camPose(c: Cam): { pos: V3; target: V3; fov: number } {
  const a = (c.az * Math.PI) / 180, e = (c.el * Math.PI) / 180;
  const tx = c.tx || 0;   // 开门镜头整体左移，给向左打开的门留出画面
  return { pos: [tx + Math.sin(a) * Math.cos(e) * c.dist, c.ty + Math.sin(e) * c.dist, Math.cos(a) * Math.cos(e) * c.dist], target: [tx, c.ty, 0], fov: c.fov };
}
// 竖屏 9:16、fov 34 时水平视角约 19°：机身宽 0.30m，距离 1.5m 左右才留得出边
const A: Cam = { az: 34, el: 13, dist: 1.62, ty: 0.18, fov: 34 }, A1: Cam = { az: 16, el: 11, dist: 1.52, ty: 0.18, fov: 34 };
const B1: Cam = { az: 22, el: 12, dist: 1.62, ty: 0.18, fov: 34, tx: -0.07 }, C1: Cam = { az: 14, el: 9, dist: 0.95, ty: 0.175, fov: 34, tx: -0.01 };
// 预览短片：0–4 s 关门环绕（右前 34° → 16°）；4–7.5 s 开门到 100°；7.5–10 s 推近内桶，内桶慢转
function shotAt(t: number): { cam: Cam; door: number; drum: number } {
  if (t < 4.0) return { cam: lerpC(A, A1, ss(t / 4)), door: 0, drum: 0 };
  if (t < 7.5) return { cam: lerpC(A1, B1, ss((t - 4) / 3.5)), door: 100 * ss((t - 4.6) / 2.2), drum: 0 };
  return { cam: lerpC(B1, C1, ss((t - 7.5) / 2.5)), door: 100, drum: ((t - 7.5) / 60) * 20 * 2 * Math.PI };   // 20 转/分
}
// 命名静帧（t = 100 + 序号）
const STILLS: { name: string; cam: Cam; door: number }[] = [
  { name: '右前45度_关门', cam: { az: 40, el: 14, dist: 1.6, ty: 0.18, fov: 34 }, door: 0 },
  { name: '正面_关门', cam: { az: 0, el: 6, dist: 1.5, ty: 0.18, fov: 34 }, door: 0 },
  { name: '右前_开门100度', cam: { az: 24, el: 14, dist: 1.65, ty: 0.18, fov: 34, tx: -0.07 }, door: 100 },
  { name: '左前_侧面', cam: { az: -50, el: 14, dist: 1.6, ty: 0.18, fov: 34 }, door: 0 },
  // A3 里背面拍不到（机器背后 16cm 就是后墙），v1/v2 改拍右侧面；G 木桌场景背后有空间，另加背面机位（序号 106）
  { name: '右侧面', cam: { az: 68, el: 20, dist: 1.3, ty: 0.18, fov: 34 }, door: 0 },   // 房间右墙 x=1.45，机位须在墙内
  { name: '内桶特写_开门', cam: { az: 12, el: 9, dist: 0.9, ty: 0.175, fov: 34, tx: -0.01 }, door: 100 },
  { name: '右后_背面', cam: { az: 150, el: 18, dist: 1.5, ty: 0.18, fov: 34 }, door: 0 },
  { name: '左前_贴近桌面_仿实拍机位', cam: { az: -30, el: 6, dist: 1.25, ty: 0.17, fov: 34 }, door: 0 },
];
ad.stills = STILLS.map((s, i) => ({ t: 100 + i, name: s.name }));

let P: any;
function renderAt(t: number) {
  let cam: Cam, door: number, drum = 0, fade = 0;
  if (t >= 100) { const s = STILLS[Math.round(t - 100)]; if (!s) throw new Error('没有这个静帧 ' + t); cam = s.cam; door = s.door; }
  else { t = Math.min(DURATION - 1e-4, Math.max(0, t)); ({ cam, door, drum } = shotAt(t)); fade = Math.max(1 - t / 0.35, ss((t - 9.5) / 0.5)); }
  const c = camPose(cam);
  camera.position.set(...c.pos); camera.fov = c.fov; camera.aspect = W / H; camera.updateProjectionMatrix(); camera.lookAt(...c.target);
  P.doors.main.set(door); P.drums.main.set(drum);
  (bokeh.uniforms as any).focus.value = camera.position.distanceTo(new THREE.Vector3(...c.target)) - 0.12;   // 对焦到机身正面（目标点前约 12cm）
  grain.uniforms.seed.value = (t * 24.0) % 97.0;
  composer.render();
  fadeEl.style.opacity = fade.toFixed(3);
  renderer.getContext().finish();
  return new Promise((r) => requestAnimationFrame(() => { hud.textContent = PLAY ? `${t.toFixed(2)}s` : ''; r({ t }); }));
}

function productEnv() {   // 同 tech 页：暖灰房间 + 几块柔光板，只给产品材质做反射
  const sc = new THREE.Scene();
  const box = new THREE.Mesh(new THREE.BoxGeometry(6, 4, 6), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.32, 0.30, 0.28), side: THREE.BackSide })); box.position.y = 1.5; sc.add(box);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(6, 6), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.10, 0.095, 0.09) })); floor.rotation.x = -Math.PI / 2; floor.position.y = -0.2; sc.add(floor);
  const panel = (w: number, h: number, I: number, col: number, pos: V3, look: V3) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(col).multiplyScalar(I), side: THREE.DoubleSide })); m.position.set(...pos); m.lookAt(...look); sc.add(m); };
  panel(1.1, 1.7, 5.5, 0xfff4e6, [-1.6, 0.9, 0.3], [0, 0.6, 0.3]);
  panel(1.6, 1.2, 1.4, 0xffffff, [0, 2.2, 0.2], [0, 0, 0.2]);
  panel(0.9, 1.4, 0.7, 0xf2efe8, [1.7, 0.7, 0.6], [0, 0.5, 0.3]);
  panel(2.4, 0.5, 0.9, 0xe9e3d8, [0, 0.4, 2.2], [0, 0.4, 0]);
  return sc;
}

async function main() {
  const D = '/library/products/09kg-single/';
  const map = await fetch(D + 'parts_map.json').then((r) => r.json());
  P = await loadProduct(map.glb.map((u: string) => D + 'model/' + u.split('/').pop()), map, { onProgress: (p: any) => { hud.textContent = `GLB ${p.loaded}/${p.total}`; } });
  // 底脚最低点已在 y=0（parts_map.frame）；水平方向按关门包围盒居中到台面原点（0.7kg 的摆放位置）
  P.doors.main.set(0); P.root.updateMatrixWorld(true);
  const bb = new THREE.Box3().setFromObject(P.root), ctr = bb.getCenter(new THREE.Vector3()), size = bb.getSize(new THREE.Vector3());
  const place = new THREE.Group(); place.add(P.root); P.root.position.set(-ctr.x, -bb.min.y, -ctr.z); scene.add(place);
  if (Math.abs(bb.min.y) > 0.003) console.warn('产品底面不在 y=0：', bb.min.y);
  // 接触阴影：实拍机身底部与台面之间有明显的暗区（底部离台面仅脚高）；实时阴影太淡，机器像悬空。
  // 在机身投影范围下铺一层柔边暗影（圆角矩形高斯渐变），不参与深度写入
  {
    // 柔边按圆角矩形距离场逐像素计算（canvas 的 blur 滤镜在无头渲染里不生效，v2 测试时得到硬边）
    const N = 256, cv = document.createElement('canvas'); cv.width = cv.height = N; const g = cv.getContext('2d')!;
    const img = g.createImageData(N, N), B = 0.6, R = 0.18;
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
      const px = Math.abs((x + 0.5) / N * 2 - 1), py = Math.abs((y + 0.5) / N * 2 - 1);
      const qx = px - B + R, qy = py - B + R, d = Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) + Math.min(Math.max(qx, qy), 0) - R;
      const u = Math.min(1, Math.max(0, (d + 0.12) / 0.42)), a = Math.pow(1 - u * u * (3 - 2 * u), 1.6);   // 机身投影内最暗，向外约 8cm 内渐隐
      const k = (y * N + x) * 4; img.data[k] = img.data[k + 1] = img.data[k + 2] = Math.round(a * 255); img.data[k + 3] = 255;
    }
    g.putImageData(img, 0, 0);
    const tex = new THREE.CanvasTexture(cv);
    const cs = new THREE.Mesh(new THREE.PlaneGeometry(size.x * 1.55, size.z * 1.55), new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: +(Q.get('csO') || 0.55), depthWrite: false, toneMapped: false, color: 0x000000, alphaMap: tex }));
    (cs.material as THREE.MeshBasicMaterial).map = null;
    cs.rotation.x = -Math.PI / 2; cs.position.set(0, 0.0012, 0); cs.renderOrder = -1; place.add(cs);
  }
  const pm = new THREE.PMREMGenerator(renderer); const env = pm.fromScene(productEnv(), 0.015, 0.05, 30).texture;
  scene.environment = env; scene.environmentIntensity = 0.7;   // 房间与道具仍用原柔光环境
  if (ROOM === 'A3') scene.add(await loadKfHang());
  for (let i = 0; ROOM === 'A3' && !room.group.userData.propsSource; i++) { if (i > 600) throw new Error('预览道具 GLB 30 秒内未加载成功，中止'); await new Promise((r) => setTimeout(r, 50)); }
  // v2：产品反射改用真实房间。在机门前方用立方体相机拍一次房间（产品隐藏），产品材质用它做反射，
  // 黑玻璃门上才会映出窗、墙和台面（实拍里门玻璃是清晰的镜面反射，v1 的纯黑平面是“像模型”的主要原因）
  const cubeRT = new THREE.WebGLCubeRenderTarget(512, { type: THREE.HalfFloatType });
  const cubeCam = new THREE.CubeCamera(0.02, 20, cubeRT); cubeCam.position.set(0, 0.2, 0.3); scene.add(cubeCam);
  // 面光灯本身在反射里不可见：拍立方体贴图时临时放上与顶灯、右前补光同位置的发光板，让玻璃和机身映出亮的灯区（实拍门玻璃上沿有明亮的反射弧）
  const box = (w: number, h: number, I: number, pos: V3, look: V3) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(1, 0.99, 0.97).multiplyScalar(I), side: THREE.DoubleSide })); m.position.set(...pos); m.lookAt(...look); return m; };
  // 产品摄影的黑旗 + 条形柔光箱：机位身后是大面浅色墙，直接反射会让黑玻璃泛成一片均匀灰雾（v2 第一次测试）。
  // 反射里放大块黑旗压住，只留顶灯和一条竖向条灯，玻璃保持深黑、带清晰高光条（对应实拍门玻璃的效果）
  const flag = (w: number, h: number, pos: V3, look: V3) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.012, 0.012, 0.013), side: THREE.DoubleSide })); m.position.set(...pos); m.lookAt(...look); return m; };
  const softboxes = [
    flag(4.0, 2.4, [0, 0.9, 2.2], [0, 0.2, 0]),
    box(1.2, 1.0, +(Q.get('sbTop') || 3.0), [0.1, 1.55, 0.35], [0.1, 0, 0.3]),
    // 主机位在右前方，门玻璃反射的是左前方：条灯放左前（与窗同侧），另一条放正前偏右，给正面与右前机位
    box(0.22, 1.2, +(Q.get('sbStrip') || 4.0), [-0.95, 0.6, 1.5], [0, 0.2, 0]),
    box(0.16, 1.0, +(Q.get('sbStrip2') || 2.5), [0.35, 0.65, 1.9], [0, 0.2, 0]),
  ];
  scene.add(...softboxes);
  place.visible = false; cubeCam.update(renderer, scene); place.visible = true;
  scene.remove(...softboxes);
  const roomEnv = pm.fromCubemap(cubeRT.texture).texture;
  const ENV_I = +(Q.get('envI') || 0.7);   // 房间墙面很亮，反射贴图同时给漫反射：强度过高会把背光侧面照平（实拍侧面只有正面的约 0.65）
  for (const m of Object.values(P.materials) as any[]) if (m && (m.isMeshStandardMaterial || m.isMeshPhysicalMaterial)) { m.envMap = roomEnv; m.envMapIntensity = (m.envMapIntensity ?? 1) * ENV_I; m.needsUpdate = true; }
  // 门玻璃：实拍为高光泽黑色穹面，反射清晰
  // G：桌面木色会映满玻璃下半，减弱后仍保持黑色
  Object.assign(P.materials.doorGlass, { envMapIntensity: +(Q.get('glassI') || (ROOM === 'G' ? 0.55 : 1.6)), roughness: 0.02, clearcoat: 1.0, clearcoatRoughness: 0.02 });
  // 吸盘脚：实拍为半透明浅灰硅胶（约 RGB 127/114/103 受暖色台面影响），不是黑色；门封仍是黑色橡胶
  const cup = new THREE.MeshPhysicalMaterial({ name: 'suction_cup_clear_grey', color: new THREE.Color().setRGB(0.42, 0.42, 0.43, THREE.LinearSRGBColorSpace), roughness: 0.3, transmission: 0.35, thickness: 0.004, transparent: true, opacity: 0.92, envMap: roomEnv, envMapIntensity: 0.8, side: THREE.DoubleSide });
  for (const id of [42, 43, 44, 45]) P.parts.get(id)?.traverse((o: any) => { if (o.isMesh) o.material = cup; });
  const nParts = [...P.parts.keys()].length;
  if (nParts !== map.part_count) throw new Error(`零件数 ${nParts} ≠ ${map.part_count}`);
  ad.info = { page: 'drum09', room: ROOM, product: map.product, parts: nParts, dimsM: [size.x, size.y, size.z].map((v) => +v.toFixed(4)), corrections: P.corrections, hidden: map.hidden?.ids, bodyLinear: P.materials.body.color.toArray().map((v: number) => +v.toFixed(3)), props: room.group.userData.propsSource || null };
  ad.renderAt = renderAt; ad.dbg = { P, THREE, camera, scene };
  await renderAt(+(Q.get('t') || 0));
  ad.ready = true;
  if (PLAY) { const t0 = performance.now(), o = +(Q.get('t') || 0); const loop = async () => { await renderAt((o + (performance.now() - t0) / 1000) % DURATION); requestAnimationFrame(loop); }; loop(); }
}
main().catch((e) => { ad.error = String(e?.stack || e); hud.textContent = '出错：' + ad.error; console.error(e); });
