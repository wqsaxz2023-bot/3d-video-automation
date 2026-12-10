// 产品英雄关键帧（路径追踪静帧）：同一套产品装配（07kg-xihong OBJ + partmap + 铰链/转轴 + 面板）与 A 写实版 v3 房间布局，
// 用 three-gpu-pathtracer（MIT）做全局光照、柔和窗光、真实反射与景深。window.__hero.done 后由 hero_render.mjs 截图。
// 布光：Poly Haven CC0 HDRI 天光透过纱帘窗进入 + 窗口大面积矩形面光（柔和主光，不用平行光直晒，避免硬边窗影）。
import * as THREE from 'three';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { WebGLPathTracer, PhysicalCamera, DenoiseMaterial } from 'three-gpu-pathtracer';
import { FullScreenQuad } from 'three/addons/postprocessing/Pass.js';
import { loadProductEngine } from '../../src/engine/product';
import { buildRoom } from '../../src/engine/scenes';
import { loadKfHang } from './kfhang';
import { PANEL_OPTS } from '../../src/engine/panel07';
PANEL_OPTS.fontsProvided = true;   // 面板字体名注册为 Noto Sans SC（见 main()），不请求兰亭黑
import type { ProductDef } from '../../src/shared/types';

const Q = new URLSearchParams(location.search);
const W = +(Q.get('w') || 540), H = +(Q.get('h') || 960);
const SPP = +(Q.get('spp') || 256);
const SHOT = Q.get('shot') || 'hero';
const hero: any = ((window as any).__hero = { done: false, error: null, samples: 0 });
const hud = document.getElementById('hud')!;
const stage = document.getElementById('stage')!;
stage.style.width = W + 'px'; stage.style.height = H + 'px';

const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(1); renderer.setSize(W, H);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.AgXToneMapping;   // 路径追踪的高光滚降更自然；整体亮度用曝光控制
renderer.toneMappingExposure = +(Q.get('exp') || 1.0);
stage.appendChild(renderer.domElement);
renderer.domElement.addEventListener('webglcontextlost', () => { hero.contextLost = (hero.contextLost || 0) + 1; });
renderer.domElement.addEventListener('webglcontextrestored', () => { hero.contextRestored = (hero.contextRestored || 0) + 1; });

const scene = new THREE.Scene();

// 机位（9:16 竖构图）。hero：窗侧低位 3/4，产品居中偏下，上方留墙面与层板；景深落在机身正面
const SHOTS: Record<string, { pos: [number, number, number]; target: [number, number, number]; fov: number; focus: number; fStop: number }> = {
  hero: { pos: [-0.56, 0.26, 0.86], target: [-0.02, 0.2, 0.0], fov: 40, focus: 1.0, fStop: 2.8 },
  wide: { pos: [0.45, 0.55, 1.9], target: [-0.18, 0.3, -0.05], fov: 44, focus: 1.95, fStop: 5.6 },
  // 右侧机位：窗在画面左侧（纱帘透光），产品侧逆光；右前景编织篮虚化，背景层板与毛巾
  h1: { pos: [0.75, 0.40, 1.0], target: [-0.22, 0.24, -0.05], fov: 40, focus: 1.26, fStop: 2.8 },
  h1b: { pos: [0.86, 0.44, 1.22], target: [-0.10, 0.22, -0.06], fov: 40, focus: 1.47, fStop: 2.8 },
  h1c: { pos: [0.78, 0.34, 1.30], target: [-0.08, 0.20, -0.06], fov: 38, focus: 1.55, fStop: 2.5 },
  // v2：挂起内裤（墙面横杆 + 夹式衣架，x≈-0.33、高 0.48–0.60m）与机器同框；内裤在画面左上，机器居中偏右
  k1: { pos: [0.78, 0.47, 1.26], target: [-0.17, 0.31, -0.08], fov: 42, focus: 1.5, fStop: 3.5 },
  k2: { pos: [0.62, 0.40, 1.20], target: [-0.16, 0.30, -0.08], fov: 44, focus: 1.38, fStop: 3.2 },
  k3: { pos: [0.40, 0.36, 1.12], target: [-0.14, 0.30, -0.10], fov: 46, focus: 1.22, fStop: 3.2 },
  // 内裤正面朝向镜头、约占画宽三分之一；机器在右下，焦点在机身
  k4: { pos: [-0.16, 0.47, 0.80], target: [-0.10, 0.35, -0.12], fov: 40, focus: 0.83, fStop: 4.0 },
  k5: { pos: [-0.05, 0.44, 0.86], target: [-0.12, 0.34, -0.12], fov: 40, focus: 0.88, fStop: 4.0 },
  k6: { pos: [0.10, 0.42, 0.95], target: [-0.13, 0.33, -0.12], fov: 38, focus: 0.96, fStop: 4.0 },
  k7: { pos: [-0.08, 0.50, 1.08], target: [-0.12, 0.30, -0.10], fov: 42, focus: 1.1, fStop: 4.0 },
  k8: { pos: [0.08, 0.48, 1.12], target: [-0.13, 0.29, -0.10], fov: 42, focus: 1.14, fStop: 4.0 },
  // v2 选定：挂起内裤（左上，约占画宽四分之一）+ 机器（右下，四周留边）+ 左侧毛巾；焦点在机身
  k9: { pos: [0.12, 0.49, 1.20], target: [-0.09, 0.29, -0.10], fov: 42, focus: 1.2, fStop: 4.0 },
  // v6 静帧（机位抬高约 20–27° 俯角：盖面掠射角变大，菲涅耳反射降到约 6%，黑玻璃保持深黑并保留淡反射）
  est6: { pos: [0.45, 0.95, 1.65], target: [-0.20, 0.32, -0.10], fov: 44, focus: 1.85, fStop: 5.6 },   // 开场：洗护角全景 + 挂衣 + 机器
  hero6: { pos: [0.30, 0.80, 1.12], target: [-0.10, 0.31, -0.08], fov: 42, focus: 1.3, fStop: 4.0 },   // 产品英雄：3/4 俯视，挂衣完整在左上
  end6: { pos: [-0.55, 0.85, 1.55], target: [-0.05, 0.30, -0.10], fov: 44, focus: 1.7, fStop: 5.6 },   // 片尾：窗侧全景（午后光）
  // v8 静帧：机位再抬到约 32–36° 俯角——盖面入射角约 55–58°，玻璃反射率降到约 6% 以下，盖面映出的墙面变暗，黑玻璃不再发灰
  // （低清实测盖面中心亮度：est7 48、hero7 41、end7 31，v6 的 hero6 为 73、远端约 122）；不改盖面材质
  est7: { pos: [0.37, 1.36, 1.489], target: [-0.22, 0.30, -0.10], fov: 46, focus: 2.0, fStop: 5.6 },
  hero7: { pos: [0.235, 1.134, 0.936], target: [-0.11, 0.34, -0.10], fov: 44, focus: 1.32, fStop: 4.0 },
  end7: { pos: [-0.517, 1.30, 1.441], target: [-0.05, 0.32, -0.10], fov: 44, focus: 1.85, fStop: 5.6 },
  h2: { pos: [0.62, 0.26, 0.95], target: [-0.15, 0.20, -0.03], fov: 38, focus: 1.12, fStop: 2.4 },
  // 窗侧 3/4：顺光面完整，背景高柜与编织篮
  h3: { pos: [-0.70, 0.36, 1.0], target: [-0.05, 0.22, -0.05], fov: 42, focus: 1.2, fStop: 3.2 },
};
// ?cam=px,py,pz,tx,ty,tz,fov,focus,fStop：试机位用（不改已定机位）
const CAMQ = Q.get('cam')?.split(',').map(Number);
const S = CAMQ ? { pos: [CAMQ[0], CAMQ[1], CAMQ[2]] as [number, number, number], target: [CAMQ[3], CAMQ[4], CAMQ[5]] as [number, number, number], fov: CAMQ[6], focus: CAMQ[7], fStop: CAMQ[8] } : (SHOTS[SHOT] || SHOTS.hero);
const camera = new PhysicalCamera(S.fov, W / H, 0.01, 30);
camera.position.set(...S.pos); camera.lookAt(...S.target);
camera.focusDistance = S.focus; camera.fStop = S.fStop; camera.apertureBlades = 7;


async function main() {
  // 房间：A 写实版 v3 布局。墙面改为双面（路径追踪下单面墙会从背面漏进环境光）；移除窗洞里的发光平面，窗外改由 HDRI 提供
  const room = buildRoom('A3');
  // 道具 GLB 异步加载：等到明确成功（propsSource 被设置）才继续；30 s 内没有成功按失败处理并中止，不在道具缺失时冻结场景
  for (let i = 0; !room.group.userData.propsSource; i++) { if (i > 600) throw new Error('预览道具 GLB 30 秒内未加载成功，中止（不冻结不完整的场景）'); await new Promise((r) => setTimeout(r, 50)); }
  const drop: THREE.Object3D[] = [];
  room.group.traverse((o: any) => {
    if (!o.isMesh) return;
    if (o.material?.isMeshBasicMaterial) { drop.push(o); return; }
    for (const m of [].concat(o.material)) (m as THREE.Material).side = THREE.DoubleSide;
  });
  for (const o of drop) o.parent?.remove(o);
  scene.add(room.group);

  // 纱帘：窗洞内侧半透明米白竖褶，柔化窗光、遮住窗外（私密感）
  {
    const z0 = -0.16, z1 = 0.66, y0 = 0.2, y1 = 1.46;
    const geo = new THREE.PlaneGeometry(z1 - z0, y1 - y0, 160, 6), pa = geo.attributes.position as THREE.BufferAttribute;
    for (let i = 0; i < pa.count; i++) { const x = pa.getX(i); pa.setZ(i, 0.018 * Math.sin((2 * Math.PI * (x + 0.41)) / 0.075) + 0.008 * Math.sin((2 * Math.PI * x) / 0.21)); }
    geo.computeVertexNormals();
    const voile = new THREE.Mesh(geo, new THREE.MeshPhysicalMaterial({ color: '#f4f1ea', roughness: 0.9, transmission: 0.6, thickness: 0.001, transparent: true, opacity: 0.85, side: THREE.DoubleSide }));
    voile.rotation.y = Math.PI / 2; voile.position.set(-1.16, (y0 + y1) / 2, (z0 + z1) / 2);
    room.group.add(voile);
  }

  // 环境：Poly Haven CC0 HDRI（library/assets/SOURCES.json 登记）
  const hdr = await new HDRLoader().loadAsync('/library/assets/polyhaven/hotel_rooftop_balcony/hotel_rooftop_balcony_2k.hdr');
  hdr.mapping = THREE.EquirectangularReflectionMapping;
  scene.environment = hdr; scene.background = hdr;
  scene.environmentIntensity = +(Q.get('env') || 1.0); scene.environmentRotation.y = 1.2; scene.backgroundRotation.y = 1.2;

  // 窗口面光源（柔和主光，色温约 5500K）+ 镜头侧极弱的反光板（只提一点暗部）
  // ?light=afternoon：午后（窗光偏暖、天光方向转动），用于片尾静帧
  const AFT = Q.get('light') === 'afternoon';
  if (AFT) { scene.environmentRotation.y = 2.1; scene.backgroundRotation.y = 2.1; }
  const win = new THREE.RectAreaLight(AFT ? 0xffdcb8 : 0xfff4e6, +(Q.get('key') || 9), 0.8, 1.2);
  win.position.set(-1.14, 0.82, 0.25); win.lookAt(0, 0.55, 0.25); scene.add(win);
  const bounce = new THREE.RectAreaLight(0xfff8f0, +(Q.get('fill') || 0.8), 0.6, 0.6);
  bounce.position.set(0.6, 0.35, 1.3); bounce.lookAt(0, 0.2, 0); scene.add(bounce);

  // 产品：同一份装配。面板关闭（不出现紫光），上盖合着
  // 面板丝印字体：与正片页相同，把 panel07 写死的字体名注册为 Noto Sans SC（OFL）。英雄帧面板为关机且去掉丝印贴图，正常不显示文字
  const NOTO = "url('/library/fonts/noto_sans_sc/NotoSansSC-wght.ttf') format('truetype')";
  for (const [name, w] of [['LTH-Demi', '600'], ['LTH-Heavy', '900']] as const) document.fonts.add(await new FontFace(name, NOTO, { weight: w }).load());
  const def: ProductDef = await fetch('/library/products/07kg-xihong/product.json').then((r) => r.json());
  const eng = await loadProductEngine(def, (p) => { hud.textContent = `${p.stage} ${p.loaded}/${p.total}`; });
  scene.add(eng.turntable);
  eng.panel?.set('lid', { on: false });
  // 产品零件几何保留了 OBJ 的 usemtl 分组，但每个零件只用一个材质；路径追踪器按分组的材质号取材质会取空（渲染成黑色），
  // 这里对单材质零件清掉分组（只影响本页）
  eng.root.traverse((o: any) => { if (o.isMesh && !Array.isArray(o.material) && o.geometry.groups.length) o.geometry.clearGroups(); });
  // 诊断：统计产品几何里的 NaN；?diag=grey 时把产品材质换成纯灰标准材质
  let nan = 0, verts = 0; const attrs = new Set<string>();
  eng.root.traverse((o: any) => { if (!o.isMesh) return; verts += o.geometry.attributes.position.count; Object.keys(o.geometry.attributes).forEach((k) => attrs.add(k)); for (const k of ['position', 'normal']) { const a = o.geometry.attributes[k]?.array; if (a) for (let i = 0; i < a.length; i++) if (!Number.isFinite(a[i])) nan++; } });
  hero.diag = { nan, verts, attrs: [...attrs] };
  if (Q.get('diag') === 'nocoat') eng.root.traverse((o: any) => { if (o.isMesh) for (const m of [].concat(o.material)) { (m as any).clearcoat = 0; } });
  if (Q.get('diag') === 'std') eng.root.traverse((o: any) => { if (o.isMesh && !Array.isArray(o.material)) { const m = o.material; o.material = new THREE.MeshStandardMaterial({ color: m.color, metalness: m.metalness, roughness: m.roughness, map: m.map, emissive: m.emissive, emissiveMap: m.emissiveMap, normalMap: m.normalMap }); } });
  if (Q.get('diag') === 'list') { const L: any = {}; eng.root.traverse((o: any) => { if (o.isMesh) { const m = o.material; L[m.name || m.type] = { type: m.type, side: m.side, transparent: m.transparent, opacity: m.opacity, metal: m.metalness, rough: m.roughness, coat: m.clearcoat, ior: m.ior, spec: m.specularIntensity, trans: m.transmission, sheen: m.sheen, vc: m.vertexColors, emI: m.emissiveIntensity, aoMap: !!m.aoMap, normalMap: !!m.normalMap, map: !!m.map, envMapI: m.envMapIntensity }; } }); hero.diag.mats = L; }
  if (Q.get('diag') === 'grey') { const g = new THREE.MeshStandardMaterial({ color: '#888', roughness: 0.5 }); eng.root.traverse((o: any) => { if (o.isMesh) o.material = g; }); }
  // three-gpu-pathtracer 0.0.24 在本场景下遇到带清漆（clearcoat>0）的物理材质会渲染成黑色（2026-11-03 排查：换标准材质或去清漆即正常），
  // 所以本页把产品材质的清漆全部关掉，用粗糙度/高光强度表达漆面与玻璃的光泽
  eng.root.traverse((o: any) => { if (o.isMesh) for (const m of [].concat(o.material) as any[]) if (m.clearcoat) m.clearcoat = 0; });
  const M = eng.materials as any;
  // 机身统一石墨灰 #6b6d71（缎面金属漆）；黑玻璃上盖与亮黑盖沿收紧粗糙度
  Object.assign(M.bodyGraphite, { metalness: 0.45, roughness: 0.3 });
  Object.assign(M.lidEdge, { roughness: 0.12 });
  const panelMat = eng.parts.get(def.panel!.glassPart)?.userData.panelMat; if (panelMat) Object.assign(panelMat, { roughness: 0.04, clearcoat: 0 });

  // 上盖黑玻璃：对照实拍（产品资料库 01_闭盖实拍.jpg）为深黑镜面玻璃、反射锐利。关机状态不显示丝印，这里去掉丝印贴图，
  // 用近黑底色 + 极低粗糙度（材质角色 lidGlass 的定稿色 #050506）
  if (panelMat) Object.assign(panelMat, { map: null, color: new THREE.Color('#050506'), roughness: 0.015, metalness: 0, ior: 1.52, specularIntensity: 1, emissiveIntensity: 0 });
  if (panelMat) panelMat.needsUpdate = true;

  // 挂起内裤 + 衣架 + 横杆：build/kf_one/kf_full.blend 已固化的现成物体（adweb/tools/export_kf_hang.py 只读导出），原位、原大小
  if (Q.get('hang') !== '0') { const kf = await loadKfHang({ only: Q.get('kf') }); hero.kfHang = kf.userData.objects; scene.add(kf); }

  { const sets: Record<string, number> = {}; scene.traverse((o: any) => { if (o.isMesh && o.visible) { const k = Object.keys(o.geometry.attributes).sort().join(',') + (o.geometry.index ? '|idx' : '|noidx'); sets[k] = (sets[k] || 0) + 1; } }); hero.attrSets = sets; }
  // —— 冻结场景前的断言：three-gpu-pathtracer 0.0.24 的 StaticGeometryGenerator 按 mesh.uuid 排序合并几何，每个网格只设一个材质号，
  // 而 getMaterials 会把材质数组展开——任何多材质网格都会让排在它后面的网格材质错位（uuid 每次启动不同，所以错位对象随机）。
  // 这里要求每个可见网格只有单一材质、分组为空或只有一个覆盖整个网格的分组，否则直接报错，不渲染
  scene.updateMatrixWorld(true);
  const bad: string[] = [], mapping: [string, string][] = [];
  let clearedGroups = 0;
  const meshes: THREE.Mesh[] = [];
  scene.traverseVisible((o: any) => { if (o.isMesh) meshes.push(o); });
  for (const m of meshes) {
    if (Array.isArray(m.material)) { bad.push(`${m.name || m.uuid}: 材质数组(${m.material.length})`); continue; }
    // 单材质网格上的几何分组（例如 BoxGeometry 自带 6 组）没有意义，清掉；多材质数组上面已拦截
    if (m.geometry.groups.length) { m.geometry.clearGroups(); clearedGroups++; }
    const mt = m.material as THREE.Material;
    if (!(mt as any).isMeshStandardMaterial) bad.push(`${m.name || m.uuid}: 不支持的材质类型 ${mt.type}`);
  }
  if (bad.length) throw new Error('场景不满足路径追踪前提：\n' + bad.slice(0, 20).join('\n'));
  // 记录按 uuid 排序后的网格 → 材质映射（与生成器顺序一致），供多次启动之间按名称比对
  for (const m of [...meshes].sort((a, b) => (a.uuid < b.uuid ? -1 : a.uuid > b.uuid ? 1 : 0))) mapping.push([m.name || '(未命名)', (m.material as THREE.Material).name || (m.material as THREE.Material).type]);
  hero.meshCount = meshes.length; hero.clearedGroups = clearedGroups;
  hero.mapping = mapping;
  hero.mappingByName = Object.fromEntries([...new Set(mapping.map(([n]) => n))].sort().map((n) => [n, [...new Set(mapping.filter(([k]) => k === n).map(([, v]) => v))].join('|')]));

  const pt = new WebGLPathTracer(renderer);
  pt.bounces = 6; pt.filterGlossyFactor = +(Q.get('glossy') || 0.2); pt.tiles.set(2, 2); pt.minSamples = 1; pt.renderDelay = 0; pt.fadeDuration = 0;
  const ts0 = performance.now();
  pt.setScene(scene, camera);
  hero.setSceneMs = Math.round(performance.now() - ts0);
  // 浏览器内降噪（three-gpu-pathtracer 自带 DenoiseMaterial，GLSL 边缘保持平滑），在同一页面完成，由 Playwright 截图；
  // 截图脚本先截原始累积结果，再调用 denoise() 截降噪版。参数：sigma 空间半径，kSigma 系数，threshold 边缘阈值
  const dnQuad = new FullScreenQuad(new DenoiseMaterial());
  hero.denoise = (sigma = 5, kSigma = 1, threshold = 0.03) => {
    const m = dnQuad.material as any;
    m.map = pt.target.texture; m.sigma = sigma; m.kSigma = kSigma; m.threshold = threshold;
    renderer.setRenderTarget(null); dnQuad.render(renderer); renderer.getContext().finish();
    return { sigma, kSigma, threshold };
  };
  // 逐帧接口（多机位 / 多帧稳定性与耗时测试）：renderShot(机位名, 采样数, 上盖角度) → 换机位；上盖角度变化 = 几何变化，需重新 setScene
  let lidNow = 0;
  hero.renderShot = async (name: string | { pos: [number, number, number]; target: [number, number, number]; fov: number; focus: number; fStop: number }, spp: number, lid = 0) => {
    const V = typeof name === 'string' ? SHOTS[name] : name; if (!V) throw new Error('无此机位 ' + name);   // 也可直接传机位参数（序列 / 闪烁测试）
    camera.fov = V.fov; camera.updateProjectionMatrix();
    camera.position.set(...V.pos); camera.lookAt(...V.target); camera.focusDistance = V.focus; camera.fStop = V.fStop; camera.updateMatrixWorld();
    const tA = performance.now();
    if (lid !== lidNow) { eng.lid?.set(lid); lidNow = lid; scene.updateMatrixWorld(true); pt.setScene(scene, camera); } else pt.setCamera(camera);
    const tB = performance.now();
    pt.reset();
    const samplesAfterReset = pt.samples;   // 核实采样确实从 0 重新开始
    // 每次采样后都让出主线程（与单帧截图循环相同）。旧循环（每 8 次采样才让出）测试中出现过整帧黑/白且耗时异常短，
    // 原因未确定（推测 GPU 长时间占用或上下文问题）；改后 3 次启动 × 5 帧未复现。异常由测试脚本按画面统计检测
    while (pt.samples < spp) { pt.renderSample(); await new Promise((r) => requestAnimationFrame(r)); if (renderer.getContext().isContextLost()) break; }
    renderer.getContext().finish();
    // 画面统计（读回画布）：平均亮度、标准差、近黑/近白像素比例，供异常帧检测
    const c2 = document.createElement('canvas'); c2.width = 160; c2.height = Math.round(160 * H / W); const g2 = c2.getContext('2d')!;
    g2.drawImage(renderer.domElement, 0, 0, c2.width, c2.height); const px = g2.getImageData(0, 0, c2.width, c2.height).data;
    let sum = 0, sum2 = 0, dark = 0, bright = 0; const n = px.length / 4;
    for (let i = 0; i < px.length; i += 4) { const y = 0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2]; sum += y; sum2 += y * y; if (y < 8) dark++; if (y > 247) bright++; }
    const mean = sum / n, std = Math.sqrt(Math.max(0, sum2 / n - mean * mean));
    let hash = 0; for (let i = 0; i < px.length; i += 37) hash = (hash * 31 + px[i]) >>> 0;
    return { setupMs: Math.round(tB - tA), sampleMs: Math.round(performance.now() - tB), samplesAfterReset, spp: Math.floor(pt.samples), contextLost: renderer.getContext().isContextLost(),
      lostEvents: hero.contextLost || 0, restoredEvents: hero.contextRestored || 0, stats: { mean: +mean.toFixed(1), std: +std.toFixed(1), darkFrac: +(dark / n).toFixed(3), brightFrac: +(bright / n).toFixed(3), hash } };
  };
  const t0 = performance.now();
  if (Q.get('manual') === '1') { hero.done = true; hero.ready = true; hud.textContent = ''; return; }
  const loop = () => {
    pt.renderSample();
    hero.samples = pt.samples;
    hud.textContent = Q.get('hud') === '0' ? '' : `${Math.floor(pt.samples)} / ${SPP} spp  ${((performance.now() - t0) / 1000).toFixed(0)} s`;
    if (pt.samples >= SPP) {
      // 盖面中心（上盖顶面约 y=0.338）在画面上的像素位置，供测量盖面亮度
      const p = new THREE.Vector3(0, 0.338, -0.01).project(camera); hero.lidPx = [Math.round((p.x * 0.5 + 0.5) * W), Math.round((0.5 - p.y * 0.5) * H)];
      hero.done = true; hero.seconds = (performance.now() - t0) / 1000; hud.textContent = ''; return;
    }
    requestAnimationFrame(loop);
  };
  loop();
}
main().catch((e) => { hero.error = String(e?.stack || e); hud.textContent = '出错：' + hero.error; console.error(e); });
