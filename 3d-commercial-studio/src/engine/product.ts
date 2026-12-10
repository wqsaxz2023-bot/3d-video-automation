// 产品引擎：真实 OBJ → 零件网格 → 非破坏性装配（铰链/转轴枢轴、材质角色、面板、不锈钢压纹）。
// 所有变换都是对象级刚体矩阵，不修改顶点；编辑层（删除重合面）只影响显示。
import * as THREE from 'three';
import type { ProductDef, Vec3 } from '../shared/types';
import type { WorkerIn, WorkerOut } from './objWorker';
import { createMaterials, ROLE_REVIEW_COLORS } from './materials';
import { createPanels } from './panel07';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

export type ReviewMode = 'normal' | 'roles' | 'mtl';

export interface LoadProgress { stage: string; loaded: number; total: number }

export interface ProductEngine {
  def: ProductDef;
  turntable: THREE.Group;
  root: THREE.Group;
  parts: Map<number, THREE.Mesh>;
  meshes: THREE.Mesh[];
  materials: Record<string, THREE.Material>;
  lid: { pivot: THREE.Group; set: (deg: number) => void } | null;
  basket: { pivot: THREE.Group; set: (rad: number) => void } | null;
  panel: { set: (name: string, st: any, alpha?: number) => void } | null;
  roleOf: Map<number, string>;
  mtlNames: string[];
  mtlKd: Record<string, [number, number, number]>;
  stats: WorkerOut['stats'];
  validation: WorkerOut['validation'];
  partCenter: (id: number) => THREE.Vector3;
  partInfo: () => { id: number; group: string; name: string; role: string; faces: number }[];
  hidden: Set<number>;
  review: ReviewMode;
  /** 产品外形尺寸（米，关盖姿态，由模型包围盒测得）——场景摆放、机位与兼容性都用它 */
  dims: { w: number; d: number; h: number };
}

const BASE = (productId: string) => `/library/products/${productId}/`;

/** 尺寸代理：中性灰圆角箱体，只用于场景摆放与构图测试（产品尚未接入三维模型时），不进入广告成片 */
function proxyEngine(def: ProductDef): ProductEngine {
  const P = def.proxy!;
  const turntable = new THREE.Group(); const root = new THREE.Group(); turntable.add(root);
  const mat = new THREE.MeshStandardMaterial({ color: '#8a8d92', roughness: 0.55, metalness: 0.1 });
  const mesh = new THREE.Mesh(new RoundedBoxGeometry(P.w, P.h, P.d, 4, Math.min(P.w, P.d) * 0.08), mat);
  mesh.position.y = P.h / 2; mesh.castShadow = mesh.receiveShadow = true; mesh.userData = { partId: 0, role: 'proxy', baseMat: mat, mtlGroups: [] };
  root.add(mesh);
  const parts = new Map([[0, mesh]]);
  return {
    def, turntable, root, parts, meshes: [mesh], materials: {}, lid: null, basket: null, panel: null, roleOf: new Map(), mtlNames: [], mtlKd: {},
    stats: { bytes: 0, vertices: 0, faces: 0, components: 1, removedFaces: 0, ms: {} }, validation: { ok: true, issues: ['尺寸代理（未接入三维模型）'], matched: 0 },
    partCenter: () => new THREE.Vector3(0, P.h / 2, 0), partInfo: () => [{ id: 0, group: 'proxy', name: `尺寸代理 ${Math.round(P.w * 1000)}×${Math.round(P.d * 1000)}×${Math.round(P.h * 1000)}mm`, role: 'proxy', faces: 12 }],
    hidden: new Set(), review: 'normal', dims: { w: P.w, d: P.d, h: P.h },
  };
}

export async function loadProductEngine(def: ProductDef, onProgress?: (p: LoadProgress) => void): Promise<ProductEngine> {
  if (def.proxy) return proxyEngine(def);
  if (!def.model) throw new Error(`${def.shortName} 尚未接入三维模型`);
  const base = BASE(def.id);
  const [partmap, edits, mtlText] = await Promise.all([
    fetch(base + def.model.partmap).then((r) => (r.ok ? r.json() : null)),
    Promise.all(def.model.edits.map((e) => fetch(base + e).then((r) => r.json()))),
    fetch(base + def.model.mtl).then((r) => (r.ok ? r.text() : '')),
  ]);
  const removeFaces: [number, number][] = edits.flatMap((e: any) => (e.objSha256 === def.model!.objSha256 ? e.removeFaces : []));
  const worker = new Worker(new URL('./objWorker.ts', import.meta.url), { type: 'module' });
  const out = await new Promise<WorkerOut>((resolve, reject) => {
    worker.onmessage = (ev) => {
      const m = ev.data;
      if (m.type === 'progress') onProgress?.(m);
      else if (m.type === 'done') resolve(m);
      else if (m.type === 'error') reject(new Error(m.message));
    };
    worker.onerror = (e) => reject(new Error(e.message || 'OBJ 解析线程出错'));
    const msg: WorkerIn = {
      objUrl: base + def.model!.obj, partmap, removeFaces,
      frame: def.model!.frame as any, creaseDeg: 30, smoothTop: def.smoothTopNormals || [],
    };
    worker.postMessage(msg);
  });
  worker.terminate();
  onProgress?.({ stage: '装配零件', loaded: 1, total: 1 });

  const mtlKd: Record<string, [number, number, number]> = {};
  { let cur = ''; for (const line of mtlText.split(/\r?\n/)) { const w = line.trim().split(/\s+/); if (w[0] === 'newmtl') cur = w[1]; if (w[0] === 'Kd' && cur) mtlKd[cur] = [+w[1], +w[2], +w[3]]; } }

  const materials = createMaterials() as Record<string, THREE.Material>;
  const roleOf = new Map<number, string>();
  for (const [role, spec] of Object.entries(def.roles || {})) for (const id of spec.ids) roleOf.set(id, role);
  const groupOf = new Map<number, string>();
  for (const [g, ids] of Object.entries(def.groups || {})) for (const id of ids) groupOf.set(id, g);

  const turntable = new THREE.Group(); turntable.name = 'TURNTABLE';
  const root = new THREE.Group(); root.name = 'PRODUCT_ROOT';
  turntable.add(root);
  const parts = new Map<number, THREE.Mesh>();
  const meshes: THREE.Mesh[] = [];
  const faceCount = new Map<number, number>();
  for (const p of out.parts) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(p.positions, 3));
    g.setAttribute('normal', new THREE.BufferAttribute(p.normals, 3));
    for (const gr of p.groups) g.addGroup(gr.start, gr.count, gr.mtl);
    g.computeBoundingBox(); g.computeBoundingSphere();
    const role = roleOf.get(p.id) || 'interior';
    const mesh = new THREE.Mesh(g, materials[role] || materials.interior);
    mesh.name = `g${p.id}`;
    mesh.userData = { partId: p.id, role, baseMat: mesh.material, mtlGroups: p.groups.map((x) => x.mtl) };
    mesh.castShadow = true; mesh.receiveShadow = true;
    root.add(mesh); parts.set(p.id, mesh); meshes.push(mesh);
    faceCount.set(p.id, p.faces);
  }

  // 不锈钢内桶：侧壁菱形压纹 / 水平面抛光（按面法线拆网格，不改顶点）+ 圆柱 UV
  const basketSpec = def.rig?.basket;
  for (const mesh of [...meshes]) {
    if (mesh.userData.role !== 'steelDiamond') continue;
    const pos = mesh.geometry.attributes.position.array as Float32Array, nor = mesh.geometry.attributes.normal.array as Float32Array;
    const nT = pos.length / 9, wall: number[] = [], flat: number[] = [];
    for (let t = 0; t < nT; t++) { const ny = (nor[t * 9 + 1] + nor[t * 9 + 4] + nor[t * 9 + 7]) / 3; (Math.abs(ny) < 0.55 ? wall : flat).push(t); }
    const take = (ids: number[]) => {
      const P = new Float32Array(ids.length * 9), Nn = new Float32Array(ids.length * 9);
      ids.forEach((t, k) => { P.set(pos.subarray(t * 9, t * 9 + 9), k * 9); Nn.set(nor.subarray(t * 9, t * 9 + 9), k * 9); });
      const ng = new THREE.BufferGeometry(); ng.setAttribute('position', new THREE.BufferAttribute(P, 3)); ng.setAttribute('normal', new THREE.BufferAttribute(Nn, 3));
      ng.computeBoundingBox(); ng.computeBoundingSphere(); return ng;
    };
    const old = mesh.geometry;
    mesh.geometry = take(wall); old.dispose();
    mesh.userData.mtlGroups = [];
    cylindricalUV(mesh.geometry, basketSpec?.center || [0, 0, 0], 0.048);
    mesh.geometry.setAttribute('uv1', mesh.geometry.attributes.uv); // aoMap 使用第二套 UV
    const fm = new THREE.Mesh(take(flat), materials.steelPolished);
    fm.name = mesh.name + '_flat';
    fm.userData = { ...mesh.userData, role: 'steelPolished', baseMat: materials.steelPolished, sub: true };
    fm.castShadow = fm.receiveShadow = true;
    root.add(fm); meshes.push(fm);
    (mesh.userData.subs ||= []).push(fm);
  }

  // 面板（上盖玻璃，代码绘制）——在装配铰链前生成 UV（关盖姿态）
  let panel: ProductEngine['panel'] = null;
  if (def.panel && parts.has(def.panel.glassPart)) {
    root.updateMatrixWorld(true);
    const P = { parts: new Map([...parts].map(([id, m]) => [id, m as THREE.Object3D])), root };
    panel = await createPanels(P, { glass_part: def.panel.glassPart, center_mm: def.panel.centerMm, envMap: null });
    const gm = parts.get(def.panel.glassPart)!;
    gm.userData.baseMat = gm.material; gm.userData.panelMat = gm.material;
  }

  // 铰链与内桶转轴
  root.updateMatrixWorld(true);
  const attachTo = (pivot: THREE.Group, ids: number[]) => {
    for (const id of ids) {
      const m = parts.get(id); if (!m) continue;
      pivot.attach(m);
      for (const s of m.userData.subs || []) pivot.attach(s);
    }
  };
  let lid: ProductEngine['lid'] = null, basket: ProductEngine['basket'] = null;
  if (def.rig?.lid) {
    const L = def.rig.lid;
    const pivot = new THREE.Group(); pivot.name = 'LID_HINGE'; pivot.position.set(...L.hinge); root.add(pivot); root.updateMatrixWorld(true);
    attachTo(pivot, L.parts);
    const ax = new THREE.Vector3(...L.axis).normalize();
    lid = { pivot, set: (deg) => pivot.quaternion.setFromAxisAngle(ax, L.openSign * THREE.MathUtils.degToRad(Math.min(Math.max(deg, 0), L.maxDeg))) };
  }
  if (def.rig?.basket) {
    const B = def.rig.basket;
    const pivot = new THREE.Group(); pivot.name = 'BASKET_AXIS'; pivot.position.set(...B.center); root.add(pivot); root.updateMatrixWorld(true);
    attachTo(pivot, B.parts);
    const ax = new THREE.Vector3(...B.axis).normalize();
    basket = { pivot, set: (rad) => pivot.quaternion.setFromAxisAngle(ax, rad) };
  }
  root.updateMatrixWorld(true);

  // 零件中心（产品坐标，关盖姿态）
  const centers = new Map<number, THREE.Vector3>();
  for (const [id, m] of parts) {
    const b = m.geometry.boundingBox!.clone();
    centers.set(id, b.getCenter(new THREE.Vector3()));
  }
  const partNames = def.partNames || {};
  const bb = new THREE.Box3().setFromObject(root);
  const dims = { w: +(bb.max.x - bb.min.x).toFixed(4), d: +(bb.max.z - bb.min.z).toFixed(4), h: +(bb.max.y - Math.max(0, bb.min.y)).toFixed(4) };
  return {
    dims,
    def, turntable, root, parts, meshes, materials, lid, basket, panel, roleOf,
    mtlNames: out.mtlNames, mtlKd, stats: out.stats, validation: out.validation,
    partCenter: (id) => (centers.get(id) || new THREE.Vector3()).clone(),
    partInfo: () => [...parts.keys()].sort((a, b) => a - b).map((id) => {
      const g = groupOf.get(id) || '';
      return { id, group: g, name: partNames[g] || (id >= 1000 ? `未映射分量 ${id - 1000}` : `零件 ${id}`), role: roleOf.get(id) || 'interior', faces: faceCount.get(id) || 0 };
    }),
    hidden: new Set(), review: 'normal',
  };
}

// 圆柱 UV（绕竖直 Y 轴展开），单位：米 / tile
function cylindricalUV(g: THREE.BufferGeometry, center: Vec3, tile: number) {
  const pos = g.attributes.position;
  const uv = new Float32Array(pos.count * 2);
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i) - center[0], y = pos.getY(i), z = pos.getZ(i) - center[2];
    const a = Math.atan2(-z, x), r = Math.hypot(x, z);
    uv[2 * i] = (a * Math.max(r, 0.09)) / tile;
    uv[2 * i + 1] = y / tile;
  }
  g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
}

// ---------------- 审核着色 ----------------
const reviewMats = new Map<string, THREE.Material>();
export function reviewMaterial(mode: ReviewMode, mesh: THREE.Mesh, eng: ProductEngine): THREE.Material | THREE.Material[] {
  if (mode === 'roles') {
    const role = mesh.userData.role as string;
    const key = 'role_' + role;
    if (!reviewMats.has(key)) reviewMats.set(key, new THREE.MeshStandardMaterial({ color: (ROLE_REVIEW_COLORS as any)[role] || '#ff00ff', roughness: 0.6, side: THREE.DoubleSide }));
    return reviewMats.get(key)!;
  }
  // MTL 历史色：按几何分组对应 OBJ 的 usemtl（仅审核用，不代表产品真实配色）
  const groups: number[] = mesh.userData.mtlGroups || [];
  if (!groups.length) return mtlMat(eng, eng.mtlNames[0]);
  const arr: THREE.Material[] = [];
  const maxIdx = Math.max(...groups);
  for (let k = 0; k <= maxIdx; k++) arr.push(mtlMat(eng, eng.mtlNames[k]));
  return arr;
}
function mtlMat(eng: ProductEngine, name: string) {
  const key = 'mtl_' + name;
  if (!reviewMats.has(key)) {
    const kd = eng.mtlKd[name];
    reviewMats.set(key, new THREE.MeshStandardMaterial({ color: kd ? new THREE.Color().setRGB(kd[0], kd[1], kd[2], THREE.SRGBColorSpace) : '#888', roughness: 0.7, side: THREE.DoubleSide }));
  }
  return reviewMats.get(key)!;
}
