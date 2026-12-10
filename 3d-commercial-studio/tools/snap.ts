// 镜头抽样：按模板生成工程 → 无头浏览器打开编辑器 → 在指定时间点只截取画面框（含字幕层）。用于外观比对与审核静帧。
// 用法：npx tsx tools/snap.ts --template v04-ptc-drying --platform douyin --duration 20 --aspect 9:16 --times 1,4,8,12 --out review/look
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright-core';
import type { AspectId, PlatformPreset, ProductDef } from '../src/shared/types';
import { generateProject, templateById } from '../src/shared/templates';

const arg = (k: string, d: string) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; };
const BASE = process.env.BASE || 'http://127.0.0.1:5273';
const boot = await (await fetch(BASE + '/api/bootstrap')).json() as { products: ProductDef[]; platforms: PlatformPreset[] };
const product = boot.products.find((p) => p.id === arg('product', '07kg-xihong'))!;
const platform = boot.platforms.find((p) => p.id === arg('platform', 'douyin'))!;
const template = templateById(arg('template', 'v04-ptc-drying'))!;
// --project <id>：直接打开已有工程（用于预览/导出一致性核对）；否则按模板生成临时抽样工程
const existing = arg('project', '');
const project = existing ? await (await fetch(`${BASE}/api/projects/${existing}`)).json() : generateProject({ template, product, platform, duration: +arg('duration', '20'), aspect: arg('aspect', '9:16') as AspectId, sceneId: arg('scene', '') || undefined }).project;
if (!existing) {
  if (arg('params', '')) project.sceneParams = JSON.parse(arg('params', '{}'));
  project.name = '[抽样] ' + project.name;
  await fetch(`${BASE}/api/projects/${project.id}`, { method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify(project) });
}
// --photocam <json 文件> [--cam 名称]：整条相机轨换成一个写实版 photo cam（与 Blender 渲染同一机位，用于前后对比）
if (arg('photocam', '')) {
  const cams = JSON.parse(fs.readFileSync(arg('photocam', ''), 'utf8')).cameras;
  const spec = cams[arg('cam', 'wide')];
  const tr = project.tracks.find((t: any) => t.type === 'camera');
  tr.clips = [{ id: 'photo1', start: 0, end: project.duration, kind: 'photo', params: { from: spec } }];
  await fetch(`${BASE}/api/projects/${project.id}`, { method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify(project) });
}
const out = path.resolve(arg('out', 'review/look'));
fs.mkdirSync(out, { recursive: true });
const times = arg('times', '1').split(',').map(Number);
const browser = await chromium.launch({ executablePath: chromium.executablePath(), headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 1700, height: 1300 }, deviceScaleFactor: 2 });
await page.addInitScript((id) => localStorage.setItem('cks:lastProject', id), project.id);
await page.goto(BASE + '/');
await page.waitForFunction(() => (window as any).__studio?.getState().engine.stage === '就绪', null, { timeout: 120000 });
await page.evaluate((ov) => (window as any).__studio.setState({ showSafe: false, quality: 'high', showOverlay: ov }), arg('overlay', '1') === '1');
await page.waitForTimeout(1500);
for (const t of times) {
  await page.evaluate((tt) => (window as any).__studio.setState({ t: tt }), t);
  await page.waitForTimeout(900);
  const f = path.join(out, `${arg('prefix', template.id)}_${project.aspect.replace(':', 'x')}_t${t.toFixed(1)}.png`);
  await page.locator('.frame').screenshot({ path: f });
  console.log(f);
}
await browser.close();
// 抽样工程用完即归档（不删除）；已有工程不动
if (!existing) await fetch(`${BASE}/api/projects/${project.id}/archive`, { method: 'POST' });
