// 写实版逐帧 PNG → MP4（BT.709，CRF 12，faststart）+ 闪烁检查（逐帧平均亮度二阶差分、相邻帧局部块差异）+ ffprobe/全解码。
// 用法：npx tsx tools/realistic_encode.ts --frames build/realistic/push_frames --fps 30 --out output/场景版_待审核/A_写实版_realistic-v1/A写实_缓推预览_6s_1080x1920.mp4
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { FFENV, FFMPEG, FFPROBE } from '../server/paths';

const arg = (k: string, d: string) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; };
const dir = path.resolve(arg('frames', 'build/realistic/push_frames')), fps = +arg('fps', '30'), out = path.resolve(arg('out', 'review/realistic/push.mp4'));
const files = fs.readdirSync(dir).filter((f) => /^f_\d{4}\.png$/.test(f)).sort();
if (!files.length) throw new Error('没有帧：' + dir);
fs.mkdirSync(path.dirname(out), { recursive: true });
const tmp = out + '.part.mp4';
const run = (bin: string, args: string[]) => { const r = spawnSync(bin, args, { env: FFENV, encoding: 'utf8', maxBuffer: 1 << 28 }); if (r.status !== 0) throw new Error(`${path.basename(bin)} 失败：${(r.stderr || '').slice(-800)}`); return r; };
run(FFMPEG, ['-y', '-hide_banner', '-loglevel', 'error', '-framerate', String(fps), '-start_number', '1', '-i', path.join(dir, 'f_%04d.png'),
  '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-c:v', 'libx264', '-preset', 'slow', '-crf', '12',
  '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-bsf:v', 'h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1', '-movflags', '+faststart', tmp]);
fs.renameSync(tmp, out);
const probe = JSON.parse(run(FFPROBE, ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', out]).stdout);
const v = probe.streams.find((s: any) => s.codec_type === 'video');
// 全解码（无错误）
// Remotion 自带 ffmpeg 的 null 输出没有默认编码器：显式用 rawvideo 编码器做“完整解码”，并统计解出的帧数
const dec = spawnSync(FFMPEG, ['-v', 'error', '-i', out, '-map', '0:v:0', '-c:v', 'rawvideo', '-f', 'null', '-'], { env: FFENV, encoding: 'utf8' });
const decCount = spawnSync(FFPROBE, ['-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', out], { env: FFENV, encoding: 'utf8' });
// 闪烁：解码为 64×114 灰度小图，逐帧平均亮度 + 相邻帧块差（缓推是平滑运动，块差应平滑变化）
const W = 64, H = 114;
const raw = spawnSync(FFMPEG, ['-v', 'error', '-i', out, '-vf', `scale=${W}:${H}:flags=area,format=gray`, '-f', 'image2pipe', '-c:v', 'rawvideo', '-'], { env: FFENV, maxBuffer: 1 << 28 }).stdout as Buffer;
const n = Math.floor(raw.length / (W * H));
const mean: number[] = [], diff: number[] = [];
for (let i = 0; i < n; i++) {
  let s = 0, d = 0;
  for (let j = 0; j < W * H; j++) { const x = raw[i * W * H + j]; s += x; if (i > 0) d += Math.abs(x - raw[(i - 1) * W * H + j]); }
  mean.push(s / (W * H)); if (i > 0) diff.push(d / (W * H));
}
const d2 = mean.slice(2).map((m, i) => Math.abs(m - 2 * mean[i + 1] + mean[i]));
const dd = diff.slice(1).map((x, i) => Math.abs(x - diff[i]));
const report = {
  file: out, codec: v.codec_name, size: `${v.width}x${v.height}`, fps: v.r_frame_rate, frames: +v.nb_frames, duration: +probe.format.duration,
  color: [v.color_primaries, v.color_transfer, v.color_space].join('/'), fullDecode: dec.status === 0 && !(dec.stderr || '').trim() ? '通过' : '失败', decodeErrors: (dec.stderr || '').trim() || '无', decodedFrames: +(decCount.stdout || '0').trim(),
  flicker: { meanLumaRange: [Math.min(...mean).toFixed(1), Math.max(...mean).toFixed(1)], maxLumaSecondDiff: +Math.max(...d2).toFixed(3), maxFrameDiffJump: +Math.max(...dd).toFixed(3), avgFrameDiff: +(diff.reduce((a, b) => a + b, 0) / diff.length).toFixed(3) },
};
fs.writeFileSync(out.replace(/\.mp4$/, '_检查.json'), JSON.stringify(report, null, 1));
console.log(JSON.stringify(report, null, 1));
