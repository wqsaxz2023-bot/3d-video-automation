// 示意特效（全部是“帧号的纯函数”）：水体、热风流线、加热辉光、预烘焙衣物、DS05 面板脚本。
// 位置全部由真实零件的包围盒量取；只沿产品资料里已知的路径画气流，不画回风管/排湿口/独立风道。
// 这些是后期示意层，出现时画面常驻“结构示意/原理示意”标注（由时间轴字幕负责）。
import * as THREE from 'three';
import { rng } from './timeline.js';

const V = (x, y, z) => new THREE.Vector3(x, y, z);
const ctr = (b) => b.getCenter(new THREE.Vector3());

function glowTexture(size = 256) {
  const c = document.createElement('canvas'); c.width = c.height = size;
  const g = c.getContext('2d'); const gr = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.25, 'rgba(255,255,255,0.55)'); gr.addColorStop(0.6, 'rgba(255,255,255,0.12)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = gr; g.fillRect(0, 0, size, size);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

// 水面细波纹法线（固定种子；随时间只做旋转/平移）
function rippleNormal(size = 256, seed = 7) {
  const r = rng(seed), waves = [];
  for (let i = 0; i < 7; i++) waves.push({ kx: Math.round((r() * 2 - 1) * 5), ky: Math.round((r() * 2 - 1) * 5), ph: r() * 6.283, a: 0.25 + r() * 0.5 });
  const c = document.createElement('canvas'); c.width = c.height = size;
  const g = c.getContext('2d'); const img = g.createImageData(size, size);
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    let dx = 0, dy = 0; const u = x / size * 6.283, v = y / size * 6.283;
    for (const w of waves) { const cs = Math.cos(w.kx * u + w.ky * v + w.ph) * w.a; dx += cs * w.kx; dy += cs * w.ky; }
    const nx = -dx * 0.05, ny = -dy * 0.05, l = Math.hypot(nx, ny, 1), i = (y * size + x) * 4;
    img.data[i] = (nx / l * 0.5 + 0.5) * 255; img.data[i + 1] = (ny / l * 0.5 + 0.5) * 255; img.data[i + 2] = (1 / l * 0.5 + 0.5) * 255; img.data[i + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.NoColorSpace; return t;
}

// 柔边气流带：沿路径的管状几何 + 移动的柔和明暗段（时间来自帧号）
function flowMaterial(color) {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide,
    uniforms: { uColor: { value: new THREE.Color(color) }, uTime: { value: 0 }, uAlpha: { value: 0 }, uBands: { value: 3.0 }, uSpeed: { value: 0.55 }, uPhase: { value: 0 } },
    vertexShader: `
      varying vec2 vUv;
      varying vec3 vN;
      varying vec3 vV;
      void main() {
        vUv = uv;
        vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
        vN = normalMatrix * normal;
        vV = -mvPosition.xyz;
        gl_Position = projectionMatrix * mvPosition;
      }`,
    fragmentShader: `
      uniform vec3 uColor;
      uniform float uTime, uAlpha, uBands, uSpeed, uPhase;
      varying vec2 vUv;
      varying vec3 vN;
      varying vec3 vV;
      void main() {
        float p = fract(vUv.x * uBands - uTime * uSpeed + uPhase);
        float band = smoothstep(0.0, 0.42, p) * smoothstep(1.0, 0.5, p);
        float soft = pow(abs(dot(normalize(vN), normalize(vV))), 1.6);
        float ends = smoothstep(0.0, 0.1, vUv.x) * smoothstep(1.0, 0.72, vUv.x);
        float a = uAlpha * soft * ends * (0.22 + 0.78 * band);
        gl_FragColor = vec4(uColor, clamp(a, 0.0, 1.0));
#include <colorspace_fragment>
      }`,
  });
}

function makeFlows(parent, paths, color, radius) {
  const group = new THREE.Group(); group.name = 'FX_AIRFLOW'; parent.add(group);
  const mats = [];
  paths.forEach((pts, i) => {
    const curve = new THREE.CatmullRomCurve3(pts, false, 'centripetal', 0.5);
    const mat = flowMaterial(color); mat.uniforms.uPhase.value = (i * 0.37) % 1;
    const m = new THREE.Mesh(new THREE.TubeGeometry(curve, 96, radius, 10, false), mat);
    m.renderOrder = 3; m.frustumCulled = false; group.add(m); mats.push(mat);
  });
  group.visible = false;
  return { group, set(alpha, time, warmColor) { group.visible = alpha > 0.002; for (const m of mats) { m.uniforms.uAlpha.value = alpha; m.uniforms.uTime.value = time; if (warmColor) m.uniforms.uColor.value.copy(warmColor); } } };
}

function glowSprite(parent, pos, size, color) {
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTexture(), color, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0, toneMapped: false }));
  s.position.copy(pos); s.scale.set(size, size, 1); s.renderOrder = 4; s.visible = false; parent.add(s);
  return { sprite: s, set(a) { s.visible = a > 0.002; s.material.opacity = a; } };
}

// 段内线性转速的精确积分（秒 → 弧度），与衣物烘焙脚本 tools/bake_briefs.py 的 integrate_rpm 相同
function integrateRpmSec(keys, t) {
  let ang = 0;
  for (let i = 0; i < keys.length - 1; i++) {
    const [t0, r0] = keys[i], [t1, r1] = keys[i + 1];
    if (t <= t0) break;
    const dt = Math.min(t, t1) - t0, slope = (r1 - r0) / Math.max(1e-6, t1 - t0);
    ang += (r0 * dt + 0.5 * slope * dt * dt) / 60 * Math.PI * 2;
    if (t <= t1) return ang;
  }
  return ang;
}
function rpmAtSec(keys, t) {
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 0; i < keys.length - 1; i++) { const [t0, r0] = keys[i], [t1, r1] = keys[i + 1]; if (t <= t1) return r0 + (r1 - r0) * (t - t0) / Math.max(1e-6, t1 - t0); }
  return keys[keys.length - 1][1];
}

// 前开滚筒内的水体：圆柱被水平面裁切 + 水面盖板（宽度 = 弦长）。level = 水面相对桶底的高度（米）。
function drumWater(parent, center, R, z0, z1, env) {
  const plane = new THREE.Plane(V(0, -1, 0), 0);
  const body = new THREE.Mesh(new THREE.CylinderGeometry(R, R, z1 - z0, 72, 1, false), new THREE.MeshPhysicalMaterial({
    color: '#9fd3e6', transparent: true, opacity: 0.34, roughness: 0.12, metalness: 0, envMapIntensity: 0.8, side: THREE.DoubleSide, depthWrite: false, clippingPlanes: [plane],
  }));
  body.rotation.x = Math.PI / 2; body.position.set(center.x, center.y, (z0 + z1) / 2); body.renderOrder = 2;
  const cap = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshPhysicalMaterial({
    color: '#bfe6f2', transparent: true, opacity: 0.5, roughness: 0.06, metalness: 0, envMapIntensity: 1.3, side: THREE.DoubleSide, depthWrite: false, normalMap: rippleNormal(256, 11), normalScale: new THREE.Vector2(0.35, 0.35),
  }));
  cap.renderOrder = 2;
  const pivot = new THREE.Group(); pivot.position.set(center.x, center.y, (z0 + z1) / 2); pivot.add(cap); cap.rotation.x = -Math.PI / 2;
  const g = new THREE.Group(); g.name = 'FX_WATER'; g.add(body, pivot); g.visible = false; parent.add(g);
  const n = V(0, 0, 0), pw = V(0, 0, 0);
  return {
    group: g,
    // h：水深（米）；tilt：水面随转向的倾角（弧度）；time：细波纹漂移
    set(h, tilt, time, displayY) {
      g.visible = h > 0.0008;
      if (!g.visible) return;
      const d = -R + h;                                   // 水面在桶心坐标里的高度
      const chord = 2 * Math.sqrt(Math.max(1e-8, R * R - d * d));
      pivot.rotation.z = tilt;
      cap.position.set(0, d, 0); cap.scale.set(chord, z1 - z0, 1);
      cap.material.normalMap.offset.set(time * 0.035, time * 0.02); cap.material.normalMap.repeat.set(chord / 0.05, (z1 - z0) / 0.05);
      // 世界坐标裁切面：保留水面以下
      n.set(Math.sin(tilt), -Math.cos(tilt), 0);
      pw.set(center.x - Math.sin(tilt) * d, center.y + displayY + Math.cos(tilt) * d, 0);
      plane.setFromNormalAndCoplanarPoint(n, pw);
    },
  };
}

export async function createFx(ctx, key, { groups, boxOf }) {
  const { P, display, stage, map } = ctx;
  const root = P.root;          // 特效挂在产品坐标系内（随展示父组一起落地/抬升）
  const dY = display.position.y; // boxOf 返回世界坐标，换回产品坐标时减去
  const local = (v) => v.clone().setY(v.y - dY);
  const lbox = (ids) => { const b = boxOf(ids); b.min.y -= dY; b.max.y -= dY; return b; };
  const warm = new THREE.Color('#ff9a4d');

  // ------------------------------------------------------------ A
  if (key === 'A') {
    // 盖内 PTC 引线/传感器线在实拍盖内侧不可见（parts_map.hide_unless_focus）→ 基线隐藏；烘干结构镜头里只显示 PTC 加热块
    for (const id of map.hide_unless_focus || []) P.parts.get(id).visible = false;
    const basket = lbox(groups.basket), cap = lbox(groups.basket_cap);
    const Rw = (basket.max.x - basket.min.x) / 2 - 0.006;
    const y0 = basket.min.y + 0.012;
    // 内桶里的水面（从上方透过示意外壳可见）；水量只作示意，不代表真实水位/用水量
    const water = new THREE.Mesh(new THREE.CircleGeometry(Rw, 96), new THREE.MeshPhysicalMaterial({
      color: '#a9d8e8', transparent: true, opacity: 0.56, roughness: 0.05, metalness: 0, envMapIntensity: 1.5, depthWrite: false, side: THREE.DoubleSide,
      normalMap: rippleNormal(256, 5), normalScale: new THREE.Vector2(0.5, 0.5),
    }));
    water.material.normalMap.repeat.set(3, 3); water.material.normalMap.center.set(0.5, 0.5);
    water.rotation.x = -Math.PI / 2; water.renderOrder = 2; water.visible = false; water.name = 'FX_WATER'; root.add(water);
    const column = new THREE.Mesh(new THREE.CylinderGeometry(Rw, Rw, 1, 72, 1, true), new THREE.MeshBasicMaterial({ color: '#7fb9cc', transparent: true, opacity: 0.16, depthWrite: false, side: THREE.DoubleSide }));
    column.renderOrder = 1; column.visible = false; root.add(column);
    // 桶底加热件 g3：自发光暖色 + 小范围辉光
    const heater = lbox(groups.water_heater), hc = ctr(heater);
    const heaterMat = new THREE.MeshStandardMaterial({ color: '#3a3330', roughness: 0.5, metalness: 0.6, emissive: '#ff5a14', emissiveIntensity: 0, side: THREE.DoubleSide });
    const heatGlow = glowSprite(root, hc.clone().setY(heater.max.y - 0.004), 0.2, '#ff7a2a');
    // 盖内烘干：风机 g80 → PTC g82（罩 g84/g85）→ 出风格栅（g84 底面，挡片 g83/g86 处）→ 向下进入内桶
    const fan = ctr(lbox(groups.dry_fan)), housing = lbox(groups.dry_ptc_housing), flaps = lbox(groups.dry_flaps);
    const out = V(0, housing.min.y, (flaps.min.z + flaps.max.z) / 2);
    const paths = [];
    for (const k of [-1, 0, 1]) {
      const x = k * 0.016;
      paths.push([
        V(fan.x + x * 0.6, fan.y, fan.z - 0.012), V(x * 0.8, fan.y, (fan.z + housing.max.z) / 2 - 0.012), V(x, fan.y - 0.002, out.z - 0.012),
        V(x * 1.1, out.y - 0.006, out.z + 0.004), V(x * 1.9, out.y - 0.05, out.z + 0.002 + Math.abs(k) * 0.004), V(x * 2.8, basket.max.y - 0.07, out.z * 0.7), V(x * 3.4, basket.min.y + 0.05, out.z * 0.35),
      ]);
    }
    const flows = makeFlows(root, paths, '#ffb070', 0.0105);
    const ptcMat = new THREE.MeshStandardMaterial({ color: '#5a4a40', roughness: 0.45, metalness: 0.7, emissive: '#ff5a14', emissiveIntensity: 0, side: THREE.DoubleSide });
    const fanMat = new THREE.MeshStandardMaterial({ color: '#2b2e33', roughness: 0.42, metalness: 0.25, side: THREE.DoubleSide });
    const ptcGlow = glowSprite(root, V(0, fan.y, (housing.min.z + housing.max.z) / 2 + 0.006), 0.13, '#ff7a2a');
    // 背面真实接口的标注锚点（世界坐标）：进水阀 g27、电源线卡 g23/g24、排水软管 g32
    const rearZ = lbox(groups.body).min.z;
    const inlet = lbox(groups.inlet_valve), cord = lbox(groups.rear_cord), drain = lbox([32]);
    const A3 = (b, y) => V((b.min.x + b.max.x) / 2, (y ?? (b.min.y + b.max.y) / 2) + dY, rearZ + 0.004);
    const anchors = { inlet: A3(inlet, inlet.min.y + 0.03), power: A3(cord), drain: A3(drain) };
    const meshesOf = (ids) => ids.flatMap((id) => ctx.E.meshesById?.get(id) || []);
    let cache = null;
    return {
      anchors, info: { basketInnerR_mm: +(Rw * 1000).toFixed(1), heaterCenter_mm: hc.toArray().map((v) => +(v * 1000).toFixed(1)), dryOutlet_mm: out.toArray().map((v) => +(v * 1000).toFixed(1)) },
      bakedDrumAngle: () => 0, panelState: () => ({ on: false }),
      apply(S) {
        cache ||= { heater: meshesOf(groups.water_heater), ptc: meshesOf(groups.dry_ptc), fan: meshesOf(groups.dry_fan) };
        const c = S.ch, t = S.time;
        const w = c.water;
        water.visible = column.visible = w > 0.002;
        if (water.visible) {
          const y = y0 + w * (basket.max.y - 0.03 - y0) * 0.62;
          water.position.set(0, y, 0); water.material.normalMap.rotation = (S.ang.basket || 0) * 0.42; water.material.normalMap.offset.set(t * 0.01, 0);
          column.position.set(0, (y0 + y) / 2, 0); column.scale.set(1, Math.max(0.001, y - y0), 1);
        }
        if (c.heatGlow > 0.002) for (const m of cache.heater) { m.material = heaterMat; }
        heaterMat.emissiveIntensity = c.heatGlow * 2.6; heatGlow.set(c.heatGlow * 0.55);
        const structure = S.view === 'dryLid';
        if (structure) { for (const m of cache.fan) m.material = fanMat; for (const m of cache.ptc) m.material = ptcMat; }
        ptcMat.emissiveIntensity = 0; ptcGlow.set(structure ? c.airflow * 0.5 : 0); // PTC 网格含引线，整件不做自发光；暖色只用加热块处的小范围辉光
        flows.set(c.airflow * 0.85, t);
      },
    };
  }

  // ------------------------------------------------------------ B
  if (key === 'B') {
    const drumSpec = map.drums.main, C0 = V(...drumSpec.center);
    const wall = lbox(groups.drum_wall);
    const R = (wall.max.x - wall.min.x) / 2 - 0.0025;
    const water = drumWater(root, C0, R, wall.min.z + 0.015, wall.max.z - 0.012);
    // 预烘焙衣物（Blender 布料模拟，内桶碰撞体按下面这条转速曲线转动；这里按片段帧号回放并线性插值）
    const RPM = [[0, 0], [15.2, 0], [15.5, 46], [16.35, 46], [16.65, 0], [16.8, 0], [17.1, -46], [18.09, -46], [18.1, 0], [18.25, 0], [19.4, 160], [21.19, 160], [21.2, 0]];
    const CLIP_T0 = 14.6;
    const meshInfo = await fetch('assets/garments/mesh.json').then((r) => { if (!r.ok) throw new Error('衣物网格读取失败'); return r.json(); });
    const clipMeta = await fetch('assets/garments/S05S06.json').then((r) => r.json());
    const buf = new Float32Array(await fetch('assets/garments/S05S06.bin').then((r) => { if (!r.ok) throw new Error('衣物模拟数据读取失败'); return r.arrayBuffer(); }));
    const NV = meshInfo.verts, STRIDE = NV * 3, NF = clipMeta.frames;
    if (buf.length !== NF * STRIDE) throw new Error('衣物模拟数据长度与元数据不符');
    const index = [], geo = new THREE.BufferGeometry();
    for (const [k, g] of meshInfo.groups.entries()) { geo.addGroup(index.length, g.index.length, k); index.push(...g.index); }
    geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(STRIDE), 3)); geo.setIndex(index);
    // 只平滑开口边（裤口/腰口）的折角，与原工程 garments.js 相同
    const edgeCount = new Map();
    for (let i = 0; i < index.length; i += 3) for (const [u, v] of [[index[i], index[i + 1]], [index[i + 1], index[i + 2]], [index[i + 2], index[i]]]) { const k2 = u < v ? u * NV + v : v * NV + u; edgeCount.set(k2, (edgeCount.get(k2) || 0) + 1); }
    const nbr = new Map();
    for (const [k2, n] of edgeCount) { if (n !== 1) continue; const u = Math.floor(k2 / NV), v = k2 % NV; (nbr.get(u) || nbr.set(u, []).get(u)).push(v); (nbr.get(v) || nbr.set(v, []).get(v)).push(u); }
    const ring = [...nbr].filter(([, n]) => n.length === 2).map(([v, n]) => [v, n[0], n[1]]);
    const tmp = new Float32Array(ring.length * 3);
    const knit = (hex, band) => new THREE.MeshPhysicalMaterial({ color: new THREE.Color(hex).multiplyScalar(band ? 0.86 : 1), roughness: 0.92, metalness: 0, sheen: 1, sheenRoughness: 0.35, sheenColor: new THREE.Color(hex).lerp(new THREE.Color('#ffffff'), 0.5), specularIntensity: 0.25, side: THREE.DoubleSide });
    const cloth = new THREE.Mesh(geo, [knit('#e9c9c6', false), knit('#e9c9c6', true)]);
    cloth.name = 'FX_GARMENTS'; cloth.frustumCulled = false; cloth.receiveShadow = true; cloth.castShadow = false; cloth.position.copy(C0); cloth.visible = false; root.add(cloth);
    let clothKey = -1;
    const setCloth = (cf) => {
      const f = Math.min(NF - 1, Math.max(0, cf)), q = Math.round(f * 1000) / 1000;
      if (q === clothKey) return; clothKey = q;
      const i0 = Math.floor(q), i1 = Math.min(NF - 1, i0 + 1), x = q - i0, pos = geo.attributes.position.array;
      const a = buf.subarray(i0 * STRIDE, (i0 + 1) * STRIDE), b = buf.subarray(i1 * STRIDE, (i1 + 1) * STRIDE);
      for (let i = 0; i < STRIDE; i++) pos[i] = a[i] + (b[i] - a[i]) * x;
      for (let it = 0; it < 3; it++) {
        ring.forEach(([v, p, n], i) => { for (let c = 0; c < 3; c++) tmp[i * 3 + c] = 0.5 * pos[v * 3 + c] + 0.25 * (pos[p * 3 + c] + pos[n * 3 + c]); });
        ring.forEach(([v], i) => { pos[v * 3] = tmp[i * 3]; pos[v * 3 + 1] = tmp[i * 3 + 1]; pos[v * 3 + 2] = tmp[i * 3 + 2]; });
      }
      geo.attributes.position.needsUpdate = true; geo.computeVertexNormals(); geo.computeBoundingSphere();
    };
    // 顶部烘干：风机 g6 → PTC g30（位置为推定，原配置注明）→ 弯头风道 g28 → 法兰 g31 → 外桶顶部前方进风口 → 门内侧 → 内桶
    const fan = ctr(lbox(groups.fan)), ptc = ctr(lbox(groups.ptc_block)), elbow = lbox(groups.ptc_elbow), flange = lbox(groups.inlet_flange);
    const rimZ = wall.max.z, paths = [];
    for (const k of [-1, 0, 1]) {
      const x = k * 0.017;
      paths.push([
        V(fan.x * 0.5 + x * 0.5, fan.y, fan.z + 0.012), V(ptc.x * 0.5 + x, ptc.y, ptc.z - 0.006), V(x, elbow.max.y - 0.012, elbow.max.z - 0.03), V(x, flange.max.y - 0.004, flange.max.z - 0.014),
        V(x * 1.1, wall.max.y + 0.006, rimZ + 0.002), V(x * 1.5, C0.y + R * 0.72, rimZ + 0.014), V(x * 2.1, C0.y + R * 0.3, rimZ - 0.02), V(x * 2.8, C0.y - R * 0.15, rimZ - 0.075), V(x * 3.0, C0.y - R * 0.45, rimZ - 0.115),
      ]);
    }
    const flows = makeFlows(root, paths, '#ee7f30', 0.0105);
    const ptcMat = new THREE.MeshStandardMaterial({ color: '#6a5446', roughness: 0.45, metalness: 0.6, emissive: '#ff5a14', emissiveIntensity: 0, side: THREE.DoubleSide });
    const modMat = new THREE.MeshStandardMaterial({ color: '#3a3d42', roughness: 0.46, metalness: 0.2, side: THREE.DoubleSide });
    const ptcGlow = glowSprite(root, ptc.clone(), 0.12, '#ff7a2a');
    const meshesOf = (ids) => ids.flatMap((id) => ctx.E.meshesById?.get(id) || []);
    let cache = null;
    // DS05 面板脚本（依据 DS05_程序摘要 2026-11-04）：长按电源开机 → 按“程序”键逐个切换；数码管 标准 0:32 / 快洗 0:26 / 加热 0:35。
    // 不演示“调节”，不出现 ℃。长按时长与提示动画只是示意。t ≥ 100 表示“洗涤运行中”的面板状态。
    const panelScript = (t) => {
      if (t >= 100) return { on: true, level: 1, digits: '032', colon: true, selected: 'standard', lit: ['washing', 'lock'] };
      if (t < 0.5) return { on: false };
      if (t < 1.7) return { on: false, press: +Math.min(1, (t - 0.5) / 0.2).toFixed(2), hold: +((t - 0.5) / 1.2).toFixed(2) };
      const st = { on: true, level: +Math.min(1, (t - 1.7) / 0.45).toFixed(3), colon: true, lit: [], digits: '032', selected: 'standard' };
      if (t >= 2.75) { st.digits = '026'; st.selected = 'quick'; }
      if (t >= 3.7) { st.digits = '035'; st.selected = 'heat'; }
      for (const t0 of [2.75, 3.7]) if (t >= t0 && t < t0 + 0.6) st.ripple = { key: 'program', phase: +((t - t0) / 0.6).toFixed(2) };
      return st;
    };
    return {
      anchors: {}, info: { drumInnerR_mm: +(R * 1000).toFixed(1), clothClip: 'S05S06', clothFrames: NF, clothVerts: NV },
      bakedDrumAngle: (cf) => integrateRpmSec(RPM, CLIP_T0 + cf / 30),
      panelState: (_fn, t) => panelScript(t),
      apply(S) {
        cache ||= { ptc: meshesOf(groups.ptc_block), mod: meshesOf([...groups.fan, ...groups.ptc_cover, ...groups.ptc_elbow, ...groups.ptc_plate, ...groups.inlet_flange]) };
        const c = S.ch, cf = c.clothFrame;
        cloth.visible = cf >= 0;
        if (cloth.visible) setCloth(cf);
        const rpm = cf >= 0 ? rpmAtSec(RPM, CLIP_T0 + cf / 30) : c.drumRpm;
        water.set(c.water * 0.07, THREE.MathUtils.clamp(rpm / 46, -1, 1) * 0.11, S.time, dY);
        const dry = S.view === 'dry';
        if (dry) { for (const m of cache.mod) m.material = modMat; for (const m of cache.ptc) m.material = ptcMat; }
        ptcMat.emissiveIntensity = dry ? c.airflow * 1.8 : 0; ptcGlow.set(dry ? c.airflow * 0.35 : 0);
        flows.set(c.airflow * 0.9, S.time);
      },
    };
  }

  // ------------------------------------------------------------ C
  const waters = {}, spots = {};
  for (const k of ['upper', 'lower']) {
    const C0 = V(...map.drums[k].center), wall = lbox(groups[`drum_wall_${k}`]);
    const R = (wall.max.x - wall.min.x) / 2 - 0.0025;
    if (k === 'upper') waters[k] = drumWater(root, C0, R, wall.min.z + 0.015, wall.max.z - 0.012);
    // 局部柔光：只打亮正在展示的那只筒（无阴影的聚光，强度来自时间轴）
    const sp = new THREE.SpotLight('#ffffff', 0, 2.2, 0.125, 0.9, 1.2); // 窄光束：只落在筒口，不在墙上打出光斑
    sp.position.set(0.12, C0.y + 0.16, 1.05); sp.target.position.set(0, C0.y, 0.12);
    root.add(sp, sp.target); spots[k] = sp;
  }
  return {
    anchors: {}, info: {}, bakedDrumAngle: () => 0, panelState: () => ({ on: false }),
    apply(S) {
      const c = S.ch;
      waters.upper.set(c.waterUpper * 0.06, THREE.MathUtils.clamp(c.drumUpperRpm / 46, -1, 1) * 0.11, S.time, dY);
      spots.upper.intensity = c.focusUpper * 5; spots.lower.intensity = c.focusLower * 5;
    },
  };
}
