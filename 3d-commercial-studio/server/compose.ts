// Remotion 合成：镜头片段 + 转场 + 字幕/标注/水温 + 音乐音效 → MP4（H.264/H.265）。
import path from 'node:path';
import fs from 'node:fs';
import { bundle } from '@remotion/bundler';
import { makeCancelSignal, renderMedia, selectComposition } from '@remotion/renderer';
import type { PlatformPreset, ProductDef, RenderJob } from '../src/shared/types';
import { outputSize } from '../src/shared/types';
import type { CommercialProps } from '../src/remotion/Commercial';
import { SCENE_DARK } from './sceneMeta';
import { BASE_URL, CACHE, ROOT, chromiumPaths } from './paths';
import type { PlateResult } from './plates';

let bundlePromise: Promise<string> | null = null;
export function getBundle(log: (s: string) => void) {
  if (!bundlePromise) {
    log('打包 Remotion 合成（首次约 20–40 秒，之后复用）');
    bundlePromise = bundle({ entryPoint: path.join(ROOT, 'src/remotion/index.tsx'), outDir: path.join(CACHE, 'remotion', 'bundle'), onProgress: () => undefined })
      .catch((e) => { bundlePromise = null; throw e; });
  }
  return bundlePromise;
}

export async function composeVideo(job: RenderJob, product: ProductDef, platform: PlatformPreset, plates: PlateResult[], audio: string | null, out: string, hooks: {
  log: (s: string) => void; progress: (k: number, msg: string) => void; registerCancel: (fn: () => void) => void;
}) {
  const fps = job.settings.fps, size = outputSize(job.project.aspect, job.settings.resolution);
  const total = Math.round(job.project.duration * fps);
  const labels: Record<string, any[]> = {};
  for (const pr of plates) {
    for (let k = 0; k < pr.seg.endF - pr.seg.startF; k++) {
      const L = pr.labels[k];
      if (L && L.length) labels[String(pr.seg.startF + k)] = L;
    }
  }
  const props: CommercialProps = {
    width: size.w, height: size.h, fps, durationInFrames: total, baseUrl: BASE_URL,
    project: job.project, product, platform,
    shots: plates.map((pr) => ({ id: pr.seg.id, src: pr.url, frames: pr.seg.endF - pr.seg.startF + pr.seg.handleF, transitionIn: pr.seg.transitionIn, transitionFrames: pr.seg.transitionF })),
    labels,
    audio: audio ? `${BASE_URL}/cache/audio/${path.basename(audio)}` : null,
    darkScenes: SCENE_DARK,
  };
  const sum = props.shots.reduce((a, s) => a + s.frames, 0) - props.shots.reduce((a, s) => a + (s.transitionIn === 'fade' ? s.transitionFrames : 0), 0);
  if (sum !== total) throw new Error(`镜头帧数合计 ${sum} ≠ 成片 ${total} 帧（转场把手计算错误）`);
  const serveUrl = await getBundle(hooks.log);
  const browserExecutable = chromiumPaths().shell || undefined;
  const composition = await selectComposition({ serveUrl, id: 'Commercial', inputProps: props, browserExecutable, logLevel: 'warn' });
  const { cancelSignal, cancel } = makeCancelSignal();
  hooks.registerCancel(cancel);
  hooks.log(`Remotion 合成 ${size.w}×${size.h} ${fps}fps ${total} 帧 · ${job.settings.codec.toUpperCase()} CRF ${job.settings.crf}`);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  await renderMedia({
    composition, serveUrl, inputProps: props, outputLocation: out, browserExecutable,
    codec: job.settings.codec === 'h265' ? 'h265' : 'h264', crf: job.settings.crf, pixelFormat: 'yuv420p', colorSpace: 'bt709',
    imageFormat: 'jpeg', jpegQuality: 95, audioCodec: 'aac', audioBitrate: '192k', x264Preset: 'medium',
    concurrency: 2, cancelSignal, logLevel: 'warn', overwrite: true,
    onProgress: ({ progress, renderedFrames, encodedFrames }) => hooks.progress(progress, `合成 ${renderedFrames}/${total} 帧 · 编码 ${encodedFrames}`),
  });
}
