// 数值检查：落桶缓存各帧，衣物顶点与产品（内桶以外零件）表面的接近/穿插。只读，不改任何文件。
// 方法：取产品非内桶零件在桶口区域（y 0.24–0.50、r<0.22）的顶点建空间哈希；衣物顶点若距产品顶点 <2.5mm 记为“接触”，
// 若位于桶口白圈内缘半径之外且低于白圈顶面记为“疑似穿插”。用法：node adweb/tools/rim_check.mjs
import { chromium } from 'playwright-core';
import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os';
const BASE = process.env.ADWEB_BASE || 'http://127.0.0.1:5291';   // 渲染请指向固定版本服务（adweb/serve_frozen.mjs，默认 5292）
const base = path.join(os.homedir(), 'Library/Caches/ms-playwright'); const d = fs.readdirSync(base).sort().reverse().find((x) => x.startsWith('chromium-'));
const browser = await chromium.launch({ executablePath: path.join(base, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'), headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 270, height: 480 } });
await page.goto(BASE + '/adweb/index.html?w=270&h=480&mode=render');
await page.waitForFunction(() => window.__ad?.ready || window.__ad?.error, null, { timeout: 180000 });
const res = await page.evaluate(() => {
  const { eng, garments, THREE } = window.__ad.dbg;
  eng.lid.set(95); eng.basket.set(0); eng.root.updateMatrixWorld(true);
  const basketIds = new Set(eng.def.rig.basket.parts), lidIds = new Set(eng.def.rig.lid.parts);
  const cell = 0.005, H = new Map(); const key = (x, y, z) => `${Math.floor(x / cell)},${Math.floor(y / cell)},${Math.floor(z / cell)}`;
  const v = new THREE.Vector3(); const prof = {};
  for (const [id, m] of eng.parts) {
    if (basketIds.has(id)) continue;
    const pos = m.geometry.attributes.position, M = m.matrixWorld;
    for (let i = 0; i < pos.count; i++) {
      v.fromBufferAttribute(pos, i).applyMatrix4(M);
      const r = Math.hypot(v.x, v.z); if (v.y < 0.24 || v.y > 0.5 || r > 0.22) continue;
      const k = key(v.x, v.y, v.z); if (!H.has(k)) H.set(k, []); H.get(k).push([v.x, v.y, v.z, id]);
      if (!lidIds.has(id)) { const b = Math.round(v.y * 200) / 200; prof[b] = Math.min(prof[b] ?? 9, r); }
    }
  }
  const C = garments.clips.get('pilot'), n = C.data.length / C.frames;
  const out = [];
  for (let f = 0; f < 60; f++) {
    const P = C.data.subarray(f * n, f * n + n); let near = 0, ids = {}, minD = 9;
    for (let i = 0; i < n; i += 3) {
      const x = P[i], y = P[i + 1], z = P[i + 2]; if (y < 0.24 || y > 0.5) continue;
      for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (let c = -1; c <= 1; c++) {
        const L = H.get(`${Math.floor(x / cell) + a},${Math.floor(y / cell) + b},${Math.floor(z / cell) + c}`); if (!L) continue;
        for (const q of L) { const dd = Math.hypot(q[0] - x, q[1] - y, q[2] - z); if (dd < minD) minD = dd; if (dd < 0.0025) { near++; ids[q[3]] = (ids[q[3]] || 0) + 1; } }
      }
    }
    out.push({ f: f + 1, t: +(f / 30).toFixed(2), near, parts: ids, minDist_mm: +(minD * 1000).toFixed(1) });
  }
  const profile = Object.entries(prof).map(([y, r]) => [+y, +r.toFixed(4)]).sort((a, b) => a[0] - b[0]);
  return { out, profile };
});
console.log('非盖零件在桶口区域的最小半径（y → r）：', JSON.stringify(res.profile.filter((p) => p[0] >= 0.27 && p[0] <= 0.36)));
for (const o of res.out) if (o.f % 2 === 1 || o.near) console.log(o.f, o.t, 'near', o.near, 'minDist', o.minDist_mm, 'mm', JSON.stringify(o.parts));
await browser.close();
