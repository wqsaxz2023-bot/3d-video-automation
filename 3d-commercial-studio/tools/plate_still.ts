// 导出渲染页单帧：与 MP4 导出完全同一渲染路径（/render.html，dpr 1，真实输出分辨率），用于前后对比与审核静帧。
// 用法：npx tsx tools/plate_still.ts --template scene-ad --scene room-a --aspect 9:16 --res 1080x1920 --times 2 [--photocam cfg.json --cam mid] --out review/x --prefix before_mid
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
const { project } = generateProject({ template: templateById(arg('template', 'scene-ad'))!, product, platform, duration: +arg('duration', '30'), aspect: arg('aspect', '9:16') as AspectId, sceneId: arg('scene', '') || undefined });
if (arg('params', '')) project.sceneParams = JSON.parse(arg('params', '{}'));
if (arg('photocam', '')) {
  const spec = JSON.parse(fs.readFileSync(arg('photocam', ''), 'utf8')).cameras[arg('cam', 'wide')];
  project.tracks.find((t) => t.type === 'camera')!.clips = [{ id: 'photo1', start: 0, end: project.duration, kind: 'photo', params: { from: spec } }];
}
project.name = '[单帧] ' + project.name;
await fetch(`${BASE}/api/projects/${project.id}`, { method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify(project) });
const [W, H] = arg('res', '1080x1920').split('x').map(Number);
const out = path.resolve(arg('out', 'review/look')); fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ executablePath: chromium.executablePath(), headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
await page.goto(`${BASE}/render.html?project=${project.id}&w=${W}&h=${H}&quality=${arg('quality', 'high')}`);
await page.waitForFunction(() => (window as any).__plate?.ready || (window as any).__plate?.error, null, { timeout: 240000 });
const err = await page.evaluate(() => (window as any).__plate.error); if (err) throw new Error(err);
// --wait <ms>：等待异步资源（写实版预览的 Cycles 同源道具 glTF）加载完成
await page.evaluate(async (tt) => (window as any).__plate.renderAt(tt), 0);
await page.waitForTimeout(+arg('wait', '0'));
for (const t of arg('times', '2').split(',').map(Number)) {
  await page.evaluate(async (tt) => (window as any).__plate.renderAt(tt), t);
  const f = path.join(out, `${arg('prefix', 'plate')}_t${t.toFixed(1)}.png`);
  await page.screenshot({ path: f, clip: { x: 0, y: 0, width: W, height: H } });
  console.log(f);
}
console.log(JSON.stringify({ project: project.id }));
await browser.close();
