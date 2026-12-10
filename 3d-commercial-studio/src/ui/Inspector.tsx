import { templateById, planBeats } from '../shared/templates';
import { captionBounds } from '../shared/overlay';
import { ASPECTS } from '../shared/types';
import { SCENES } from '../engine/studio';
import { libItem, LIBRARY, TRACK_LABEL, type Field } from './library';
import { deleteSelected, duplicateSelected, edit, platformOf, productOf, selectedClip, splitAtPlayhead, useStudio } from './store';
import { Dev, Icon, Section } from './widgets';

const S = useStudio;

export function Inspector() {
  S((s) => s.project);
  S((s) => s.selected);
  const sel = selectedClip();
  return (
    <aside className="panel right">
      <nav className="tabs"><button className="on">{sel ? '片段属性' : '工程属性'}</button></nav>
      <div className="panel-body">{sel ? <ClipProps /> : <ProjectProps />}</div>
    </aside>
  );
}

function num(v: string) { const x = parseFloat(v); return Number.isFinite(x) ? x : 0; }

function ClipProps() {
  const project = S((s) => s.project)!;
  const sel = selectedClip()!;
  const { track, clip } = sel;
  const item = libItem(track.type, clip.kind);
  const kinds = LIBRARY.filter((x) => x.type === track.type && !x.dev);
  const setClip = (mut: (c: typeof clip) => void) => edit((p) => { for (const tr of p.tracks) for (const c of tr.clips) if (c.id === clip.id) mut(c); });
  const platform = platformOf(project);
  const a = ASPECTS[project.aspect];
  const cap = track.type === 'caption' ? captionBounds(String(clip.params.text || ''), clip.params.sub, clip.kind, a.w, a.h, platform.safe[project.aspect], platform.captionScale) : null;
  return (
    <>
      <Section title={`${TRACK_LABEL[track.type]} · ${item?.name ?? clip.kind}`} right={
        <div className="row-actions tight">
          <button className="ibtn" title="在播放头处拆分 (S)" onClick={splitAtPlayhead}><Icon name="cut" /></button>
          <button className="ibtn" title="复制 (⌘D)" onClick={duplicateSelected}><Icon name="copy" /></button>
          <button className="ibtn danger" title="删除 (Delete)" onClick={deleteSelected}><Icon name="trash" /></button>
        </div>
      }>
        <div className="form">
          <label>名称<input value={clip.label || ''} onChange={(e) => setClip((c) => { c.label = e.target.value; })} /></label>
          <label>类型
            <select value={clip.kind} onChange={(e) => {
              const it = libItem(track.type, e.target.value)!;
              setClip((c) => { c.kind = it.kind; c.params = { ...it.params, ...(track.type === 'caption' ? { text: c.params.text, sub: c.params.sub } : {}) }; });
            }}>
              {kinds.map((k) => <option key={k.kind} value={k.kind}>{k.name}</option>)}
            </select>
          </label>
          <div className="grid3">
            <label>开始 s<input type="number" step={0.1} value={clip.start} onChange={(e) => setClip((c) => { c.start = Math.max(0, Math.min(c.end - 0.1, num(e.target.value))); })} /></label>
            <label>结束 s<input type="number" step={0.1} value={clip.end} onChange={(e) => setClip((c) => { c.end = Math.min(project.duration, Math.max(c.start + 0.1, num(e.target.value))); })} /></label>
            <label>时长 s<input type="number" step={0.1} value={+(clip.end - clip.start).toFixed(3)} onChange={(e) => setClip((c) => { c.end = Math.min(project.duration, c.start + Math.max(0.1, num(e.target.value))); })} /></label>
          </div>
          {(item?.fields || []).map((f) => <ParamField key={f.key} f={f} value={clip.params[f.key]} onChange={(v) => setClip((c) => { c.params[f.key] = v; })} />)}
          {cap?.overflow && <p className="warn-line"><Icon name="warn" size={14} /> 文字超出 {platform.name} {project.aspect} 安全区宽度，已自动缩小字号；建议精简文案。</p>}
          {track.type === 'caption' && <p className="hint">文案规则：不出现品牌；衣物用“内裤/袜子/宝宝衣物”；不标转速；不使用未核验数据。</p>}
        </div>
      </Section>
    </>
  );
}

function ParamField({ f, value, onChange }: { f: Field; value: any; onChange: (v: any) => void }) {
  if (f.type === 'bool') return <label className="check"><input type="checkbox" checked={value !== false} onChange={(e) => onChange(e.target.checked)} />{f.label}</label>;
  if (f.type === 'select') return (
    <label>{f.label}
      <select value={value ?? ''} onChange={(e) => { const o = f.options!.find((x) => String(x[0]) === e.target.value); onChange(o ? o[0] : e.target.value); }}>
        {f.options!.map(([v, n]) => <option key={String(v)} value={String(v)}>{n}</option>)}
      </select>
      {f.hint && <small>{f.hint}</small>}
    </label>
  );
  if (f.type === 'parts') return (
    <label>{f.label}<input value={(value || []).join(',')} onChange={(e) => onChange(e.target.value.split(/[,，\s]+/).map((x) => parseInt(x, 10)).filter((x) => Number.isFinite(x)))} /><small>零件编号，逗号分隔（见“产品 → 零件”）</small></label>
  );
  if (f.type === 'number') return (
    <label>{f.label}<input type="number" step={f.step ?? 1} min={f.min} max={f.max} value={value ?? ''} placeholder="默认" onChange={(e) => onChange(e.target.value === '' ? undefined : num(e.target.value))} />{f.hint && <small>{f.hint}</small>}</label>
  );
  return <label>{f.label}<input value={value ?? ''} onChange={(e) => onChange(e.target.value)} />{f.hint && <small>{f.hint}</small>}</label>;
}

function ProjectProps() {
  const project = S((s) => s.project);
  const system = S((s) => s.system);
  if (!project) return null;
  const product = productOf(project)!;
  const tpl = templateById(project.templateId);
  const plan = tpl ? planBeats(tpl, product, project.duration) : null;
  const platform = platformOf(project);
  return (
    <>
      <Section title="工程">
        <div className="form">
          <label>名称<input value={project.name} onChange={(e) => edit((p) => { p.name = e.target.value; })} /></label>
          <div className="grid2">
            <label>帧率<select value={project.fps} onChange={(e) => edit((p) => { p.fps = +e.target.value; })}>{[24, 25, 30, 60].map((f) => <option key={f} value={f}>{f} fps</option>)}</select></label>
            <label>场景<select value={project.sceneId} onChange={(e) => edit((p) => { p.sceneId = e.target.value; })}>{SCENES.filter((s) => s.status === 'ready').map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
          </div>
          <label>备注<textarea rows={2} value={project.notes || ''} onChange={(e) => edit((p) => { p.notes = e.target.value; })} /></label>
        </div>
      </Section>
      {tpl && plan && (
        <Section title={'模板 · ' + tpl.name}>
          <p className="hint">{tpl.description}</p>
          <ol className="beats">{plan.beats.map((b, i) => <li key={b.id}><span>{b.name}</span><em>{plan.durations[i].toFixed(1)}s</em></li>)}</ol>
          {plan.skipped.length > 0 && <p className="hint">本时长省略：{plan.skipped.map((s) => `${s.name}（${s.reason}）`).join('；')}</p>}
        </Section>
      )}
      <Section title={'平台预设 · ' + platform.name}>
        <p className="hint">{platform.note}。推荐比例 {platform.aspects.join(' / ')}，推荐时长 {platform.durations.join(' / ')} 秒。制作建议，不代表平台官方上传限制。</p>
      </Section>
      <Section title="营销脚本字段" right={<Dev />}>
        <p className="hint">目标消费者、痛点、行动引导等脚本字段与自动编排在 Phase 4 开发。</p>
      </Section>
      {system && (
        <Section title="本机渲染能力">
          <dl className="kv">
            <dt>处理器</dt><dd>{system.cpu} · {system.cores} 核</dd>
            <dt>内存</dt><dd>{system.memGB} GB</dd>
            <dt>GPU</dt><dd>{system.gpu}</dd>
            <dt>FFmpeg</dt><dd>{system.ffmpegVersion || '未找到'}</dd>
            <dt>Chromium</dt><dd>{system.chromium ? '已就绪（无头逐帧）' : '未找到'}</dd>
            <dt>Remotion</dt><dd>{system.remotion}</dd>
            <dt>建议上限</dt><dd>{system.maxResolution}</dd>
          </dl>
          {system.notes.map((n, i) => <p key={i} className="hint">{n}</p>)}
        </Section>
      )}
    </>
  );
}
