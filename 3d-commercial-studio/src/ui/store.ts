// 编辑器状态：工程、播放头、选择、撤销/重做、自动保存、渲染队列。
import { create } from 'zustand';
import type { AspectId, Clip, PlatformPreset, ProductDef, Project, RenderJob, TrackType } from '../shared/types';
import { generateProject, templateById, uid } from '../shared/templates';
import type { ReviewMode } from '../engine/product';
import type { Quality, ScreenLabel } from '../engine/runtime';
import { api, type Bootstrap, type ProjectMeta, type SystemInfo } from './api';

export interface EngineStatus {
  stage: string; pct: number; error?: string;
  info?: {
    vertices: number; faces: number; components: number; removedFaces: number; ms: Record<string, number>; bytes: number;
    validation: { ok: boolean; issues: string[]; matched: number };
    parts: { id: number; group: string; name: string; role: string; faces: number }[];
    mtlNames: string[];
    dims: { w: number; d: number; h: number };
  };
}

interface State {
  boot: Bootstrap | null;
  products: ProductDef[];
  platforms: PlatformPreset[];
  system: SystemInfo | null;
  projects: ProjectMeta[];
  project: Project | null;
  saved: 'saved' | 'dirty' | 'saving' | 'error';
  saveError?: string;
  past: Project[];
  future: Project[];
  t: number;
  playing: boolean;
  loop: boolean;
  selected: string | null;
  review: ReviewMode;
  freeCam: boolean;
  showSafe: boolean;
  showOverlay: boolean;
  quality: Quality;
  hidden: number[];
  engine: EngineStatus;
  labels: ScreenLabel[];
  jobs: RenderJob[];
  leftTab: 'project' | 'product' | 'library' | 'scene';
  bottomTab: 'timeline' | 'queue';
  dialog: null | 'export' | 'batch' | 'new' | 'versions';
  toast: { text: string; kind: 'info' | 'error' | 'ok'; at: number } | null;
  zoom: number; // 时间线：像素/秒
  snap: boolean;
}

export const useStudio = create<State>(() => ({
  boot: null, products: [], platforms: [], system: null, projects: [],
  project: null, saved: 'saved', past: [], future: [],
  t: 0, playing: false, loop: false, selected: null,
  review: 'normal', freeCam: false, showSafe: true, showOverlay: true, quality: 'standard', hidden: [],
  engine: { stage: '等待加载', pct: 0 }, labels: [], jobs: [],
  leftTab: 'project', bottomTab: 'timeline', dialog: null, toast: null, zoom: 48, snap: true,
}));
const set = useStudio.setState;
const get = useStudio.getState;

export const toast = (text: string, kind: 'info' | 'error' | 'ok' = 'info') => set({ toast: { text, kind, at: Date.now() } });

export const productOf = (p: Project | null) => (p ? get().products.find((x) => x.id === p.productId) || null : null);
export const platformOf = (p: Project | null) => (p ? get().platforms.find((x) => x.id === p.platformId) || get().platforms[0] : get().platforms[0]);

// ---------- 工程编辑（带历史） ----------
const clone = (p: Project): Project => JSON.parse(JSON.stringify(p));
export function edit(mut: (p: Project) => void, opts: { history?: boolean } = {}) {
  const cur = get().project;
  if (!cur) return;
  const next = clone(cur);
  mut(next);
  next.updatedAt = new Date().toISOString();
  set({
    project: next, saved: 'dirty',
    past: opts.history === false ? get().past : [...get().past.slice(-99), cur],
    future: opts.history === false ? get().future : [],
  });
  scheduleSave();
}
/** 拖拽过程中先更新不入历史，松手时 commit 一次 */
let dragBase: Project | null = null;
export function beginDrag() { dragBase = get().project; }
export function dragEdit(mut: (p: Project) => void) { edit(mut, { history: false }); }
export function endDrag() {
  if (dragBase && get().project !== dragBase) set({ past: [...get().past.slice(-99), dragBase], future: [] });
  dragBase = null;
}
export function undo() {
  const { past, project, future } = get();
  if (!past.length || !project) return;
  set({ project: past[past.length - 1], past: past.slice(0, -1), future: [project, ...future], saved: 'dirty' });
  scheduleSave();
}
export function redo() {
  const { past, project, future } = get();
  if (!future.length || !project) return;
  set({ project: future[0], future: future.slice(1), past: [...past, project], saved: 'dirty' });
  scheduleSave();
}

// ---------- 保存 ----------
let saveTimer: number | undefined;
function scheduleSave() {
  window.clearTimeout(saveTimer);
  saveTimer = window.setTimeout(() => void saveNow(), 1500);
}
export async function saveNow() {
  const p = get().project;
  if (!p) return;
  window.clearTimeout(saveTimer);
  set({ saved: 'saving' });
  try {
    await api.saveProject(p);
    if (get().project?.id === p.id) set({ saved: get().project === p ? 'saved' : 'dirty' });
    void refreshProjects();
  } catch (e: any) {
    set({ saved: 'error', saveError: e.message });
    toast('保存失败：' + e.message, 'error');
  }
}
export async function refreshProjects() { set({ projects: await api.listProjects() }); }

// ---------- 初始化 / 新建 / 打开 ----------
export async function bootstrap() {
  const b = await api.bootstrap();
  set({ boot: b, products: b.products, platforms: b.platforms, system: b.system });
  await refreshProjects();
  const lastId = localStorage.getItem('cks:lastProject');
  const list = get().projects;
  const pick = list.find((x) => x.id === lastId) || list[0];
  if (pick) await openProject(pick.id);
  else await createProject({ templateId: 'v04-ptc-drying', productId: b.products[0].id, platformId: 'douyin', duration: 20, aspect: '9:16' });
}
export async function openProject(id: string) {
  const p = await api.getProject(id);
  set({ project: p, past: [], future: [], selected: null, t: 0, playing: false, saved: 'saved' });
  localStorage.setItem('cks:lastProject', id);
}
export async function createProject(o: { templateId: string; productId: string; platformId: string; duration: number; aspect: AspectId; name?: string }) {
  const template = templateById(o.templateId), product = get().products.find((x) => x.id === o.productId), platform = get().platforms.find((x) => x.id === o.platformId);
  if (!template || !product || !platform) throw new Error('模板/产品/平台无效');
  const { project, skipped } = generateProject({ template, product, platform, duration: o.duration, aspect: o.aspect, name: o.name });
  set({ project, past: [], future: [], selected: null, t: 0, playing: false, saved: 'dirty' });
  localStorage.setItem('cks:lastProject', project.id);
  await saveNow();
  if (skipped.length) toast(`已按 ${o.duration}s 重新编排：省略 ${skipped.map((s) => s.name).join('、')}`, 'info');
}
/** 换模板/时长：按模板重新编排时间线（可撤销） */
export function regenerate(o: Partial<{ templateId: string; duration: number; platformId: string; aspect: AspectId }>) {
  const cur = get().project; if (!cur) return;
  const template = templateById(o.templateId ?? cur.templateId);
  const product = productOf(cur), platform = get().platforms.find((x) => x.id === (o.platformId ?? cur.platformId));
  if (!template || !product || !platform) return;
  const { project, skipped } = generateProject({ template, product, platform, duration: o.duration ?? cur.duration, aspect: o.aspect ?? cur.aspect });
  edit((p) => {
    p.templateId = template.id; p.duration = project.duration; p.tracks = project.tracks; p.platformId = platform.id; p.aspect = project.aspect;
    p.name = project.name;
  });
  set({ t: Math.min(get().t, project.duration), selected: null });
  toast(`已重新编排为 ${project.duration}s${skipped.length ? '，省略：' + skipped.map((s) => s.name).join('、') : ''}（可撤销）`, 'ok');
}

// ---------- 片段操作 ----------
export function findClip(p: Project, id: string) {
  for (const tr of p.tracks) { const c = tr.clips.find((x) => x.id === id); if (c) return { track: tr, clip: c }; }
  return null;
}
export function selectedClip() {
  const { project, selected } = get();
  return project && selected ? findClip(project, selected) : null;
}
export function deleteSelected() {
  const id = get().selected; if (!id) return;
  edit((p) => { for (const tr of p.tracks) tr.clips = tr.clips.filter((c) => c.id !== id); });
  set({ selected: null });
}
export function duplicateSelected() {
  const id = get().selected; if (!id) return;
  let newId = '';
  edit((p) => {
    const f = findClip(p, id); if (!f) return;
    const len = f.clip.end - f.clip.start;
    const c: Clip = { ...JSON.parse(JSON.stringify(f.clip)), id: uid() };
    c.start = Math.min(p.duration - 0.1, f.clip.end); c.end = Math.min(p.duration, c.start + len);
    f.track.clips.push(c); newId = c.id;
  });
  if (newId) set({ selected: newId });
}
export function splitAtPlayhead() {
  const { selected, t } = get(); if (!selected) return;
  edit((p) => {
    const f = findClip(p, selected); if (!f) return;
    if (t <= f.clip.start + 0.05 || t >= f.clip.end - 0.05) { toast('播放头需位于所选片段内部', 'error'); return; }
    const b: Clip = { ...JSON.parse(JSON.stringify(f.clip)), id: uid(), start: Math.round(t * 1000) / 1000 };
    f.clip.end = b.start;
    f.track.clips.push(b);
  });
}
export function addClip(type: TrackType, kind: string, params: Record<string, any>, len: number, label?: string) {
  const { t } = get();
  let id = '';
  edit((p) => {
    const tr = p.tracks.find((x) => x.type === type); if (!tr) return;
    const start = Math.min(Math.max(0, t), Math.max(0, p.duration - 0.2));
    const c: Clip = { id: uid(), start: Math.round(start * 1000) / 1000, end: Math.min(p.duration, Math.round((start + len) * 1000) / 1000), kind, params: { ...params }, label };
    tr.clips.push(c); id = c.id;
  });
  if (id) set({ selected: id });
}

// ---------- 渲染队列 ----------
let poll: number | undefined;
export async function refreshJobs() {
  try { set({ jobs: await api.jobs() }); } catch { /* 服务未就绪 */ }
  window.clearTimeout(poll);
  const active = get().jobs.some((j) => j.status === 'queued' || j.status === 'running');
  poll = window.setTimeout(refreshJobs, active ? 1000 : 4000);
}
