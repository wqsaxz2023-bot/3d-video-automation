// 对已编码的写实版 MP4 单独做 ffprobe + 完整解码（rawvideo → null）+ 解码帧数统计（不重编码）
import { spawnSync } from 'node:child_process';
import { FFENV, FFMPEG, FFPROBE } from '../server/paths';
for (const f of process.argv.slice(2)) {
  const probe = JSON.parse(spawnSync(FFPROBE, ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', f], { env: FFENV, encoding: 'utf8' }).stdout);
  const v = probe.streams.find((s: any) => s.codec_type === 'video');
  const dec = spawnSync(FFMPEG, ['-v', 'error', '-i', f, '-map', '0:v:0', '-c:v', 'rawvideo', '-f', 'null', '-'], { env: FFENV, encoding: 'utf8' });
  const n = spawnSync(FFPROBE, ['-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', f], { env: FFENV, encoding: 'utf8' }).stdout.trim();
  console.log(JSON.stringify({ file: f, codec: v.codec_name, size: `${v.width}x${v.height}`, fps: v.r_frame_rate, nbFrames: +v.nb_frames, decodedFrames: +n, duration: +probe.format.duration, color: [v.color_primaries, v.color_transfer, v.color_space].join('/'), fullDecode: dec.status === 0 && !dec.stderr.trim() ? '通过' : '失败：' + dec.stderr.trim().slice(0, 300) }));
}
