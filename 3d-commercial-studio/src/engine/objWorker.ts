
// 真实 OBJ 加载（Web Worker）：流式下载 → 字节级解析 v/f/usemtl → 按共享顶点求连通分量 → 与已核验的部件映射逐项核对
// → 应用非破坏性编辑层（删除重合面）→ 转产品坐标 → 折角面积加权法线 → 按零件输出几何（Transferable）。
// 原始 OBJ 不做任何修改。

export interface WorkerIn {
  objUrl: string;
  partmap: { componentCount: number; faceCount: number; vertexCount: number; components: { c: number; id: number; faces: number; vertices: number }[] } | null;
  removeFaces: [number, number][];
  frame: { order: [number, number, number]; sign: [number, number, number]; offset: [number, number, number]; scale: number };
  creaseDeg: number;
  smoothTop: number[];
}
export interface WorkerPart { id: number; c: number; positions: Float32Array; normals: Float32Array; groups: { start: number; count: number; mtl: number }[]; faces: number }
export interface WorkerOut {
  type: 'done';
  parts: WorkerPart[];
  mtlNames: string[];
  stats: { bytes: number; vertices: number; faces: number; components: number; removedFaces: number; ms: Record<string, number> };
  validation: { ok: boolean; issues: string[]; matched: number };
}

const post = (m: any, transfer: Transferable[] = []) => (self as unknown as Worker).postMessage(m, transfer);

self.onmessage = async (ev: MessageEvent<WorkerIn>) => {
  try {
    await run(ev.data);
  } catch (e: any) {
    post({ type: 'error', message: String(e?.message || e) });
  }
};

async function run(inp: WorkerIn) {
  const ms: Record<string, number> = {};
  let t0 = performance.now();
  // ---------- 下载（带进度） ----------
  const res = await fetch(inp.objUrl);
  if (!res.ok) throw new Error(`OBJ 读取失败 ${res.status} ${inp.objUrl}`);
  const total = +(res.headers.get('content-length') || 0);
  const reader = res.body!.getReader();
  const chunks: Uint8Array[] = [];
  let got = 0, lastPost = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value); got += value.length;
    if (performance.now() - lastPost > 100) { post({ type: 'progress', stage: '读取 OBJ', loaded: got, total }); lastPost = performance.now(); }
  }
  const buf = new Uint8Array(got);
  { let o = 0; for (const c of chunks) { buf.set(c, o); o += c.length; } }
  ms.download = performance.now() - t0; t0 = performance.now();
  post({ type: 'progress', stage: '解析 OBJ', loaded: got, total: got });

  // ---------- 解析 ----------
  let V = new Float32Array(1 << 20), nV = 0;
  let Fi = new Uint32Array(1 << 21), nF = 0;
  let FM = new Uint16Array(1 << 20);
  const mtlNames: string[] = [];
  let curMtl = 0;
  const growV = () => { const n = new Float32Array(V.length * 2); n.set(V); V = n; };
  const growF = () => { const n = new Uint32Array(Fi.length * 2); n.set(Fi); Fi = n; const m = new Uint16Array(FM.length * 2); m.set(FM); FM = m; };
  const N = buf.length;
  let i = 0;
  const poly: number[] = [];
  const skipWS = () => { while (i < N && (buf[i] === 32 || buf[i] === 9)) i++; };
  const toEOL = () => { while (i < N && buf[i] !== 10) i++; i++; };
  const readFloat = (): number => {
    skipWS();
    let sign = 1;
    if (buf[i] === 45) { sign = -1; i++; } else if (buf[i] === 43) i++;
    let v = 0;
    while (i < N && buf[i] >= 48 && buf[i] <= 57) { v = v * 10 + (buf[i] - 48); i++; }
    if (buf[i] === 46) {
      i++; let f = 0.1;
      while (i < N && buf[i] >= 48 && buf[i] <= 57) { v += (buf[i] - 48) * f; f *= 0.1; i++; }
    }
    if (buf[i] === 101 || buf[i] === 69) {
      i++; let es = 1; if (buf[i] === 45) { es = -1; i++; } else if (buf[i] === 43) i++;
      let e = 0; while (i < N && buf[i] >= 48 && buf[i] <= 57) { e = e * 10 + (buf[i] - 48); i++; }
      v *= Math.pow(10, es * e);
    }
    return sign * v;
  };
  const readWord = () => { skipWS(); const s = i; while (i < N && buf[i] !== 10 && buf[i] !== 13 && buf[i] !== 32 && buf[i] !== 9) i++; return new TextDecoder().decode(buf.subarray(s, i)); };
  let progressAt = 0;
  while (i < N) {
    const c = buf[i];
    if (c === 118 && (buf[i + 1] === 32 || buf[i + 1] === 9)) { // "v "
      i += 2;
      if (nV * 3 + 3 > V.length) growV();
      V[nV * 3] = readFloat(); V[nV * 3 + 1] = readFloat(); V[nV * 3 + 2] = readFloat(); nV++;
      toEOL();
    } else if (c === 102 && (buf[i + 1] === 32 || buf[i + 1] === 9)) { // "f "
      i += 2; poly.length = 0;
      for (;;) {
        skipWS();
        if (i >= N || buf[i] === 10 || buf[i] === 13) break;
        let s = 1; if (buf[i] === 45) { s = -1; i++; }
        let v = 0; while (i < N && buf[i] >= 48 && buf[i] <= 57) { v = v * 10 + (buf[i] - 48); i++; }
        while (i < N && buf[i] !== 32 && buf[i] !== 9 && buf[i] !== 10 && buf[i] !== 13) i++; // 跳过 /vt/vn
        poly.push(s < 0 ? nV - v : v - 1);
      }
      for (let k = 1; k + 1 < poly.length; k++) {
        if (nF * 3 + 3 > Fi.length) growF();
        Fi[nF * 3] = poly[0]; Fi[nF * 3 + 1] = poly[k]; Fi[nF * 3 + 2] = poly[k + 1]; FM[nF] = curMtl; nF++;
      }
      toEOL();
    } else if (c === 117 && buf[i + 1] === 115 && buf[i + 2] === 101 && buf[i + 3] === 109) { // usemtl
      i += 6; const name = readWord();
      let k = mtlNames.indexOf(name); if (k < 0) { k = mtlNames.length; mtlNames.push(name); }
      curMtl = k; toEOL();
    } else toEOL();
    if (i - progressAt > 4_000_000) { progressAt = i; post({ type: 'progress', stage: '解析 OBJ', loaded: i, total: N }); }
  }
  ms.parse = performance.now() - t0; t0 = performance.now();

  // ---------- 连通分量（并查集，根 = 分量最小顶点序号 → 编号与 numpy 标签传播一致） ----------
  post({ type: 'progress', stage: '连通分量', loaded: 0, total: 1 });
  const parent = new Int32Array(nV);
  for (let k = 0; k < nV; k++) parent[k] = k;
  const find = (x: number) => { while (parent[x] !== x) { parent[x] = parent[parent[x]]; x = parent[x]; } return x; };
  const union = (a: number, b: number) => { const ra = find(a), rb = find(b); if (ra === rb) return; if (ra < rb) parent[rb] = ra; else parent[ra] = rb; };
  for (let f = 0; f < nF; f++) { union(Fi[f * 3], Fi[f * 3 + 1]); union(Fi[f * 3], Fi[f * 3 + 2]); }
  const comp = new Int32Array(nV);
  let nC = 0;
  for (let k = 0; k < nV; k++) { const r = find(k); comp[k] = r === k ? nC++ : comp[r]; }
  const compFaces = new Int32Array(nC), compVerts = new Int32Array(nC);
  for (let k = 0; k < nV; k++) compVerts[comp[k]]++;
  for (let f = 0; f < nF; f++) compFaces[comp[Fi[f * 3]]]++;
  ms.components = performance.now() - t0; t0 = performance.now();

  // ---------- 与部件映射核对 ----------
  const issues: string[] = [];
  const idOf = new Int32Array(nC).fill(-1);
  let matched = 0;
  const pm = inp.partmap;
  if (pm) {
    if (pm.vertexCount !== nV) issues.push(`顶点数 ${nV} ≠ 映射 ${pm.vertexCount}`);
    if (pm.faceCount !== nF) issues.push(`三角面 ${nF} ≠ 映射 ${pm.faceCount}`);
    if (pm.componentCount !== nC) issues.push(`连通分量 ${nC} ≠ 映射 ${pm.componentCount}`);
    for (const e of pm.components) {
      if (e.c >= nC) { issues.push(`分量 ${e.c} 不存在`); continue; }
      if (compFaces[e.c] !== e.faces || compVerts[e.c] !== e.vertices) { issues.push(`分量 ${e.c}（零件 ${e.id}）面/顶点 ${compFaces[e.c]}/${compVerts[e.c]} ≠ ${e.faces}/${e.vertices}`); continue; }
      idOf[e.c] = e.id; matched++;
    }
  } else issues.push('没有部件映射：零件按分量编号显示（1000+分量号），未核验');
  const ok = !!pm && issues.length === 0;
  for (let c = 0; c < nC; c++) if (idOf[c] < 0) idOf[c] = 1000 + c;

  // ---------- 编辑层：删除面 ----------
  const removed = new Uint8Array(nF);
  let nRemoved = 0;
  if (ok) for (const [a, b] of inp.removeFaces) for (let f = a; f < Math.min(b, nF); f++) { removed[f] = 1; nRemoved++; }

  // ---------- 按零件分桶 ----------
  const partFaces = new Map<number, number[]>();
  for (let f = 0; f < nF; f++) {
    if (removed[f]) continue;
    const c = comp[Fi[f * 3]];
    if (compFaces[c] === 0) continue;
    let L = partFaces.get(c); if (!L) { L = []; partFaces.set(c, L); } L.push(f);
  }
  const { order, sign, offset, scale } = inp.frame;
  const parts: WorkerPart[] = [];
  const transfer: Transferable[] = [];
  let done = 0;
  for (const [c, faces] of partFaces) {
    faces.sort((a, b) => FM[a] - FM[b] || a - b);
    const nT = faces.length;
    const pos = new Float32Array(nT * 9);
    const groups: WorkerPart['groups'] = [];
    for (let k = 0; k < nT; k++) {
      const f = faces[k];
      if (!groups.length || groups[groups.length - 1].mtl !== FM[f]) groups.push({ start: k * 3, count: 0, mtl: FM[f] });
      groups[groups.length - 1].count += 3;
      for (let j = 0; j < 3; j++) {
        const v = Fi[f * 3 + j] * 3, o = k * 9 + j * 3;
        pos[o] = (sign[0] * V[v + order[0]] + offset[0]) * scale;
        pos[o + 1] = (sign[1] * V[v + order[1]] + offset[1]) * scale;
        pos[o + 2] = (sign[2] * V[v + order[2]] + offset[2]) * scale;
      }
    }
    // 镜像（det<0）时翻转绕序，保证法线朝外
    if (sign[0] * sign[1] * sign[2] * permSign(order) < 0) for (let k = 0; k < nT; k++) swapCorner(pos, k);
    const nor = creasedAreaNormals(pos, inp.creaseDeg);
    if (inp.smoothTop.includes(idOf[c])) smoothTopNormals(pos, nor);
    parts.push({ id: idOf[c], c, positions: pos, normals: nor, groups, faces: nT });
    transfer.push(pos.buffer, nor.buffer);
    done++;
    if (done % 8 === 0) post({ type: 'progress', stage: '计算法线', loaded: done, total: partFaces.size });
  }
  ms.geometry = performance.now() - t0;
  const out: WorkerOut = {
    type: 'done', parts, mtlNames,
    stats: { bytes: got, vertices: nV, faces: nF, components: nC, removedFaces: nRemoved, ms },
    validation: { ok, issues: issues.slice(0, 30), matched },
  };
  post(out, transfer);
}

function permSign(o: [number, number, number]) {
  // 置换奇偶：(0,1,2) 偶；交换一次为奇
  let s = 1; const a = [...o];
  for (let i = 0; i < 3; i++) for (let j = i + 1; j < 3; j++) if (a[i] > a[j]) s = -s;
  return s;
}
function swapCorner(p: Float32Array, k: number) {
  const o = k * 9;
  for (let j = 0; j < 3; j++) { const t = p[o + 3 + j]; p[o + 3 + j] = p[o + 6 + j]; p[o + 6 + j] = t; }
}

// 面积加权 + 折角阈值顶点法线（功能演示工程 product.js 同算法；按零件包围盒相对量化，避免大数哈希精度问题）
function creasedAreaNormals(pos: Float32Array, creaseDeg: number) {
  const nTri = pos.length / 9;
  const fn = new Float32Array(nTri * 3), un = new Float32Array(nTri * 3);
  let mnx = Infinity, mny = Infinity, mnz = Infinity;
  for (let k = 0; k < pos.length; k += 3) { if (pos[k] < mnx) mnx = pos[k]; if (pos[k + 1] < mny) mny = pos[k + 1]; if (pos[k + 2] < mnz) mnz = pos[k + 2]; }
  for (let t = 0; t < nTri; t++) {
    const o = t * 9;
    const ax = pos[o + 3] - pos[o], ay = pos[o + 4] - pos[o + 1], az = pos[o + 5] - pos[o + 2];
    const bx = pos[o + 6] - pos[o], by = pos[o + 7] - pos[o + 1], bz = pos[o + 8] - pos[o + 2];
    const nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx;
    const l = Math.hypot(nx, ny, nz) || 1e-30;
    fn[t * 3] = nx; fn[t * 3 + 1] = ny; fn[t * 3 + 2] = nz;
    un[t * 3] = nx / l; un[t * 3 + 1] = ny / l; un[t * 3 + 2] = nz / l;
  }
  const nC = nTri * 3, Q = 1e5; // 10µm
  const head = new Map<number, number>(), next = new Int32Array(nC).fill(-1);
  for (let c = 0; c < nC; c++) {
    const X = Math.round((pos[c * 3] - mnx) * Q), Y = Math.round((pos[c * 3 + 1] - mny) * Q), Z = Math.round((pos[c * 3 + 2] - mnz) * Q);
    const key = (X * 65536 + Y) * 65536 + Z;
    const h = head.get(key);
    if (h !== undefined) next[c] = h;
    head.set(key, c);
  }
  const first = new Int32Array(nC);
  for (const h of head.values()) for (let c = h; c !== -1; c = next[c]) first[c] = h;
  const cosT = Math.cos((creaseDeg * Math.PI) / 180);
  const out = new Float32Array(nC * 3);
  for (let c = 0; c < nC; c++) {
    const t = (c / 3) | 0;
    let sx = 0, sy = 0, sz = 0;
    for (let d = first[c]; d !== -1; d = next[d]) {
      const u = (d / 3) | 0;
      if (un[t * 3] * un[u * 3] + un[t * 3 + 1] * un[u * 3 + 1] + un[t * 3 + 2] * un[u * 3 + 2] >= cosT) { sx += fn[u * 3]; sy += fn[u * 3 + 1]; sz += fn[u * 3 + 2]; }
    }
    const l = Math.hypot(sx, sy, sz) || 1;
    out[c * 3] = sx / l; out[c * 3 + 1] = sy / l; out[c * 3 + 2] = sz / l;
  }
  return out;
}

// 玻璃顶面：对朝上的顶点做 4 次多项式 y=f(x,z) 最小二乘拟合，用解析法线替换（消除 CAD 三角化在镜面反光上的波纹；只改法线）
function smoothTopNormals(p: Float32Array, n: Float32Array) {
  const Nn = p.length / 3, s = 0.12;
  const basis = (x: number, z: number) => [1, x, z, x * x, x * z, z * z, x ** 3, x * x * z, x * z * z, z ** 3, x ** 4, x ** 3 * z, x * x * z * z, x * z ** 3, z ** 4];
  const dbx = (x: number, z: number) => [0, 1, 0, 2 * x, z, 0, 3 * x * x, 2 * x * z, z * z, 0, 4 * x ** 3, 3 * x * x * z, 2 * x * z * z, z ** 3, 0];
  const dbz = (x: number, z: number) => [0, 0, 1, 0, x, 2 * z, 0, x * x, 2 * x * z, 3 * z * z, 0, x ** 3, 2 * x * x * z, 3 * x * z * z, 4 * z ** 3];
  const K = 15, A = Array.from({ length: K }, () => new Float64Array(K)), b = new Float64Array(K);
  for (let i = 0; i < Nn; i++) {
    if (n[i * 3 + 1] < 0.97) continue;
    const x = p[i * 3] / s, z = p[i * 3 + 2] / s, y = p[i * 3 + 1] / s, f = basis(x, z);
    for (let r = 0; r < K; r++) { b[r] += f[r] * y; for (let c = 0; c < K; c++) A[r][c] += f[r] * f[c]; }
  }
  for (let c = 0; c < K; c++) {
    let m = c; for (let r = c + 1; r < K; r++) if (Math.abs(A[r][c]) > Math.abs(A[m][c])) m = r;
    [A[c], A[m]] = [A[m], A[c]]; [b[c], b[m]] = [b[m], b[c]];
    if (Math.abs(A[c][c]) < 1e-12) return;
    for (let r = 0; r < K; r++) if (r !== c) { const k = A[r][c] / A[c][c]; for (let q = c; q < K; q++) A[r][q] -= k * A[c][q]; b[r] -= k * b[c]; }
  }
  const coef = Array.from(b, (v, i) => v / A[i][i]);
  for (let i = 0; i < Nn; i++) {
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
}
