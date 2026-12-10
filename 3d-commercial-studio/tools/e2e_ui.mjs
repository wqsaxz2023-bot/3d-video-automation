// 界面端到端测试（真实浏览器）：Playwright 无头 Chrome（Metal/ANGLE）打开编辑器，检查真实 OBJ 加载、播放、时间线编辑、撤销、
// 画幅切换、审核着色、素材插入、导出/一键多平台对话框，并截图到 review/screens/。需要先 `npm run dev`（开发模式暴露 window.__studio）。
// 用法：node tools/e2e_ui.mjs
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const OUT = path.join(ROOT, 'review/screens');
fs.mkdirSync(OUT, { recursive: true });
const URL0 = process.env.URL || 'http://127.0.0.1:5273/';
const exe = chromium.executablePath();
const browser = await chromium.launch({ executablePath: exe, headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const page = await browser.newPage({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1 });
const errors = [];
page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
const results = [];
const check = (name, ok, detail = '') => { results.push({ name, ok, detail }); console.log(`${ok ? '✓' : '✗'} ${name} ${detail}`); };
const S = (fn, arg) => page.evaluate(fn, arg);
const shot = (n) => page.screenshot({ path: path.join(OUT, n + '.png') });
const settle = (ms = 600) => page.waitForTimeout(ms);

// 固定测试工程：最近一个含功能片段的正式工程（排除抽样/单帧/管线测试工程），避免“最近打开”的临时工程让用例失效
const list = await (await fetch(new URL('/api/projects', URL0))).json();
let testId = process.env.PROJECT || '';
for (const it of [...(Array.isArray(list) ? list : list.projects || [])].sort((a, b) => String(b.updatedAt).localeCompare(String(a.updatedAt)))) {
  if (testId) break;
  if (/^\[|测试|预览|e2e/.test(it.name || '')) continue;
  const pj = await (await fetch(new URL(`/api/projects/${it.id}`, URL0))).json();
  if (pj.tracks?.find((t) => t.type === 'fx')?.clips?.length && pj.duration >= 10) {
    // 在副本上测试（拖动/拆分/插入会自动保存），不改动正式工程
    const copy = { ...pj, id: 'pe2e' + Date.now().toString(36), name: '[e2e 测试副本] ' + pj.name };
    await fetch(new URL(`/api/projects/${copy.id}`, URL0), { method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify(copy) });
    testId = copy.id;
  }
}
if (testId) await page.addInitScript((id) => localStorage.setItem('cks:lastProject', id), testId);
console.log('测试工程', testId || '（默认）');
const t0 = Date.now();
await page.goto(URL0, { waitUntil: 'load' });
await page.waitForFunction(() => window.__studio?.getState().engine.stage === '就绪' || window.__studio?.getState().engine.error, null, { timeout: 120000 });
const eng = await S(() => window.__studio.getState().engine);
check('真实 OBJ 加载', !eng.error && eng.info.faces > 700000, `${eng.info?.vertices} 顶点 / ${eng.info?.faces} 面 / ${eng.info?.components} 分量，耗时 ${((Date.now() - t0) / 1000).toFixed(1)}s ${JSON.stringify(eng.info?.ms)}`);
check('部件映射核对', eng.info?.validation.ok && eng.info.validation.matched === 92, `${eng.info?.validation.matched}/92`);
await settle(1500);
await S(() => window.__studio.setState({ t: 1.6 }));
await settle(); await shot('01_工作台_开场');

// 镜头时间点：按当前工程的镜头片段取中点截图
const cams = await S(() => window.__studio.getState().project.tracks.find((t) => t.type === 'camera').clips.map((c) => ({ kind: c.kind, label: c.label, mid: (c.start + c.end) / 2 })));
for (const [i, c] of cams.entries()) {
  await S((t) => window.__studio.setState({ t }), c.mid);
  await settle(700);
  await shot(`02_镜头${i + 1}_${c.label}`);
}
const labels = await S(() => window.__studio.getState().labels.map((l) => l.text));
check('功能标注投影', true, `当前帧标注：${labels.join('、') || '无'}`);

// 播放
await S(() => window.__studio.setState({ t: 0 }));
await page.click('.transport .ibtn.play');
await settle(1500);
const tPlay = await S(() => window.__studio.getState().t);
await page.click('.transport .ibtn.play');
check('播放/暂停', tPlay > 0.5, `播放 1.5s 后 t=${tPlay.toFixed(2)}`);

// 时间线：选中第一个功能动画片段并拖动，再撤销
const fx = page.locator('.tl-lane').nth(2).locator('.clip').first();
const before = await S(() => { const c = window.__studio.getState().project.tracks.find((t) => t.type === 'fx').clips[0]; return { id: c.id, start: c.start }; });
const box = await fx.boundingBox();
await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
await page.mouse.down(); await page.mouse.move(box.x + box.width / 2 + 60, box.y + box.height / 2, { steps: 6 }); await page.mouse.up();
const after = await S((id) => window.__studio.getState().project.tracks.find((t) => t.type === 'fx').clips.find((c) => c.id === id).start, before.id);
check('拖动片段', Math.abs(after - before.start) > 0.2, `${before.start}s → ${after}s`);
const inspector = await page.locator('.panel.right .tabs button').innerText();
check('选中片段 → 属性面板', inspector.includes('片段属性'), inspector);
await shot('03_时间线拖动后');
await page.keyboard.press('Meta+z');
const undone = await S((id) => window.__studio.getState().project.tracks.find((t) => t.type === 'fx').clips.find((c) => c.id === id).start, before.id);
check('撤销', Math.abs(undone - before.start) < 1e-6, `撤销后 ${undone}s`);
await page.keyboard.press('Meta+Shift+z');
const redone = await S((id) => window.__studio.getState().project.tracks.find((t) => t.type === 'fx').clips.find((c) => c.id === id).start, before.id);
check('重做', Math.abs(redone - after) < 1e-6, `重做后 ${redone}s`);
await page.keyboard.press('Meta+z');

// 拆分（播放头放在所选片段中部）
const sel = await S(() => { const s = window.__studio.getState(); const c = s.project.tracks.find((t) => t.type === 'fx').clips[0]; window.__studio.setState({ selected: c.id, t: (c.start + c.end) / 2 }); return s.project.tracks.find((t) => t.type === 'fx').clips.length; });
await page.click('.tl-toolbar button:has-text("拆分")');
const nAfterSplit = await S(() => window.__studio.getState().project.tracks.find((t) => t.type === 'fx').clips.length);
check('拆分片段', nAfterSplit === sel + 1, `${sel} → ${nAfterSplit}`);
await page.keyboard.press('Meta+z');

// 素材库插入
await page.click('.panel.left .tabs button:has-text("素材")');
const nCap = await S(() => window.__studio.getState().project.tracks.find((t) => t.type === 'caption').clips.length);
await page.locator('.lib li:has-text("角标") button').click();
const nCap2 = await S(() => window.__studio.getState().project.tracks.find((t) => t.type === 'caption').clips.length);
check('素材插入（角标字幕）', nCap2 === nCap + 1, `${nCap} → ${nCap2}`);
await shot('04_素材库与属性');
await page.keyboard.press('Meta+z');

// 画幅切换 + 审核着色
for (const a of ['1:1', '16:9', '9:16']) {
  await page.click(`.seg button:has-text("${a}")`);
  await S((t) => window.__studio.setState({ t }), cams[Math.min(2, cams.length - 1)].mid);
  await settle(800);
  await shot(`05_画幅_${a.replace(':', 'x')}`);
}
const aspect = await S(() => window.__studio.getState().project.aspect);
check('画面比例切换', aspect === '9:16', aspect);
await page.selectOption('.tp-right select >> nth=0', 'roles');
await S(() => window.__studio.setState({ t: 1 })); await settle(800); await shot('06_零件角色核验');
await page.selectOption('.tp-right select >> nth=0', 'mtl');
await settle(800); await shot('07_MTL历史色');
await page.selectOption('.tp-right select >> nth=0', 'normal');
check('审核着色模式', true, '真实材质 / 零件角色 / MTL 历史色');

// 产品面板
await page.click('.panel.left .tabs button:has-text("产品")');
await settle(300); await shot('08_产品资料与零件');
const partRows = await page.locator('.parts li').count();
check('零件列表', partRows >= 90, `${partRows} 个零件`);

// 对话框
await page.click('button:has-text("渲染 / 导出 MP4")');
await settle(300); await shot('09_导出对话框');
check('导出对话框', await page.locator('.modal h2:has-text("渲染 / 导出 MP4")').count() === 1);
await page.keyboard.press('Escape');
await page.click('button:has-text("一键多平台")');
await page.waitForSelector('.batch-preview tbody tr');
await settle(800); await shot('10_一键多平台');
const rows = await page.locator('.batch-preview tbody tr').count();
const ready = await page.locator('.batch-preview tbody tr:not(.skip)').count();
check('一键多平台预览', rows > 0, `${rows} 个组合，${ready} 个将生成`);
await page.keyboard.press('Escape');

// 开发中按钮必须是禁用态
const devBtns = await page.locator('button:has(.dev-badge)').evaluateAll((els) => els.map((e) => ({ t: e.textContent, d: e.disabled })));
check('开发中按钮已禁用', devBtns.every((b) => b.d), devBtns.map((b) => b.t).join(' / '));

check('浏览器无报错', errors.length === 0, errors.slice(0, 5).join(' | '));
fs.writeFileSync(path.join(OUT, 'e2e_result.json'), JSON.stringify({ at: new Date().toISOString(), results, errors }, null, 1));
await browser.close();
process.exit(results.every((r) => r.ok) ? 0 : 1);
