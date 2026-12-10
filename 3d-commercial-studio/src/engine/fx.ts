// 功能动画：烘干热风（送风 / 侧方排湿 / 部分循环）、桶底加热（水体升温、对流）、X 光透视、发热件发光。
// 气流用柔边半透明“气流带”表示（双筒商业片 functions.js style:'ribbon' 同算法），不使用密集粒子/水珠（用户 2026-10-16）。
import * as THREE from 'three';
import type { FrameState } from '../shared/timeline';
import type { Vec3 } from '../shared/types';
import { reviewMaterial, type ProductEngine, type ReviewMode } from './product';

const lerpC = (a: THREE.Color, b: THREE.Color, x: number) => a.clone().lerp(b, x);

interface Ribbon { mesh: THREE.Mesh; mat: THREE.ShaderMaterial; update: (opacity: number, reveal: number, time: number) => void }

function makeRibbon(points: THREE.Vector3[], colors: [number, string][], radius: [number, number][], opts: { repeat?: number; speed?: number; opacity?: number } = {}): Ribbon {
  const curve = new THREE.CatmullRomCurve3(points, false, 'centripetal', 0.5);
  const SEG = 260, RAD = 14;
  const geo = new THREE.TubeGeometry(curve, SEG, 1, RAD, false);
  const L = curve.getLengths(400), tot = L[L.length - 1];
  const uOf = (i: number) => L[Math.round((i / (points.length - 1)) * 400)] / tot;
  const cols = colors.map(([i, hex]) => [uOf(i), new THREE.Color(hex)] as [number, THREE.Color]);
  const rad = radius.map(([i, v]) => [uOf(i), v] as [number, number]);
  const sample = (arr: [number, number][], u: number) => {
    if (u <= arr[0][0]) return arr[0][1];
    for (let i = 0; i < arr.length - 1; i++) if (u <= arr[i + 1][0]) return arr[i][1] + (arr[i + 1][1] - arr[i][1]) * ((u - arr[i][0]) / (arr[i + 1][0] - arr[i][0] || 1));
    return arr[arr.length - 1][1];
  };
  const colorAt = (u: number) => {
    if (u <= cols[0][0]) return cols[0][1];
    for (let i = 0; i < cols.length - 1; i++) if (u <= cols[i + 1][0]) return lerpC(cols[i][1], cols[i + 1][1], (u - cols[i][0]) / (cols[i + 1][0] - cols[i][0] || 1));
    return cols[cols.length - 1][1];
  };
  const pos = geo.attributes.position, col = new Float32Array(pos.count * 3), c0 = new THREE.Vector3(), p = new THREE.Vector3();
  for (let i = 0; i <= SEG; i++) {
    const u = i / SEG; curve.getPointAt(u, c0);
    const r = sample(rad, u), c = colorAt(u);
    for (let j = 0; j <= RAD; j++) {
      const k = i * (RAD + 1) + j;
      p.fromBufferAttribute(pos, k).sub(c0).multiplyScalar(r).add(c0); pos.setXYZ(k, p.x, p.y, p.z);
      col.set([c.r, c.g, c.b], k * 3);
    }
  }
  geo.setAttribute('color', new THREE.BufferAttribute(col, 3)); geo.computeVertexNormals();
  const mat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, depthTest: false, side: THREE.DoubleSide,
    uniforms: { uOpacity: { value: 0 }, uTime: { value: 0 }, uReveal: { value: 0 }, uRepeat: { value: opts.repeat ?? 5 } },
    vertexShader: `attribute vec3 color; varying vec3 vC; varying vec3 vN; varying vec3 vV; varying vec2 vUv;
      void main(){ vC = color; vUv = uv; vec4 mv = modelViewMatrix * vec4(position, 1.0); vN = normalMatrix * normal; vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform float uOpacity, uTime, uReveal, uRepeat; varying vec3 vC; varying vec3 vN; varying vec3 vV; varying vec2 vUv;
      void main(){
        float rim = abs(dot(normalize(vN), normalize(vV)));
        float core = smoothstep(0.05, 0.9, rim);
        float flow = 0.55 + 0.45 * (0.5 + 0.5 * sin((vUv.x * uRepeat - uTime) * 6.2831853));
        float ends = smoothstep(0.0, 0.04, vUv.x) * (1.0 - smoothstep(0.94, 1.0, vUv.x));
        float grow = 1.0 - smoothstep(uReveal - 0.06, uReveal, vUv.x);
        gl_FragColor = vec4(vC * (0.9 + 0.25 * flow), uOpacity * core * flow * ends * grow);
        #include <colorspace_fragment>
      }`,
  });
  const mesh = new THREE.Mesh(geo, mat); mesh.frustumCulled = false; mesh.renderOrder = 8;
  const speed = opts.speed ?? 1.2, base = opts.opacity ?? 0.85;
  return {
    mesh, mat,
    update(opacity, reveal, time) {
      mesh.visible = opacity > 0.002;
      if (!mesh.visible) return;
      mat.uniforms.uOpacity.value = opacity * base;
      mat.uniforms.uTime.value = time * speed;
      mat.uniforms.uReveal.value = Math.min(1.08, reveal * 1.08);
    },
  };
}

export class FxSystem {
  group = new THREE.Group();
  private supply?: Ribbon; private exhaust?: Ribbon; private recirc?: Ribbon;
  private convection: Ribbon[] = [];
  private water?: THREE.Mesh; private waterMat?: THREE.MeshPhysicalMaterial;
  private ghostCache = new Map<string, THREE.Material>();
  private glowCache = new Map<THREE.Material, THREE.MeshPhysicalMaterial | THREE.MeshStandardMaterial>();
  private lidParts: Set<number>; private ghostHide: Set<number>; private hideUnlessFocus: Set<number>;
  private heaterIds: Set<number>; private ptcIds: Set<number>;

  constructor(private eng: ProductEngine) {
    const F = eng.def.fx;
    this.group.name = 'FUNCTION_FX';
    eng.root.add(this.group);
    this.lidParts = new Set(eng.def.rig?.lid.parts || []);
    this.ghostHide = new Set(eng.def.rig?.lid.ghostHide || []);
    this.hideUnlessFocus = new Set(F?.hideUnlessFocus || []);
    this.heaterIds = new Set(F?.heater.parts || []);
    this.ptcIds = new Set(F?.drying.ptc || []);
    if (!F) return;
    const cy = F.basketCenterY;
    const V = (a: Vec3) => new THREE.Vector3(a[0], a[1] + cy, a[2]);
    const D = F.drying;
    // 送风：风机（冷风·蓝）→ PTC（加热·橙红）→ 出风口 → 内桶（暖橙）
    this.supply = makeRibbon(D.supply.map(V), [[0, '#3aa6ff'], [1, '#4fb0ff'], [2, '#ff4a12'], [4, '#ff6a00'], [7, '#ff9a1f'], [D.supply.length - 1, '#ffc58c']],
      [[0, 0.007], [2, 0.006], [5, 0.0065], [8, 0.011], [D.supply.length - 1, 0.012]], { repeat: 6, speed: 1.1 });
    // 侧方排湿：暖湿空气 → 浅灰白
    this.exhaust = makeRibbon(D.exhaust.map(V), [[0, '#ffc58c'], [2, '#f2d9c4'], [D.exhaust.length - 1, '#dfe6ee']],
      [[0, 0.011], [2, 0.009], [D.exhaust.length - 1, 0.014]], { repeat: 3, speed: 0.9, opacity: 0.8 });
    // 部分循环：暖 → 回到风机（半透明，不画风道）
    this.recirc = makeRibbon(D.recirc.map(V), [[0, '#ffc58c'], [D.recirc.length - 1, '#8cc6ff']],
      [[0, 0.009], [D.recirc.length - 1, 0.006]], { repeat: 3, speed: 0.9, opacity: 0.55 });
    for (const r of [this.supply, this.exhaust, this.recirc]) this.group.add(r.mesh);
    // 水体（内桶竖直圆柱）
    const W = F.water;
    this.waterMat = new THREE.MeshPhysicalMaterial({ color: '#2f8fe8', transparent: true, opacity: 0.45, roughness: 0.05, metalness: 0, depthWrite: false, side: THREE.DoubleSide, clearcoat: 1, clearcoatRoughness: 0.05, emissive: '#0b3f7a', emissiveIntensity: 0.35 });
    this.water = new THREE.Mesh(new THREE.CylinderGeometry(W.radius, W.radius, 1, 64, 1, false), this.waterMat);
    this.water.renderOrder = 6; this.water.visible = false;
    this.group.add(this.water);
    // 桶底加热对流：3 条细气流带由加热侧向上（不用气泡）
    const src = F.heater.source;
    const top = W.yBottom + W.height * 0.95;
    for (let k = 0; k < 3; k++) {
      const z = (k - 1) * 0.032, x0 = Math.min(src[0], W.radius * 0.7) - 0.006 * k;
      const pts: Vec3[] = [];
      for (let s = 0; s <= 6; s++) {
        const u = s / 6;
        pts.push([x0 - u * 0.03 + Math.sin(u * Math.PI * 2 + k) * 0.006, W.yBottom + 0.004 + u * (top - W.yBottom), z + Math.cos(u * Math.PI * 1.5 + k) * 0.008]);
      }
      const r = makeRibbon(pts.map(V), [[0, '#ff6a2a'], [3, '#ffa45c'], [6, '#ffe2c4']], [[0, 0.004], [6, 0.0065]], { repeat: 3, speed: 0.7, opacity: 0.7 });
      this.convection.push(r); this.group.add(r.mesh);
    }
  }

  /** 每帧：材质（X 光 / 发光 / 审核 / 隐藏）+ 功能动画 */
  apply(st: FrameState, review: ReviewMode, ghost: { other: number; semi: number } = { other: 0.07, semi: 0.16 }) {
    const eng = this.eng;
    const focus = new Set(st.xray.focus), semi = new Set(st.xray.semi);
    const mix = review === 'normal' ? st.xray.mix : 0;
    const panelMat = eng.def.panel ? (eng.parts.get(eng.def.panel.glassPart)?.userData.panelMat as THREE.MeshPhysicalMaterial | undefined) : undefined;
    for (const m of eng.meshes) {
      const id = m.userData.partId as number;
      let visible = !eng.hidden.has(id);
      if (this.hideUnlessFocus.has(id)) visible &&= mix > 0.5 && focus.has(id);
      if (mix > 0.5 && this.ghostHide.has(id) && !focus.has(id)) visible = false;
      m.visible = visible;
      if (!visible) continue;
      if (review !== 'normal') { m.material = reviewMaterial(review, m, eng); m.castShadow = true; continue; }
      let mat = m.userData.baseMat as THREE.Material;
      const glow = this.heaterIds.has(id) ? st.heaterGlow : this.ptcIds.has(id) ? st.ptcGlow : 0;
      if (glow > 0.001) mat = this.glow(mat, glow, this.heaterIds.has(id) ? '#ff3d0a' : '#ff5a14');
      if (mix > 0.001 && !focus.has(id)) {
        const target = semi.has(id) ? ghost.semi : ghost.other; // 暗场：机身 0.07 / 内桶 0.16；明亮家居场景提高，外壳轮廓不消失
        const a = 1 + (target - 1) * mix;
        mat = this.ghost(mat, semi.has(id) ? 'semi' : 'other', a, mat === panelMat ? panelMat : undefined);
        m.castShadow = false;
      } else m.castShadow = true;
      m.material = mat;
    }
    // 功能动画
    const A = st.air;
    this.supply?.update(A.opacity * A.supply, A.reveal, A.flow);
    this.exhaust?.update(A.opacity * A.exhaust, A.exhaust, A.flow);
    this.recirc?.update(A.opacity * A.recirc, A.recirc, A.flow);
    for (const r of this.convection) r.update(st.convection.opacity, 1, st.convection.flow);
    const F = eng.def.fx;
    if (this.water && F) {
      const w = st.water;
      this.water.visible = w.visible > 0.001 && w.level > 0.001;
      if (this.water.visible) {
        this.waterMat!.opacity = 0.45 * w.visible;
        // 升温：水色略褪饱和、自发光由深蓝转暖橙（避免蓝橙直接混合出紫色）
        this.waterMat!.color.set('#2f8fe8').lerp(new THREE.Color('#9cc3dc'), w.warm * 0.55);
        this.waterMat!.emissive.set('#0b3f7a').lerp(new THREE.Color('#a8461a'), w.warm);
        this.waterMat!.emissiveIntensity = 0.35 + 0.2 * w.warm;
        const h = Math.max(0.002, w.level * F.water.height);
        this.water.scale.set(1, h, 1);
        this.water.position.set(0, F.basketCenterY + F.water.yBottom + h / 2, 0);
      }
    }
  }

  private ghost(base: THREE.Material, cls: string, a: number, panel?: THREE.MeshPhysicalMaterial) {
    const key = base.uuid + cls;
    let g = this.ghostCache.get(key);
    if (!g) { g = base.clone(); g.transparent = true; g.depthWrite = false; this.ghostCache.set(key, g); }
    g.opacity = a * (base.opacity ?? 1);
    if (panel) (g as THREE.MeshPhysicalMaterial).emissiveIntensity = panel.emissiveIntensity * a;
    return g;
  }
  private glow(base: THREE.Material, k: number, color: string) {
    let g = this.glowCache.get(base);
    if (!g) { g = (base as THREE.MeshStandardMaterial).clone(); g.emissive = new THREE.Color(color); this.glowCache.set(base, g); }
    g.emissiveIntensity = k * 2.2;
    return g;
  }
}
