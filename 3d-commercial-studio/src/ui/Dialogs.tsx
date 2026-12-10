import { useEffect, useMemo, useState } from 'react';
import { ASPECTS, outputSize, RESOLUTIONS, type AspectId, type BatchRequest, type RenderSettings, type ResolutionId } from '../shared/types';
import { TEMPLATES, templateById } from '../shared/templates';
import { api } from './api';
import { createProject, openProject, productOf, refreshJobs, saveNow, toast, useStudio } from './store';
import { Dev, Icon } from './widgets';

const S = useStudio;

function Modal({ title, children, onClose, wide }: { title: string; children: React.ReactNode; onClose: () => void; wide?: boolean }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k);
  }, [onClose]);
  return (
    <div className="modal-back" onPointerDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={'modal' + (wide ? ' wide' : '')} role="dialog" aria-label={title}>
        <header><h2>{title}</h2><button className="ibtn" onClick={onClose} aria-label="关闭"><Icon name="close" /></button></header>
        {children}
      </div>
    </div>
  );
}

const defaultSettings: RenderSettings = { resolution: '1080p', fps: 30, codec: 'h264', quality: 'standard', crf: 18 };

function SettingsForm({ s, set, aspect }: { s: RenderSettings; set: (s: RenderSettings) => void; aspect?: AspectId }) {
  const system = S((x) => x.system);
  return (
    <div className="form grid2">
      <label>分辨率
        <select value={s.resolution} onChange={(e) => set({ ...s, resolution: e.target.value as ResolutionId })}>
          {(Object.keys(RESOLUTIONS) as ResolutionId[]).map((r) => {
            const sz = aspect ? outputSize(aspect, r) : null;
            return <option key={r} value={r}>{r === '720p' ? '720p 预览' : r === '1080p' ? '1080p 正式' : r === '2k' ? '2K' : '4K（耗时长）'}{sz ? ` · ${sz.w}×${sz.h}` : ''}</option>;
          })}
        </select>
      </label>
      <label>帧率<select value={s.fps} onChange={(e) => set({ ...s, fps: +e.target.value })}>{[24, 25, 30, 60].map((f) => <option key={f} value={f}>{f} fps</option>)}</select></label>
      <label>编码<select value={s.codec} onChange={(e) => set({ ...s, codec: e.target.value as any })}><option value="h264">H.264 MP4（通用）</option><option value="h265">H.265 MP4（体积小）</option></select></label>
      <label>画质模式<select value={s.quality} onChange={(e) => set({ ...s, quality: e.target.value as any })}><option value="fast">快速预览</option><option value="standard">标准成片</option><option value="high">高质量（GTAO 环境光遮蔽）</option></select></label>
      <label>压缩质量 CRF<input type="number" min={12} max={28} value={s.crf} onChange={(e) => set({ ...s, crf: +e.target.value })} /><small>越小越清晰（18 = 视觉无损级）</small></label>
      <div className="dev-row"><span>PNG 序列帧导出 <Dev /></span><span>透明背景素材 <Dev /></span></div>
      {s.resolution === '4k' && <p className="warn-line"><Icon name="warn" size={14} />{system?.maxResolution}。按项目要求，4K 正式渲染需先审核 1080p 成片。</p>}
    </div>
  );
}

export function ExportDialog() {
  const project = S((s) => s.project)!;
  const [s, set] = useState<RenderSettings>({ ...defaultSettings, fps: project.fps });
  const [busy, setBusy] = useState(false);
  const sz = outputSize(project.aspect, s.resolution);
  const close = () => S.setState({ dialog: null });
  return (
    <Modal title="渲染 / 导出 MP4" onClose={close}>
      <p className="hint">当前工程：<b>{project.name}</b> · {project.aspect} · {project.duration}s → {sz.w}×{sz.h}。流程：三维逐帧（无头 Chromium，确定性时间驱动）→ Remotion 合成字幕/标注/音乐音效 → FFmpeg 封装 → 自动质检。</p>
      <SettingsForm s={s} set={set} aspect={project.aspect} />
      <footer>
        <button className="btn ghost" onClick={close}>取消</button>
        <button className="btn primary" disabled={busy} onClick={async () => {
          setBusy(true);
          try {
            await saveNow();
            await api.enqueue(S.getState().project!, s);
            toast('已加入渲染队列', 'ok');
            S.setState({ dialog: null, bottomTab: 'queue' });
            void refreshJobs();
          } catch (e: any) { toast(e.message, 'error'); } finally { setBusy(false); }
        }}><Icon name="render" />加入渲染队列</button>
      </footer>
    </Modal>
  );
}

export function BatchDialog() {
  const project = S((s) => s.project);
  const products = S((s) => s.products);
  const platforms = S((s) => s.platforms);
  const [productId, setProduct] = useState(project?.productId || products[0]?.id);
  const [templateId, setTemplate] = useState(project?.templateId || 'v04-ptc-drying');
  const [sel, setSel] = useState<string[]>(platforms.map((p) => p.id));
  const [durs, setDurs] = useState<number[]>([15, 30, 60]);
  const [aspectMode, setAspectMode] = useState<'primary' | 'all'>('primary');
  const [onlyRec, setOnlyRec] = useState(true);
  const [s, set] = useState<RenderSettings>(defaultSettings);
  const [preview, setPreview] = useState<Awaited<ReturnType<typeof api.batchPreview>>['items']>([]);
  const [busy, setBusy] = useState(false);
  const req: BatchRequest = useMemo(() => ({ productId, templateId, platforms: sel, durations: durs, aspectMode, onlyRecommended: onlyRec, settings: s }), [productId, templateId, sel, durs, aspectMode, onlyRec, s]);
  useEffect(() => { void api.batchPreview(req).then((r) => setPreview(r.items)).catch((e) => toast(e.message, 'error')); }, [req]);
  const close = () => S.setState({ dialog: null });
  const tpl = templateById(templateId);
  const allDur = [6, 15, 20, 30, 60];
  const run = preview.filter((x) => !x.skipped);
  const toggle = <T,>(arr: T[], v: T) => (arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v]);
  return (
    <Modal title="一键生成多平台视频" onClose={close} wide>
      <p className="hint">一个产品的三维素材只做一次：选择平台与时长后，系统按模板为每个版本重新编排镜头（不是裁剪长视频），按平台比例与安全区重排字幕，统一排队渲染。同一比例、同一时长的三维镜头在不同平台间复用缓存。</p>
      <div className="batch-grid">
        <div className="form">
          <label>产品<select value={productId} onChange={(e) => setProduct(e.target.value)}>{products.map((p) => <option key={p.id} value={p.id}>{p.shortName}</option>)}</select></label>
          <label>广告模板
            <select value={templateId} onChange={(e) => setTemplate(e.target.value)}>
              {TEMPLATES.map((t) => <option key={t.id} value={t.id} disabled={t.status !== 'ready'}>{t.name}{t.status !== 'ready' ? '（开发中）' : ''}</option>)}
            </select>
            <small>{tpl?.description}</small>
          </label>
          <fieldset><legend>平台</legend>
            {platforms.map((p) => <label key={p.id} className="check"><input type="checkbox" checked={sel.includes(p.id)} onChange={() => setSel(toggle(sel, p.id))} />{p.name}<small>{p.aspects.join(' / ')} · {p.durations.join('/')}s</small></label>)}
          </fieldset>
          <fieldset><legend>时长</legend>
            <div className="seg multi">{allDur.map((d) => <button key={d} className={durs.includes(d) ? 'on' : ''} onClick={() => setDurs(toggle(durs, d).sort((a, b) => a - b))}>{d}s</button>)}</div>
            <label className="check"><input type="checkbox" checked={onlyRec} onChange={(e) => setOnlyRec(e.target.checked)} />只生成平台推荐时长（其余列为跳过）</label>
          </fieldset>
          <fieldset><legend>画面比例</legend>
            <label className="check"><input type="radio" checked={aspectMode === 'primary'} onChange={() => setAspectMode('primary')} />每个平台只出主推比例</label>
            <label className="check"><input type="radio" checked={aspectMode === 'all'} onChange={() => setAspectMode('all')} />每个平台出全部推荐比例（1:1 / 3:4 / 9:16）</label>
          </fieldset>
          <h4>输出设置</h4>
          <SettingsForm s={s} set={set} />
        </div>
        <div className="batch-preview">
          <h4>将生成 {run.length} 个任务{preview.length - run.length > 0 ? `（跳过 ${preview.length - run.length}）` : ''}</h4>
          <table>
            <thead><tr><th>平台</th><th>比例</th><th>时长</th><th>镜头编排</th><th>状态</th></tr></thead>
            <tbody>
              {preview.map((x, i) => (
                <tr key={i} className={x.skipped ? 'skip' : ''}>
                  <td>{x.platform}</td><td>{x.aspect}</td><td>{x.duration}s</td>
                  <td className="beats-cell">{x.beats.join(' → ')}</td>
                  <td>{x.skipped ? <span className="tag warn" title={x.skipped}>跳过</span> : x.warnings.length ? <span className="tag warn" title={x.warnings.join('\n')}>注意</span> : <span className="tag ok">就绪</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <footer>
        <button className="btn ghost" onClick={close}>取消</button>
        <button className="btn primary" disabled={busy || !run.length} onClick={async () => {
          setBusy(true);
          try {
            const r = await api.batch(req);
            toast(`已创建 ${r.jobs.length} 个渲染任务（批次 ${r.batchId}）`, 'ok');
            S.setState({ dialog: null, bottomTab: 'queue' });
            void refreshJobs();
          } catch (e: any) { toast(e.message, 'error'); } finally { setBusy(false); }
        }}><Icon name="batch" />生成 {run.length} 个任务并排队渲染</button>
      </footer>
    </Modal>
  );
}

export function NewProjectDialog() {
  const products = S((s) => s.products);
  const platforms = S((s) => s.platforms);
  const [o, setO] = useState({ templateId: 'v04-ptc-drying', productId: products[0]?.id, platformId: 'douyin', duration: 20, aspect: '9:16' as AspectId, name: '' });
  const tpl = templateById(o.templateId);
  const pf = platforms.find((p) => p.id === o.platformId);
  const close = () => S.setState({ dialog: null });
  return (
    <Modal title="新建工程" onClose={close}>
      <div className="form">
        <label>产品<select value={o.productId} onChange={(e) => setO({ ...o, productId: e.target.value })}>{products.map((p) => <option key={p.id} value={p.id}>{p.shortName}</option>)}</select></label>
        <label>模板<select value={o.templateId} onChange={(e) => setO({ ...o, templateId: e.target.value, duration: templateById(e.target.value)!.defaultDuration })}>
          {TEMPLATES.map((t) => <option key={t.id} value={t.id} disabled={t.status !== 'ready'}>{t.name}{t.status !== 'ready' ? '（开发中）' : ''}</option>)}
        </select><small>{tpl?.description}</small></label>
        <div className="grid3">
          <label>平台<select value={o.platformId} onChange={(e) => { const p = platforms.find((x) => x.id === e.target.value)!; setO({ ...o, platformId: p.id, aspect: p.primaryAspect }); }}>{platforms.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
          <label>时长<select value={o.duration} onChange={(e) => setO({ ...o, duration: +e.target.value })}>{[...new Set([...(tpl?.durations || []), ...(pf?.durations || [])])].sort((a, b) => a - b).map((d) => <option key={d} value={d}>{d} 秒</option>)}</select></label>
          <label>比例<select value={o.aspect} onChange={(e) => setO({ ...o, aspect: e.target.value as AspectId })}>{(Object.keys(ASPECTS) as AspectId[]).map((a) => <option key={a} value={a}>{ASPECTS[a].label}</option>)}</select></label>
        </div>
        <label>工程名称（可空）<input value={o.name} placeholder="自动命名" onChange={(e) => setO({ ...o, name: e.target.value })} /></label>
      </div>
      <footer>
        <button className="btn ghost" onClick={close}>取消</button>
        <button className="btn primary" onClick={async () => {
          try { await createProject({ ...o, name: o.name || undefined }); S.setState({ dialog: null }); } catch (e: any) { toast(e.message, 'error'); }
        }}>创建</button>
      </footer>
    </Modal>
  );
}

export function VersionsDialog() {
  const project = S((s) => s.project)!;
  const [list, setList] = useState<{ version: string; note: string; savedAt: string; rev: number }[]>([]);
  const [note, setNote] = useState('');
  const load = () => api.listVersions(project.id).then(setList).catch((e) => toast(e.message, 'error'));
  useEffect(() => { void load(); }, [project.id]);
  const close = () => S.setState({ dialog: null });
  return (
    <Modal title="版本记录" onClose={close}>
      <div className="form">
        <label>保存当前为新版本<input value={note} placeholder="版本说明，如：用户审核前 v1" onChange={(e) => setNote(e.target.value)} /></label>
        <button className="btn primary sm" onClick={async () => {
          await saveNow();
          const r = await api.saveVersion(project.id, note || '手动保存');
          toast('已保存版本 ' + r.version, 'ok'); setNote(''); void load();
        }}><Icon name="save" size={14} />保存版本</button>
      </div>
      <ul className="list versions">
        {list.length === 0 && <li className="disabled">暂无版本</li>}
        {list.map((v) => (
          <li key={v.version}>
            <div className="li-title">{v.note}</div>
            <div className="li-meta">{new Date(v.savedAt).toLocaleString('zh-CN', { hour12: false })} · r{v.rev}</div>
            <button className="li-act" onClick={async () => {
              await saveNow();
              await api.restoreVersion(project.id, v.version);
              await openProject(project.id);
              toast('已恢复到版本：' + v.note + '（恢复前的状态已自动另存为版本）', 'ok');
              close();
            }}>恢复</button>
          </li>
        ))}
      </ul>
      <p className="hint">恢复前服务器会把当前工程自动另存为一个版本，不会丢失。</p>
      <footer><button className="btn ghost" onClick={close}>关闭</button></footer>
    </Modal>
  );
}

export function Dialogs() {
  const d = S((s) => s.dialog);
  const p = S((s) => s.project);
  if (!d) return null;
  if (d === 'export' && p && productOf(p)) return <ExportDialog />;
  if (d === 'batch') return <BatchDialog />;
  if (d === 'new') return <NewProjectDialog />;
  if (d === 'versions' && p) return <VersionsDialog />;
  return null;
}
