// 内桶里的内裤（与 0.7kg 演示视频同一套网格与针织面料）。分镜里有 garments 字段时才加载，旧分镜不受影响。
// 形状来自 tools/bake_briefs.py 的 Blender 布料模拟：内桶碰撞体按分镜同一条 drumUpperRpm 转速曲线转动，
// 所以这里只按时间取帧回放（确定性，逐帧导出与预览一致），不再另做动画；提升筋带起、翻落、脱水贴壁都来自模拟。
//   clips：每段模拟（.bin，float32 帧×顶点×3，内桶局部坐标：截面 x/y、y 向上，桶轴 +z 朝前）
//   drums.<名>.use：该时间段用哪段模拟；其余时间用 rest（静置在桶底的形状）
import * as THREE from 'three';

export async function createGarments(P, board) {
  const G = board.garments;
  if (!G) return { update() {} };
  const base = G.dir;
  const mesh = await fetch(base + G.mesh).then((r) => r.json());
  const clips = {};
  for (const [name, c] of Object.entries(G.clips)) {
    clips[name] = { ...c, data: new Float32Array(await fetch(base + c.bin).then((r) => r.arrayBuffer())) };
  }
  const NV = mesh.verts, STRIDE = NV * 3;
  const index = [], groups = [];
  for (const [k, g] of mesh.groups.entries()) { groups.push({ start: index.length, count: g.index.length, k }); index.push(...g.index); }
  // 开口边（裤口、腰口边缘）平滑：4K 下开口边的锯齿折角最明显（0.7kg 广告同样问题，用只平滑边界的方法解决）
  const edgeCount = new Map();
  for (let i = 0; i < index.length; i += 3) {
    for (const [u, v] of [[index[i], index[i + 1]], [index[i + 1], index[i + 2]], [index[i + 2], index[i]]]) {
      const key = u < v ? u * NV + v : v * NV + u; edgeCount.set(key, (edgeCount.get(key) || 0) + 1);
    }
  }
  const nbr = new Map();
  for (const [key, n] of edgeCount) {
    if (n !== 1) continue;
    const u = Math.floor(key / NV), v = key % NV;
    (nbr.get(u) || nbr.set(u, []).get(u)).push(v); (nbr.get(v) || nbr.set(v, []).get(v)).push(u);
  }
  const ring = [...nbr].filter(([, n]) => n.length === 2).map(([v, n]) => [v, n[0], n[1]]);
  const tmp = new Float32Array(ring.length * 3);
  const smoothBoundary = (pos, iters = G.edge_smooth ?? 3) => {
    for (let it = 0; it < iters; it++) {
      ring.forEach(([v, a, b], i) => { for (let c = 0; c < 3; c++) tmp[i * 3 + c] = 0.5 * pos[v * 3 + c] + 0.25 * (pos[a * 3 + c] + pos[b * 3 + c]); });
      ring.forEach(([v], i) => { pos[v * 3] = tmp[i * 3]; pos[v * 3 + 1] = tmp[i * 3 + 1]; pos[v * 3 + 2] = tmp[i * 3 + 2]; });
    }
  };
  const knit = (hex, band) => {
    const c = new THREE.Color(hex);
    if (band) c.multiplyScalar(0.86); // 腰带略深（同 0.7kg 面料）
    return new THREE.MeshPhysicalMaterial({
      color: c, roughness: 0.92, metalness: 0, sheen: 1, sheenRoughness: 0.35,
      sheenColor: new THREE.Color(hex).lerp(new THREE.Color('#ffffff'), 0.5), specularIntensity: 0.25, side: THREE.DoubleSide,
    });
  };
  const sets = [];
  for (const [name, spec] of Object.entries(G.drums)) {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(STRIDE), 3));
    geo.setIndex(index);
    for (const g of groups) geo.addGroup(g.start, g.count, g.k);
    const m = new THREE.Mesh(geo, [knit(spec.color, false), knit(spec.color, true)]);
    m.name = `GARMENTS_${name}`; m.frustumCulled = false; m.castShadow = false; m.receiveShadow = true;
    m.position.set(...P.drums[name].spec.center);
    if (spec.mirror) m.scale.x = -1; // 左右镜像：同一堆形状在另一只桶里看起来不重复（提升筋 210°/330° 左右对称，不会穿模）
    P.root.add(m);
    sets.push({ spec, geo, key: '' });
  }
  const pick = (spec, t) => {
    for (const u of spec.use || []) {
      if (t >= u.t0 && t < u.t1) {
        const c = clips[u.clip];
        return [u.clip, Math.min(c.frames - 1, Math.max(0, Math.round((t - c.t0) * board.fps)))];
      }
    }
    return [G.rest.clip, G.rest.frame];
  };
  return {
    update(t) {
      for (const s of sets) {
        const [clip, f] = pick(s.spec, t);
        const key = clip + ':' + f;
        if (key === s.key) continue;
        s.key = key;
        s.geo.attributes.position.array.set(clips[clip].data.subarray(f * STRIDE, (f + 1) * STRIDE));
        smoothBoundary(s.geo.attributes.position.array);
        s.geo.attributes.position.needsUpdate = true;
        s.geo.computeVertexNormals();
        s.geo.computeBoundingSphere();
      }
    },
  };
}
