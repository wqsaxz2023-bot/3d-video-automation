// 路径追踪序列闪烁验证（最小）：在固定版本上沿一段缓推机位渲染 N 帧，每帧先截原始累积图、再截页面降噪图；
// 帧间闪烁指标 = 相邻两帧下采样亮度的平均绝对差（缓推位移很小，差异主要来自逐帧独立的噪点/降噪波动），原始 vs 降噪对比。
// 用法：ADWEB_BASE=http://127.0.0.1:5292 node adweb/tools/pt_flicker.mjs <新目录> <帧数> <w> <h> <spp> <sigma,kSigma,threshold>
import { chromium } from 'playwright-core';
import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os';
const BASE = process.env.ADWEB_BASE || 'http://127.0.0.1:5291';
const [OUT, N = '12', W = '540', H = '960', SPP = '48', DN = '5,1,0.03', MODE = 'push'] = process.argv.slice(2);   // MODE=static：机位固定，只看噪点/降噪的帧间波动
if (fs.existsSync(OUT)) { console.error('目录已存在，不覆盖：', OUT); process.exit(1); }
fs.mkdirSync(OUT, { recursive: true });
const base = path.join(os.homedir(), 'Library/Caches/ms-playwright'); const d = fs.readdirSync(base).sort().reverse().find((x) => x.startsWith('chromium-'));
const browser = await chromium.launch({ executablePath: path.join(base, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'), headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: +W, height: +H } });
const logs = []; page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) logs.push(`[console.${m.type()}] ${m.text()}`); });
page.on('response', (r) => { if (r.status() >= 400) logs.push(`[http ${r.status()}] ${r.url()}`); });
await page.goto(`${BASE}/adweb/hero.html?w=${W}&h=${H}&hud=0&manual=1&exp=0.85`);
await page.waitForFunction(() => window.__hero && (window.__hero.ready || window.__hero.error), null, { timeout: 300000, polling: 500 });
const [sg, ks, th] = DN.split(',').map(Number);
const A = { pos: [0.16, 0.50, 1.26], target: [-0.09, 0.29, -0.10] }, B = { pos: [0.12, 0.49, 1.20], target: [-0.09, 0.29, -0.10] };   // k9 前 6cm 缓推
const lum = () => page.evaluate(() => { const c = document.querySelector('#stage canvas'); const t = document.createElement('canvas'); t.width = 135; t.height = 240; const g = t.getContext('2d'); g.drawImage(c, 0, 0, 135, 240); const p = g.getImageData(0, 0, 135, 240).data; const o = []; for (let i = 0; i < p.length; i += 4) o.push(0.2126 * p[i] + 0.7152 * p[i + 1] + 0.0722 * p[i + 2]); return o; });
const prev = { raw: null, dn: null }, diffs = { raw: [], dn: [] }, rows = [];
for (let i = 0; i < +N; i++) {
  const u = MODE === 'static' ? 1 : i / Math.max(1, +N - 1), L = (a, b) => a.map((x, k) => x + (b[k] - x) * u);
  const cam = { pos: L(A.pos, B.pos), target: L(A.target, B.target), fov: 42, focus: 1.2, fStop: 4.0 };
  const t = await page.evaluate(([c, s]) => window.__hero.renderShot(c, s, 0), [cam, +SPP]);
  await page.screenshot({ path: path.join(OUT, `raw_${String(i + 1).padStart(3, '0')}.png`) });
  const lr = await lum();
  await page.evaluate(([a, b, c]) => window.__hero.denoise(a, b, c), [sg, ks, th]);
  await page.screenshot({ path: path.join(OUT, `dn_${String(i + 1).padStart(3, '0')}.png`) });
  const ld = await lum();
  for (const [k, v] of [['raw', lr], ['dn', ld]]) { if (prev[k]) diffs[k].push(v.reduce((s, x, j) => s + Math.abs(x - prev[k][j]), 0) / v.length); prev[k] = v; }
  rows.push({ frame: i + 1, ...t }); console.log(`帧 ${i + 1}/${N} 采样 ${t.sampleMs}ms reset后=${t.samplesAfterReset} 亮度 ${t.stats.mean}`);
}
const avg = (a) => a.reduce((s, x) => s + x, 0) / a.length;
const rep = { mode: MODE, w: +W, h: +H, spp: +SPP, denoise: { sigma: sg, kSigma: ks, threshold: th }, frames: rows, flicker: { rawMeanAbsDiff: +avg(diffs.raw).toFixed(3), dnMeanAbsDiff: +avg(diffs.dn).toFixed(3), raw: diffs.raw.map((x) => +x.toFixed(3)), dn: diffs.dn.map((x) => +x.toFixed(3)) }, logs };
fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(rep, null, 1));
console.log('帧间平均绝对差（0–255）：原始', rep.flicker.rawMeanAbsDiff, ' 降噪', rep.flicker.dnMeanAbsDiff, ' 日志', logs.length, '条');
await browser.close();
