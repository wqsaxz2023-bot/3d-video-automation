// 逐帧渲染：Playwright 打开 adweb 页面，逐帧调用 window.__ad.renderAt(t) 后截取画面（含 HTML 字卡层），已存在的帧跳过（可断点续渲）。
// 用法：
//   node adweb/render.mjs --out <目录> [--w 540 --h 960] [--fps 24] [--from 0 --to 30] [--times 1.2,4,9.5] [--captions 0] [--wash w250] [--q 'sample=drop'] [--jpg] [--page tech.html]
// 需要 adweb 预览服务在 127.0.0.1:5291 运行（node node_modules/vite/bin/vite.js --config adweb/vite.config.ts）。
import { chromium } from 'playwright-core';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
const BASE = process.env.ADWEB_BASE || 'http://127.0.0.1:5291';   // 渲染请指向固定版本服务（adweb/serve_frozen.mjs，默认 5292）

const A = process.argv.slice(2);
const arg = (n, d) => { const i = A.indexOf('--' + n); return i < 0 ? d : (A[i + 1]?.startsWith('--') || A[i + 1] === undefined ? true : A[i + 1]); };
const OUT = path.resolve(arg('out', 'build/adweb/frames'));
const W = +arg('w', 540), H = +arg('h', 960), FPS = +arg('fps', 24);
const FROM = +arg('from', 0), TO = +arg('to', 30);
const TIMES = arg('times', null);
const JPG = !!arg('jpg', false);
const PAGE = String(arg('page', 'index.html'));   // --page tech.html：0.7kg 科技感短片（默认仍是家居短片 index.html）
const query = new URLSearchParams({ w: W, h: H, mode: 'render', captions: arg('captions', '1'), ...(arg('wash', null) ? { wash: arg('wash') } : {}) });
// --q 'a=1&b=2'：额外的页面查询参数（例如 sample=drop 投放小样）
for (const [k, v] of new URLSearchParams(String(arg('q', '')))) query.set(k, v);
fs.mkdirSync(OUT, { recursive: true });

function chromiumExe() {
  const base = path.join(os.homedir(), 'Library/Caches/ms-playwright');
  for (const d of fs.readdirSync(base).sort().reverse()) {
    if (!d.startsWith('chromium-')) continue;
    const p = path.join(base, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing');
    if (fs.existsSync(p)) return p;
  }
  throw new Error('找不到 Playwright Chromium');
}

const list = TIMES
  ? String(TIMES).split(',').map((s) => ({ t: +s, name: `t${(+s).toFixed(2).replace('.', '_')}` }))
  : Array.from({ length: Math.round((TO - FROM) * FPS) }, (_, i) => ({ t: FROM + i / FPS, name: String(Math.round(FROM * FPS) + i + 1).padStart(4, '0') }));

const browser = await chromium.launch({ executablePath: chromiumExe(), headless: true,
  args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-background-timer-throttling', '--disable-renderer-backgrounding'] });
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
const pageLogs = [];
page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) { const l = `[console.${m.type()}] ${m.text()}`; pageLogs.push(l); console.log(l); } });
page.on('response', (r) => { if (r.status() >= 400) { const l = `[http ${r.status()}] ${r.url()}`; pageLogs.push(l); console.log(l); } });
page.on('pageerror', (e) => { const l = `[pageerror] ${e.message}`; pageLogs.push(l); console.log(l); });
await page.goto(`${BASE}/adweb/${PAGE}?${query}`);
await page.waitForFunction(() => window.__ad && (window.__ad.ready || window.__ad.error), null, { timeout: 180000 });
const err = await page.evaluate(() => window.__ad.error);
if (err) { console.error('页面出错：', err); await browser.close(); process.exit(1); }
const info = await page.evaluate(() => window.__ad.info);
fs.writeFileSync(path.join(OUT, '_info.json'), JSON.stringify({ base: BASE, query: Object.fromEntries(query), info, renderedAt: new Date().toISOString() }, null, 1));

const t0 = Date.now(); let done = 0;
for (const f of list) {
  const file = path.join(OUT, f.name + (JPG ? '.jpg' : '.png'));
  if (fs.existsSync(file)) continue;   // 已存在的帧一律不覆盖；重渲染请用新的输出目录
  await page.evaluate((t) => window.__ad.renderAt(t), f.t);
  await page.screenshot({ path: file + '.tmp', type: JPG ? 'jpeg' : 'png', quality: JPG ? 92 : undefined, clip: { x: 0, y: 0, width: W, height: H } });
  fs.renameSync(file + '.tmp', file);
  done++;
  if (done % 24 === 0) console.log(`${f.name}  t=${f.t.toFixed(2)}s  ${((Date.now() - t0) / done / 1000).toFixed(2)} 秒/帧`);
}
console.log(`完成 ${done} 帧，用时 ${((Date.now() - t0) / 1000).toFixed(1)} 秒 → ${OUT}`);
fs.writeFileSync(path.join(OUT, '_logs.json'), JSON.stringify({ base: BASE, frames: done, logs: pageLogs }, null, 1));
console.log(`页面日志 ${pageLogs.length} 条`);
await browser.close();
