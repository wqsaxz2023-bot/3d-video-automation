// 衣物：直接使用 0.7kg Blender 广告工程已有的 CLOTHES 网格（白/粉内裤 + 浅蓝/浅灰袜子）及其已烘焙布料缓存
// （adweb/tools/export_clothes.py 只读导出，见 library/garments/07kg_pilot_clothes/PROVENANCE.md）。
// 不重新建模、不重新解算：桶内镜头逐帧读取缓存顶点；台面镜头用同一网格的静止形态，只做刚体摆放（放平 + 平移 + 绕竖轴转）。
import * as THREE from 'three';
import { clipAngle, FPS_CACHE, type ClipId, type ClothMode } from './timeline';

const DIR = '/library/garments/07kg_pilot_clothes/';
interface MeshJson { verts: number; tris: number[]; triMat: number[]; vertGarment: number[]; materials: { name: string; linear: [number, number, number]; roughness: number }[]; rest: number[] }

// 针织纹理（细密纬编线圈）法线贴图，程序绘制；只影响表面细节
function knitNormal() {
  const N = 256, c = document.createElement('canvas'); c.width = c.height = N;
  const g = c.getContext('2d')!, img = g.createImageData(N, N);
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    const u = (x / N) * 16 * Math.PI * 2, v = (y / N) * 24 * Math.PI * 2;
    const h1 = Math.sin(u + 0.6 * Math.sin(v)) * 0.5 + 0.5;                 // 竖向线圈列（V 形摆动）
    const dx = Math.cos(u + 0.6 * Math.sin(v)) * 0.55, dy = Math.cos(u + 0.6 * Math.sin(v)) * 0.6 * Math.cos(v) * 0.33 + Math.sin(v) * 0.08 * h1;
    const l = Math.hypot(dx, dy, 1), i = (y * N + x) * 4;
    img.data[i] = (-dx / l * 0.5 + 0.5) * 255; img.data[i + 1] = (-dy / l * 0.5 + 0.5) * 255; img.data[i + 2] = (1 / l * 0.5 + 0.5) * 255; img.data[i + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.NoColorSpace; t.anisotropy = 8; return t;
}

// 台面摆放（产品坐标，台面 y=0；产品 319×319mm 居中于原点，台面前沿 z=0.30）。order：下层先放，上层叠在下层最高点之上
type Place = { g: number; x: number; z: number; yaw: number; flip?: boolean };
// 台面只放两条内裤：静止形态本身是平铺的两层布（离线核验 24×15cm、厚 1.4cm，flat_layout.json）；
// 袜子静止形态是未解算的 L 形圆管（约 7.5cm 粗），不能当平铺衣物，只在入桶缓存里出现。
const LAYOUTS: Record<'before' | 'after', Place[]> = {
  // 洗前：随手放在机器左前方，两条略错开叠放
  before: [{ g: 0, x: -0.31, z: 0.12, yaw: 0.42 }, { g: 1, x: -0.27, z: 0.16, yaw: -0.18 }],
  // 洗后：同一批两条内裤整齐叠放在机器左侧
  after: [{ g: 0, x: -0.32, z: 0.08, yaw: 0.0 }, { g: 1, x: -0.32, z: 0.085, yaw: 0.05 }],
};

export class Garments {
  group = new THREE.Group();
  private clipMesh!: THREE.Mesh;
  private display: Record<'before' | 'after', THREE.Group> = { before: new THREE.Group(), after: new THREE.Group() };
  clips = new Map<ClipId, { frames: number; data: Float32Array }>();
  private nV = 0;
  private pos!: Float32Array;
  private lastKey = '';
  // 高质量片段（源工程成片渲染链：布料 → 边界平滑 → 细分 1 级 → 加厚 0.7mm）：
  // pilot = 旧缓存第 24–140 帧（export_clothes_hq.py）；drop = 按真实桶口重新解算的投放小样（sim_drop_v2.py，第 1–72 帧，可选）
  private hq = new Map<ClipId, { mesh: THREE.Mesh; pos: Float32Array; data: Float32Array; frames: number; f0: number; nV: number }>();
  info: Record<string, unknown> = {};

  async load() {
    const [mj, flat, pd, pw, w250] = await Promise.all([
      fetch(DIR + 'mesh.json').then((r) => r.json()) as Promise<MeshJson>,
      fetch(DIR + 'flat_layout.json').then((r) => r.json()) as Promise<{ R: number[][]; c: number[]; yMin: number }[]>,
      ...['pilot_drop', 'pilot_wash40', 'wash250'].map((c) => Promise.all([fetch(DIR + c + '.json').then((r) => r.json()), fetch(DIR + c + '.bin').then((r) => r.arrayBuffer())])),
    ]) as [MeshJson, { R: number[][]; c: number[]; yMin: number }[], [any, ArrayBuffer], [any, ArrayBuffer], [any, ArrayBuffer]];
    const nV = (this.nV = mj.verts);
    // pilot = 落桶段（帧 1–140）+ 慢速洗涤段（帧 141–300），同一次解算，拼成一个连续片段
    const a = new Float32Array(pd[1]), b = new Float32Array(pw[1]), pil = new Float32Array(a.length + b.length); pil.set(a); pil.set(b, a.length);
    this.clips.set('pilot', { frames: pd[0].frames + pw[0].frames, data: pil });
    this.clips.set('wash250', { frames: w250[0].frames, data: new Float32Array(w250[1]) });
    clipAngle.pilot = [...pd[0].basketAngle, ...pw[0].basketAngle];
    clipAngle.wash250 = w250[0].basketAngle;
    const loadHQ = async (stem: string) => {
      const r = await fetch(stem + '.json'); if (!r.ok || !(r.headers.get('content-type') || '').includes('json')) return null;
      return Promise.all([r.json(), fetch(stem + '.bin').then((x) => x.arrayBuffer()), fetch(stem + '_mesh.json').then((x) => x.json())]);
    };
    const dropName = new URLSearchParams(location.search).get('drop') || 'drop_v2';   // ?drop=<目录名>：选用哪一份重新解算的缓存
    const hqSrc = { pilot: await loadHQ(DIR + 'pilot_hq'), drop: await loadHQ(`${DIR}${dropName}/${dropName}_hq`) } as Record<ClipId, any>;
    this.info = { verts: nV, pilotFrames: pd[0].frames + pw[0].frames, wash250Frames: w250[0].frames, source: [pd[0].sourceSha256, w250[0].sourceSha256],
      hq: Object.fromEntries(Object.entries(hqSrc).filter(([, v]) => v).map(([k, v]) => [k, { verts: v[0].verts, frames: v[0].frames, frameRange: v[0].frameRange, chain: v[0].chain, source: v[0].source }])) };

    // 材质：沿用原工程各件颜色（Blender 线性值），针织面料 = 高粗糙度 + 绒面光泽
    const nmap = knitNormal();
    const mats = mj.materials.map((m, k) => {
      const col = new THREE.Color().setRGB(...m.linear, THREE.LinearSRGBColorSpace);
      return new THREE.MeshPhysicalMaterial({
        name: m.name, color: col, roughness: k % 2 ? 0.7 : 0.86, sheen: 0.7, sheenRoughness: 0.55, sheenColor: col.clone().lerp(new THREE.Color(1, 1, 1), 0.35),
        normalMap: nmap, normalScale: new THREE.Vector2(0.28, 0.28), side: THREE.DoubleSide, envMapIntensity: 0.6,
      });
    });

    // UV：每件衣物按静止形态主平面投影（flat_layout 的 X/Z 轴，米 / 1.1cm 一格），所有帧共用
    const rest = new Float32Array(mj.rest);
    const garmentIdx: number[][] = [[], [], [], []];
    mj.vertGarment.forEach((g, i) => garmentIdx[g].push(i));
    const uv = new Float32Array(nV * 2);
    garmentIdx.forEach((ids, g) => {
      const { R, c } = flat[g];
      for (const i of ids) {
        const d = [rest[i * 3] - c[0], rest[i * 3 + 1] - c[1], rest[i * 3 + 2] - c[2]];
        uv[i * 2] = (R[0][0] * d[0] + R[0][1] * d[1] + R[0][2] * d[2]) / 0.011; uv[i * 2 + 1] = (R[2][0] * d[0] + R[2][1] * d[1] + R[2][2] * d[2]) / 0.011;
      }
    });

    // 三角面按材质分组
    const order = mj.triMat.map((m, i) => [m, i]).sort((p, q) => p[0] - q[0] || p[1] - q[1]);
    const index = new Uint32Array(order.length * 3);
    const groups: { start: number; count: number; mat: number }[] = [];
    order.forEach(([m, ti], k) => {
      index.set(mj.tris.slice(ti * 3, ti * 3 + 3), k * 3);
      const g = groups[groups.length - 1];
      if (!g || g.mat !== m) groups.push({ start: k * 3, count: 3, mat: m }); else g.count += 3;
    });
    const mkGeo = (positions: Float32Array) => {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
      geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
      geo.setIndex(new THREE.BufferAttribute(index, 1));
      for (const g of groups) geo.addGroup(g.start, g.count, g.mat);
      geo.computeVertexNormals(); geo.computeBoundingSphere();
      return geo;
    };
    this.pos = new Float32Array(nV * 3);
    this.clipMesh = new THREE.Mesh(mkGeo(this.pos), mats);
    this.clipMesh.name = 'CLOTHES_CACHE'; this.clipMesh.castShadow = this.clipMesh.receiveShadow = true; this.clipMesh.frustumCulled = false;
    this.group.add(this.clipMesh);

    // 高质量网格：拓扑来自求值结果（细分 + 加厚后），三角面按材质分组
    for (const [clip, src] of Object.entries(hqSrc) as [ClipId, any][]) {
      if (!src) continue;
      const [hj, hb, hm] = src;
      const order = (hm.triMat as number[]).map((m, i) => [m, i]).sort((p, q) => p[0] - q[0] || p[1] - q[1]);
      const idx = new Uint32Array(order.length * 3), grp: { start: number; count: number; mat: number }[] = [];
      order.forEach(([m, ti], k) => { idx[k * 3] = hm.tris[ti * 3]; idx[k * 3 + 1] = hm.tris[ti * 3 + 1]; idx[k * 3 + 2] = hm.tris[ti * 3 + 2]; const g = grp[grp.length - 1]; if (!g || g.mat !== m) grp.push({ start: k * 3, count: 3, mat: m }); else g.count += 3; });
      const pos = new Float32Array(hj.verts * 3);
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(pos, 3)); geo.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(hm.uv), 2)); geo.setIndex(new THREE.BufferAttribute(idx, 1));
      for (const g of grp) geo.addGroup(g.start, g.count, g.mat);
      const mesh = new THREE.Mesh(geo, mats); mesh.name = 'CLOTHES_HQ_' + clip; mesh.castShadow = mesh.receiveShadow = true; mesh.frustumCulled = false; mesh.visible = false;
      this.group.add(mesh);
      this.hq.set(clip, { mesh, pos, data: new Float32Array(hb), frames: hj.frames, f0: hj.frameRange[0], nV: hj.verts });
    }

    // 台面摆放：每件衣物单独一份几何（同一网格的子集），放平后按布局摆放；落在台面或下层衣物之上，不悬空不穿插
    const subsets = garmentIdx.map((ids, g) => {
      const remap = new Map<number, number>(); ids.forEach((i, k) => remap.set(i, k));
      const P = new Float32Array(ids.length * 3), U = new Float32Array(ids.length * 2), I: number[] = [];
      // 放平：离线主成分分析（adweb/tools/flat_layout.py，numpy）给出的旋转 R 与质心 c；最长轴 → X、衣物平面法线 → +Y，最低点落到 y=0
      const { R, c: cc, yMin } = flat[g];
      ids.forEach((i, k) => {
        const d = [rest[i * 3] - cc[0], rest[i * 3 + 1] - cc[1], rest[i * 3 + 2] - cc[2]];
        P.set([R[0][0] * d[0] + R[0][1] * d[1] + R[0][2] * d[2], R[1][0] * d[0] + R[1][1] * d[1] + R[1][2] * d[2] - yMin, R[2][0] * d[0] + R[2][1] * d[1] + R[2][2] * d[2]], k * 3);
        U[k * 2] = uv[i * 2]; U[k * 2 + 1] = uv[i * 2 + 1];
      });
      const gm: number[] = [];
      order.forEach(([m, ti]) => { if (mj.vertGarment[mj.tris[ti * 3]] !== g) return; I.push(remap.get(mj.tris[ti * 3])!, remap.get(mj.tris[ti * 3 + 1])!, remap.get(mj.tris[ti * 3 + 2])!); gm.push(m); });
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(P, 3)); geo.setAttribute('uv', new THREE.BufferAttribute(U, 2)); geo.setIndex(I);
      let s = 0; for (let k = 1; k <= gm.length; k++) if (k === gm.length || gm[k] !== gm[s]) { geo.addGroup(s * 3, (k - s) * 3, gm[s]); s = k; }
      geo.computeVertexNormals(); geo.computeBoundingBox();
      return geo;
    });
    for (const key of ['before', 'after'] as const) {
      const grp = this.display[key]; grp.name = 'CLOTHES_' + key;
      const placed: THREE.Mesh[] = [];
      for (const p of LAYOUTS[key]) {
        const m = new THREE.Mesh(subsets[p.g], mats); m.castShadow = m.receiveShadow = true;
        if (p.flip) m.rotation.x = Math.PI;
        m.rotation.y = p.yaw; m.position.set(p.x, 0, p.z); m.updateMatrixWorld(true);
        // 落座：取该件底面最低点，落到台面（y=0）或已放衣物顶面之上（只做竖直平移）
        const bb = new THREE.Box3().setFromObject(m);
        let floor = 0;
        for (const q of placed) { const qb = new THREE.Box3().setFromObject(q); if (qb.intersectsBox(new THREE.Box3(new THREE.Vector3(bb.min.x, -1, bb.min.z), new THREE.Vector3(bb.max.x, 1, bb.max.z)))) floor = Math.max(floor, qb.max.y - 0.004); }
        m.position.y += floor - bb.min.y + 0.0004;
        grp.add(m); placed.push(m);
      }
      grp.visible = false; this.group.add(grp);
    }
  }

  private frameAt(clip: ClipId, f: number) {
    const C = this.clips.get(clip)!, n = this.nV * 3;
    f = Math.min(C.frames - 1, Math.max(0, f));
    const i = Math.floor(f), k = f - i, j = Math.min(C.frames - 1, i + 1);
    const A = C.data.subarray(i * n, i * n + n), B = C.data.subarray(j * n, j * n + n);
    for (let q = 0; q < n; q++) this.pos[q] = A[q] + (B[q] - A[q]) * k;
  }

  set(mode: ClothMode) {
    this.display.before.visible = mode.kind === 'display' && mode.layout === 'before';
    this.display.after.visible = mode.kind === 'display' && mode.layout === 'after';
    // 缓存在高质量片段覆盖范围内时用高质量网格
    const H = mode.kind === 'clip' ? this.hq.get(mode.clip) : undefined, fHQ = mode.kind === 'clip' && H ? mode.tc * FPS_CACHE + 1 - H.f0 : -1;
    const useHQ = !!H && fHQ >= 0 && fHQ <= H.frames - 1;
    for (const h of this.hq.values()) h.mesh.visible = useHQ && h === H;
    this.clipMesh.visible = !useHQ && (mode.kind === 'clip' || mode.kind === 'rigid');
    const key = JSON.stringify(mode);
    if (key === this.lastKey) return;
    this.lastKey = key;
    if (useHQ && H) {
      const n = H.nV * 3, i = Math.floor(fHQ), k = fHQ - i, j = Math.min(H.frames - 1, i + 1);
      const A = H.data.subarray(i * n, i * n + n), B = H.data.subarray(j * n, j * n + n);
      for (let q = 0; q < n; q++) H.pos[q] = A[q] + (B[q] - A[q]) * k;
      (H.mesh.geometry.attributes.position as THREE.BufferAttribute).needsUpdate = true; H.mesh.geometry.computeVertexNormals();
      return;
    }
    if (!this.clipMesh.visible) return;
    if (mode.kind === 'clip') this.frameAt(mode.clip, mode.tc * FPS_CACHE);
    else if (mode.kind === 'rigid') {
      this.frameAt(mode.clip, mode.frame);
      // 随内桶刚体转动：绕内桶竖轴（x=z=0）转 turn（相对该帧时的桶角）
      const c = Math.cos(mode.turn), s = Math.sin(mode.turn);
      for (let q = 0; q < this.nV; q++) { const x = this.pos[q * 3], z = this.pos[q * 3 + 2]; this.pos[q * 3] = x * c + z * s; this.pos[q * 3 + 2] = -x * s + z * c; }
    }
    const geo = this.clipMesh.geometry;
    (geo.attributes.position as THREE.BufferAttribute).needsUpdate = true;
    geo.computeVertexNormals();
  }
}
