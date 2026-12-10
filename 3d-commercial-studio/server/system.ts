// 硬件与工具检测：决定渲染档位建议
import os from 'node:os';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { createRequire } from 'node:module';
import { FFENV, FFMPEG, chromiumPaths } from './paths';

const run = promisify(execFile);
const require = createRequire(import.meta.url);
let cached: any = null;

export async function systemInfo() {
  if (cached) return cached;
  let gpu = '未知 GPU';
  try {
    const { stdout } = await run('/usr/sbin/system_profiler', ['SPDisplaysDataType'], { timeout: 8000 });
    const model = /Chipset Model:\s*(.+)/.exec(stdout)?.[1]?.trim();
    const cores = /Total Number of Cores:\s*(\d+)/.exec(stdout)?.[1];
    const metal = /Metal Support:\s*(.+)/.exec(stdout)?.[1]?.trim();
    gpu = [model, cores && `${cores} 核`, metal].filter(Boolean).join(' · ');
  } catch { /* 非 macOS */ }
  let ffmpegVersion: string | null = null;
  try { ffmpegVersion = (await run(FFMPEG, ['-version'], { env: FFENV })).stdout.split('\n')[0].replace('ffmpeg version ', '').split(' ')[0]; } catch { /* 无 */ }
  const memGB = Math.round(os.totalmem() / 2 ** 30);
  const ch = chromiumPaths();
  const notes: string[] = [];
  if (memGB <= 8) notes.push('内存 8GB：渲染队列单任务顺序执行；Remotion 合成并发 2；渲染期间避免同时运行配音/大型模型。');
  notes.push('三维逐帧使用 GPU（Metal/ANGLE）；成片编码使用 libx264/libx265（CPU）。');
  cached = {
    cpu: os.cpus()[0]?.model || os.arch(), cores: os.cpus().length, memGB, gpu, platform: `${os.platform()} ${os.release()}`,
    ffmpeg: FFMPEG, ffmpegVersion, chromium: ch.full, chromiumShell: ch.shell,
    remotion: require('remotion/package.json').version, node: process.version,
    maxResolution: memGB <= 8 ? '建议 1080p 正式成片；4K 可渲染，单条耗时约 4 倍，适合夜间批量' : '4K 可用',
    notes,
  };
  return cached;
}
