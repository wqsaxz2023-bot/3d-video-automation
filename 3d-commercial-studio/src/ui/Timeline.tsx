// 多轨时间线：拖动（移动）、拖边（裁剪）、选择、拆分、复制、删除、吸附、缩放；片段重叠时自动分行显示。
import { useEffect, useMemo, useRef } from 'react';
import type { Clip, Project, Track } from '../shared/types';
import { libItem, TRACK_COLOR } from './library';
import { beginDrag, deleteSelected, dragEdit, duplicateSelected, edit, endDrag, splitAtPlayhead, useStudio } from './store';
import { Icon, fmtTime } from './widgets';

const S = useStudio;
const ROW = 24, HEAD = 132;

function layoutRows(clips: Clip[]) {
  const sorted = [...clips].sort((a, b) => a.start - b.start || a.end - b.end);
  const ends: number[] = [];
  const row = new Map<string, number>();
  for (const c of sorted) {
    let r = ends.findIndex((e) => e <= c.start + 1e-6);
    if (r < 0) { r = ends.length; ends.push(0); }
    ends[r] = c.end; row.set(c.id, r);
  }
  return { row, rows: Math.max(1, ends.length) };
}

export function Timeline() {
  const project = S((s) => s.project);
  const zoom = S((s) => s.zoom);
  const snap = S((s) => s.snap);
  const selected = S((s) => s.selected);
  const scrollRef = useRef<HTMLDivElement>(null);
  const fit = () => { const el = scrollRef.current; if (el && project) S.setState({ zoom: Math.max(8, (el.clientWidth - 24) / project.duration) }); };
  useEffect(() => { fit(); }, [project?.id, project?.duration]);
  if (!project) return null;
  const W = project.duration * zoom + 40;
  return (
    <div className="timeline">
      <div className="tl-toolbar">
        <button className="btn sm" disabled={!selected} onClick={splitAtPlayhead} title="在播放头处拆分所选片段 (S)"><Icon name="cut" size={14} />拆分</button>
        <button className="btn sm" disabled={!selected} onClick={duplicateSelected} title="复制所选片段 (⌘D)"><Icon name="copy" size={14} />复制</button>
        <button className="btn sm" disabled={!selected} onClick={deleteSelected} title="删除所选片段 (Delete)"><Icon name="trash" size={14} />删除</button>
        <span className="sep" />
        <label className={'chip' + (snap ? ' on' : '')}><input type="checkbox" checked={snap} onChange={(e) => S.setState({ snap: e.target.checked })} /><Icon name="magnet" size={13} />吸附</label>
        <label className="zoom">缩放<input type="range" min={8} max={240} value={zoom} onChange={(e) => S.setState({ zoom: +e.target.value })} /></label>
        <button className="btn sm ghost" onClick={fit}>适应宽度</button>
        <span className="tl-hint">拖动片段移动 · 拖边缘裁剪 · 点击标尺定位播放头</span>
      </div>
      <div className="tl-body">
        <div className="tl-heads">
          <div className="tl-ruler-head" />
          {project.tracks.map((tr) => <TrackHead key={tr.id} tr={tr} rows={layoutRows(tr.clips).rows} />)}
        </div>
        <div className="tl-scroll" ref={scrollRef}>
          <div style={{ width: W, position: 'relative' }}>
            <Ruler project={project} zoom={zoom} />
            {project.tracks.map((tr) => <Lane key={tr.id} tr={tr} project={project} zoom={zoom} />)}
            <Playhead zoom={zoom} />
          </div>
        </div>
      </div>
    </div>
  );
}

function TrackHead({ tr, rows }: { tr: Track; rows: number }) {
  const disabled = tr.type === 'voice';
  return (
    <div className={'tl-head' + (tr.muted ? ' muted' : '')} style={{ height: rows * ROW + 8 }}>
      <i style={{ background: TRACK_COLOR[tr.type] }} />
      <span>{tr.name}{disabled && <em className="dev-inline">停用</em>}</span>
      {!disabled && (
        <>
          <button className={'ibtn xs' + (tr.locked ? ' on' : '')} title={tr.locked ? '解锁轨道' : '锁定轨道'} onClick={() => edit((p) => { const t = p.tracks.find((x) => x.id === tr.id)!; t.locked = !t.locked; })}><Icon name="lock" size={12} /></button>
          <button className={'ibtn xs' + (tr.muted ? ' on' : '')} title={tr.muted ? '启用轨道' : '停用轨道（预览与渲染都不计入）'} onClick={() => edit((p) => { const t = p.tracks.find((x) => x.id === tr.id)!; t.muted = !t.muted; })}><Icon name={tr.muted ? 'eyeOff' : 'eye'} size={12} /></button>
        </>
      )}
    </div>
  );
}

function Ruler({ project, zoom }: { project: Project; zoom: number }) {
  const ticks = useMemo(() => {
    const step = zoom > 90 ? 0.5 : zoom > 40 ? 1 : zoom > 18 ? 2 : 5;
    const out: number[] = []; for (let t = 0; t <= project.duration + 1e-6; t += step) out.push(+t.toFixed(3)); return out;
  }, [project.duration, zoom]);
  const seek = (e: React.PointerEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const set = (x: number) => S.setState({ t: Math.max(0, Math.min(project.duration, x / zoom)), playing: false });
    set(e.clientX - r.left);
    const move = (ev: PointerEvent) => set(ev.clientX - r.left);
    const up = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); };
    window.addEventListener('pointermove', move); window.addEventListener('pointerup', up);
  };
  return (
    <div className="tl-ruler" onPointerDown={seek}>
      {ticks.map((t) => <span key={t} style={{ left: t * zoom }}>{Number.isInteger(t) ? `${t}s` : ''}</span>)}
      <div className="tl-end" style={{ left: project.duration * zoom }} />
    </div>
  );
}

function Playhead({ zoom }: { zoom: number }) {
  const t = S((s) => s.t);
  const fps = S((s) => s.project?.fps ?? 30);
  return <div className="tl-playhead" style={{ left: t * zoom }}><b>{fmtTime(t, fps)}</b></div>;
}

function Lane({ tr, project, zoom }: { tr: Track; project: Project; zoom: number }) {
  const { row, rows } = layoutRows(tr.clips);
  const selected = S((s) => s.selected);
  return (
    <div className={'tl-lane' + (tr.muted ? ' muted' : '')} style={{ height: rows * ROW + 8 }} onPointerDown={(e) => { if (e.target === e.currentTarget) S.setState({ selected: null }); }}>
      {tr.type === 'voice' && <div className="lane-note">旁白已停用（用户 2026-10-16：不做解说版，只用背景音乐 + 音效）</div>}
      {tr.clips.map((c) => (
        <ClipBox key={c.id} c={c} tr={tr} project={project} zoom={zoom} top={4 + (row.get(c.id) || 0) * ROW} sel={selected === c.id} />
      ))}
    </div>
  );
}

function ClipBox({ c, tr, project, zoom, top, sel }: { c: Clip; tr: Track; project: Project; zoom: number; top: number; sel: boolean }) {
  const name = c.kind === 'hook' || c.kind === 'lower' || c.kind === 'end' || c.kind === 'badge' ? String(c.params.text || '') : (c.label || libItem(tr.type, c.kind)?.name || c.kind);
  const sub = tr.type === 'camera' ? libItem('camera', c.kind)?.name : tr.type === 'caption' ? '' : libItem(tr.type, c.kind)?.name;
  const onDown = (e: React.PointerEvent<HTMLElement>, mode: 'move' | 'l' | 'r') => {
    e.stopPropagation();
    S.setState({ selected: c.id });
    if (tr.locked) return;
    const x0 = e.clientX, s0 = c.start, e0 = c.end;
    const edges = project.tracks.flatMap((t) => t.clips.filter((x) => x.id !== c.id).flatMap((x) => [x.start, x.end]));
    const snapT = (t: number) => {
      if (!S.getState().snap) return Math.round(t * project.fps) / project.fps;
      const cands = [...edges, S.getState().t, 0, project.duration];
      for (const k of cands) if (Math.abs(k - t) * zoom < 7) return k;
      return Math.round(t * 10) / 10;
    };
    let moved = false;
    beginDrag();
    const move = (ev: PointerEvent) => {
      const dt = (ev.clientX - x0) / zoom;
      if (!moved && Math.abs(ev.clientX - x0) < 3) return;
      moved = true;
      dragEdit((p) => {
        const cc = p.tracks.find((t) => t.id === tr.id)!.clips.find((x) => x.id === c.id)!;
        const len = e0 - s0;
        if (mode === 'move') {
          let ns = snapT(s0 + dt);
          const ne = snapT(s0 + dt + len);
          if (Math.abs(ne - (s0 + dt + len)) < Math.abs(ns - (s0 + dt))) ns = ne - len;
          ns = Math.max(0, Math.min(p.duration - len, ns));
          cc.start = +ns.toFixed(3); cc.end = +(ns + len).toFixed(3);
        } else if (mode === 'l') cc.start = +Math.max(0, Math.min(cc.end - 0.1, snapT(s0 + dt))).toFixed(3);
        else cc.end = +Math.min(p.duration, Math.max(cc.start + 0.1, snapT(e0 + dt))).toFixed(3);
      });
    };
    const up = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); endDrag(); };
    window.addEventListener('pointermove', move); window.addEventListener('pointerup', up);
  };
  return (
    <div className={'clip' + (sel ? ' sel' : '') + (tr.locked ? ' locked' : '')}
      style={{ left: c.start * zoom, width: Math.max(4, (c.end - c.start) * zoom), top, ['--c' as any]: TRACK_COLOR[tr.type] }}
      onPointerDown={(e) => onDown(e, 'move')}
      onDoubleClick={() => S.setState({ t: c.start + 0.001 })}
      title={`${name}\n${c.start.toFixed(2)}–${c.end.toFixed(2)} s（双击跳到片段开头）`}>
      <span className="h l" onPointerDown={(e) => onDown(e, 'l')} />
      <span className="clip-name">{name}</span>{sub && sub !== name && <span className="clip-sub">{sub}</span>}
      <span className="h r" onPointerDown={(e) => onDown(e, 'r')} />
    </div>
  );
}
