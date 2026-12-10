// 导出 0.9kg 门玻璃显示贴图 PNG（2048²，透明底）。用法：node adweb/tools/drum09_panel_png.mjs <输出.png> '<状态 JSON>'
// 需要 adweb 预览服务（默认 127.0.0.1:5291）。已存在的文件不覆盖。
import { chromium } from 'playwright-core';
import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os';
const [out, st] = process.argv.slice(2);
if (fs.existsSync(out)) { console.error('已存在，不覆盖：', out); process.exit(1); }
const base = path.join(os.homedir(), 'Library/Caches/ms-playwright');
const exe = fs.readdirSync(base).sort().reverse().filter((d) => d.startsWith('chromium-')).map((d) => path.join(base, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')).find((p) => fs.existsSync(p));
const b = await chromium.launch({ executablePath: exe, headless: true });
const p = await b.newPage();
p.on('pageerror', (e) => console.error('pageerror', e.message));
await p.goto(`${process.env.ADWEB_BASE || 'http://127.0.0.1:5291'}/adweb/drum09_panel.html?st=${encodeURIComponent(st)}`);
await p.waitForFunction(() => window.__png, null, { timeout: 30000 });
const url = await p.evaluate(() => window.__png);
fs.mkdirSync(path.dirname(out), { recursive: true });
fs.writeFileSync(out, Buffer.from(url.split(',')[1], 'base64'));
console.log('写出', out); await b.close();
