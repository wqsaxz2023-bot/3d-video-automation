// 加载真实产品 GLB（由用户 OBJ 按连通分量拆件并轻量化，节点保留 source_group_id；可为多个分批 GLB），
// 按 config/parts_map.json 做非破坏性的：坐标系统一、刚体校正、门铰链/滚筒转轴分组、材质角色。
// 不修改任何顶点；所有变换都是对象级刚体矩阵。
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { createMaterials, ROLE_REVIEW_COLORS } from './materials.js';

const GLB_MATERIAL_ROLE = {
  'Photo matched white cabinet': 'body',
  'Dark door surround': 'doorSurround',
  'Photo matched dark glossy door': 'doorGlass',
  'Chrome edge': 'chrome',
  'Rubber parts': 'rubber',
  'Interior neutral metal': 'interior',
};

function rigidMatrix(c) {
  const m = new THREE.Matrix4();
  if (c.type === 'rotate_z' || c.type === 'rotate_y') {
    const ctr = new THREE.Vector3(...c.center);
    const axis = c.type === 'rotate_z' ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(0, 1, 0);
    m.makeTranslation(ctr.x, ctr.y, ctr.z)
      .multiply(new THREE.Matrix4().makeRotationAxis(axis, THREE.MathUtils.degToRad(c.deg)))
      .multiply(new THREE.Matrix4().makeTranslation(-ctr.x, -ctr.y, -ctr.z));
  } else if (c.type === 'translate') {
    m.makeTranslation(...c.offset);
  } else if (c.type === 'matrix') { // 一般刚体变换（产品坐标，米，4×4 行主序），如蓝光模块改装位置
    m.set(...c.m);
  } else throw new Error('未知校正类型 ' + c.type);
  return m;
}

// 面积加权 + 折角阈值的顶点法线（非索引输出）。
// 同一平面上的面给出完全一致的法线；与孔壁/硬边（夹角 > crease）不互相平均，
// 消除抽稀后细长三角形在孔、槽周围产生的放射状条纹。
export function creasedAreaNormals(geom, creaseDeg = 30) {
  const g = geom.index ? geom.toNonIndexed() : geom;
  const pos = g.attributes.position.array;
  const nTri = pos.length / 9;
  const fn = new Float32Array(nTri * 3), un = new Float32Array(nTri * 3);
  for (let t = 0; t < nTri; t++) {
    const o = t * 9;
    const ax = pos[o + 3] - pos[o], ay = pos[o + 4] - pos[o + 1], az = pos[o + 5] - pos[o + 2];
    const bx = pos[o + 6] - pos[o], by = pos[o + 7] - pos[o + 1], bz = pos[o + 8] - pos[o + 2];
    const nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx;
    const l = Math.hypot(nx, ny, nz) || 1e-30;
    fn[t * 3] = nx; fn[t * 3 + 1] = ny; fn[t * 3 + 2] = nz; // 长度 = 2×面积
    un[t * 3] = nx / l; un[t * 3 + 1] = ny / l; un[t * 3 + 2] = nz / l;
  }
  const nC = nTri * 3, Qs = 1e5, OFF = 131072; // 10µm 量化合并同位置顶点
  const head = new Map(), next = new Int32Array(nC).fill(-1);
  for (let c = 0; c < nC; c++) {
    const k = (Math.round(pos[c * 3] * Qs) + OFF) * 68719476736 + (Math.round(pos[c * 3 + 1] * Qs) + OFF) * 262144 + (Math.round(pos[c * 3 + 2] * Qs) + OFF);
    const h = head.get(k);
    if (h !== undefined) next[c] = h;
    head.set(k, c);
  }
  // 把同位置的角点串成环：从链表头遍历即可得到全部
  const first = new Int32Array(nC);
  for (const h of head.values()) for (let c = h; c !== -1; c = next[c]) first[c] = h;
  const cosT = Math.cos(creaseDeg * Math.PI / 180);
  const out = new Float32Array(nC * 3);
  for (let c = 0; c < nC; c++) {
    const t = (c / 3) | 0;
    let sx = 0, sy = 0, sz = 0;
    for (let d = first[c]; d !== -1; d = next[d]) {
      const u = (d / 3) | 0;
      if (un[t * 3] * un[u * 3] + un[t * 3 + 1] * un[u * 3 + 1] + un[t * 3 + 2] * un[u * 3 + 2] >= cosT) {
        sx += fn[u * 3]; sy += fn[u * 3 + 1]; sz += fn[u * 3 + 2];
      }
    }
    const l = Math.hypot(sx, sy, sz) || 1;
    out[c * 3] = sx / l; out[c * 3 + 1] = sy / l; out[c * 3 + 2] = sz / l;
  }
  g.setAttribute('normal', new THREE.BufferAttribute(out, 3));
  return g;
}

// 圆柱 UV（绕滚筒轴），供菱形压纹法线贴图使用；单位：米 / tile
function cylindricalUV(mesh, root, center, tile, axis = [0, 0, 1]) {
  const g = mesh.geometry;
  const pos = g.attributes.position;
  const m = new THREE.Matrix4().copy(root.matrixWorld).invert().multiply(mesh.matrixWorld);
  const v = new THREE.Vector3();
  const uv = new Float32Array(pos.count * 2);
  const vertical = axis[1] === 1; // 波轮内桶：绕竖直 Y 轴展开
  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i).applyMatrix4(m);
    const p = vertical ? [v.x - center[0], -(v.z - center[2]), v.y] : [v.x - center[0], v.y - center[1], v.z];
    const a = Math.atan2(p[1], p[0]);
    const r = Math.hypot(p[0], p[1]);
    uv[2 * i] = (a * Math.max(r, 0.09)) / tile;
    uv[2 * i + 1] = p[2] / tile;
  }
  g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
}

// 版本解析：竖版为默认（parts_map 顶层）；横版等在 map.variants[name] 中覆盖
export function resolveVariant(map, name) {
  const v = (name && map.variants?.[name]) || {};
  const skip = new Set(v.exclude_corrections || []);
  return {
    name: name && map.variants?.[name] ? name : 'vertical',
    corrections: [...(map.corrections || []).filter((c) => !skip.has(c.id)), ...(v.corrections || [])],
    doors: v.doors || map.doors,
    drums: v.drums || map.drums,
    panel: { ...(map.panel || {}), ...(v.panel || {}) },
    frame: v.frame || null,
    shadow_size: v.shadow_size || map.shadow_size || [0.52, 0.5],
    label: v.label || map.label || '竖版',
    detail: v.detail || map.detail || [],
  };
}

export async function loadProduct(glbUrl, map, { onProgress, useDetail = true, variant } = {}) {
  const V = resolveVariant(map, variant);
  const urls = Array.isArray(glbUrl) ? glbUrl : [glbUrl];
  const done = new Array(urls.length).fill(0), total = new Array(urls.length).fill(0);
  const scenes = await Promise.all(urls.map((u, i) => new GLTFLoader().loadAsync(u, (e) => {
    done[i] = e.loaded; total[i] = e.total || 0;
    onProgress?.({ loaded: done.reduce((a, b) => a + b, 0), total: total.every(Boolean) ? total.reduce((a, b) => a + b, 0) : 0 });
  }).then((g) => g.scene)));
  const materials = createMaterials();
  const root = new THREE.Group();
  root.name = 'PRODUCT_ROOT';
  const frame = new THREE.Group();
  frame.name = 'GLB_TO_PRODUCT_FRAME';
  frame.rotation.y = Math.PI; // GLB 正面 -Z → 产品空间正面 +Z
  for (const sc of scenes) frame.add(sc);
  root.add(frame);
  root.updateMatrixWorld(true);

  const parts = new Map();
  for (const sc of scenes) sc.traverse((o) => {
    if (o.userData && o.userData.source_group_id !== undefined && !parts.has(o.userData.source_group_id)) {
      parts.set(o.userData.source_group_id, o);
    }
  });
  if (parts.size !== (map.part_count || 240)) console.warn('零件数量异常', parts.size);
  for (const o of parts.values()) root.attach(o); // 统一到产品空间
  root.remove(frame);

  // 0) 细节层：用从原始 OBJ 适度抽稀 + 高模法线的几何替换同一零件的轻量几何（只换几何，不换变换/材质）
  const detailReport = [];
  if (useDetail) {
    for (const url of V.detail) {
      const dg = await new GLTFLoader().loadAsync(url);
      dg.scene.updateMatrixWorld(true);
      const nodes = [];
      for (const o of dg.scene.children) { const m = /^g(\d+)$/.exec(o.name); if (m && parts.has(+m[1])) nodes.push([+m[1], o]); }
      for (const [id, dnode] of nodes) {
        const base = parts.get(id);
        const bMeshes = []; base.traverse((c) => c.isMesh && bMeshes.push(c));
        const dMeshes = []; dnode.traverse((c) => c.isMesh && dMeshes.push(c));
        const bb = new THREE.Box3(), db = new THREE.Box3();
        for (const m of bMeshes) { m.geometry.computeBoundingBox(); bb.union(m.geometry.boundingBox); }
        for (const m of dMeshes) { m.geometry.applyMatrix4(m.matrixWorld); m.geometry.computeBoundingBox(); db.union(m.geometry.boundingBox); }
        const bs = bb.getSize(new THREE.Vector3()), ds = db.getSize(new THREE.Vector3());
        const sizeErr = Math.max(Math.abs(bs.x - ds.x), Math.abs(bs.y - ds.y), Math.abs(bs.z - ds.z)) * 1000;
        if (sizeErr > 2.5) { console.warn('细节几何尺寸不符，跳过', id, sizeErr); detailReport.push({ id, skipped: true, sizeErr }); continue; }
        const off = db.getCenter(new THREE.Vector3()).sub(bb.getCenter(new THREE.Vector3()));
        const labels = base.userData.source_material_labels || [];
        let ok = 0;
        for (const dm of dMeshes) {
          const k = bMeshes.length === 1 ? 0 : labels.indexOf(dm.material?.name);
          const target = bMeshes[k];
          if (!target) { console.warn('细节子网格无法对应', id, dm.material?.name); continue; }
          dm.geometry.translate(-off.x, -off.y, -off.z);
          target.geometry.dispose();
          target.geometry = dm.geometry;
          target.userData.detail = true; ok++;
        }
        if (ok) base.userData.detailApplied = true;
        detailReport.push({ id, primitives: ok, sizeErr_mm: +sizeErr.toFixed(2) });
      }
    }
  }

  // 0b) 法线重算：原 GLB 与法线传递结果在大面上有条纹（build/test A/B 已验证）；
  // 2026-10-09 第三轮：后壳孔/槽周围放射状条纹 → 改为面积加权 + 30° 折角（creasedAreaNormals）。
  if (map.recompute_normals) {
    // 不锈钢件保留由高模传递的法线（孔边更干净）
    const keep = new Set(['steelPolished', 'steelDiamond', 'screw'].flatMap((r) => map.roles?.[r]?.ids || []));
    for (const [id, o] of parts) {
      if (keep.has(id) && o.userData.detailApplied) continue;
      o.traverse((m) => {
        if (!m.isMesh) return;
        const g = creasedAreaNormals(m.geometry, map.normal_crease_deg || 30);
        if (g !== m.geometry) m.geometry.dispose();
        m.geometry = g;
      });
    }
  }

  // 0c) 玻璃顶面：4 次多项式曲面拟合法线（主图工程做法），消除 CAD 三角化在镜面反光上的波纹（只改法线）
  root.updateMatrixWorld(true);
  const rootInv = new THREE.Matrix4().copy(root.matrixWorld).invert();
  const toProduct = (m) => new THREE.Matrix4().multiplyMatrices(rootInv, m.matrixWorld); // 网格局部 → 产品坐标（Blender 导出的网格局部坐标为 Z 上）
  for (const id of map.smooth_top_normals || []) parts.get(id)?.traverse((m) => m.isMesh && smoothTopNormals(m.geometry, toProduct(m)));

  // 1) 刚体校正（对象矩阵）
  const applied = [];
  for (const c of V.corrections) {
    const m = rigidMatrix(c);
    for (const id of c.ids) {
      const o = parts.get(id);
      if (!o) throw new Error('校正引用了不存在的零件 ' + id);
      o.applyMatrix4(m);
    }
    applied.push(c.id);
  }
  root.updateMatrixWorld(true);

  // 2) 材质角色
  const roleOf = new Map();
  for (const [role, spec] of Object.entries(map.roles || {})) for (const id of spec.ids) roleOf.set(id, role);
  const meshes = [];
  for (const [id, o] of parts) {
    const list = [];
    o.traverse((c) => c.isMesh && list.push(c));
    list.forEach((mesh, k) => {
      const glbName = mesh.material?.name;
      let role = roleOf.get(id) || GLB_MATERIAL_ROLE[glbName] || 'interior';
      const ov = (map.primitive_overrides || []).find((p) => p.id === id && p.primitive === k);
      if (ov) role = ov.role;
      // 多材质零件上由 GLB 标为白色/黑玻璃/镀铬的子网格保留原角色
      if (roleOf.has(id) && map.roles[roleOf.get(id)].keep_glb_primitives && GLB_MATERIAL_ROLE[glbName]) {
        role = GLB_MATERIAL_ROLE[glbName];
      }
      mesh.userData.partId = id;
      mesh.userData.role = role;
      mesh.userData.glbMaterial = glbName;
      mesh.material = materials[role] || materials.interior;
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      meshes.push(mesh);
    });
  }

  // 3) 门铰链与滚筒转轴枢轴
  const doors = {};
  for (const [name, d] of Object.entries(V.doors)) {
    const pivot = new THREE.Group();
    pivot.name = `DOOR_${name}_HINGE`;
    pivot.position.set(...d.hinge);
    root.add(pivot);
    root.updateMatrixWorld(true);
    for (const id of d.parts) pivot.attach(parts.get(id));
    const axis = new THREE.Vector3(...(d.axis || [0, 1, 0])).normalize();
    doors[name] = { pivot, spec: d, set(deg) { pivot.quaternion.setFromAxisAngle(axis, d.open_sign * THREE.MathUtils.degToRad(Math.min(deg, d.max_deg))); } };
  }
  const drums = {};
  for (const [name, d] of Object.entries(V.drums)) {
    const pivot = new THREE.Group();
    pivot.name = `DRUM_${name}_AXIS`;
    pivot.position.set(...d.center);
    root.add(pivot);
    root.updateMatrixWorld(true);
    for (const id of d.parts) pivot.attach(parts.get(id));
    const dax = new THREE.Vector3(...(d.axis || [0, 0, 1])).normalize(); // 滚筒 Z 轴 / 波轮内桶 Y 轴
    drums[name] = { pivot, spec: d, set(rad) { pivot.quaternion.setFromAxisAngle(dax, rad); } };
  }
  root.updateMatrixWorld(true);
  for (const mesh of [...meshes]) {
    if (mesh.userData.role === 'steelDiamond') {
      const drum = Object.values(V.drums).find((d) => d.parts.includes(mesh.userData.partId));
      if (drum && (drum.axis || [0, 0, 1])[1] === 1) {
        // 波轮内桶：侧壁菱形压纹（实拍），桶底/桶口水平面光面 → 按面法线拆成两个网格（只拆网格，不改顶点）
        const g = mesh.geometry.index ? mesh.geometry.toNonIndexed() : mesh.geometry;
        const pos = g.attributes.position.array, nor = g.attributes.normal.array, nT = pos.length / 9;
        const R = new THREE.Matrix3().setFromMatrix4(new THREE.Matrix4().copy(root.matrixWorld).invert().multiply(mesh.matrixWorld));
        const ry = [R.elements[1], R.elements[4], R.elements[7]]; // 局部法线 → 产品坐标 y 分量（网格局部坐标为 Z 上）
        const wall = [], flat = [];
        for (let t = 0; t < nT; t++) {
          let ny = 0;
          for (let k = 0; k < 3; k++) { const o = t * 9 + k * 3; ny += ry[0] * nor[o] + ry[1] * nor[o + 1] + ry[2] * nor[o + 2]; }
          (Math.abs(ny / 3) < 0.55 ? wall : flat).push(t);
        }
        const take = (ids) => {
          const P = new Float32Array(ids.length * 9), N = new Float32Array(ids.length * 9);
          ids.forEach((t, k) => { P.set(pos.subarray(t * 9, t * 9 + 9), k * 9); N.set(nor.subarray(t * 9, t * 9 + 9), k * 9); });
          const ng = new THREE.BufferGeometry(); ng.setAttribute('position', new THREE.BufferAttribute(P, 3)); ng.setAttribute('normal', new THREE.BufferAttribute(N, 3)); return ng;
        };
        mesh.geometry = take(wall);
        const fm = new THREE.Mesh(take(flat), materials.steelPolished);
        fm.userData = { ...mesh.userData, role: 'steelPolished' }; fm.castShadow = fm.receiveShadow = true;
        fm.position.copy(mesh.position); fm.quaternion.copy(mesh.quaternion); fm.scale.copy(mesh.scale);
        mesh.parent.add(fm); meshes.push(fm);
      }
      cylindricalUV(mesh, root, drum ? drum.center : [0, 0, 0], 0.048, drum?.axis); // 4 个菱形 / 48mm ≈ 12mm 节距（按实拍估计）
    }
  }

  for (const id of map.hidden?.ids || []) parts.get(id).visible = false; // 用户要求去掉的圆坑内圆片

  // 4) 门系统“透视示意”用的半透明副本材质
  const ghostCache = new Map();
  const doorMeshes = [];
  for (const d of Object.values(doors)) d.pivot.traverse((c) => c.isMesh && doorMeshes.push(c));
  const ghostHide = new Set(Object.values(V.doors).flatMap((d) => d.ghost_hide || []));
  const hideAlways = new Set(map.hide_unless_focus || []); // 如盖内 PTC/传感器导线会穿出内衬表面（实拍盖内侧无此线）
  function setDoorGhost(alpha) {
    for (const mesh of doorMeshes) {
      const base = mesh.userData.panelMat || materials[mesh.userData.role] || materials.interior; // 面板玻璃保留代码绘制的面板材质
      if (mesh.userData.role === 'interior' || ghostHide.has(mesh.userData.partId)) mesh.visible = alpha >= 0.999; // 门/盖内部件：平时被遮住，透视时不显示
      if (hideAlways.has(mesh.userData.partId)) mesh.visible = false;
      if (alpha >= 0.999) { mesh.material = base; mesh.castShadow = true; continue; }
      let g = ghostCache.get(base);
      if (!g) {
        g = base.clone();
        g.transparent = true; g.depthWrite = false;
        ghostCache.set(base, g);
      }
      g.opacity = alpha * (base.opacity ?? 1);
      mesh.material = g; mesh.castShadow = false;
    }
  }

  // 5) 审核着色模式
  const reviewMats = {};
  function setReview(mode) {
    for (const mesh of meshes) {
      const role = mesh.userData.role;
      if (mode === 'roles') {
        reviewMats[role] ||= new THREE.MeshStandardMaterial({ color: ROLE_REVIEW_COLORS[role] || '#ff00ff', roughness: 0.6, side: THREE.DoubleSide });
        mesh.material = reviewMats[role];
      } else if (mode === 'mtl') {
        const kd = mesh.userData.mtlKd;
        const key = 'mtl_' + (kd ? kd.join(',') : 'none');
        reviewMats[key] ||= new THREE.MeshStandardMaterial({ color: kd ? new THREE.Color().setRGB(kd[0], kd[1], kd[2], THREE.SRGBColorSpace) : '#888', roughness: 0.7, side: THREE.DoubleSide });
        mesh.material = reviewMats[key];
      } else {
        mesh.material = mesh.userData.panelMat || materials[role] || materials.interior;
      }
    }
  }
  // MTL 历史色（仅审核用）：按零件的源材质标签顺序对应 GLB 子网格
  for (const mesh of meshes) {
    const node = parts.get(mesh.userData.partId);
    const labels = node.userData.source_material_labels || [];
    const k = node === mesh ? 0 : node.children.filter((c) => c.isMesh).indexOf(mesh);
    const label = labels[Math.max(0, k)] || labels[0];
    mesh.userData.mtlLabel = label;
    mesh.userData.mtlKd = map.mtl_kd?.[label] || null;
  }

  return { root, parts, meshes, doors, drums, materials, setDoorGhost, setReview, corrections: applied, detailReport, variant: V };
}

// 玻璃顶面着色法线：对朝上的顶点做 4 次多项式 y=f(x,z) 最小二乘拟合，用解析法线替换（主图工程 js/product.js 同法）
export function smoothTopNormals(g, M = new THREE.Matrix4()) {
  // 在产品坐标（Y 上）中拟合，再把法线转回网格局部坐标
  const N = g.attributes.position.count, p = new Float32Array(N * 3), n = new Float32Array(N * 3);
  const R = new THREE.Matrix3().setFromMatrix4(M), Rt = R.clone().transpose(), v = new THREE.Vector3();
  for (let i = 0; i < N; i++) {
    v.fromBufferAttribute(g.attributes.position, i).applyMatrix4(M); p.set([v.x, v.y, v.z], i * 3);
    v.fromBufferAttribute(g.attributes.normal, i).applyMatrix3(R).normalize(); n.set([v.x, v.y, v.z], i * 3);
  }
  const s = 0.12;
  const basis = (x, z) => [1, x, z, x * x, x * z, z * z, x * x * x, x * x * z, x * z * z, z * z * z, x ** 4, x ** 3 * z, x * x * z * z, x * z ** 3, z ** 4];
  const dbx = (x, z) => [0, 1, 0, 2 * x, z, 0, 3 * x * x, 2 * x * z, z * z, 0, 4 * x ** 3, 3 * x * x * z, 2 * x * z * z, z ** 3, 0];
  const dbz = (x, z) => [0, 0, 1, 0, x, 2 * z, 0, x * x, 2 * x * z, 3 * z * z, 0, x ** 3, 2 * x * x * z, 3 * x * z * z, 4 * z ** 3];
  const K = 15, A = Array.from({ length: K }, () => new Float64Array(K)), b = new Float64Array(K);
  for (let i = 0; i < N; i++) {
    if (n[i * 3 + 1] < 0.97) continue;
    const x = p[i * 3] / s, z = p[i * 3 + 2] / s, y = p[i * 3 + 1] / s, f = basis(x, z);
    for (let r = 0; r < K; r++) { b[r] += f[r] * y; for (let c = 0; c < K; c++) A[r][c] += f[r] * f[c]; }
  }
  for (let c = 0; c < K; c++) {
    let m = c; for (let r = c + 1; r < K; r++) if (Math.abs(A[r][c]) > Math.abs(A[m][c])) m = r;
    [A[c], A[m]] = [A[m], A[c]]; [b[c], b[m]] = [b[m], b[c]];
    for (let r = 0; r < K; r++) if (r !== c) { const k = A[r][c] / A[c][c]; for (let q = c; q < K; q++) A[r][q] -= k * A[c][q]; b[r] -= k * b[c]; }
  }
  const coef = Array.from(b, (v, i) => v / A[i][i]);
  for (let i = 0; i < N; i++) {
    const ny = n[i * 3 + 1];
    if (ny < 0.85) continue;
    const x = p[i * 3] / s, z = p[i * 3 + 2] / s;
    const gx = dbx(x, z).reduce((a, v, k) => a + v * coef[k], 0), gz = dbz(x, z).reduce((a, v, k) => a + v * coef[k], 0);
    let fx = -gx, fy = 1, fz = -gz; const l = Math.hypot(fx, fy, fz); fx /= l; fy /= l; fz /= l;
    const w = Math.min(1, Math.max(0, (ny - 0.85) / 0.1));
    const ox = n[i * 3], oz = n[i * 3 + 2];
    const mx = ox + (fx - ox) * w, my = ny + (fy - ny) * w, mz = oz + (fz - oz) * w; const ml = Math.hypot(mx, my, mz);
    n[i * 3] = mx / ml; n[i * 3 + 1] = my / ml; n[i * 3 + 2] = mz / ml;
  }
  for (let i = 0; i < N; i++) { v.set(n[i * 3], n[i * 3 + 1], n[i * 3 + 2]).applyMatrix3(Rt); g.attributes.normal.setXYZ(i, v.x, v.y, v.z); }
  g.attributes.normal.needsUpdate = true;
}
