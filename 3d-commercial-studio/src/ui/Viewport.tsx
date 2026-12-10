import { useEffect, useMemo, useRef, useState } from 'react';
import { Canvas } from '@react-three/fiber';
import { ASPECTS } from '../shared/types';
import { evaluate } from '../shared/timeline';
import { Overlay } from '../shared/overlay';
import { sceneById } from '../engine/studio';
import { CAMERA_PRESETS, SCENE_SHOT_NAMES } from '../engine/camera';
import { Scene3D } from './Scene3D';
import { platformOf, productOf, useStudio } from './store';
import { fmtTime, Icon } from './widgets';

const S = useStudio;

export function Viewport() {
  const project = S((s) => s.project);
  const product = productOf(project);
  const wrapRef = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState({ w: 800, h: 600 });
  useEffect(() => {
    const el = wrapRef.current; if (!el) return;
    const ro = new ResizeObserver(() => setBox({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el); return () => ro.disconnect();
  }, []);
  if (!project || !product) return <div className="viewport-empty">请选择或新建工程</div>;
  const a = ASPECTS[project.aspect];
  const pad = 24;
  const k = Math.min((box.w - pad * 2) / a.w, (box.h - pad * 2) / a.h);
  const fw = Math.max(80, Math.floor(a.w * k)), fh = Math.max(80, Math.floor(a.h * k));
  return (
    <div className="viewport">
      <div className="viewport-stage" ref={wrapRef}>
        <div className="frame" style={{ width: fw, height: fh }}>
          {product.model ? <Stage3D key={product.id} /> : <div className="viewport-empty">该产品尚未接入三维模型（开发中）</div>}
          <OverlayLayer fw={fw} fh={fh} />
          <LoadingCover />
        </div>
      </div>
      <Transport />
    </div>
  );
}

function Stage3D() {
  const project = S((s) => s.project)!;
  const product = productOf(project)!;
  const dark = sceneById(project.sceneId).dark;
  return (
    <Canvas
      className="canvas3d"
      dpr={[1, 2]}
      gl={{ antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' }}
      camera={{ fov: 28, near: 0.01, far: 30, position: [0.4, 0.5, 0.9] }}
      style={{ background: dark ? '#111' : '#e8e5e0' }}
    >
      <Scene3D
        product={product}
        mode="editor"
        getProject={() => S.getState().project}
        getTime={() => S.getState().t}
        view={() => { const s = S.getState(); return { review: s.review, freeCam: s.freeCam, aspectId: s.project?.aspect ?? null, quality: s.quality, hidden: s.hidden }; }}
        onTick={(dt) => {
          const s = S.getState();
          if (!s.playing || !s.project) return;
          let t = s.t + dt;
          if (t >= s.project.duration) { if (s.loop) t = 0; else { t = s.project.duration; S.setState({ playing: false }); } }
          S.setState({ t });
        }}
        onFrame={(labels) => {
          const prev = S.getState().labels;
          if (labels.length || prev.length) S.setState({ labels });
        }}
        onProgress={(p) => S.setState({ engine: { ...S.getState().engine, stage: p.stage, pct: p.total ? p.loaded / p.total : 0 } })}
        onReady={(_h, eng) => S.setState({
          engine: {
            stage: '就绪', pct: 1,
            info: { ...eng.stats, validation: eng.validation, parts: eng.partInfo(), mtlNames: eng.mtlNames, dims: eng.dims },
          },
        })}
        onError={(e) => S.setState({ engine: { stage: '加载失败', pct: 0, error: e.message } })}
      />
    </Canvas>
  );
}

function OverlayLayer({ fw, fh }: { fw: number; fh: number }) {
  const project = S((s) => s.project)!;
  const t = S((s) => s.t);
  const labels = S((s) => s.labels);
  const showSafe = S((s) => s.showSafe);
  const showOverlay = S((s) => s.showOverlay);
  const product = productOf(project)!;
  const platform = platformOf(project);
  const a = ASPECTS[project.aspect];
  const safe = platform?.safe[project.aspect] || { top: 0.05, bottom: 0.1, left: 0.05, right: 0.05 };
  const st = useMemo(() => evaluate(project, product, t), [project, product, t]);
  const k = fw / a.w;
  return (
    <>
      {showOverlay && (
        <div style={{ position: 'absolute', left: 0, top: 0, width: a.w, height: a.h, transform: `scale(${k})`, transformOrigin: '0 0', pointerEvents: 'none' }}>
          <Overlay W={a.w} H={a.h} safe={safe} scale={platform?.captionScale ?? 1} dark={sceneById(st.sceneId).dark} captions={st.captions} temp={st.temp} labels={labels} />
        </div>
      )}
      {showSafe && (
        <div className="safe-guide" style={{ left: safe.left * fw, top: safe.top * fh, right: safe.right * fw, bottom: safe.bottom * fh }} title={`${platform?.name} ${project.aspect} 安全区（制作建议）`}>
          <span>{platform?.name} 安全区</span>
        </div>
      )}
    </>
  );
}

function LoadingCover() {
  const engine = S((s) => s.engine);
  if (engine.stage === '就绪') return null;
  return (
    <div className="loading-cover">
      {engine.error ? (
        <div className="err"><b>模型加载失败</b><div>{engine.error}</div></div>
      ) : (
        <div>
          <div className="spinner" />
          <div className="ld-stage">{engine.stage}</div>
          <div className="bar"><i style={{ width: `${Math.round(engine.pct * 100)}%` }} /></div>
          <div className="ld-note">正在读取真实 OBJ（约 29MB，75.8 万三角面）并核对部件映射</div>
        </div>
      )}
    </div>
  );
}

function Transport() {
  const project = S((s) => s.project)!;
  const t = S((s) => s.t);
  const playing = S((s) => s.playing);
  const loop = S((s) => s.loop);
  const freeCam = S((s) => s.freeCam);
  const showSafe = S((s) => s.showSafe);
  const showOverlay = S((s) => s.showOverlay);
  const quality = S((s) => s.quality);
  const review = S((s) => s.review);
  const fps = project.fps;
  const st = evaluate(project, productOf(project)!, t);
  const shot = st.camera?.clip;
  const step = (d: number) => S.setState({ playing: false, t: Math.min(project.duration, Math.max(0, Math.round((t + d) * fps) / fps)) });
  return (
    <div className="transport">
      <div className="tp-left">
        <button className="ibtn" title="回到开头 (Home)" onClick={() => S.setState({ t: 0 })}><Icon name="start" /></button>
        <button className="ibtn" title="上一帧 (←)" onClick={() => step(-1 / fps)}><Icon name="prev" /></button>
        <button className="ibtn play" title="播放/暂停 (空格)" onClick={() => { const s = S.getState(); S.setState({ playing: !s.playing, t: s.t >= project.duration - 1e-3 ? 0 : s.t }); }}><Icon name={playing ? 'pause' : 'play'} /></button>
        <button className="ibtn" title="下一帧 (→)" onClick={() => step(1 / fps)}><Icon name="next" /></button>
        <button className="ibtn" title="跳到结尾 (End)" onClick={() => S.setState({ t: project.duration })}><Icon name="end" /></button>
        <button className={'ibtn' + (loop ? ' on' : '')} title="循环播放" onClick={() => S.setState({ loop: !loop })}><Icon name="loop" /></button>
        <span className="tc">{fmtTime(t, fps)} <em>/ {fmtTime(project.duration, fps)}</em></span>
        <span className="shot-name">{shot ? `${CAMERA_PRESETS[shot.kind]?.name ?? SCENE_SHOT_NAMES[shot.kind] ?? shot.kind} · ${shot.label ?? ''}` : ''}</span>
      </div>
      <div className="tp-right">
        <label className={'chip' + (freeCam ? ' on' : '')} title="自由视角：鼠标拖动旋转、滚轮缩放（不影响镜头轨道）"><input type="checkbox" checked={freeCam} onChange={(e) => S.setState({ freeCam: e.target.checked })} />自由视角</label>
        <label className={'chip' + (showSafe ? ' on' : '')}><input type="checkbox" checked={showSafe} onChange={(e) => S.setState({ showSafe: e.target.checked })} />安全区</label>
        <label className={'chip' + (showOverlay ? ' on' : '')}><input type="checkbox" checked={showOverlay} onChange={(e) => S.setState({ showOverlay: e.target.checked })} />字幕层</label>
        <select value={review} onChange={(e) => S.setState({ review: e.target.value as any })} title="着色模式">
          <option value="normal">真实材质</option>
          <option value="roles">零件角色核验</option>
          <option value="mtl">MTL 历史色（仅审核）</option>
        </select>
        <select value={quality} onChange={(e) => S.setState({ quality: e.target.value as any })} title="预览质量">
          <option value="fast">快速预览</option>
          <option value="standard">标准</option>
          <option value="high">高质量（GTAO）</option>
        </select>
      </div>
    </div>
  );
}
