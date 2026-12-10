// 外观对齐（只读测试）：用路径追踪静帧的同一机位渲染实时画面（t 时刻，_cam 覆盖机位），并统计几个区域的平均颜色，与静帧对比。
// 用法：node adweb/tools/look_match.mjs <输出目录> <静帧.png> <t> <px,py,pz,tx,ty,tz,fov> [额外查询参数]
import { chromium } from 'playwright-core';
import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os';
const BASE = process.env.ADWEB_BASE || 'http://127.0.0.1:5291';
const [OUT, STILL, T, CAM, EXTRA = ''] = process.argv.slice(2);
fs.mkdirSync(OUT, { recursive: true });
const base = path.join(os.homedir(), 'Library/Caches/ms-playwright'); const d = fs.readdirSync(base).sort().reverse().find((x) => x.startsWith('chromium-'));
const browser = await chromium.launch({ executablePath: path.join(base, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'), headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 540, height: 960 } });
await page.goto(`${BASE}/adweb/index.html?w=540&h=960&mode=render&captions=0&${EXTRA}`);
await page.waitForFunction(() => window.__ad?.ready || window.__ad?.error, null, { timeout: 180000 });
await page.evaluate(async ([t, cam]) => { window.__ad._cam = cam; await window.__ad.renderAt(t); }, [+T, CAM.split(',').map(Number)]);
const shot = path.join(OUT, `raster_${EXTRA.replace(/[^a-z0-9]+/gi, '_') || 'base'}.png`);
await page.screenshot({ path: shot });
// 区域统计：在页面里读两张图（实时截图、静帧缩到 540×960）
const regions = { 墙面右上: [380, 140, 120, 160], 机身: [250, 560, 90, 120], 台面前: [200, 860, 140, 60], 盖面: [250, 450, 80, 30] };
const stats = await page.evaluate(async ([a, b, R]) => {
  const load = (src) => new Promise((res) => { const im = new Image(); im.onload = () => res(im); im.src = src; });
  const out = {};
  for (const [k, src] of [['实时', a], ['静帧', b]]) {
    const im = await load(src); const c = document.createElement('canvas'); c.width = 540; c.height = 960; const g = c.getContext('2d'); g.drawImage(im, 0, 0, 540, 960);
    out[k] = {}; for (const [n, [x, y, w, h]] of Object.entries(R)) { const p = g.getImageData(x, y, w, h).data; const s = [0, 0, 0]; for (let i = 0; i < p.length; i += 4) { s[0] += p[i]; s[1] += p[i + 1]; s[2] += p[i + 2]; } const m = p.length / 4; out[k][n] = s.map((v) => Math.round(v / m)); }
  }
  return out;
}, ['data:image/png;base64,' + fs.readFileSync(shot).toString('base64'), 'data:image/png;base64,' + fs.readFileSync(STILL).toString('base64'), regions]);
console.log(JSON.stringify(stats));
await browser.close();
