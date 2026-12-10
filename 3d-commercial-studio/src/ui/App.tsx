import { useEffect } from 'react';
import { TopBar } from './TopBar';
import { LeftPanel } from './LeftPanel';
import { Viewport } from './Viewport';
import { Inspector } from './Inspector';
import { Timeline } from './Timeline';
import { RenderQueue } from './RenderQueue';
import { Dialogs } from './Dialogs';
import { bootstrap, deleteSelected, duplicateSelected, redo, refreshJobs, saveNow, splitAtPlayhead, toast, undo, useStudio } from './store';

const S = useStudio;

export function App() {
  const boot = S((s) => s.boot);
  const bottomTab = S((s) => s.bottomTab);
  const jobs = S((s) => s.jobs);
  useEffect(() => {
    bootstrap().catch((e) => toast('初始化失败：' + e.message, 'error'));
    void refreshJobs();
    const key = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT' || el.isContentEditable)) return;
      const s = S.getState(); const p = s.project; if (!p) return;
      const mod = e.metaKey || e.ctrlKey;
      if (e.code === 'Space') { e.preventDefault(); S.setState({ playing: !s.playing, t: s.t >= p.duration - 1e-3 ? 0 : s.t }); }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); S.setState({ playing: false, t: Math.max(0, Math.round((s.t - (e.shiftKey ? 1 : 1 / p.fps)) * p.fps) / p.fps) }); }
      else if (e.key === 'ArrowRight') { e.preventDefault(); S.setState({ playing: false, t: Math.min(p.duration, Math.round((s.t + (e.shiftKey ? 1 : 1 / p.fps)) * p.fps) / p.fps) }); }
      else if (e.key === 'Home') S.setState({ t: 0 });
      else if (e.key === 'End') S.setState({ t: p.duration });
      else if (mod && e.key.toLowerCase() === 'z') { e.preventDefault(); if (e.shiftKey) redo(); else undo(); }
      else if (mod && e.key.toLowerCase() === 's') { e.preventDefault(); void saveNow().then(() => toast('工程已保存', 'ok')); }
      else if (mod && e.key.toLowerCase() === 'd') { e.preventDefault(); duplicateSelected(); }
      else if (!mod && (e.key === 'Delete' || e.key === 'Backspace')) deleteSelected();
      else if (!mod && e.key.toLowerCase() === 's') splitAtPlayhead();
    };
    window.addEventListener('keydown', key);
    const unload = (e: BeforeUnloadEvent) => { if (S.getState().saved === 'dirty') { void saveNow(); e.preventDefault(); } };
    window.addEventListener('beforeunload', unload);
    return () => { window.removeEventListener('keydown', key); window.removeEventListener('beforeunload', unload); };
  }, []);
  if (!boot) return <div className="boot">川科特 3D Commercial Studio 启动中…</div>;
  const active = jobs.filter((j) => j.status === 'running' || j.status === 'queued').length;
  return (
    <div className="app">
      <TopBar />
      <div className="main">
        <LeftPanel />
        <Viewport />
        <Inspector />
      </div>
      <div className="bottom">
        <nav className="tabs">
          <button className={bottomTab === 'timeline' ? 'on' : ''} onClick={() => S.setState({ bottomTab: 'timeline' })}>时间线</button>
          <button className={bottomTab === 'queue' ? 'on' : ''} onClick={() => S.setState({ bottomTab: 'queue' })}>渲染队列{active ? <em className="count">{active}</em> : null}</button>
        </nav>
        {bottomTab === 'timeline' ? <Timeline /> : <RenderQueue />}
      </div>
      <StatusBar />
      <Dialogs />
      <Toast />
    </div>
  );
}

function StatusBar() {
  const system = S((s) => s.system);
  const engine = S((s) => s.engine);
  const project = S((s) => s.project);
  return (
    <footer className="statusbar">
      <span>模型：{engine.stage}{engine.info ? ` · ${(engine.info.faces / 1e4).toFixed(1)} 万面 · 部件映射 ${engine.info.validation.ok ? '一致' : '失效'}` : ''}</span>
      {project && <span>工程 {project.id} · r{project.rev}</span>}
      {system && <span>{system.cpu} · {system.memGB}GB · {system.gpu} · FFmpeg {system.ffmpegVersion ? '✓' : '✗'} · Chromium {system.chromium ? '✓' : '✗'} · Remotion {system.remotion}</span>}
      <span className="keys">空格 播放 · ←/→ 逐帧 · S 拆分 · ⌘D 复制 · Delete 删除 · ⌘Z 撤销 · ⌘S 保存</span>
    </footer>
  );
}

function Toast() {
  const t = S((s) => s.toast);
  useEffect(() => {
    if (!t) return;
    const id = window.setTimeout(() => S.setState({ toast: null }), t.kind === 'error' ? 7000 : 3500);
    return () => window.clearTimeout(id);
  }, [t]);
  if (!t) return null;
  return <div className={'toast ' + t.kind} onClick={() => S.setState({ toast: null })}>{t.text}</div>;
}
