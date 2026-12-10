// 命令行加入渲染任务（与界面“渲染 / 导出 MP4”相同的 API）。
// 用法：npx tsx tools/enqueue.ts --template v04-ptc-drying --platform douyin --duration 10 --aspect 9:16 --res 1080p --fps 30
import type { AspectId, PlatformPreset, ProductDef, RenderSettings, ResolutionId } from '../src/shared/types';
import { generateProject, templateById } from '../src/shared/templates';

const arg = (k: string, d: string) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; };
const BASE = process.env.BASE || 'http://127.0.0.1:5273';
const boot = await (await fetch(BASE + '/api/bootstrap')).json() as { products: ProductDef[]; platforms: PlatformPreset[] };
const product = boot.products.find((p) => p.id === arg('product', '07kg-xihong'))!;
const platform = boot.platforms.find((p) => p.id === arg('platform', 'douyin'))!;
const template = templateById(arg('template', 'v04-ptc-drying'))!;
const { project, skipped } = generateProject({ template, product, platform, duration: +arg('duration', '10'), aspect: arg('aspect', '9:16') as AspectId, name: arg('name', '') || undefined, sceneId: arg('scene', '') || undefined });
if (arg('params', '')) project.sceneParams = JSON.parse(arg('params', '{}'));
// --nosweep：去掉“光带扫过”片段（写实版用真实窗光，不加无来源的扫光）
if (process.argv.includes('--nosweep')) for (const tr of project.tracks) if (tr.type === 'light') tr.clips = tr.clips.filter((c) => c.kind !== 'sweep');
if (arg('name', '')) project.name = arg('name', '');
// --clip a,b：只取时间线 [a,b] 段（低成本运镜预览），片段整体平移到 0 起。
// 三维轨道（镜头/产品/功能/场景/光）只平移不裁剪：片段可从负时间开始、超出时长结束，
// 这样每帧的运镜进度、X 光淡入淡出、动画相位都与完整时间线同一时刻一致（10-20 前的裁剪会把这些压缩，样片与成片不符）。
// 字幕/音效/音乐不影响三维画面，仍按旧方式裁剪。
if (arg('clip', '')) {
  const [a, b] = arg('clip', '').split(',').map(Number);
  const faithful = new Set(['camera', 'product', 'fx', 'scene', 'light']);
  for (const tr of project.tracks) tr.clips = tr.clips.filter((c) => c.end > a && c.start < b).map((c) => faithful.has(tr.type)
    ? { ...c, start: c.start - a, end: c.end - a }
    : { ...c, start: +(Math.max(a, c.start) - a).toFixed(3), end: +(Math.min(b, c.end) - a).toFixed(3) });
  project.duration = b - a; project.name += ` · 预览 ${a}–${b}s`;
}
const settings: RenderSettings = { resolution: arg('res', '1080p') as ResolutionId, fps: +arg('fps', '30'), codec: arg('codec', 'h264') as 'h264', quality: arg('quality', 'standard') as 'standard', crf: +arg('crf', '18'), outDir: arg('outdir', '') || undefined };
await fetch(`${BASE}/api/projects/${project.id}`, { method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify(project) });
const r = await fetch(BASE + '/api/jobs', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ project, settings }) });
const job = await r.json();
console.log(JSON.stringify({ job: job.id, name: job.name, project: project.id, skipped }, null, 1));
