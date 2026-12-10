import { useEffect, useMemo, useState } from 'react';
import { ROLE_REVIEW_COLORS } from '../engine/materials';
import { SCENES } from '../engine/studio';
import { api, type ScenePreset } from './api';
import { checkCompat, SCENE_LIBRARY, sceneDefById } from '../shared/sceneLibrary';
import { LIBRARY, TRACK_COLOR, TRACK_LABEL } from './library';
import { addClip, edit, openProject, productOf, refreshProjects, toast, useStudio } from './store';
import { Dev, Icon, Section, StatusTag } from './widgets';

const S = useStudio;

export function LeftPanel() {
  const tab = S((s) => s.leftTab);
  const tabs: [typeof tab, string][] = [['project', '项目'], ['product', '产品'], ['library', '素材'], ['scene', '场景']];
  return (
    <aside className="panel left">
      <nav className="tabs">
        {tabs.map(([k, n]) => <button key={k} className={tab === k ? 'on' : ''} onClick={() => S.setState({ leftTab: k })}>{n}</button>)}
      </nav>
      <div className="panel-body">
        {tab === 'project' && <Projects />}
        {tab === 'product' && <Product />}
        {tab === 'library' && <Library />}
        {tab === 'scene' && <Scenes />}
      </div>
    </aside>
  );
}

function Projects() {
  const projects = S((s) => s.projects);
  const cur = S((s) => s.project?.id);
  return (
    <>
      <div className="row-actions">
        <button className="btn primary sm" onClick={() => S.setState({ dialog: 'new' })}><Icon name="plus" />新建工程</button>
      </div>
      <ul className="list">
        {projects.map((p) => (
          <li key={p.id} className={p.id === cur ? 'on' : ''} onClick={() => p.id !== cur && void openProject(p.id)}>
            <div className="li-title">{p.name}</div>
            <div className="li-meta">{p.aspect} · {p.duration}s · r{p.rev} · {new Date(p.updatedAt).toLocaleString('zh-CN', { hour12: false })}</div>
            {p.id !== cur && (
              <button className="li-act" title="归档（移到 data/archive，不删除）" onClick={(e) => {
                e.stopPropagation();
                void api.archiveProject(p.id).then(refreshProjects).then(() => toast('已归档：' + p.name, 'ok'));
              }}>归档</button>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}

function Product() {
  const project = S((s) => s.project);
  const products = S((s) => s.products);
  const planned = S((s) => s.boot?.planned || []);
  const engine = S((s) => s.engine);
  const hidden = S((s) => s.hidden);
  const [filter, setFilter] = useState('');
  const def = productOf(project);
  const parts = useMemo(() => (engine.info?.parts || []).filter((p) => !filter || `${p.id} ${p.name} ${p.group} ${p.role}`.includes(filter)), [engine.info, filter]);
  return (
    <>
      <Section title="产品资料库">
        <ul className="list compact">
          {products.map((p) => <li key={p.id} className={p.id === def?.id ? 'on' : ''}><div className="li-title">{p.shortName}</div><div className="li-meta">{p.category} · 已接入</div></li>)}
          {planned.map((p) => <li key={p.id} className="disabled" title={p.reason}><div className="li-title">{p.shortName} <Dev /></div><div className="li-meta">{p.reason}</div></li>)}
        </ul>
        <button className="btn sm" disabled title="开发中：GLB/GLTF/FBX 导入与自动部件映射">导入新模型 <Dev /></button>
      </Section>
      {def && (
        <>
          <Section title="模型核验">
            <dl className="kv">
              <dt>源文件</dt><dd title={def.model?.source}>{def.model?.obj.split('/').pop()}（只读）</dd>
              <dt>SHA256</dt><dd className="mono">{def.model?.objSha256.slice(0, 16)}…</dd>
              {engine.info ? (
                <>
                  <dt>规模</dt><dd>{(engine.info.vertices / 1e4).toFixed(1)} 万顶点 · {(engine.info.faces / 1e4).toFixed(1)} 万三角面</dd>
                  <dt>连通分量</dt><dd>{engine.info.components}</dd>
                  <dt>部件映射</dt><dd>{engine.info.validation.ok ? <span className="tag ok">{engine.info.validation.matched}/{engine.info.components} 逐项一致</span> : <span className="tag bad">映射失效</span>}</dd>
                  <dt>编辑层</dt><dd>隐藏重合面 {engine.info.removedFaces.toLocaleString()} 个（原 OBJ 不改）</dd>
                  <dt>加载耗时</dt><dd>{Object.entries(engine.info.ms).map(([k, v]) => `${({ download: '读取', parse: '解析', components: '分量', geometry: '法线' } as any)[k] || k} ${(v / 1000).toFixed(1)}s`).join(' · ')}</dd>
                </>
              ) : <><dt>状态</dt><dd>{engine.stage}</dd></>}
            </dl>
            {engine.info && !engine.info.validation.ok && <ul className="issues">{engine.info.validation.issues.map((x, i) => <li key={i}>{x}</li>)}</ul>}
            <div className="row-actions">
              <button className="btn sm" disabled title="开发中：按装配关系生成爆炸图">爆炸结构图 <Dev /></button>
              <button className="btn sm" disabled title="开发中：剖切平面">透明剖面 <Dev /></button>
            </div>
          </Section>
          <Section title={`零件（${parts.length}）`} right={<input className="search" placeholder="筛选编号/名称" value={filter} onChange={(e) => setFilter(e.target.value)} />}>
            <ul className="parts">
              {parts.map((p) => {
                const off = hidden.includes(p.id);
                return (
                  <li key={p.id} className={off ? 'off' : ''}>
                    <i style={{ background: (ROLE_REVIEW_COLORS as any)[p.role] || '#4a3b2a' }} title={'材质角色：' + p.role} />
                    <span className="pid">g{p.id}</span><span className="pname">{p.name}</span>
                    <button className="ibtn xs" title={off ? '显示' : '隐藏'} onClick={() => S.setState({ hidden: off ? hidden.filter((x) => x !== p.id) : [...hidden, p.id] })}><Icon name={off ? 'eyeOff' : 'eye'} size={14} /></button>
                  </li>
                );
              })}
            </ul>
            {hidden.length > 0 && <button className="btn sm" onClick={() => S.setState({ hidden: [] })}>全部显示</button>}
            <p className="hint">隐藏只影响当前预览，不写入工程，不修改模型。</p>
          </Section>
          <Section title="功能核验（可用于广告）">
            <ul className="claims">{def.features.map((f) => <li key={f.id} title={f.source}><StatusTag status={f.status} /> {f.name}</li>)}</ul>
          </Section>
          <Section title="待验证（不进入正式广告）">
            <ul className="claims">{def.pendingClaims.map((c, i) => <li key={i} title={c.reason}><StatusTag status="pending" /> {c.claim}<div className="hint">{c.reason}</div></li>)}</ul>
          </Section>
          <Section title="结构说明">
            <ul className="claims">{Object.entries(def.structure).map(([k, v]) => <li key={k} title={v.source}><StatusTag status={v.status} /> {v.text}</li>)}</ul>
          </Section>
        </>
      )}
    </>
  );
}

function Library() {
  const groups = useMemo(() => {
    const m = new Map<string, typeof LIBRARY>();
    for (const it of LIBRARY) { const k = it.type; if (!m.has(k)) m.set(k, []); m.get(k)!.push(it); }
    return [...m.entries()];
  }, []);
  return (
    <>
      <p className="hint">点击 + 把素材插入到播放头位置（对应轨道）。</p>
      {groups.map(([type, items]) => (
        <Section key={type} title={<><i className="dot" style={{ background: TRACK_COLOR[type as keyof typeof TRACK_COLOR] }} />{TRACK_LABEL[type as keyof typeof TRACK_LABEL]}</>}>
          <ul className="lib">
            {items.map((it) => (
              <li key={it.kind} className={it.dev ? 'disabled' : ''} title={it.dev || it.desc || ''}>
                <span>{it.name}</span>
                {it.dev ? <Dev /> : <button className="ibtn xs" title="插入到播放头" onClick={() => addClip(it.type, it.kind, it.params, it.len, it.name)}><Icon name="plus" size={14} /></button>}
              </li>
            ))}
          </ul>
        </Section>
      ))}
    </>
  );
}

function Scenes() {
  const project = S((s) => s.project);
  const engine = S((s) => s.engine);
  const [presets, setPresets] = useState<ScenePreset[]>([]);
  const [cat, setCat] = useState<string>('全部');
  useEffect(() => { void api.scenePresets().then(setPresets).catch(() => undefined); }, []);
  if (!project) return null;
  const sceneId = project.sceneId;
  const params = project.sceneParams || {};
  const def = productOf(project);
  const dims = engine.info?.dims;
  const pdims = dims && def ? { ...dims, category: def.productCategory || 'mini-washer' } : null;
  const cats = ['全部', ...new Set(SCENE_LIBRARY.map((s) => s.category))];
  const list = SCENE_LIBRARY.filter((s) => cat === '全部' || s.category === cat);
  const cur = sceneDefById(sceneId === 'studio-dark-stage' ? 'studio-dark' : sceneId);
  const engineScene = SCENES.find((x) => x.id === sceneId);
  const setParam = (k: string, v: any) => edit((p) => { p.sceneParams = { ...(p.sceneParams || {}), [k]: v }; });
  const PROPS: [string, string][] = [['towels', '毛巾'], ['basket', '衣篮'], ['shelf', '层板/吊柜'], ['plant', '绿植/树木'], ['bins', '分类收纳筐'], ['decor', '装饰/场地道具']];
  return (
    <>
      <p className="hint">场景库与产品无关：摆放、机位按当前产品真实尺寸（{dims ? `${Math.round(dims.w * 1000)}×${Math.round(dims.d * 1000)}×${Math.round(dims.h * 1000)}mm` : '加载中'}）自动求解；不兼容的组合会提示并禁止选用。</p>
      <div className="seg multi cats">{cats.map((c) => <button key={c} className={cat === c ? 'on' : ''} onClick={() => setCat(c)}>{c}</button>)}</div>
      <ul className="scene-cards">
        {list.map((s) => {
          const compat = pdims ? checkCompat(s, pdims) : { ok: true, issues: [] };
          const ready = SCENES.some((x) => x.id === s.id && x.status === 'ready');
          return (
            <li key={s.id} className={(s.id === sceneId ? 'on ' : '') + (!compat.ok || !ready ? 'disabled' : '')}
              title={[s.lighting, ...compat.issues.map((i) => i.text)].join('\n')}
              onClick={() => ready && compat.ok && s.id !== sceneId && edit((p) => { p.sceneId = s.id; })}>
              <img src={'/' + s.thumbnail} alt="" onError={(e) => { (e.target as HTMLImageElement).style.visibility = 'hidden'; }} />
              <div className="sc-meta">
                <b>{s.short} · {s.name}</b>
                <small>{s.category} · {s.placement.desc} · {s.version}</small>
                {!ready && <Dev>待实现</Dev>}
                {compat.issues.map((i, k) => <span key={k} className={'tag ' + (i.level === 'block' ? 'bad' : 'warn')}>{i.level === 'block' ? '不兼容' : '注意'}</span>)}
              </div>
            </li>
          );
        })}
      </ul>
      {cur && (
        <Section title={'场景参数 · ' + cur.short + ' ' + cur.name}>
          <div className="form">
            {engineScene?.room && (
              <label className="check"><input type="checkbox" checked={params.showProduct !== false} onChange={(e) => setParam('showProduct', e.target.checked)} />显示产品（关闭 = 空景预览）</label>
            )}
            {engineScene?.room && (
              <label>曝光倍数 {(params.exposure ?? 1).toFixed(2)}
                <input type="range" min={0.6} max={1.4} step={0.05} value={params.exposure ?? 1} onChange={(e) => setParam('exposure', +e.target.value)} />
              </label>
            )}
            <label>机位方位偏移 {(params.camYaw ?? 0).toFixed(0)}°
              <input type="range" min={-30} max={30} step={1} value={params.camYaw ?? 0} onChange={(e) => setParam('camYaw', +e.target.value)} />
            </label>
            <label>机位距离倍数 {(params.camDist ?? 1).toFixed(2)}
              <input type="range" min={0.8} max={1.3} step={0.01} value={params.camDist ?? 1} onChange={(e) => setParam('camDist', +e.target.value)} />
            </label>
            {engineScene?.room && PROPS.map(([k, n]) => (
              <label key={k} className="check"><input type="checkbox" checked={(params as any)[k] !== false} onChange={(e) => setParam(k, e.target.checked)} />{n}</label>
            ))}
            <p className="hint">场景机位（时间线镜头选“场景 · 全景/中景/特写/英雄/收尾”）随产品尺寸重新构图；道具与产品安全区冲突时自动隐藏。参数随工程保存并参与镜头缓存键。</p>
            <div className="row-actions">
              <button className="btn sm" onClick={async () => {
                const name = `${cur.short} ${cur.name} · ${new Date().toLocaleString('zh-CN', { hour12: false })}`;
                await api.saveScenePreset({ name, sceneId, sceneVersion: cur.version, params });
                setPresets(await api.scenePresets()); toast('已保存场景预设', 'ok');
              }}>保存为预设</button>
            </div>
          </div>
        </Section>
      )}
      <Section title={`场景预设（${presets.length}）`}>
        <ul className="list compact">
          {presets.map((p) => (
            <li key={p.id} onClick={() => edit((pr) => { pr.sceneId = p.sceneId; pr.sceneParams = { ...p.params }; })} title="点击应用到当前工程">
              <div className="li-title">{p.name}</div><div className="li-meta">{p.sceneVersion}</div>
              <button className="li-act" onClick={async (e) => { e.stopPropagation(); await api.duplicateScenePreset(p.id); setPresets(await api.scenePresets()); toast('已复制预设', 'ok'); }}>复制</button>
            </li>
          ))}
          {presets.length === 0 && <li className="disabled">暂无预设</li>}
        </ul>
      </Section>
    </>
  );
}
