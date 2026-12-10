import { ASPECTS, type AspectId } from '../shared/types';
import { TEMPLATES, templateById } from '../shared/templates';
import { edit, platformOf, redo, regenerate, saveNow, toast, undo, useStudio } from './store';
import { Icon } from './widgets';

const S = useStudio;

export function TopBar() {
  const project = S((s) => s.project);
  const products = S((s) => s.products);
  const planned = S((s) => s.boot?.planned || []);
  const platforms = S((s) => s.platforms);
  const saved = S((s) => s.saved);
  const past = S((s) => s.past.length);
  const future = S((s) => s.future.length);
  const playing = S((s) => s.playing);
  const tpl = templateById(project?.templateId);
  const platform = platformOf(project);
  const durations = [...new Set([...(tpl?.durations || [15, 20, 30, 60]), ...(platform?.durations || [])])].sort((a, b) => a - b);
  const savedText = { saved: '已保存', dirty: '未保存', saving: '保存中…', error: '保存失败' }[saved];
  return (
    <header className="topbar">
      <div className="tb-row">
      <div className="brand">
        <div className="logo">3D</div>
        <div><b>川科特 3D Commercial Studio</b><small>本地三维商业视频生产平台 v0.1</small></div>
      </div>
      <div className="tb-group">
        <button className="ibtn" title="撤销 (⌘Z)" disabled={!past} onClick={undo}><Icon name="undo" /></button>
        <button className="ibtn" title="重做 (⇧⌘Z)" disabled={!future} onClick={redo}><Icon name="redo" /></button>
        <button className="btn" title="保存 (⌘S)" onClick={() => void saveNow().then(() => toast('工程已保存', 'ok'))}><Icon name="save" />保存</button>
        <button className="btn ghost" title="保存一个可恢复的版本快照" onClick={() => S.setState({ dialog: 'versions' })}><Icon name="history" />版本</button>
        <span className={'save-state ' + saved}>{savedText}</span>
      </div>
      <div className="tb-group right">
        <button className="btn ghost" onClick={() => S.setState({ playing: !playing })}><Icon name={playing ? 'pause' : 'play'} />{playing ? '暂停' : '预览'}</button>
        <button className="btn" onClick={() => S.setState({ dialog: 'export' })}><Icon name="render" />渲染 / 导出 MP4</button>
        <button className="btn primary" onClick={() => S.setState({ dialog: 'batch' })}><Icon name="batch" />一键多平台</button>
      </div>
      </div>
      {project && (
        <div className="tb-row setup">
          <span className="setup-title">项目设置</span>
          <label>产品
            <select value={project.productId} onChange={() => toast('当前只接入 0.7kg 洗烘版，其余产品开发中', 'info')}>
              {products.map((p) => <option key={p.id} value={p.id}>{p.shortName}</option>)}
              {planned.map((p) => <option key={p.id} value={p.id} disabled>{p.shortName}（开发中）</option>)}
            </select>
          </label>
          <label>模板
            <select value={project.templateId || ''} onChange={(e) => regenerate({ templateId: e.target.value, duration: templateById(e.target.value)!.defaultDuration })}>
              {TEMPLATES.map((t) => <option key={t.id} value={t.id} disabled={t.status !== 'ready'}>{t.name}{t.status !== 'ready' ? '（开发中）' : ''}</option>)}
            </select>
          </label>
          <label>平台
            <select value={project.platformId} onChange={(e) => {
              const pf = platforms.find((x) => x.id === e.target.value)!;
              edit((p) => { p.platformId = pf.id; if (!pf.aspects.includes(p.aspect)) p.aspect = pf.primaryAspect; });
            }}>
              {platforms.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
          <label>时长
            <select value={project.duration} onChange={(e) => regenerate({ duration: +e.target.value })}>
              {durations.map((d) => <option key={d} value={d}>{d} 秒{platform?.durations.includes(d) ? '' : '（非平台推荐）'}</option>)}
            </select>
          </label>
          <div className="seg" role="group" aria-label="画面比例">
            {(Object.keys(ASPECTS) as AspectId[]).map((a) => (
              <button key={a} className={project.aspect === a ? 'on' : ''} onClick={() => edit((p) => { p.aspect = a; })} title={ASPECTS[a].label + (platform?.aspects.includes(a) ? '' : '（非平台主推比例）')}>{a}</button>
            ))}
          </div>
          <span className="setup-note">{platform?.name}：推荐 {platform?.aspects.join(' / ')} · {platform?.durations.join('/')} 秒（制作建议）</span>
        </div>
      )}
    </header>
  );
}
