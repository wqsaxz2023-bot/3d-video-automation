// 0.7kg 波轮洗衣机 · 电商图 3D 图层渲染（Three.js r180，本地运行，不调用生成式模型/云服务）
// window.STILL.render(spec) → 按 spec 设置机位/开盖/面板/X 光/特效，分块（setViewOffset）渲染任意分辨率，返回 PNG dataURL。
// 产品几何全部来自新版 OBJ（tools/export_segmented.py → GLB），材质角色见 config/parts_map.json。
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { SMAAPass } from 'three/addons/postprocessing/SMAAPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { loadProduct } from './product.js';
import { createPanels } from './panel07.js';
import { createWorlds } from './worlds.js';
import { createStillFX } from './stillfx.js';

const D2R = THREE.MathUtils.degToRad;
const renderer = new THREE.WebGLRenderer({ antialias: false, alpha: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(1);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.NeutralToneMapping;
renderer.toneMappingExposure = 1.1;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.VSMShadowMap;
renderer.setClearColor(0x000000, 0);
document.getElementById('holder').appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(28, 1, 0.01, 200);

// ---------- 程序化环境贴图（软箱棚 / 暖色 / 冷色 / 暗棚），供金属、玻璃、不锈钢反射 ----------
const ENV_PRESETS = {
  studio: { room: 0x8c8a86, floor: 0x4a4846, boxes: [[5, 2.2, [0, 6.5, 0.5], 7.5], [1.2, 4, [-5.5, 2.5, 2.5], 5.0], [1.2, 4, [5.5, 2.0, -1.5], 3.2], [4, 2.5, [0.5, 2.0, 6.5], 1.8], [3, 0.8, [-2, 1.2, -6], 4.0]] },
  bright: { room: 0xa9adb3, floor: 0x5d5f63, boxes: [[6, 3, [0, 6.5, 0.5], 8.0], [1.6, 5, [-5.5, 2.5, 2.5], 6.5], [1.6, 5, [5.5, 2.5, 1.0], 5.5], [5, 3, [0.5, 2.0, 6.5], 2.6], [4, 1.0, [-2, 1.2, -6], 4.5]] },
  cool: { room: 0x6f8196, floor: 0x37414d, tint: 0xd8e6ff, boxes: [[6, 2.6, [0, 6.5, 0.5], 7.0], [1.4, 4.5, [-5.5, 2.5, 2.5], 5.5], [1.4, 4.5, [5.5, 2.2, -1.0], 4.2], [5, 2.5, [0.5, 2.0, 6.5], 2.0], [4, 1.0, [-2, 1.2, -6], 4.0]] },
  warm: { room: 0x9a6a46, floor: 0x5a3a24, tint: 0xffd2a8, boxes: [[6, 2.6, [0, 6.5, 0.5], 7.0], [1.4, 4.5, [-5.5, 2.5, 2.5], 5.0], [1.4, 4.5, [5.5, 2.2, -1.0], 4.0], [5, 2.5, [0.5, 2.0, 6.5], 2.2], [4, 1.0, [-2, 1.2, -6], 3.5]] },
  dark: { room: 0x1a1b1e, floor: 0x0c0c0d, boxes: [[4, 1.2, [0, 6.5, 0.5], 6.0], [0.8, 4.5, [-5.5, 2.5, 2.5], 7.0], [0.8, 4.5, [5.5, 2.2, -1.0], 5.0], [3, 0.6, [-2, 1.2, -6], 5.0]] },
};
const envCache = new Map();
function environment(name) {
  if (envCache.has(name)) return envCache.get(name);
  const E = ENV_PRESETS[name] || ENV_PRESETS.studio;
  const s = new THREE.Scene();
  const room = new THREE.Mesh(new THREE.BoxGeometry(14, 8, 14), new THREE.MeshBasicMaterial({ color: E.room, side: THREE.BackSide }));
  room.position.y = 3.5; s.add(room);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), new THREE.MeshBasicMaterial({ color: E.floor }));
  floor.rotation.x = -Math.PI / 2; floor.position.y = -0.45; s.add(floor);
  const tint = new THREE.Color(E.tint ?? 0xffffff);
  for (const [w, h, p, k] of E.boxes) {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: tint.clone().multiplyScalar(k), side: THREE.DoubleSide }));
    m.position.set(...p); m.lookAt(0, 0.5, 0); s.add(m);
  }
  const pm = new THREE.PMREMGenerator(renderer);
  const tex = pm.fromScene(s, 0.035).texture;
  pm.dispose();
  envCache.set(name, tex);
  return tex;
}

// ---------- 灯光（预设 + spec 覆盖） ----------
const key = new THREE.DirectionalLight(0xfff6ec, 2.4);
key.castShadow = true;
key.shadow.mapSize.set(4096, 4096);
Object.assign(key.shadow.camera, { left: -1.1, right: 1.1, top: 1.1, bottom: -1.1, near: 0.3, far: 10 });
key.shadow.bias = -0.0004; key.shadow.normalBias = 0.002; key.shadow.radius = 12; key.shadow.blurSamples = 24;
const rim = new THREE.DirectionalLight(0xeef3ff, 0.9);
const fill = new THREE.DirectionalLight(0xffffff, 0.0);
const hemi = new THREE.HemisphereLight(0xffffff, 0xd9d2c7, 0.35);
scene.add(key, key.target, rim, fill, hemi);
const pointGroup = new THREE.Group(); scene.add(pointGroup);

// 阴影接收面（透明背景时只输出阴影 alpha）+ 柔和接触阴影
const catcher = new THREE.Mesh(new THREE.PlaneGeometry(6, 6), new THREE.ShadowMaterial({ color: 0x000000, opacity: 0.3 }));
catcher.rotation.x = -Math.PI / 2; catcher.receiveShadow = true; catcher.renderOrder = -2;
scene.add(catcher);
const contact = (() => {
  const c = document.createElement('canvas'); c.width = c.height = 256;
  const g = c.getContext('2d'); const gr = g.createRadialGradient(128, 128, 10, 128, 128, 128);
  gr.addColorStop(0, 'rgba(0,0,0,0.9)'); gr.addColorStop(0.5, 'rgba(0,0,0,0.45)'); gr.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 256, 256);
  const m = new THREE.Mesh(new THREE.PlaneGeometry(0.5, 0.5), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthWrite: false, toneMapped: false, opacity: 0.5 }));
  m.rotation.x = -Math.PI / 2; m.position.y = 0.0006; m.renderOrder = -1; scene.add(m); return m;
})();

// ---------- 后期 ----------
const rt = new THREE.WebGLRenderTarget(16, 16, { type: THREE.HalfFloatType, samples: 4 });
const composer = new EffectComposer(renderer, rt);
const renderPass = new RenderPass(scene, camera);
renderPass.clearAlpha = 0;
composer.addPass(renderPass);
const gtao = new GTAOPass(scene, camera, 16, 16);
gtao.updateGtaoMaterial({ radius: 0.03, distanceExponent: 1.4, thickness: 1.0, scale: 1.0, samples: 16, distanceFallOff: 1, screenSpaceRadius: false });
gtao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, rings: 2, samples: 16 });
gtao.blendIntensity = 0.8;
// AO 只看不透明实体：透明玻璃/水/蒸汽/流线不写入法线深度（否则蒸汽、X 光内部被压暗）
gtao._overrideVisibility = function () {
  const cache = this._visibilityCache;
  this.scene.traverse((o) => {
    if (!o.visible) return;
    const m = o.material;
    if (o.isPoints || o.isLine || o.isSprite || o.isLine2 || (m && !Array.isArray(m) && m.transparent && !m.depthWrite) || o.userData.noAO) { o.visible = false; cache.push(o); }
  });
};
composer.addPass(gtao);
const bloom = new UnrealBloomPass(new THREE.Vector2(16, 16), 0.0, 0.4, 0.9);
bloom.enabled = false;
composer.addPass(bloom);
// 输出：透明背景下先反预乘再做色调映射与 sRGB，再预乘回去（否则半透明边缘、蒸汽、玻璃的颜色会发灰发黑）
const outPass = new OutputPass();
outPass.material.fragmentShader = outPass.material.fragmentShader
  .replace('gl_FragColor = texture2D( tDiffuse, vUv );', 'vec4 srcPM = texture2D( tDiffuse, vUv ); float aPM = clamp(srcPM.a, 0.0, 1.0); gl_FragColor = vec4( aPM > 1e-5 ? srcPM.rgb / aPM : vec3(0.0), 1.0 );')
  .replace(/}\s*$/, '  gl_FragColor = vec4( gl_FragColor.rgb * aPM, aPM );\n}');
composer.addPass(outPass);
const smaa = new SMAAPass(16, 16);
composer.addPass(smaa);
let curSize = 0;
function setTileSize(T) {
  if (T === curSize) return;
  renderer.setSize(T, T, false); composer.setSize(T, T); curSize = T;
}

// ---------- 加载产品 ----------
const map = await fetch('config/parts_map.json').then((r) => r.json());
const P = await loadProduct(map.glb, map, {});
const PANEL = await createPanels(P, { ...P.variant.panel, envMap: environment('studio') });
const turntable = new THREE.Group(); turntable.add(P.root); scene.add(turntable);
const WORLDS = createWorlds(scene, renderer);
const FX = createStillFX(P, scene, environment);
for (const m of P.meshes) m.userData.baseMat = m.material;
P.setDoorGhost(1);

const v3 = (a) => new THREE.Vector3(...a);
function orbitPos(o) {
  const t = v3(o.target || [0, 0.17, 0]);
  const az = D2R(o.az ?? 30), el = D2R(o.el ?? 20), d = o.dist ?? 1.0;
  return t.clone().add(new THREE.Vector3(Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el)).multiplyScalar(d));
}

function applySpec(s) {
  // 环境/曝光
  const envName = s.env || 'studio';
  scene.environment = environment(envName);
  scene.environmentIntensity = s.envIntensity ?? 0.95;
  for (const [k, I] of Object.entries(map.steel_env_intensity || {})) if (P.materials[k]) { P.materials[k].envMap = scene.environment; P.materials[k].envMapIntensity = I * (s.steelEnv ?? 1); }
  PANEL.panels.lid; // 面板材质的环境贴图跟随场景
  P.parts.get(map.panel.glass_part).traverse((m) => { if (m.isMesh && m.userData.panelMat) { m.userData.panelMat.envMap = scene.environment; m.userData.panelMat.envMapIntensity = s.panelEnv ?? 0.3; } });
  renderer.toneMappingExposure = s.exposure ?? 1.1;
  // 灯光
  const L = s.lights || {};
  const setDir = (l, d, def) => { const o = { ...def, ...(d || {}) }; l.position.set(...o.pos); l.intensity = o.int; l.color.set(o.color); if (l.target) l.target.position.set(...(o.target || [0, 0.15, 0])); };
  setDir(key, L.key, { pos: [-0.9, 3.0, 1.5], int: 2.4, color: '#fff6ec' });
  setDir(rim, L.rim, { pos: [1.6, 1.4, -1.8], int: 0.9, color: '#eef3ff' });
  setDir(fill, L.fill, { pos: [1.5, 0.8, 2.0], int: 0.0, color: '#ffffff' });
  key.castShadow = (s.shadow?.opacity ?? 0.3) > 0 || !!s.world;
  key.shadow.radius = s.shadow?.radius ?? 12;
  hemi.intensity = L.hemi?.int ?? 0.35; hemi.color.set(L.hemi?.sky || '#ffffff'); hemi.groundColor.set(L.hemi?.ground || '#d9d2c7');
  pointGroup.clear();
  for (const p of L.points || []) {
    const pl = new THREE.PointLight(p.color || '#ffffff', p.int ?? 1, p.distance ?? 0.5, p.decay ?? 2);
    pl.position.set(...p.pos); pointGroup.add(pl);
  }
  catcher.material.opacity = s.shadow?.opacity ?? 0.3;
  catcher.visible = !s.world && (s.shadow?.opacity ?? 0.3) > 0;
  contact.material.opacity = s.shadow?.contact ?? 0.5;
  contact.visible = (s.shadow?.contact ?? 0.5) > 0;
  contact.scale.setScalar(s.shadow?.contactScale ?? 1);
  // 产品姿态
  turntable.rotation.y = D2R(s.yaw || 0);
  P.doors.lid.set(s.lid || 0);
  P.drums.basket.set(s.basket || 0);
  P.setDoorGhost(1);
  for (const m of P.meshes) { m.material = m.userData.panelMat || m.userData.baseMat; m.visible = true; m.castShadow = true; }
  for (const id of map.hide_unless_focus || []) P.parts.get(id)?.traverse((m) => { if (m.isMesh) m.visible = false; });
  // 面板
  PANEL.set('lid', s.panel || { on: false }, 1);
  P.parts.get(map.panel.glass_part).traverse((m) => { if (m.isMesh && m.userData.panelMat) m.userData.panelMat.emissiveIntensity *= (s.panelBoost ?? 1); });
  // 世界（湖面圆台等实景背景）
  WORLDS.set(s.world || null);
  // 背景
  if (s.background && !s.world) { renderer.setClearColor(new THREE.Color(s.background), 1); renderPass.clearAlpha = 1; }
  else if (!s.world) { renderer.setClearColor(0x000000, 0); renderPass.clearAlpha = 0; }
  // X 光 / 发光 / 特效
  FX.apply(s);
  for (const id of s.hide || []) P.parts.get(id)?.traverse((m) => { if (m.isMesh) m.visible = false; });
  for (const id of s.show || []) P.parts.get(id)?.traverse((m) => { if (m.isMesh) m.visible = true; });
  // 后期
  gtao.enabled = s.ao !== false;
  gtao.blendIntensity = s.aoIntensity ?? 0.8;
  bloom.enabled = !!s.bloom;
  if (s.bloom) { bloom.strength = s.bloom.strength ?? 0.6; bloom.radius = s.bloom.radius ?? 0.5; bloom.threshold = s.bloom.threshold ?? 0.85; }
  // 相机
  const c = s.camera || {};
  camera.position.copy(c.orbit ? orbitPos(c.orbit) : v3(c.pos || [0.6, 0.45, 1.2]));
  camera.up.set(0, 1, 0);
  camera.lookAt(v3(c.orbit?.target || c.target || [0, 0.17, 0]));
  camera.fov = c.fov || 28;
  camera.near = c.near || 0.02; camera.far = c.far || 200;
  scene.updateMatrixWorld(true);
}

async function frame() { await new Promise((r) => requestAnimationFrame(() => r())); }

// 分块渲染：虚拟画幅 W·ss × H·ss，tile + pad 重叠（屏幕空间 AO/SMAA 不出现接缝），裁中间区域缩小贴入输出画布
async function renderTiles(s) {
  const [W, H] = s.size;
  const ss = s.ss || 1, tile = s.tile || 1536, pad = s.pad ?? 96;
  const FW = Math.round(W * ss), FH = Math.round(H * ss), T = tile + 2 * pad;
  setTileSize(T);
  camera.aspect = FW / FH;
  const [sx, sy] = s.camera?.shift || [0, 0];
  const out = document.createElement('canvas'); out.width = W; out.height = H;
  const ctx = out.getContext('2d'); ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
  const mb = s.motionBlur;
  const tileCanvas = document.createElement('canvas'); tileCanvas.width = tileCanvas.height = T;
  const tctx = tileCanvas.getContext('2d');
  for (let y0 = 0; y0 < FH; y0 += tile) {
    for (let x0 = 0; x0 < FW; x0 += tile) {
      camera.setViewOffset(FW, FH, x0 - pad - sx * FW, y0 - pad - sy * FH, T, T);
      camera.updateProjectionMatrix();
      let src = renderer.domElement;
      if (mb) { // 运动模糊：内桶在角度区间内采样多帧取平均（不透明背景）
        tctx.clearRect(0, 0, T, T);
        for (let i = 0; i < mb.samples; i++) {
          P.drums.basket.set(mb.from + (mb.to - mb.from) * (i + 0.5) / mb.samples);
          scene.updateMatrixWorld(true);
          composer.render();
          tctx.globalAlpha = 1 / (i + 1); tctx.drawImage(renderer.domElement, 0, 0);
        }
        tctx.globalAlpha = 1; src = tileCanvas;
      } else composer.render();
      const w = Math.min(tile, FW - x0), h = Math.min(tile, FH - y0);
      ctx.drawImage(src, pad, pad, w, h, x0 / ss, y0 / ss, w / ss, h / ss);
      await frame();
    }
  }
  camera.clearViewOffset();
  return out;
}

// 屏幕投影：产品坐标点 → 输出像素（供版式页放置标注线）
function project(pts, s) {
  const [W, H] = s.size; const [sx, sy] = s.camera?.shift || [0, 0];
  camera.aspect = W / H; camera.clearViewOffset(); camera.updateProjectionMatrix();
  return pts.map((p) => {
    let w;
    if (typeof p === 'object' && !Array.isArray(p)) { // {part: id, at: [fx, fy, fz]}：零件世界包围盒内的相对位置（含开盖转动）
      const b = new THREE.Box3().setFromObject(P.parts.get(p.part)); const a = p.at || [0.5, 0.5, 0.5];
      w = new THREE.Vector3(b.min.x + (b.max.x - b.min.x) * a[0], b.min.y + (b.max.y - b.min.y) * a[1], b.min.z + (b.max.z - b.min.z) * a[2]);
    } else w = P.root.localToWorld(v3(p));
    const v = w.project(camera);
    return [(v.x * 0.5 + 0.5 + sx) * W, (-v.y * 0.5 + 0.5 + sy) * H];
  });
}

window.STILL = {
  map, P, scene, camera, renderer,
  async render(spec) {
    const t0 = performance.now();
    applySpec(spec);
    const c = await renderTiles(spec);
    const proj = spec.project ? project(spec.project, spec) : null;
    const url = c.toDataURL('image/png');
    return { url, ms: Math.round(performance.now() - t0), proj, tris: renderer.info.render.triangles };
  },
  project(pts, spec) { applySpec(spec); return project(pts, spec); },
  partBoxes(ids) {
    P.root.updateMatrixWorld(true);
    const inv = new THREE.Matrix4().copy(P.root.matrixWorld).invert();
    return ids.map((id) => { const b = new THREE.Box3().setFromObject(P.parts.get(id)); b.applyMatrix4(inv); return { id, min: b.min.toArray().map((v) => +v.toFixed(4)), max: b.max.toArray().map((v) => +v.toFixed(4)) }; });
  },
};
window.STILL_READY = true;
