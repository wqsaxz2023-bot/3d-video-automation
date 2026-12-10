// Remotion 成片合成：三维镜头（Three.js 逐帧渲染的无字镜头）+ 转场 + 字幕/标注/水温（与编辑器同一叠加层组件）+ 音乐音效。
// 本合成由平台按工程自动生成参数（一套源码模板控制全部实例），在平台编辑器里编辑，不在 Remotion Studio 里逐项编辑。
import React from 'react';
import { AbsoluteFill, continueRender, delayRender, getInputProps, useCurrentFrame, useVideoConfig } from 'remotion';
import { Audio, Video } from '@remotion/media';
import { TransitionSeries, linearTiming } from '@remotion/transitions';
import { fade } from '@remotion/transitions/fade';
import type { PlatformPreset, ProductDef, Project } from '../shared/types';
import { evaluate } from '../shared/timeline';
import { Overlay, type OverlayLabel } from '../shared/overlay';

export interface ShotPlate { id: string; src: string; frames: number; transitionIn: 'fade' | 'cut'; transitionFrames: number }
export interface CommercialProps {
  width: number; height: number; fps: number; durationInFrames: number;
  baseUrl: string;
  project: Project; product: ProductDef; platform: PlatformPreset;
  shots: ShotPlate[];
  labels: Record<string, OverlayLabel[]>;
  audio: string | null;
  darkScenes: string[];
  [key: string]: unknown;
}

// 字体（兰亭黑，本地渲染）：渲染前加载完成
const inputs = getInputProps() as Partial<CommercialProps>;
if (inputs.baseUrl && typeof document !== 'undefined') {
  const h = delayRender('加载字体');
  Promise.all([['LTH-Demi', 'LantingheiSC-Demibold.ttf'], ['LTH-Heavy', 'LantingheiSC-Heavy.ttf']].map(([n, f]) =>
    new FontFace(n, `url(${inputs.baseUrl}/fonts/${f})`).load().then((ff) => document.fonts.add(ff)),
  )).then(() => continueRender(h)).catch(() => continueRender(h));
}

export const Commercial: React.FC<CommercialProps> = (p) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const t = frame / fps;
  const st = evaluate(p.project, p.product, t);
  const safe = p.platform.safe[p.project.aspect];
  return (
    <AbsoluteFill style={{ backgroundColor: '#000' }}>
      <TransitionSeries>
        {p.shots.flatMap((s, i) => {
          const seq = (
            <TransitionSeries.Sequence key={s.id} name={`镜头 ${i + 1}`} durationInFrames={s.frames}>
              <Video src={s.src} muted objectFit="cover" style={{ position: 'absolute', width: '100%', height: '100%' }} />
            </TransitionSeries.Sequence>
          );
          if (i > 0 && s.transitionIn === 'fade' && s.transitionFrames > 0) {
            return [<TransitionSeries.Transition key={s.id + '_t'} presentation={fade()} timing={linearTiming({ durationInFrames: s.transitionFrames })} />, seq];
          }
          return [seq];
        })}
      </TransitionSeries>
      <Overlay W={width} H={height} safe={safe} scale={p.platform.captionScale} dark={p.darkScenes.includes(st.sceneId)}
        captions={st.captions} temp={st.temp} labels={p.labels[String(frame)] || []} />
      {p.audio && <Audio src={p.audio} />}
    </AbsoluteFill>
  );
};
