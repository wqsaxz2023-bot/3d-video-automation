// 川科特 3D Commercial Studio 本地服务：API + 资料库静态文件 + Vite（开发）/ dist（生产）。只监听 127.0.0.1。
import fs from 'node:fs';
import path from 'node:path';
import express from 'express';
import type { AspectId, BatchRequest, Project } from '../src/shared/types';
import { generateProject, planBeats, templateById, uid } from '../src/shared/templates';
import { CACHE, HOST, LIB, OUTPUT, PORT, ROOT } from './paths';
import * as store from './store';
import { systemInfo } from './system';
import { RenderQueue } from './queue';
import { closeBrowser } from './plates';

const app = express();
app.use(express.json({ limit: '20mb' }));
let queue: RenderQueue; // 端口绑定成功后才启动队列，避免两个服务同时处理同一批任务
const wrap = (fn: (req: express.Request, res: express.Response) => any) => async (req: express.Request, res: express.Response) => {
  try { const r = await fn(req, res); if (r !== undefined) res.json(r); } catch (e: any) { res.status(400).json({ error: String(e?.message || e) }); }
};
const id = (req: express.Request) => String(req.params.id);

// ---------- 资料 ----------
app.get('/api/bootstrap', wrap(async () => {
  const { platforms, note } = store.loadPlatforms();
  return { products: store.loadProducts(), planned: store.loadPlanned(), platforms, platformsNote: note, system: await systemInfo() };
}));

// ---------- 工程 ----------
app.get('/api/projects', wrap(() => store.listProjects()));
app.get('/api/projects/:id', wrap((req) => store.getProject(id(req))));
app.put('/api/projects/:id', wrap((req) => {
  const p = req.body as Project;
  if (p.id !== id(req)) throw new Error('工程编号不一致');
  const s = store.saveProject(p);
  return { ok: true, rev: s.rev, updatedAt: s.updatedAt };
}));
app.post('/api/projects/:id/archive', wrap((req) => ({ ok: true, path: store.archiveProject(id(req)) })));
app.get('/api/projects/:id/versions', wrap((req) => store.listVersions(id(req))));
app.post('/api/projects/:id/versions', wrap((req) => ({ ok: true, version: store.saveVersion(id(req), String(req.body?.note || '手动保存')) })));
app.post('/api/projects/:id/versions/:v/restore', wrap((req) => store.restoreVersion(id(req), String(req.params.v))));

// ---------- 场景预设 ----------
app.get('/api/scene-presets', wrap(() => store.listScenePresets()));
app.post('/api/scene-presets', wrap((req) => store.saveScenePreset(req.body)));
app.post('/api/scene-presets/:id/duplicate', wrap((req) => store.duplicateScenePreset(id(req))));

// ---------- 渲染 ----------
app.get('/api/jobs', wrap(() => queue.list()));
app.get('/api/jobs/:id/project', wrap((req) => { const j = queue.jobs.get(id(req)); if (!j) throw new Error('任务不存在'); return j.project; }));
app.post('/api/jobs', wrap((req) => queue.light(queue.add(req.body.project, req.body.settings))));
app.post('/api/jobs/:id/cancel', wrap((req) => queue.light(queue.cancel(id(req)))));
app.post('/api/jobs/:id/retry', wrap((req) => queue.light(queue.retry(id(req)))));
app.delete('/api/jobs/:id', wrap((req) => { queue.remove(id(req)); return { ok: true }; }));
app.post('/api/jobs/:id/requalify', wrap(async (req) => queue.light(await queue.requalify(id(req)))));
app.post('/api/jobs/:id/reveal', wrap((req) => ({ ok: true, path: queue.reveal(id(req)) })));

// ---------- 一键多平台 ----------
function batchItems(b: BatchRequest) {
  const product = store.loadProducts().find((p) => p.id === b.productId);
  const tpl = templateById(b.templateId);
  if (!product) throw new Error('产品不存在');
  if (!tpl || tpl.status !== 'ready') throw new Error('模板不可用（开发中）');
  const { platforms } = store.loadPlatforms();
  const items: { platformId: string; platform: string; aspect: AspectId; duration: number; name: string; skipped?: string; warnings: string[]; beats: string[]; project?: Project }[] = [];
  for (const pid of b.platforms) {
    const pf = platforms.find((p) => p.id === pid); if (!pf) continue;
    const aspects = b.aspectMode === 'all' ? pf.aspects : [pf.primaryAspect];
    for (const aspect of aspects) for (const d of b.durations) {
      const warnings: string[] = [];
      const plan = planBeats(tpl, product, d);
      if (!tpl.durations.includes(d)) warnings.push(`模板按 ${tpl.durations.join('/')}s 设计，${d}s 为自动编排`);
      plan.skipped.forEach((s) => warnings.push(`省略：${s.name}（${s.reason}）`));
      const skipped = b.onlyRecommended && !pf.durations.includes(d) ? `${pf.name} 推荐时长为 ${pf.durations.join('/')}s` : undefined;
      const { project } = generateProject({ template: tpl, product, platform: pf, duration: d, aspect });
      items.push({ platformId: pf.id, platform: pf.name, aspect, duration: d, name: project.name, skipped, warnings, beats: plan.beats.map((x, i) => `${x.name}${plan.durations[i].toFixed(1)}s`), project });
    }
  }
  return items;
}
app.post('/api/batch/preview', wrap((req) => ({ items: batchItems(req.body).map(({ project, ...x }) => x) })));
app.post('/api/batch', wrap((req) => {
  const b = req.body as BatchRequest;
  const batchId = uid('b');
  const jobs = batchItems(b).filter((x) => !x.skipped).map((x) => {
    const p = { ...x.project!, notes: `一键多平台批次 ${batchId}` };
    store.saveProject(p); // 每个版本都保存为可编辑工程，便于后续单独修改与追溯
    return queue.light(queue.add(p, b.settings, batchId));
  });
  if (!jobs.length) throw new Error('没有可生成的任务（全部被跳过）');
  return { batchId, jobs };
}));

// ---------- 静态文件 ----------
// Remotion 渲染页来自另一个本地端口：字体、镜头片段、音频需允许跨源读取（只监听 127.0.0.1）
app.use(['/fonts', '/cache', '/output', '/library'], (_req, res, next) => { res.setHeader('Access-Control-Allow-Origin', '*'); next(); });
// Vite 的模块请求（?import / ?v=…，例如 sceneLibrary.ts 引入的写实版配置 JSON）交给 Vite 转成 JS 模块，不按静态文件返回
const libStatic = express.static(LIB, { fallthrough: false });
app.use('/library', (req, res, next) => ('import' in req.query || 'v' in req.query || 't' in req.query ? next() : libStatic(req, res, next)));
app.use('/fonts', express.static(path.join(LIB, 'fonts'), { maxAge: '7d' }));
app.use('/output', express.static(OUTPUT));
app.use('/cache', express.static(CACHE));

async function main() {
  const dist = path.join(ROOT, 'dist');
  if (process.env.NODE_ENV === 'production' && fs.existsSync(path.join(dist, 'index.html'))) {
    app.use(express.static(dist));
  } else {
    const { createServer } = await import('vite');
    const vite = await createServer({ root: ROOT, server: { middlewareMode: true, hmr: { port: PORT + 1 } }, appType: 'mpa' });
    app.use(vite.middlewares);
  }
  const server = app.listen(PORT, HOST);
  server.on('error', (e: any) => {
    console.error(e.code === 'EADDRINUSE' ? `端口 ${PORT} 已被占用：已有一个 Studio 服务在运行（不重复启动）` : String(e));
    process.exit(1);
  });
  server.on('listening', () => {
    queue = new RenderQueue();
    console.log(`川科特 3D Commercial Studio 已启动：http://${HOST}:${PORT}/`);
  });
}
// 优雅退出：Playwright 的 SIGTERM 处理只关浏览器不退出进程，这里显式关闭后退出（重启后未完成任务会自动续渲）
for (const sig of ['SIGTERM', 'SIGINT'] as const) {
  process.on(sig, () => { console.log(`收到 ${sig}，停止服务`); void closeBrowser().finally(() => process.exit(0)); setTimeout(() => process.exit(0), 3000).unref(); });
}
void main();
