// 面板图标核查：每个程序依次设为选中，分别在 isolateIconErase 关/开下绘制发光层，统计差异像素与范围，并输出图标区裁切对比图。只读。
// 用法：node adweb/tools/panel_icon_check.mjs <输出目录>
import { chromium } from 'playwright-core';
import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os';
const BASE = process.env.ADWEB_BASE || 'http://127.0.0.1:5291';   // 渲染请指向固定版本服务（adweb/serve_frozen.mjs，默认 5292）
const OUT = process.argv[2]; fs.mkdirSync(OUT, { recursive: true });
const base = path.join(os.homedir(), 'Library/Caches/ms-playwright'); const d = fs.readdirSync(base).sort().reverse().find((x) => x.startsWith('chromium-'));
const browser = await chromium.launch({ executablePath: path.join(base, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'), headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 270, height: 480 } });
await page.goto(BASE + '/adweb/index.html?w=270&h=480&mode=render');
await page.waitForFunction(() => window.__ad?.ready || window.__ad?.error, null, { timeout: 180000 });
const res = await page.evaluate(() => {
  const { eng, PANEL_OPTS } = window.__ad.dbg; const cv = eng.panel.panels.lid.canvas; const N = cv.width, L = 240, k = N / L;
  const grab = (flag, active) => { PANEL_OPTS.isolateIconErase = flag; eng.panel.set('lid', { on: false }); eng.panel.set('lid', { on: true, active, digits: '1:06' }); return cv.getContext('2d').getImageData(0, 0, N, N).data.slice(); };
  const icons = { std: [-59.5, 3.0], fast: [-48.1, 39.7], soak: [-18.2, 60.8], heat45: [18.3, 60.8], heat95: [48.9, 38.3], spin: [59.9, 3.0] };
  const out = {}, crops = {};
  for (const a of Object.keys(icons)) {
    const A = grab(false, a), B = grab(true, a); let n = 0, x0 = N, y0 = N, x1 = 0, y1 = 0, maxd = 0;
    for (let i = 0; i < A.length; i += 4) { const dd = Math.abs(A[i] - B[i]) + Math.abs(A[i + 1] - B[i + 1]) + Math.abs(A[i + 2] - B[i + 2]); if (dd > 6) { n++; const p = i / 4, x = p % N, y = (p / N) | 0; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); maxd = Math.max(maxd, dd); } }
    const mm = (px) => +((px - N / 2) / k).toFixed(1);
    out[a] = { diffPixels: n, bbox_mm: n ? { u: [mm(x0), mm(x1)], v: [-mm(y1), -mm(y0)] } : null, maxDiff: maxd };
    // 选中图标附近裁切（关 / 开）
    const [u, v] = icons[a], cx = N / 2 + u * k, cy = N / 2 - (v - 4.3) * k, s = 22 * k;
    const c2 = document.createElement('canvas'); c2.width = 2 * s; c2.height = s; const g2 = c2.getContext('2d');
    for (const [j, D] of [[0, A], [1, B]]) { const im = new ImageData(new Uint8ClampedArray(D), N, N); const t = document.createElement('canvas'); t.width = N; t.height = N; t.getContext('2d').putImageData(im, 0, 0); g2.drawImage(t, cx - s / 2, cy - s / 2, s, s, j * s, 0, s, s); }
    crops[a] = c2.toDataURL('image/png');
  }
  PANEL_OPTS.isolateIconErase = true; eng.panel.set('lid', { on: false });
  return { out, crops };
});
console.log(JSON.stringify(res.out, null, 1));
for (const [a, u] of Object.entries(res.crops)) fs.writeFileSync(path.join(OUT, `icon_${a}_关vs开.png`), Buffer.from(u.split(',')[1], 'base64'));
await browser.close();
