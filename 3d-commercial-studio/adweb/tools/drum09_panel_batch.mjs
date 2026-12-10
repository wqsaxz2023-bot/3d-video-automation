// 批量导出 0.9kg 门玻璃显示贴图（一个浏览器会话）。用法：node adweb/tools/drum09_panel_batch.mjs <panel_states.json> <输出目录>
// panel_states.json = [{file, st}]；已存在的文件跳过（不覆盖）。需要 adweb 预览服务（默认 127.0.0.1:5291）。
import { chromium } from 'playwright-core';
import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os';
const [list, outDir] = process.argv.slice(2);
const items = JSON.parse(fs.readFileSync(list, 'utf8'));
fs.mkdirSync(outDir, { recursive: true });
const base = path.join(os.homedir(), 'Library/Caches/ms-playwright');
const exe = fs.readdirSync(base).sort().reverse().filter((d) => d.startsWith('chromium-')).map((d) => path.join(base, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')).find((p) => fs.existsSync(p));
const b = await chromium.launch({ executablePath: exe, headless: true });
const p = await b.newPage();
p.on('pageerror', (e) => { console.error('pageerror', e.message); process.exitCode = 1; });
let n = 0;
for (const { file, st } of items) {
  const out = path.join(outDir, file);
  if (fs.existsSync(out)) continue;
  await p.goto(`${process.env.ADWEB_BASE || 'http://127.0.0.1:5291'}/adweb/drum09_panel.html?st=${encodeURIComponent(JSON.stringify(st))}`);
  await p.waitForFunction(() => window.__png, null, { timeout: 30000 });
  const url = await p.evaluate(() => window.__png);
  fs.writeFileSync(out, Buffer.from(url.split(',')[1], 'base64')); n++;
}
console.log('写出', n, '/', items.length); await b.close();
