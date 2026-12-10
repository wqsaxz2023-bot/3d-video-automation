// 英雄关键帧截图：打开 adweb/hero.html，等路径追踪达到目标采样数后截图。不覆盖已有文件。
// 用法：node adweb/hero_render.mjs <输出.png> [w=1080] [h=1920] [spp=512] [其他查询参数，如 shot=hero&exp=1.0] [降噪版输出.png] [sigma,kSigma,threshold]
import { chromium } from 'playwright-core';
import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os';
const BASE = process.env.ADWEB_BASE || 'http://127.0.0.1:5291';   // 渲染请指向固定版本服务（adweb/serve_frozen.mjs，默认 5292）
const [OUT, W = '1080', H = '1920', SPP = '512', EXTRA = '', DN_OUT = '', DN_PARAM = '5,1,0.03'] = process.argv.slice(2);

if (fs.existsSync(OUT)) { console.error('已存在，不覆盖：', OUT); process.exit(1); }
fs.mkdirSync(path.dirname(OUT), { recursive: true });
const base = path.join(os.homedir(), 'Library/Caches/ms-playwright'); const d = fs.readdirSync(base).sort().reverse().find((x) => x.startsWith('chromium-'));
const browser = await chromium.launch({ executablePath: path.join(base, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'), headless: true,
  args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-background-timer-throttling', '--disable-renderer-backgrounding'] });
const page = await browser.newPage({ viewport: { width: +W, height: +H }, deviceScaleFactor: 1 });
page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) console.log(`[console.${m.type()}]`, m.text()); });
page.on('response', (res) => { if (res.status() >= 400) console.log(`[http ${res.status()}]`, res.url()); });
await page.goto(`${BASE}/adweb/hero.html?w=${W}&h=${H}&spp=${SPP}&hud=0&${EXTRA}`);
const t0 = Date.now();
await page.waitForFunction(() => window.__hero && (window.__hero.done || window.__hero.error), null, { timeout: 1800000, polling: 2000 });
const st = await page.evaluate(() => ({ error: window.__hero.error, samples: window.__hero.samples, seconds: window.__hero.seconds, diag: window.__hero.diag, attrSets: window.__hero.attrSets, lidPx: window.__hero.lidPx }));
if (st.lidPx) console.log('盖面中心像素', JSON.stringify(st.lidPx));
if (st.attrSets) console.log('属性组合', JSON.stringify(st.attrSets));
if (st.diag) console.log('诊断', JSON.stringify(st.diag));
if (st.error) { console.error('页面出错：', st.error); await browser.close(); process.exit(1); }
await page.screenshot({ path: OUT, clip: { x: 0, y: 0, width: +W, height: +H } });
console.log(`完成 ${OUT}  ${st.samples} spp  路径追踪 ${st.seconds?.toFixed(0)} 秒，总 ${((Date.now() - t0) / 1000).toFixed(0)} 秒`);
if (DN_OUT) {
  // 多组参数用 ';' 分隔，第 k 组输出到 <降噪版>_k.png（单组时直接用给定文件名）；同一次采样结果，便于对比
  const sets = DN_PARAM.split(';');
  for (const [k, ps] of sets.entries()) {
    const [sg, ks, th] = ps.split(',').map(Number);
    const out = sets.length > 1 ? DN_OUT.replace(/\.png$/, `_${k + 1}.png`) : DN_OUT;
    if (fs.existsSync(out)) { console.error('已存在，不覆盖：', out); continue; }
    const used = await page.evaluate(([a, b, c]) => window.__hero.denoise(a, b, c), [sg, ks, th]);
    await page.screenshot({ path: out, clip: { x: 0, y: 0, width: +W, height: +H } });
    console.log('降噪版', out, JSON.stringify(used));
  }
}
await browser.close();
