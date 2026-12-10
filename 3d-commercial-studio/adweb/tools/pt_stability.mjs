// 路径追踪稳定性与耗时测试（只读）：独立启动浏览器 N 次；每次按同一顺序渲染多个机位与上盖角度（多帧），
// 记录：冻结场景前的网格→材质映射（按名称汇总，跨启动比对）、setScene 耗时、每帧采样耗时；并保存每帧画面供目视比对。
// 用法：node adweb/tools/pt_stability.mjs <输出目录> <启动次数> <w> <h> <spp> <机位:上盖角,...>
import { chromium } from 'playwright-core';
import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os';
const BASE = process.env.ADWEB_BASE || 'http://127.0.0.1:5291';   // 渲染请指向固定版本服务（adweb/serve_frozen.mjs，默认 5292）
const [OUT, RUNS = '3', W = '540', H = '960', SPP = '32', SEQ = 'k1:0,h1b:0,k5:0,h1b:95'] = process.argv.slice(2);
fs.mkdirSync(OUT, { recursive: true });
const seq = SEQ.split(',').map((x) => { const [n, l] = x.split(':'); return { name: n, lid: +l }; });
const base = path.join(os.homedir(), 'Library/Caches/ms-playwright'); const d = fs.readdirSync(base).sort().reverse().find((x) => x.startsWith('chromium-'));
const report = { w: +W, h: +H, spp: +SPP, seq, runs: [] };
for (let r = 1; r <= +RUNS; r++) {
  const browser = await chromium.launch({ executablePath: path.join(base, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'), headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: +W, height: +H } });
  const logs = [];
  page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) logs.push(`[console.${m.type()}] ${m.text()}`); });
  page.on('pageerror', (e) => logs.push(`[pageerror] ${e.message}`));
  page.on('crash', () => logs.push('[crash] 页面崩溃'));
  page.on('response', (res) => { if (res.status() >= 400) logs.push(`[http ${res.status()}] ${res.url()}`); });
  page.on('requestfailed', (req) => logs.push(`[requestfailed] ${req.url()} ${req.failure()?.errorText || ''}`));
  const tLoad = Date.now();
  await page.goto(`${BASE}/adweb/hero.html?w=${W}&h=${H}&hud=0&manual=1&exp=0.85`);
  await page.waitForFunction(() => window.__hero && (window.__hero.ready || window.__hero.error), null, { timeout: 300000, polling: 500 });
  const head = await page.evaluate(() => ({ error: window.__hero.error, meshCount: window.__hero.meshCount, clearedGroups: window.__hero.clearedGroups, setSceneMs: window.__hero.setSceneMs, mappingByName: window.__hero.mappingByName, firstUuidOrder: window.__hero.mapping.slice(0, 5) }));
  if (head.error) { console.error('页面出错', head.error); process.exit(1); }
  const run = { run: r, loadMs: Date.now() - tLoad, ...head, frames: [] };
  for (const [i, f] of seq.entries()) {
    const t = await page.evaluate(([n, s, l]) => window.__hero.renderShot(n, s, l), [f.name, +SPP, f.lid]);
    const file = path.join(OUT, `run${r}_${String(i + 1).padStart(2, '0')}_${f.name}_lid${f.lid}.png`);
    await page.screenshot({ path: file, clip: { x: 0, y: 0, width: +W, height: +H } });
    // 异常帧检测：上下文丢失、采样未从 0 重新开始、采样数不足、画面过暗/过亮/几乎无对比、与上一帧（不同机位或上盖）完全相同
    const prev = run.frames[run.frames.length - 1];
    const why = [];
    if (t.contextLost || t.lostEvents) why.push('WebGL 上下文丢失');
    if (t.samplesAfterReset !== 0) why.push(`reset 后采样数 ${t.samplesAfterReset}`);
    if (t.spp < +SPP) why.push(`采样不足 ${t.spp}`);
    if (t.stats.mean < 25 || t.stats.mean > 235) why.push(`平均亮度异常 ${t.stats.mean}`);
    if (t.stats.std < 8) why.push(`对比度异常 ${t.stats.std}`);
    if (t.stats.darkFrac > 0.5 || t.stats.brightFrac > 0.5) why.push(`近黑 ${t.stats.darkFrac} / 近白 ${t.stats.brightFrac}`);
    if (prev && prev.stats.hash === t.stats.hash && (prev.name !== f.name || prev.lid !== f.lid)) why.push('与上一帧相同');
    run.frames.push({ ...f, ...t, file: path.basename(file), anomaly: why });
    console.log(`启动${r} 帧${i + 1} ${f.name} 上盖${f.lid}° setup ${t.setupMs}ms 采样 ${t.sampleMs}ms (${t.spp}spp, reset后=${t.samplesAfterReset}) 亮度 ${t.stats.mean} 对比 ${t.stats.std} ${why.length ? '异常：' + why.join('；') : '正常'}`);
    if (why.length) {
      run.logs = logs; report.runs.push(run); report.aborted = { run: r, frame: i + 1, why };
      fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(report, null, 1));
      console.error('检测到异常帧，中止。日志：', JSON.stringify(logs.slice(-20))); await browser.close(); process.exit(2);
    }
  }
  run.logs = logs;
  report.runs.push(run);
  await browser.close();
}
const names = report.runs.map((x) => JSON.stringify(x.mappingByName));
report.mappingIdenticalAcrossRuns = names.every((x) => x === names[0]);
report.uuidOrderDiffers = new Set(report.runs.map((x) => JSON.stringify(x.firstUuidOrder))).size > 1;
fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(report, null, 1));
console.log('网格数', report.runs.map((x) => x.meshCount), '清分组', report.runs[0].clearedGroups, 'setScene(ms)', report.runs.map((x) => x.setSceneMs), '映射跨启动一致', report.mappingIdenticalAcrossRuns, 'uuid 顺序是否不同', report.uuidOrderDiffers);
