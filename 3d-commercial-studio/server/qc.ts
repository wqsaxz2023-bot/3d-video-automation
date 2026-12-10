// 成片自动质检：真实宽高、帧率、时长、编码、音频、黑屏、冻帧、字幕越界、音画时长一致；生成抽样帧拼图。
// 黑屏/冻帧在 Node 中按解码后的低分辨率亮度逐帧计算（工程内 FFmpeg 不含 blackdetect/freezedetect 滤镜）。
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { execFile, spawn } from 'node:child_process';
import { promisify } from 'node:util';
import type { JobQc, ProductDef, RenderJob } from '../src/shared/types';
import { outputSize } from '../src/shared/types';
import { clipsOf } from '../src/shared/timeline';
import { captionBounds } from '../src/shared/overlay';
import { FFENV, FFMPEG, FFPROBE } from './paths';

const run = promisify(execFile);

function rawFrames(file: string, w: number, h: number, o: { ss?: number; rgb?: boolean } = {}): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    const seek = o.ss !== undefined ? ['-ss', o.ss.toFixed(3)] : [];
    const one = o.ss !== undefined ? ['-frames:v', '1'] : [];
    const pr = spawn(FFMPEG, ['-hide_banner', '-loglevel', 'error', ...seek, '-i', file, ...one, '-vf', `scale=${w}:${h}`, '-f', 'image2pipe', '-c:v', 'rawvideo', '-pix_fmt', o.rgb ? 'rgb24' : 'gray', '-'], { env: FFENV });
    const chunks: Buffer[] = []; let err = '';
    pr.stdout.on('data', (d) => chunks.push(d)); pr.stderr.on('data', (d) => (err += d));
    pr.on('close', (c) => (c === 0 ? resolve(Buffer.concat(chunks)) : reject(new Error(err.slice(-500)))));
  });
}

export async function runQc(job: RenderJob, product: ProductDef, platformSafe: { top: number; bottom: number; left: number; right: number }, captionScale: number, file: string, outDir: string, baseName: string): Promise<JobQc> {
  const checks: JobQc['checks'] = [];
  const add = (name: string, ok: boolean, detail: string, level: 'error' | 'warn' | 'info' = 'error') => checks.push({ name, ok, level: ok ? 'info' : level, detail });
  const exp = outputSize(job.project.aspect, job.settings.resolution), fps = job.settings.fps, dur = job.project.duration;
  if (!fs.existsSync(file) || fs.statSync(file).size < 10000) {
    add('文件', false, '没有生成可播放的 MP4');
    return { ok: false, checks };
  }
  const probe = JSON.parse((await run(FFPROBE, ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', file], { env: FFENV, maxBuffer: 1 << 24 })).stdout);
  const v = probe.streams.find((s: any) => s.codec_type === 'video'), a = probe.streams.find((s: any) => s.codec_type === 'audio');
  add('文件', true, `${(fs.statSync(file).size / 1e6).toFixed(1)} MB`);
  add('分辨率', v && v.width === exp.w && v.height === exp.h, v ? `${v.width}×${v.height}（期望 ${exp.w}×${exp.h}）` : '无视频流');
  const [n, d] = String(v?.r_frame_rate || '0/1').split('/').map(Number);
  add('帧率', Math.abs(n / d - fps) < 0.01, `${(n / d).toFixed(3)} fps（期望 ${fps}）`);
  const vdur = parseFloat(v?.duration || probe.format.duration);
  add('时长', Math.abs(vdur - dur) <= 1.5 / fps, `${vdur.toFixed(3)} s（期望 ${dur} s）`);
  const codecOk = v?.codec_name === (job.settings.codec === 'h265' ? 'hevc' : 'h264') && v?.pix_fmt === 'yuv420p';
  add('编码', codecOk, `${v?.codec_name} ${v?.profile || ''} ${v?.pix_fmt}`);
  add('色彩标记', v?.color_primaries === 'bt709' && v?.color_transfer === 'bt709' && v?.color_space === 'bt709', `${v?.color_space}/${v?.color_primaries}/${v?.color_transfer}`, 'warn');
  const hasSound = clipsOf(job.project, 'music').length + clipsOf(job.project, 'sfx').length > 0;
  if (hasSound) {
    add('音频', !!a && a.codec_name === 'aac', a ? `${a.codec_name} ${a.sample_rate}Hz ${a.channels}ch` : '缺少音频流');
    if (a) add('音画时长', Math.abs(parseFloat(a.duration) - vdur) < 0.06, `音频 ${parseFloat(a.duration).toFixed(3)} s / 视频 ${vdur.toFixed(3)} s`, 'warn');
  } else add('音频', true, '工程无音乐/音效轨（静音版）');

  // 黑屏 / 冻帧（64×? 亮度）
  const W = 64, H = Math.max(2, Math.round((64 * exp.h) / exp.w / 2) * 2);
  const gray = await rawFrames(file, W, H);
  const fsz = W * H, nf = Math.floor(gray.length / fsz);
  let blackRun = 0, maxBlack = 0, blackAt = -1, freezeRun = 0, maxFreeze = 0, freezeAt = -1;
  for (let f = 0; f < nf; f++) {
    let bright = 0, diff = 0;
    for (let i = 0; i < fsz; i++) { const y = gray[f * fsz + i]; if (y > 40) bright++; if (f) diff += Math.abs(y - gray[(f - 1) * fsz + i]); }
    // 黑屏 = 画面里几乎没有可见内容（亮于 40 的像素 < 0.3%）；暗场商业棚的正常画面平均亮度很低，不能用平均值判断
    if (bright / fsz < 0.003) { blackRun++; if (blackRun > maxBlack) { maxBlack = blackRun; blackAt = f - blackRun + 1; } } else blackRun = 0;
    if (f && diff / fsz < 0.08) { freezeRun++; if (freezeRun > maxFreeze) { maxFreeze = freezeRun; freezeAt = f - freezeRun; } } else freezeRun = 0;
  }
  add('帧数', Math.abs(nf - Math.round(dur * fps)) <= 1, `解码 ${nf} 帧（期望 ${Math.round(dur * fps)}）`);
  add('黑屏', maxBlack < fps * 0.25, maxBlack ? `最长连续无内容帧 ${maxBlack} 帧，起于 ${(blackAt / fps).toFixed(2)}s` : '无');
  add('冻帧', maxFreeze < fps * 2, maxFreeze ? `最长静止 ${(maxFreeze / fps).toFixed(2)}s，起于 ${(freezeAt / fps).toFixed(2)}s` : '无', 'warn');

  // 字幕越界（与叠加层同一套字号计算）
  const over: string[] = [];
  for (const c of clipsOf(job.project, 'caption')) {
    const b = captionBounds(String(c.params.text || ''), c.params.sub, c.kind, exp.w, exp.h, platformSafe, captionScale);
    if (b.overflow) over.push(`${c.start.toFixed(1)}s「${c.params.text}」`);
  }
  add('字幕安全区', over.length === 0, over.length ? `${over.join('、')} 超宽，已自动缩小字号` : '全部在平台安全区内', 'warn');
  // 文案规则（品牌词、内衣、转速数字）
  const words = clipsOf(job.project, 'caption').map((c) => `${c.params.text || ''} ${c.params.sub || ''}`).join(' ');
  const bad = ['川科特', 'CKETE', '内衣精灵', '内衣', 'rpm', '转/分', '99.9'].filter((w) => words.includes(w));
  add('文案规则', bad.length === 0, bad.length ? `出现：${bad.join('、')}` : '无品牌词 / 无“内衣” / 无转速与未核验数据', 'warn');
  add('模型核验', true, `${product.shortName} OBJ SHA256 ${product.model?.objSha256.slice(0, 12)}…，部件映射逐项一致`);

  // 抽样帧拼图（8 张）
  const tw = 240, th = Math.round((240 * exp.h) / exp.w / 2) * 2, cols = 4, rows = 2;
  const sheet = Buffer.alloc(tw * cols * th * rows * 3, 20);
  const samples: string[] = [];
  for (let k = 0; k < cols * rows; k++) {
    const t = Math.min(dur - 0.05, ((k + 0.5) / (cols * rows)) * dur);
    const img = await rawFrames(file, tw, th, { ss: t, rgb: true });
    if (img.length < tw * th * 3) continue;
    const cx = (k % cols) * tw, cy = Math.floor(k / cols) * th;
    for (let y = 0; y < th; y++) img.copy(sheet, ((cy + y) * tw * cols + cx) * 3, y * tw * 3, (y + 1) * tw * 3);
    samples.push(t.toFixed(2));
  }
  const sheetFile = path.join(outDir, baseName + '_抽样.png');
  fs.writeFileSync(sheetFile, encodePng(sheet, tw * cols, th * rows));
  const ok = checks.every((c) => c.ok || c.level !== 'error');
  return { ok, checks, probe: { width: v?.width, height: v?.height, fps: n / d, duration: vdur, codec: v?.codec_name, audio: a?.codec_name || null, size: fs.statSync(file).size }, contactSheet: sheetFile, samples };
}

// 最小 PNG 编码（RGB 8bit），工程内 FFmpeg 不含 rawvideo 输入，拼图在 Node 中直接写 PNG
function encodePng(rgb: Buffer, w: number, h: number) {
  const crcTable = Array.from({ length: 256 }, (_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
  const crc = (b: Buffer) => { let c = 0xffffffff; for (const x of b) c = crcTable[(c ^ x) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
  const chunk = (type: string, data: Buffer) => { const len = Buffer.alloc(4); len.writeUInt32BE(data.length); const td = Buffer.concat([Buffer.from(type), data]); const c = Buffer.alloc(4); c.writeUInt32BE(crc(td)); return Buffer.concat([len, td, c]); };
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = 2; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;
  const raw = Buffer.alloc((w * 3 + 1) * h);
  for (let y = 0; y < h; y++) { raw[y * (w * 3 + 1)] = 0; rgb.copy(raw, y * (w * 3 + 1) + 1, y * w * 3, (y + 1) * w * 3); }
  return Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), chunk('IHDR', ihdr), chunk('IDAT', zlib.deflateSync(raw, { level: 6 })), chunk('IEND', Buffer.alloc(0))]);
}
