// 本地持久化：工程（data/projects）、版本快照（data/versions）、归档（data/archive）、渲染任务（data/jobs）、产品与平台资料（library）。
import fs from 'node:fs';
import path from 'node:path';
import type { PlatformPreset, ProductDef, Project, RenderJob } from '../src/shared/types';
import { DATA, LIB } from './paths';

const readJSON = <T>(p: string): T => JSON.parse(fs.readFileSync(p, 'utf8'));
const writeJSON = (p: string, v: unknown) => {
  const tmp = p + '.tmp';
  fs.writeFileSync(tmp, JSON.stringify(v, null, 1));
  fs.renameSync(tmp, p); // 原子替换，断电不留半个文件
};
const safeId = (id: string) => { if (!/^[\w-]+$/.test(id)) throw new Error('非法编号'); return id; };

// ---------- 资料库 ----------
export function loadProducts(): ProductDef[] {
  const dir = path.join(LIB, 'products');
  return fs.readdirSync(dir).filter((d) => fs.existsSync(path.join(dir, d, 'product.json'))).map((d) => readJSON<ProductDef>(path.join(dir, d, 'product.json')));
}
export function loadPlanned() { return readJSON<any[]>(path.join(LIB, 'products/planned.json')); }
export function loadPlatforms(): { platforms: PlatformPreset[]; note: string } {
  const j = readJSON<{ _doc: string; platforms: PlatformPreset[] }>(path.join(LIB, 'platforms.json'));
  return { platforms: j.platforms, note: j._doc };
}

// ---------- 工程 ----------
const P = (id: string) => path.join(DATA, 'projects', safeId(id) + '.json');
export function listProjects() {
  return fs.readdirSync(path.join(DATA, 'projects')).filter((f) => f.endsWith('.json')).map((f) => {
    const p = readJSON<Project>(path.join(DATA, 'projects', f));
    return { id: p.id, name: p.name, productId: p.productId, platformId: p.platformId, aspect: p.aspect, duration: p.duration, updatedAt: p.updatedAt, rev: p.rev, templateId: p.templateId };
  }).sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
}
export function getProject(id: string) { return readJSON<Project>(P(id)); }
export function saveProject(p: Project) {
  const prev = fs.existsSync(P(p.id)) ? readJSON<Project>(P(p.id)) : null;
  const next = { ...p, rev: (prev?.rev ?? 0) + 1, updatedAt: new Date().toISOString() };
  writeJSON(P(p.id), next);
  return next;
}
export function archiveProject(id: string) {
  const dst = path.join(DATA, 'archive', `${safeId(id)}_${Date.now()}.json`);
  fs.renameSync(P(id), dst);
  return dst;
}
const V = (id: string) => path.join(DATA, 'versions', safeId(id));
export function saveVersion(id: string, note: string) {
  const p = getProject(id);
  fs.mkdirSync(V(id), { recursive: true });
  const version = new Date().toISOString().replace(/[:.]/g, '-');
  writeJSON(path.join(V(id), version + '.json'), { note, savedAt: new Date().toISOString(), project: p });
  return version;
}
export function listVersions(id: string) {
  if (!fs.existsSync(V(id))) return [];
  return fs.readdirSync(V(id)).filter((f) => f.endsWith('.json')).map((f) => {
    const v = readJSON<{ note: string; savedAt: string; project: Project }>(path.join(V(id), f));
    return { version: f.replace(/\.json$/, ''), note: v.note, savedAt: v.savedAt, rev: v.project.rev };
  }).sort((a, b) => b.savedAt.localeCompare(a.savedAt));
}
export function restoreVersion(id: string, version: string) {
  if (!/^[\w-]+$/.test(version)) throw new Error('非法版本号');
  saveVersion(id, '恢复前自动备份');
  const v = readJSON<{ project: Project }>(path.join(V(id), version + '.json'));
  return saveProject({ ...v.project, id });
}

// ---------- 渲染任务 ----------
const J = (id: string) => path.join(DATA, 'jobs', safeId(id) + '.json');
export function saveJob(j: RenderJob) { writeJSON(J(j.id), j); }
export function loadJobs(): RenderJob[] {
  return fs.readdirSync(path.join(DATA, 'jobs')).filter((f) => f.endsWith('.json')).map((f) => readJSON<RenderJob>(path.join(DATA, 'jobs', f)))
    .sort((a, b) => a.createdAt.localeCompare(b.createdAt));
}
export function deleteJobRecord(id: string) { if (fs.existsSync(J(id))) fs.unlinkSync(J(id)); }

// ---------- 场景预设（library/scene-presets，可复用到任何工程） ----------
const SP = path.join(LIB, 'scene-presets');
fs.mkdirSync(SP, { recursive: true });
export function listScenePresets() {
  return fs.readdirSync(SP).filter((f) => f.endsWith('.json')).map((f) => readJSON<any>(path.join(SP, f))).sort((a, b) => b.savedAt.localeCompare(a.savedAt));
}
export function saveScenePreset(p: any) {
  const id = p.id && /^[\w-]+$/.test(p.id) ? p.id : 'sp' + Date.now().toString(36);
  const v = { ...p, id, savedAt: new Date().toISOString() };
  writeJSON(path.join(SP, id + '.json'), v);
  return v;
}
export function duplicateScenePreset(id: string) {
  const v = readJSON<any>(path.join(SP, safeId(id) + '.json'));
  return saveScenePreset({ ...v, id: undefined, name: v.name + ' 副本' });
}
