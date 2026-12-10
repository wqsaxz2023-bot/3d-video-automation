// 川科特 3D Commercial Studio · 共享数据模型（浏览器、渲染页、服务器、Remotion 共用，纯 TS，无 three 依赖）

export type Vec3 = [number, number, number];
export type AspectId = '9:16' | '1:1' | '3:4' | '16:9';

export const ASPECTS: Record<AspectId, { w: number; h: number; label: string }> = {
  '9:16': { w: 1080, h: 1920, label: '9:16 竖屏' },
  '1:1': { w: 1080, h: 1080, label: '1:1 方屏' },
  '3:4': { w: 1080, h: 1440, label: '3:4 竖版' },
  '16:9': { w: 1920, h: 1080, label: '16:9 横屏' },
};

/** 输出分辨率档位：短边像素 */
export const RESOLUTIONS = { '720p': 720, '1080p': 1080, '2k': 1440, '4k': 2160 } as const;
export type ResolutionId = keyof typeof RESOLUTIONS;

export function outputSize(aspect: AspectId, res: ResolutionId) {
  const a = ASPECTS[aspect];
  const short = RESOLUTIONS[res];
  const k = short / Math.min(a.w, a.h);
  const even = (v: number) => Math.round(v / 2) * 2;
  return { w: even(a.w * k), h: even(a.h * k) };
}

export type TrackType = 'camera' | 'product' | 'fx' | 'scene' | 'light' | 'caption' | 'voice' | 'sfx' | 'music';

export interface Clip {
  id: string;
  start: number; // 秒
  end: number; // 秒
  kind: string; // 由轨道类型决定的动作/预设
  params: Record<string, any>;
  label?: string;
}

export interface SceneParams { exposure?: number; towels?: boolean; basket?: boolean; shelf?: boolean; plant?: boolean; bins?: boolean; decor?: boolean; camYaw?: number; camDist?: number; showProduct?: boolean }

export interface Track {
  id: string;
  type: TrackType;
  name: string;
  clips: Clip[];
  locked?: boolean;
  muted?: boolean;
}

export interface Project {
  id: string;
  name: string;
  productId: string;
  templateId: string | null;
  platformId: string;
  aspect: AspectId;
  duration: number;
  fps: number;
  sceneId: string;
  /** 场景参数（家居场景）：曝光倍数、道具开关；场景轨道片段的同名参数优先 */
  sceneParams?: SceneParams;
  tracks: Track[];
  createdAt: string;
  updatedAt: string;
  rev: number; // 每次保存 +1
  notes?: string;
}

// ---------------- 产品资料库 ----------------
export type ClaimStatus = 'verified' | 'user-stated' | 'inferred' | 'pending';

export interface ProductFeature {
  id: string;
  name: string;
  status: ClaimStatus;
  source: string;
  adCopy?: string; // 可用于广告的措辞
}

export interface ProductPart {
  id: number;
  name?: string;
}

export interface ProductRig {
  lid: { parts: number[]; hinge: Vec3; axis: Vec3; openSign: number; maxDeg: number; ghostHide: number[] };
  basket: { parts: number[]; center: Vec3; axis: Vec3 };
}

export interface ProductFx {
  basketCenterY: number;
  heater: { parts: number[]; source: Vec3; label: string };
  water: { radius: number; yBottom: number; height: number };
  drying: {
    fan: number[]; ptc: number[]; housing: number[]; flaps: number[];
    supply: Vec3[]; recirc: Vec3[]; exhaust: Vec3[];
    exhaustStatus: string; recircStatus: string;
  };
  xraySemi: number[];
  hideUnlessFocus: number[];
}

export interface ProductDef {
  id: string;
  name: string;
  shortName: string;
  status: 'active' | 'planned' | 'proxy';
  productCategory?: string; // 场景兼容：mini-washer / small-appliance / floor-appliance / ride-on-toy
  proxy?: { w: number; d: number; h: number; source: string }; // 尺寸代理（只用于场景/构图测试，不进入广告）
  category: string;
  modelNumber: { value: string | null; status: ClaimStatus; note: string };
  dimensions: { nominalCm: Vec3 | null; cadMm: Vec3 | null; note: string };
  weight: { value: string | null; status: ClaimStatus };
  colors: { name: string; status: ClaimStatus }[];
  capacity: { value: string; status: ClaimStatus };
  features: ProductFeature[];
  programs: { id: string; name: string; status: ClaimStatus; note?: string }[];
  pendingClaims: { claim: string; reason: string }[];
  structure: Record<string, { text: string; status: ClaimStatus; source: string }>;
  copyRules: string[];
  model?: {
    obj: string; mtl: string; objSha256: string; units: string;
    frame: { desc: string; order: [number, number, number]; sign: Vec3; offset: Vec3; scale: number };
    partmap: string; edits: string[];
    source: string;
  };
  rig?: ProductRig;
  roles?: Record<string, { ids: number[]; status: string; note: string }>;
  groups?: Record<string, number[]>;
  partNames?: Record<string, string>;
  panel?: { glassPart: number; centerMm: Vec3; sizeMm: number };
  smoothTopNormals?: number[];
  steelEnvIntensity?: Record<string, number>;
  fx?: ProductFx;
  motion?: { washRpm: number; washReverseS: number; spinRpm: number; dryRpm: number; note: string };
  evidence?: string[];
}

// ---------------- 平台预设 ----------------
export interface PlatformPreset {
  id: string;
  name: string;
  aspects: AspectId[];
  primaryAspect: AspectId;
  durations: number[];
  safe: Record<AspectId, { top: number; bottom: number; left: number; right: number }>;
  captionScale: number;
  note: string;
}

// ---------------- 渲染任务 ----------------
export type JobStatus = 'queued' | 'running' | 'done' | 'failed' | 'canceled';
export type JobStage = 'plan' | 'plates' | 'audio' | 'compose' | 'finalize' | 'qc' | 'done';

export interface RenderSettings {
  resolution: ResolutionId;
  fps: number;
  codec: 'h264' | 'h265';
  quality: 'fast' | 'standard' | 'high';
  crf: number;
  outDir?: string; // 相对 output/ 的输出目录（如 场景版_待审核/A_现代洗衣区）；缺省按 日期/产品/平台
}

export interface JobQc {
  ok: boolean;
  checks: { name: string; ok: boolean; level: 'error' | 'warn' | 'info'; detail: string }[];
  probe?: any;
  contactSheet?: string;
  samples?: string[];
}

export interface RenderJob {
  id: string;
  batchId?: string;
  name: string;
  status: JobStatus;
  stage: JobStage;
  progress: number; // 0..1 全任务
  stageProgress: number;
  message: string;
  project: Project; // 渲染时的工程快照（可追溯）
  settings: RenderSettings;
  output?: string; // 相对 output/ 的路径
  outputUrl?: string;
  qc?: JobQc;
  attempts: number;
  createdAt: string;
  startedAt?: string;
  finishedAt?: string;
  log: string[];
  warnings: string[];
  platePlan?: { shotId: string; key: string; cached: boolean }[];
  trace?: { productSha?: string; gitCommit?: string; engine: string };
}

export interface BatchRequest {
  productId: string;
  templateId: string;
  platforms: string[];
  durations: number[];
  aspectMode: 'primary' | 'all';
  onlyRecommended: boolean;
  settings: RenderSettings;
}
