// 在已有缓存里找桶内衣物最易辨认的时刻：固定开盖俯拍机位，逐个缓存时刻截图（只换帧，不改形状）。
// 用法：node adweb/tools/pose_scan.mjs <输出目录> <clip> <tc,tc,...>
import { chromium } from 'playwright-core';
import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os';
const BASE = process.env.ADWEB_BASE || 'http://127.0.0.1:5291';   // 渲染请指向固定版本服务（adweb/serve_frozen.mjs，默认 5292）
const [OUT, CLIP, LIST, CAM] = process.argv.slice(2);   // CAM（可选）：'px,py,pz,tx,ty,tz,fov' 覆盖机位 fs.mkdirSync(OUT, { recursive: true });
const base = path.join(os.homedir(), 'Library/Caches/ms-playwright'); const d = fs.readdirSync(base).sort().reverse().find((x) => x.startsWith('chromium-'));
const browser = await chromium.launch({ executablePath: path.join(base, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'), headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 360, height: 640 } });
await page.goto(BASE + '/adweb/index.html?w=360&h=640&mode=render&captions=0');
await page.waitForFunction(() => window.__ad?.ready || window.__ad?.error, null, { timeout: 180000 });
for (const tc of LIST.split(',').map(Number)) {
  // S3b 的机位/光线/开盖，衣物换成指定缓存帧（renderAt 读取 _force）
  await page.evaluate(async ([clip, tc, cam]) => { window.__ad._force = { kind: 'clip', clip, tc }; window.__ad._cam = cam; await window.__ad.renderAt(9.0); }, [CLIP, tc, CAM ? CAM.split(',').map(Number) : null]);
  await page.screenshot({ path: path.join(OUT, `t${tc.toFixed(2).replace('.', '_')}.png`) });
}
await browser.close();
