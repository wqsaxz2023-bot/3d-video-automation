// 渲染任务队列：单任务顺序执行（8GB 内存），状态持久化；服务重启后未完成任务自动排队续渲（已完成镜头走缓存、已渲染帧跳过）。
// 阶段：编排 → 三维逐帧 → 音乐音效 → Remotion 合成 → 封装（BT.709 标记 + faststart）→ 质检。失败自动重试 1 次。
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync, spawn } from 'node:child_process';
import type { JobStage, Project, RenderJob, RenderSettings } from '../src/shared/types';
import { outputSize } from '../src/shared/types';
import { templateById, uid } from '../src/shared/templates';
import { CACHE, ENGINE_VERSION, OUTPUT, ROOT } from './paths';
import { deleteJobRecord, loadJobs, loadPlatforms, loadProducts, saveJob } from './store';
import { closeBrowser, ffmpeg, planSegments, renderPlates } from './plates';
import { buildAudio } from './audio';
import { composeVideo } from './compose';
import { runQc } from './qc';

const WEIGHTS: Record<JobStage, [number, number]> = { plan: [0, 0.02], plates: [0.02, 0.7], audio: [0.7, 0.73], compose: [0.73, 0.95], finalize: [0.95, 0.97], qc: [0.97, 1], done: [1, 1] };
const sanitize = (s: string) => s.replace(/[\\/:*?"<>|\s]+/g, '').replace(/·/g, '_');

function gitCommit() { try { return execFileSync('git', ['rev-parse', '--short', 'HEAD'], { cwd: ROOT, stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim(); } catch { return undefined; } }

export class RenderQueue {
  jobs = new Map<string, RenderJob>();
  private running: string | null = null;
  private cancelFns = new Map<string, () => void>();
  private canceled = new Set<string>();
  private saveTimer = new Map<string, NodeJS.Timeout>();

  constructor() {
    for (const j of loadJobs()) {
      if (j.status === 'running') { j.status = 'queued'; j.message = '服务重启，等待续渲（已完成镜头复用缓存）'; j.log.push(`[${now()}] 服务重启，任务重新排队`); }
      this.jobs.set(j.id, j);
    }
    setTimeout(() => this.tick(), 1500);
  }

  light(j: RenderJob) {
    const { project, ...rest } = j;
    return { ...rest, project: { id: project.id, name: project.name, aspect: project.aspect, duration: project.duration, platformId: project.platformId } as any, log: j.log.slice(-80) };
  }
  list() { return [...this.jobs.values()].map((j) => this.light(j)); }

  add(project: Project, settings: RenderSettings, batchId?: string) {
    const products = loadProducts();
    const product = products.find((p) => p.id === project.productId);
    if (!product?.model) throw new Error('产品未接入三维模型');
    const { platforms } = loadPlatforms();
    const platform = platforms.find((p) => p.id === project.platformId) || platforms[0];
    const tpl = templateById(project.templateId);
    const name = `${product.shortName}_${(tpl?.name || '自定义').replace(/^V\d+ · /, '')}_${platform.name}_${project.aspect.replace(':', 'x')}_${project.duration}s_${settings.resolution}`;
    const job: RenderJob = {
      id: uid('j'), batchId, name: sanitize(name), status: 'queued', stage: 'plan', progress: 0, stageProgress: 0, message: '排队中',
      project: JSON.parse(JSON.stringify(project)), settings, attempts: 0, createdAt: new Date().toISOString(), log: [], warnings: [],
      trace: { productSha: product.model.objSha256, gitCommit: gitCommit(), engine: ENGINE_VERSION },
    };
    const size = outputSize(project.aspect, settings.resolution);
    job.log.push(`[${now()}] 创建任务：${project.name} → ${size.w}×${size.h} ${settings.fps}fps ${settings.codec}`);
    if (!platform.durations.includes(project.duration)) job.warnings.push(`${project.duration}s 不在 ${platform.name} 推荐时长 ${platform.durations.join('/')}s 内`);
    if (!platform.aspects.includes(project.aspect)) job.warnings.push(`${project.aspect} 不是 ${platform.name} 推荐比例`);
    this.jobs.set(job.id, job); saveJob(job);
    setTimeout(() => this.tick(), 50);
    return job;
  }

  cancel(id: string) {
    const j = this.jobs.get(id); if (!j) throw new Error('任务不存在');
    if (j.status === 'queued') { j.status = 'canceled'; j.message = '已取消'; this.persist(j, true); }
    if (j.status === 'running') { this.canceled.add(id); this.cancelFns.get(id)?.(); j.message = '正在取消…'; }
    return j;
  }
  retry(id: string) {
    const j = this.jobs.get(id); if (!j) throw new Error('任务不存在');
    if (j.status === 'running' || j.status === 'queued') return j;
    Object.assign(j, { status: 'queued', stage: 'plan', progress: 0, stageProgress: 0, message: '重新排队', attempts: 0, qc: undefined, finishedAt: undefined });
    j.log.push(`[${now()}] 手动重新渲染`);
    this.persist(j, true);
    setTimeout(() => this.tick(), 50);
    return j;
  }
  remove(id: string) {
    const j = this.jobs.get(id); if (!j) return;
    if (j.status === 'running') throw new Error('任务正在渲染，请先取消');
    this.jobs.delete(id); deleteJobRecord(id);
  }

  private persist(j: RenderJob, now = false) {
    clearTimeout(this.saveTimer.get(j.id));
    if (now) { saveJob(j); return; }
    this.saveTimer.set(j.id, setTimeout(() => saveJob(j), 800));
  }

  private tick() {
    if (this.running) return;
    const next = [...this.jobs.values()].find((j) => j.status === 'queued');
    if (!next) { void closeBrowser(); return; }
    this.running = next.id;
    this.run(next).finally(() => { this.running = null; setTimeout(() => this.tick(), 100); });
  }

  private async run(j: RenderJob) {
    const log = (s: string) => { j.log.push(`[${now()}] ${s}`); if (j.log.length > 400) j.log.splice(0, j.log.length - 400); this.persist(j); };
    const stage = (s: JobStage, msg: string) => { j.stage = s; j.stageProgress = 0; j.message = msg; j.progress = WEIGHTS[s][0]; log(msg); this.persist(j, true); };
    const progress = (k: number, msg: string) => { j.stageProgress = Math.min(1, k); const [a, b] = WEIGHTS[j.stage]; j.progress = a + (b - a) * j.stageProgress; j.message = msg; this.persist(j); };
    const isCanceled = () => this.canceled.has(j.id);
    j.status = 'running'; j.attempts++; j.startedAt = new Date().toISOString(); j.warnings = j.warnings.filter((w) => !w.startsWith('质检'));
    try {
      stage('plan', `开始第 ${j.attempts} 次渲染`);
      const product = loadProducts().find((p) => p.id === j.project.productId)!;
      const platform = loadPlatforms().platforms.find((p) => p.id === j.project.platformId)!;
      const size = outputSize(j.project.aspect, j.settings.resolution);
      const segs = planSegments(j.project, product, j.settings.fps, size, j.settings.quality);
      j.platePlan = segs.map((s) => ({ shotId: s.id, key: s.key, cached: fs.existsSync(path.join(CACHE, 'plates', s.key + '.mp4')) }));
      log(`编排：${segs.length} 个镜头，${segs.filter((s) => s.transitionIn === 'fade').length} 个交叉淡化转场；缓存命中 ${j.platePlan.filter((x) => x.cached).length}`);

      stage('plates', '三维逐帧渲染（无头 Chromium · 确定性时间驱动）');
      const plates = await renderPlates(j, product, segs, { log, progress, canceled: isCanceled });

      stage('audio', '合成背景音乐与音效（无旁白）');
      const audio = await buildAudio(j.project, path.join(CACHE, 'audio', j.id));
      log(audio ? '音频：' + path.basename(audio) : '工程无音乐/音效轨，输出静音版');
      if (isCanceled()) throw new Error('已取消');

      stage('compose', 'Remotion 合成字幕 / 标注 / 转场 / 音频');
      const d0 = new Date(); const day = `${d0.getFullYear()}${String(d0.getMonth() + 1).padStart(2, '0')}${String(d0.getDate()).padStart(2, '0')}`;
      const sub = j.settings.outDir && /^[^.][^\0]*$/.test(j.settings.outDir) && !j.settings.outDir.includes('..') ? j.settings.outDir : path.join(day, sanitize(product.shortName), sanitize(platform.name));
      const dir = path.join(OUTPUT, sub);
      fs.mkdirSync(dir, { recursive: true });
      let ver = 1; while (fs.existsSync(path.join(dir, `${j.name}_v${ver}.mp4`))) ver++;
      const final = path.join(dir, `${j.name}_v${ver}.mp4`);
      const tmp = path.join(CACHE, 'remotion', `${j.id}.mp4`);
      const staged = path.join(CACHE, 'remotion', `${j.id}_final.mp4`);
      await composeVideo(j, product, platform, plates, audio, tmp, { log, progress, registerCancel: (fn) => this.cancelFns.set(j.id, fn) });
      if (isCanceled()) throw new Error('已取消');

      stage('finalize', '封装：BT.709 色彩标记 + 快速起播');
      const bsf = j.settings.codec === 'h265' ? 'hevc_metadata' : 'h264_metadata';
      await ffmpeg(['-y', '-hide_banner', '-loglevel', 'error', '-i', tmp, '-map', '0', '-c', 'copy', '-bsf:v', `${bsf}=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1`,
        '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-movflags', '+faststart', '-t', String(j.project.duration), staged]);
      fs.unlinkSync(tmp);

      stage('qc', '质量检测');
      // 先在缓存目录质检，质检流程完成后才放入 output/（避免留下未经检测的成片）
      const qc = await runQc(j, product, platform.safe[j.project.aspect], platform.captionScale, staged, dir, path.basename(final, '.mp4'));
      fs.renameSync(staged, final);
      j.output = path.relative(OUTPUT, final);
      j.outputUrl = '/output/' + j.output.split(path.sep).map(encodeURIComponent).join('/');
      if (qc.contactSheet) qc.contactSheet = '/output/' + path.relative(OUTPUT, qc.contactSheet).split(path.sep).map(encodeURIComponent).join('/');
      j.qc = qc;
      const report = { job: { id: j.id, name: j.name, createdAt: j.createdAt, settings: j.settings, trace: j.trace, batchId: j.batchId }, output: j.output, qc, project: j.project, log: j.log };
      fs.writeFileSync(final.replace(/\.mp4$/, '_质检报告.json'), JSON.stringify(report, null, 1));
      for (const c of qc.checks) if (!c.ok) log(`质检 ${c.level === 'error' ? '不通过' : '提示'}：${c.name} ${c.detail}`);
      if (!qc.ok) j.warnings.push('质检发现严重问题，不能标记为可发布');
      j.status = 'done'; j.stage = 'done'; j.progress = 1; j.stageProgress = 1; j.finishedAt = new Date().toISOString();
      j.message = qc.ok ? '完成 · 质检通过（待人工审核）' : '完成 · 质检有严重问题';
      log(`输出 output/${j.output}`);
      this.persist(j, true);
    } catch (e: any) {
      const msg = String(e?.message || e);
      const canceled = isCanceled() || msg === '已取消';
      log((canceled ? '已取消' : '失败：') + (canceled ? '' : msg));
      j.finishedAt = new Date().toISOString();
      if (!canceled && j.attempts < 2) {
        j.status = 'queued'; j.message = '失败，自动重试（已完成镜头不重复渲染）';
        log('自动重试');
        await closeBrowser();
      } else {
        j.status = canceled ? 'canceled' : 'failed'; j.message = canceled ? '已取消' : msg.slice(0, 300);
      }
      this.persist(j, true);
    } finally {
      this.canceled.delete(j.id); this.cancelFns.delete(j.id);
    }
  }

  /** 不重新渲染，只对已输出成片重新质检（质检规则更新后使用） */
  async requalify(id: string) {
    const j = this.jobs.get(id); if (!j?.output) throw new Error('没有输出文件');
    if (j.status === 'running') throw new Error('任务正在渲染');
    const product = loadProducts().find((p) => p.id === j.project.productId)!;
    const platform = loadPlatforms().platforms.find((p) => p.id === j.project.platformId)!;
    const final = path.join(OUTPUT, j.output);
    const qc = await runQc(j, product, platform.safe[j.project.aspect], platform.captionScale, final, path.dirname(final), path.basename(final, '.mp4'));
    if (qc.contactSheet) qc.contactSheet = '/output/' + path.relative(OUTPUT, qc.contactSheet).split(path.sep).map(encodeURIComponent).join('/');
    j.qc = qc;
    j.warnings = j.warnings.filter((w) => !w.startsWith('质检'));
    if (!qc.ok) j.warnings.push('质检发现严重问题，不能标记为可发布');
    j.message = qc.ok ? '完成 · 质检通过（待人工审核）' : '完成 · 质检有严重问题';
    j.log.push(`[${now()}] 重新质检：${qc.ok ? '通过' : '有严重问题'}`);
    const rp = final.replace(/\.mp4$/, '_质检报告.json');
    if (fs.existsSync(rp)) { const r = JSON.parse(fs.readFileSync(rp, 'utf8')); r.qc = qc; r.requalifiedAt = new Date().toISOString(); fs.writeFileSync(rp, JSON.stringify(r, null, 1)); }
    this.persist(j, true);
    return j;
  }

  reveal(id: string) {
    const j = this.jobs.get(id); if (!j?.output) throw new Error('没有输出文件');
    const f = path.join(OUTPUT, j.output);
    spawn('open', ['-R', f], { detached: true, stdio: 'ignore' }).unref();
    return f;
  }
}

function now() { return new Date().toLocaleTimeString('zh-CN', { hour12: false }); }
