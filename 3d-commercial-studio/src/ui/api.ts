import type { BatchRequest, PlatformPreset, ProductDef, Project, RenderJob, RenderSettings } from '../shared/types';

async function j<T>(r: Promise<Response>): Promise<T> {
  const res = await r;
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try { const b = await res.json(); msg = b.error || msg; } catch { /* ignore */ }
    throw new Error(msg);
  }
  return res.json();
}
const J = (method: string, body?: unknown): RequestInit => ({ method, headers: { 'content-type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });

export interface Bootstrap {
  products: ProductDef[];
  planned: { id: string; shortName: string; status: string; category: string; reason: string }[];
  platforms: PlatformPreset[];
  platformsNote: string;
  system: SystemInfo;
}
export interface SystemInfo {
  cpu: string; cores: number; memGB: number; gpu: string; platform: string;
  ffmpeg: string | null; ffmpegVersion: string | null; chromium: string | null; remotion: string; node: string;
  maxResolution: string; notes: string[];
}
export interface ScenePreset { id: string; name: string; sceneId: string; sceneVersion: string; params: Record<string, any>; savedAt: string; note?: string }
export interface ProjectMeta { id: string; name: string; productId: string; platformId: string; aspect: string; duration: number; updatedAt: string; rev: number; templateId: string | null }

export const api = {
  bootstrap: () => j<Bootstrap>(fetch('/api/bootstrap')),
  listProjects: () => j<ProjectMeta[]>(fetch('/api/projects')),
  getProject: (id: string) => j<Project>(fetch(`/api/projects/${id}`)),
  saveProject: (p: Project) => j<{ ok: true; rev: number; updatedAt: string }>(fetch(`/api/projects/${p.id}`, J('PUT', p))),
  archiveProject: (id: string) => j<{ ok: true }>(fetch(`/api/projects/${id}/archive`, J('POST'))),
  saveVersion: (id: string, note: string) => j<{ ok: true; version: string }>(fetch(`/api/projects/${id}/versions`, J('POST', { note }))),
  listVersions: (id: string) => j<{ version: string; note: string; savedAt: string; rev: number }[]>(fetch(`/api/projects/${id}/versions`)),
  restoreVersion: (id: string, version: string) => j<Project>(fetch(`/api/projects/${id}/versions/${encodeURIComponent(version)}/restore`, J('POST'))),
  scenePresets: () => j<ScenePreset[]>(fetch('/api/scene-presets')),
  saveScenePreset: (p: Omit<ScenePreset, 'id' | 'savedAt'> & { id?: string }) => j<ScenePreset>(fetch('/api/scene-presets', J('POST', p))),
  duplicateScenePreset: (id: string) => j<ScenePreset>(fetch(`/api/scene-presets/${id}/duplicate`, J('POST'))),
  jobs: () => j<RenderJob[]>(fetch('/api/jobs')),
  enqueue: (project: Project, settings: RenderSettings) => j<RenderJob>(fetch('/api/jobs', J('POST', { project, settings }))),
  batchPreview: (b: BatchRequest) => j<{ items: { platformId: string; platform: string; aspect: string; duration: number; name: string; skipped?: string; warnings: string[]; beats: string[] }[] }>(fetch('/api/batch/preview', J('POST', b))),
  batch: (b: BatchRequest) => j<{ batchId: string; jobs: RenderJob[] }>(fetch('/api/batch', J('POST', b))),
  cancel: (id: string) => j<RenderJob>(fetch(`/api/jobs/${id}/cancel`, J('POST'))),
  retry: (id: string) => j<RenderJob>(fetch(`/api/jobs/${id}/retry`, J('POST'))),
  remove: (id: string) => j<{ ok: true }>(fetch(`/api/jobs/${id}`, J('DELETE'))),
  requalify: (id: string) => j<RenderJob>(fetch(`/api/jobs/${id}/requalify`, J('POST'))),
  openFolder: (id: string) => j<{ ok: true; path: string }>(fetch(`/api/jobs/${id}/reveal`, J('POST'))),
};
