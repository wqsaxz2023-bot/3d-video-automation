// 三维镜头逐帧渲染：Playwright 无头 Chromium（Metal/ANGLE）打开 /render.html，确定性时间驱动逐帧截图 → PNG（断点续渲）→ FFmpeg 编码镜头片段。
// 镜头片段按“三维相关轨道内容 + 画幅 + 分辨率 + 帧率 + 质量 + 产品模型”求哈希缓存：不同平台同比例同时长的版本直接复用。
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';
import { chromium, type Browser, type Page } from 'playwright-core';
import type { Project, ProductDef, RenderJob } from '../src/shared/types';
import { outputSize } from '../src/shared/types';
import { clipsOf } from '../src/shared/timeline';
import { SCENE_LIBRARY } from '../src/shared/sceneLibrary';
import { BASE_URL, CACHE, ENGINE_VERSION, FFENV, FFMPEG, ROOT, chromiumPaths } from './paths';
import { cyclesFingerprint, cyclesSceneFor, planCyclesFrames, runCycles } from './cycles';

export interface Segment { id: string; index: number; startF: number; endF: number; handleF: number; transitionIn: 'fade' | 'cut'; transitionF: number; key: string; renderer?: 'three' | 'cycles'; cyclesConfig?: string }
export interface PlateResult { seg: Segment; file: string; url: string; labels: any[][]; cached: boolean }

const TRANSITION_S = 0.4;

/** 渲染代码指纹：三维引擎/时间轴/渲染页源码任一改动 → 镜头缓存自动失效 */
export function engineFingerprint() {
  const h = crypto.createHash('sha1').update(ENGINE_VERSION);
  const files = [...fs.readdirSync(path.join(ROOT, 'src/engine')).map((f) => path.join('src/engine', f)), 'src/shared/timeline.ts', 'src/shared/types.ts', 'src/ui/Scene3D.tsx', 'src/render/main.tsx'];
  for (const f of files.sort()) h.update(f).update(fs.readFileSync(path.join(ROOT, f)));
  return h.digest('hex').slice(0, 12);
}

/** 按镜头片段切分整条时间线（镜头之间的空隙并入前一个镜头），计算转场把手帧 */
export function planSegments(p: Project, product: ProductDef, fps: number, size: { w: number; h: number }, quality: string): Segment[] {
  const cams = clipsOf(p, 'camera');
  const total = Math.round(p.duration * fps);
  if (!cams.length) throw new Error('镜头轨道为空：至少需要一个镜头片段');
  const starts = cams.map((c, i) => (i === 0 ? 0 : Math.round(c.start * fps)));
  const segs: Segment[] = [];
  // 只把影响三维画面的内容放进缓存键：去掉片段编号/名称（每个工程随机生成），按时间排序 → 不同平台同画幅同时长的镜头可复用
  const tracks3d = p.tracks.filter((t) => ['camera', 'product', 'fx', 'scene', 'light'].includes(t.type) && !t.muted)
    .map((t) => ({ type: t.type, clips: t.clips.map(({ start, end, kind, params }) => ({ start, end, kind, params })).sort((a, b) => a.start - b.start || a.kind.localeCompare(b.kind)) }));
  const base = JSON.stringify({ engine: engineFingerprint(), product: product.id, sha: product.model?.objSha256, rig: product.rig, fx: product.fx, roles: product.roles, motion: product.motion, aspect: p.aspect, size, fps, quality, sceneId: p.sceneId, sceneVersions: [...new Set([p.sceneId, ...clipsOf(p, 'scene').map((c) => c.params.sceneId)])].map((sid) => SCENE_LIBRARY.find((x) => x.id === sid)?.version || sid).join(','), sceneParams: p.sceneParams || {}, duration: p.duration, tracks3d });
  cams.forEach((c, i) => {
    const startF = starts[i], endF = i + 1 < cams.length ? starts[i + 1] : total;
    if (endF <= startF) return;
    const next = cams[i + 1];
    const nextFade = next && (next.params.transition ?? 'fade') === 'fade';
    const transitionF = Math.round(TRANSITION_S * fps);
    const handleF = nextFade ? Math.min(transitionF, total - endF, Math.floor((endF - startF) / 2)) : 0;
    // 写实版场景机位 → Cycles：缓存键再加 Blender 脚本/写实配置/采样指纹
    const cdef = cyclesSceneFor(p, product, startF, endF, fps);
    const cyc = cdef ? `|cycles:${cyclesFingerprint(cdef.photo!.config)}` : '';
    const key = crypto.createHash('sha1').update(base + `|${startF}-${endF}+${handleF}` + cyc).digest('hex').slice(0, 20);
    segs.push({ id: c.id, index: segs.length, startF, endF, handleF, transitionIn: i === 0 ? 'cut' : (c.params.transition ?? 'fade'), transitionF: 0, key, renderer: cdef ? 'cycles' : 'three', cyclesConfig: cdef?.photo?.config });
  });
  // 转场帧数 = 前一镜头的把手帧
  for (let i = 1; i < segs.length; i++) segs[i].transitionF = segs[i].transitionIn === 'fade' ? segs[i - 1].handleF : 0;
  for (let i = 1; i < segs.length; i++) if (segs[i].transitionF === 0) segs[i].transitionIn = 'cut';
  return segs;
}

let browser: Browser | null = null;
async function getBrowser() {
  if (browser?.isConnected()) return browser;
  const exe = chromiumPaths().full;
  if (!exe) throw new Error('未找到 Playwright Chromium（~/Library/Caches/ms-playwright）');
  browser = await chromium.launch({ executablePath: exe, headless: true, handleSIGTERM: false, handleSIGINT: false, handleSIGHUP: false, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader', '--disable-background-timer-throttling', '--disable-renderer-backgrounding'] });
  return browser;
}
export async function closeBrowser() { try { await browser?.close(); } catch { /* ignore */ } browser = null; }

export async function renderPlates(job: RenderJob, product: ProductDef, segs: Segment[], hooks: {
  log: (s: string) => void; progress: (k: number, msg: string) => void; canceled: () => boolean;
}): Promise<PlateResult[]> {
  const p = job.project, fps = job.settings.fps;
  const size = outputSize(p.aspect, job.settings.resolution);
  const results: PlateResult[] = [];
  const totalFrames = segs.reduce((a, s) => a + s.endF - s.startF + s.handleF, 0);
  let doneFrames = 0;
  let page: Page | null = null;
  try {
    for (const seg of segs) {
      const file = path.join(CACHE, 'plates', seg.key + '.mp4'), meta = path.join(CACHE, 'plates', seg.key + '.json');
      const n = seg.endF - seg.startF + seg.handleF;
      if (fs.existsSync(file) && fs.existsSync(meta)) {
        results.push({ seg, file, url: `${BASE_URL}/cache/plates/${seg.key}.mp4`, labels: JSON.parse(fs.readFileSync(meta, 'utf8')).labels, cached: true });
        doneFrames += n; hooks.progress(doneFrames / totalFrames, `镜头 ${seg.index + 1}/${segs.length} 复用缓存`);
        hooks.log(`镜头 ${seg.index + 1}：缓存命中 ${seg.key}`);
        continue;
      }
      if (!page) {
        const b = await getBrowser();
        page = await b.newPage({ viewport: { width: size.w, height: size.h }, deviceScaleFactor: 1 });
        page.on('console', (m) => { if (m.type() === 'error') hooks.log('页面错误: ' + m.text().slice(0, 300)); });
        page.on('pageerror', (e) => hooks.log('页面异常: ' + e.message.slice(0, 300)));
        const url = `${BASE_URL}/render.html?job=${job.id}&w=${size.w}&h=${size.h}&quality=${job.settings.quality}`;
        hooks.log('打开渲染页 ' + url);
        await page.goto(url, { waitUntil: 'load', timeout: 120000 });
        const t0 = Date.now();
        for (;;) {
          const st = await page.evaluate(() => ({ ready: window.__plate?.ready, error: window.__plate?.error, progress: window.__plate?.progress }));
          if (st.error) throw new Error('渲染页加载失败：' + st.error);
          if (st.ready) break;
          if (Date.now() - t0 > 240000) throw new Error('渲染页加载超时（OBJ 解析/部件映射）');
          if (hooks.canceled()) throw new Error('已取消');
          if (st.progress) hooks.progress(doneFrames / totalFrames, `加载真实 OBJ：${st.progress.stage} ${st.progress.total ? Math.round((st.progress.loaded / st.progress.total) * 100) : 0}%`);
          await new Promise((r) => setTimeout(r, 300));
        }
        const info = await page.evaluate(() => window.__plate.info);
        hooks.log(`模型：${info.stats.vertices} 顶点 / ${info.stats.faces} 面 / ${info.stats.components} 分量；部件映射 ${info.validation.ok ? '逐项一致' : '失效：' + info.validation.issues.join('；')}`);
        if (!info.validation.ok) throw new Error('部件映射与 OBJ 不一致（模型可能被替换），已停止渲染，请先重新核验部件映射');
      }
      // 逐帧（PNG，已存在的帧跳过 → 断点续渲）
      const fdir = path.join(CACHE, 'frames', seg.key);
      fs.mkdirSync(fdir, { recursive: true });
      const labelFile = path.join(fdir, 'labels.json');
      const labels: any[][] = fs.existsSync(labelFile) ? JSON.parse(fs.readFileSync(labelFile, 'utf8')) : [];
      const t0 = Date.now(); let rendered = 0;
      if (seg.renderer === 'cycles') {
        // Cycles：渲染页只用来取屏幕标注与面板发光层；画面由 Blender 逐帧渲染
        for (let k = 0; k < n; k++) labels[k] = (await page.evaluate(async ([tt, hh]) => window.__plate.renderAt(tt, hh), [(seg.startF + k) / fps, k >= seg.endF - seg.startF ? seg.id : undefined] as const)).labels;
        const gdir = path.join(fdir, 'glow'); fs.mkdirSync(gdir, { recursive: true });
        const glows = new Map<string, string>();
        const dims = await page.evaluate(() => window.__plate.info.dims);
        const frames = await planCyclesFrames(p, product, seg.startF, n, seg.endF - seg.startF, seg.id, fps, dims, async (t, key) => {
          if (glows.has(key)) return glows.get(key)!;
          await page!.evaluate(async (tt) => window.__plate.renderAt(tt), t);
          const url: string | null = await page!.evaluate(() => window.__plate.panelGlow());
          if (!url) return null;
          const f = path.join(gdir, `glow_${crypto.createHash('sha1').update(key).digest('hex').slice(0, 10)}.png`);
          fs.writeFileSync(f, Buffer.from(url.split(',')[1], 'base64')); glows.set(key, f); return f;
        });
        const seqFile = path.join(fdir, 'cycles_frames.json'); fs.writeFileSync(seqFile, JSON.stringify(frames));
        const rc = JSON.parse(fs.readFileSync(path.join(ROOT, seg.cyclesConfig!), 'utf8')).render;
        // 逐帧内容缓存：同一写实配置/脚本指纹 + 尺寸 + 采样 + 相机（取 6 位小数）+ 面板发光图内容 → 同一帧。
        // 片段预览（enqueue --clip，时间忠实）渲过的帧可直接给完整成片用，反之亦然；段缓存键不同也能命中。
        const store = path.join(CACHE, 'cycles_frame_store'); fs.mkdirSync(store, { recursive: true });
        const r6 = (v: unknown): unknown => (typeof v === 'number' ? Math.round(v * 1e6) / 1e6 : Array.isArray(v) ? v.map(r6) : v);
        const glowSha = new Map<string, string>();
        const fkeys = frames.map((f) => {
          const { file: _file, panel, ...cam } = f;
          let g: string | null = null;
          if (panel) { g = glowSha.get(panel.glow) ?? crypto.createHash('sha1').update(fs.readFileSync(panel.glow)).digest('hex'); glowSha.set(panel.glow, g); }
          const camR = Object.fromEntries(Object.entries(cam).sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => [k, r6(v)]));
          return crypto.createHash('sha1').update(JSON.stringify({ cyc: cyclesFingerprint(seg.cyclesConfig!), size, spp: rc.animSamples, thr: rc.animAdaptiveThreshold, cam: camR, glow: g, level: panel ? r6(panel.level) : 0 })).digest('hex').slice(0, 24);
        });
        let reused = 0;
        frames.forEach((f, k) => { const dst = path.join(fdir, f.file), src = path.join(store, fkeys[k] + '.png'); if (!fs.existsSync(dst) && fs.existsSync(src)) { fs.copyFileSync(src, dst, fs.constants.COPYFILE_FICLONE); reused++; } });
        const already = frames.filter((f) => fs.existsSync(path.join(fdir, f.file))).length;
        hooks.log(`镜头 ${seg.index + 1}：Cycles 渲染 ${n} 帧（已有 ${already}，其中逐帧缓存复用 ${reused}），面板发光层 ${glows.size} 张，${rc.animSamples} spp`);
        if (already < n) {   // 全部帧已在逐帧缓存 → 不必启动 Blender（省去 1–2 分钟建场景）
          const run = runCycles(seg.cyclesConfig!, seqFile, fdir, size, rc.animSamples, rc.animAdaptiveThreshold, (d) => {
            const spf = (Date.now() - t0) / 1000 / Math.max(1, d);
            hooks.progress((doneFrames + already + d) / totalFrames, `镜头 ${seg.index + 1}/${segs.length} Cycles 帧 ${already + d}/${n} · ${spf.toFixed(1)} s/帧`);
          }, hooks.log);
          const iv = setInterval(() => { if (hooks.canceled()) run.kill(); }, 1000);
          try { await run.promise; } finally { clearInterval(iv); }
        }
        if (hooks.canceled()) throw new Error('已取消');
        frames.forEach((f, k) => { const src = path.join(fdir, f.file), dst = path.join(store, fkeys[k] + '.png'); if (fs.existsSync(src) && !fs.existsSync(dst)) fs.copyFileSync(src, dst, fs.constants.COPYFILE_FICLONE); });
        doneFrames += n; rendered = n;
      }
      for (let k = 0; k < n && seg.renderer !== 'cycles'; k++) {
        if (hooks.canceled()) throw new Error('已取消');
        const png = path.join(fdir, `f${String(k).padStart(5, '0')}.png`);
        if (fs.existsSync(png) && labels[k]) { doneFrames++; continue; }
        const t = (seg.startF + k) / fps;
        const hold = k >= seg.endF - seg.startF ? seg.id : undefined;   // 把手帧：沿用本镜头机位（叠化）
        const r = await page.evaluate(async ([tt, hh]) => window.__plate.renderAt(tt, hh), [t, hold] as const);
        const buf = await page.screenshot({ type: 'png', clip: { x: 0, y: 0, width: size.w, height: size.h } });
        fs.writeFileSync(png + '.tmp', buf); fs.renameSync(png + '.tmp', png); // 原子写入：中断时不会留下半张 PNG
        labels[k] = r.labels;
        rendered++; doneFrames++;
        if (k % 10 === 0 || k === n - 1) {
          fs.writeFileSync(labelFile + '.tmp', JSON.stringify(labels)); fs.renameSync(labelFile + '.tmp', labelFile);
          const spf = (Date.now() - t0) / 1000 / Math.max(1, rendered);
          hooks.progress(doneFrames / totalFrames, `镜头 ${seg.index + 1}/${segs.length} 帧 ${k + 1}/${n} · ${spf.toFixed(2)} s/帧`);
        }
      }
      fs.writeFileSync(labelFile, JSON.stringify(labels));
      // 编码镜头片段：sRGB PNG → BT.709 yuv420p（显式矩阵，避免默认 BT.601 偏色），近无损 CRF 10
      const tmp = file + '.part.mp4';
      await ffmpeg(['-y', '-hide_banner', '-loglevel', 'error', '-framerate', String(fps), '-i', path.join(fdir, 'f%05d.png'),
        '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-c:v', 'libx264', '-preset', 'medium', '-crf', '10',
        '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-movflags', '+faststart', '-frames:v', String(n), tmp]);
      fs.renameSync(tmp, file);
      fs.writeFileSync(meta, JSON.stringify({ key: seg.key, frames: n, fps, size, labels }));
      if (seg.renderer === 'cycles') { const keep = path.join(CACHE, 'cycles_frames', seg.key); fs.mkdirSync(path.dirname(keep), { recursive: true }); fs.rmSync(keep, { recursive: true, force: true }); fs.renameSync(fdir, keep); }   // Cycles 帧保留（贵），便于复查/重编码
      else fs.rmSync(fdir, { recursive: true, force: true });
      hooks.log(`镜头 ${seg.index + 1}（${seg.renderer === 'cycles' ? 'Cycles' : 'Three.js'}）：${n} 帧完成（${((Date.now() - t0) / 1000).toFixed(0)}s）→ ${seg.key}.mp4`);
      results.push({ seg, file, url: `${BASE_URL}/cache/plates/${seg.key}.mp4`, labels, cached: false });
    }
  } finally {
    await page?.close().catch(() => undefined);
  }
  return results;
}

export function ffmpeg(args: string[], onLine?: (s: string) => void) {
  return new Promise<void>((resolve, reject) => {
    const pr = spawn(FFMPEG, args, { env: FFENV });
    let err = '';
    pr.stderr.on('data', (d) => { err += d; onLine?.(String(d)); if (err.length > 20000) err = err.slice(-10000); });
    pr.on('error', reject);
    pr.on('close', (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg 退出码 ${code}：${err.slice(-800)}`))));
  });
}
