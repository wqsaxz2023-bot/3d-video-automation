import { useState } from 'react';
import type { RenderJob } from '../shared/types';
import { api } from './api';
import { refreshJobs, toast, useStudio } from './store';
import { Icon } from './widgets';

const S = useStudio;
const STAGE: Record<string, string> = { plan: '编排', plates: '三维逐帧', audio: '音乐音效', compose: 'Remotion 合成', finalize: '封装', qc: '质量检测', done: '完成' };
const STATUS: Record<string, string> = { queued: '排队中', running: '渲染中', done: '已完成', failed: '失败', canceled: '已取消' };

export function RenderQueue() {
  const jobs = S((s) => s.jobs);
  const [open, setOpen] = useState<string | null>(null);
  const act = (p: Promise<unknown>, ok: string) => p.then(() => { toast(ok, 'ok'); return refreshJobs(); }).catch((e) => toast(e.message, 'error'));
  const counts = jobs.reduce((m, j) => ((m[j.status] = (m[j.status] || 0) + 1), m), {} as Record<string, number>);
  return (
    <div className="queue">
      <div className="tl-toolbar">
        <b>渲染队列</b>
        <span className="q-sum">{Object.entries(counts).map(([k, v]) => `${STATUS[k]} ${v}`).join(' · ') || '暂无任务'}</span>
        <span className="tl-hint">单线程顺序渲染（8GB 内存）；中断后重启服务会从已完成镜头继续；相同镜头跨平台复用缓存</span>
      </div>
      <div className="q-list">
        {jobs.length === 0 && <div className="empty">还没有渲染任务。点击顶部“渲染 / 导出 MP4”或“一键多平台”。</div>}
        {jobs.map((j) => (
          <div key={j.id} className={'job ' + j.status}>
            <div className="job-main" onClick={() => setOpen(open === j.id ? null : j.id)}>
              <span className={'st ' + j.status}>{STATUS[j.status]}</span>
              <span className="job-name" title={j.name}>{j.name}</span>
              <span className="job-meta">{j.settings.resolution} · {j.settings.fps}fps · {j.settings.codec.toUpperCase()}</span>
              <div className="job-prog" title={j.message}>
                <i style={{ width: `${Math.round(j.progress * 100)}%` }} />
                <span>{j.status === 'running' ? `${STAGE[j.stage]} ${Math.round(j.stageProgress * 100)}% · ${j.message}` : j.status === 'done' ? (j.qc?.ok ? '质检通过' : '质检有问题') : j.message}</span>
              </div>
              <div className="job-acts" onClick={(e) => e.stopPropagation()}>
                {j.outputUrl && j.status === 'done' && <a className="btn sm" href={j.outputUrl} target="_blank" rel="noreferrer">播放</a>}
                {j.status === 'done' && <button className="btn sm ghost" title="在访达中显示" onClick={() => act(api.openFolder(j.id), '已在访达中显示')}><Icon name="folder" size={14} /></button>}
                {j.status === 'done' && <button className="btn sm ghost" title="重新质检（不重新渲染）" onClick={() => act(api.requalify(j.id), '已重新质检')}><Icon name="check" size={14} /></button>}
                {(j.status === 'queued' || j.status === 'running') && <button className="btn sm ghost" title="取消" onClick={() => act(api.cancel(j.id), '已取消')}><Icon name="stop" size={14} /></button>}
                {(j.status === 'failed' || j.status === 'canceled' || j.status === 'done') && <button className="btn sm ghost" title="重新渲染（复用已缓存镜头）" onClick={() => act(api.retry(j.id), '已重新排队')}><Icon name="retry" size={14} /></button>}
                {j.status !== 'running' && <button className="btn sm ghost" title="从队列移除（成片文件保留）" onClick={() => act(api.remove(j.id), '已从队列移除')}><Icon name="close" size={14} /></button>}
              </div>
            </div>
            {open === j.id && <JobDetail j={j} />}
          </div>
        ))}
      </div>
    </div>
  );
}

function JobDetail({ j }: { j: RenderJob }) {
  return (
    <div className="job-detail">
      <div className="jd-cols">
        <div>
          <h4>质量检测</h4>
          {j.qc ? (
            <ul className="qc">{j.qc.checks.map((c, i) => <li key={i} className={c.ok ? 'ok' : c.level}><Icon name={c.ok ? 'check' : 'warn'} size={13} /> <b>{c.name}</b> {c.detail}</li>)}</ul>
          ) : <p className="hint">完成后自动检测：分辨率、帧率、时长、编码、音频、黑屏、冻帧、字幕越界、音画时长。</p>}
          {j.warnings.length > 0 && <><h4>提示</h4><ul className="qc">{j.warnings.map((w, i) => <li key={i} className="warn">{w}</li>)}</ul></>}
          {j.platePlan && <><h4>镜头缓存</h4><p className="hint">{j.platePlan.filter((p) => p.cached).length}/{j.platePlan.length} 个镜头复用已渲染缓存</p></>}
          {j.output && <p className="hint mono">输出：output/{j.output}</p>}
        </div>
        <div>
          {j.qc?.contactSheet && <><h4>抽样帧</h4><img className="sheet" src={j.qc.contactSheet} alt="抽样帧" /></>}
          <h4>日志</h4>
          <pre className="log">{j.log.slice(-60).join('\n')}</pre>
        </div>
      </div>
    </div>
  );
}
