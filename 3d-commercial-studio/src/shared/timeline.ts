// 确定性时间轴求值：任意时间 t → 画面状态（与实时播放、逐帧导出结果一致）。纯函数，无 three 依赖。
import type { Clip, Project, ProductDef, SceneParams, Track, TrackType, Vec3 } from './types';

export const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
export const ease = {
  linear: (x: number) => x,
  inOut: (x: number) => x * x * (3 - 2 * x),
  inOutCubic: (x: number) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2),
  out: (x: number) => 1 - (1 - x) * (1 - x),
  in: (x: number) => x * x,
};
export type EaseName = keyof typeof ease;

/** 片段内淡入淡出权重 */
export function fadeWindow(t: number, t0: number, t1: number, f = 0.35) {
  if (t < t0 || t > t1) return 0;
  return Math.min(1, (t - t0) / f, (t1 - t) / f);
}
/** 淡入、淡出长度分别指定；0 = 硬边（片段内整段为 1）。用于硬切边界上的功能效果 */
export function fadeWindow2(t: number, t0: number, t1: number, fin: number, fout: number) {
  if (t < t0 || t > t1) return 0;
  return Math.min(1, fin > 0 ? (t - t0) / fin : 1, fout > 0 ? (t1 - t) / fout : 1);
}

export function tracksOf(p: Project, type: TrackType): Track[] {
  return p.tracks.filter((tr) => tr.type === type && !tr.muted);
}
export function clipsOf(p: Project, type: TrackType): Clip[] {
  return tracksOf(p, type).flatMap((tr) => tr.clips).sort((a, b) => a.start - b.start);
}
export function activeClips(p: Project, type: TrackType, t: number) {
  return clipsOf(p, type).filter((c) => t >= c.start && t < c.end);
}
/** “保持型”参数：当前片段内插值；片段之间保持上一个片段结束值 */
function heldValue(clips: Clip[], t: number, from: (c: Clip) => number, to: (c: Clip) => number, init: number, e: EaseName = 'inOut') {
  let v = init;
  for (const c of clips) {
    if (t < c.start) break;
    if (t < c.end) return from(c) + (to(c) - from(c)) * ease[e](clamp01((t - c.start) / Math.max(1e-6, c.end - c.start)));
    v = to(c);
  }
  return v;
}

// ---------------- 内桶转速曲线 ----------------
/** 片段内局部时间 τ 的转速（rpm，带符号） */
export function basketRpm(c: Clip, tau: number, motion: ProductDef['motion']): number {
  const len = c.end - c.start;
  const m = motion || { washRpm: 250, washReverseS: 3, spinRpm: 350, dryRpm: 40 };
  if (c.kind === 'wash' || c.kind === 'dryTumble') {
    const rpm = c.params.rpm ?? (c.kind === 'wash' ? m.washRpm : m.dryRpm);
    const half = c.params.reverseS ?? (c.kind === 'wash' ? m.washReverseS : 4);
    const ramp = Math.min(0.45, half * 0.2), pause = Math.min(0.3, half * 0.1);
    const k = Math.floor(tau / half), u = tau - k * half;
    const dir = k % 2 === 0 ? 1 : -1;
    let a = 0;
    if (u < ramp) a = u / ramp;
    else if (u < half - ramp - pause) a = 1;
    else if (u < half - pause) a = (half - pause - u) / ramp;
    const fade = Math.min(1, tau / 0.3, (len - tau) / 0.5);
    return dir * rpm * ease.inOut(clamp01(a)) * clamp01(fade);
  }
  if (c.kind === 'spin') {
    const rpm = c.params.rpm ?? m.spinRpm;
    const up = Math.min(1.4, len * 0.3), down = Math.min(1.0, len * 0.25);
    const a = Math.min(1, tau / up, (len - tau) / down);
    return rpm * ease.inOut(clamp01(a));
  }
  return 0;
}

/** 内桶角度（弧度）：对全部内桶片段的转速积分（固定步长，确定性） */
export function basketAngle(p: Project, t: number, motion: ProductDef['motion']) {
  let ang = 0;
  const DT = 1 / 240;
  for (const c of clipsOf(p, 'product')) {
    if (!['wash', 'spin', 'dryTumble'].includes(c.kind) || t <= c.start) continue;
    const end = Math.min(t, c.end);
    for (let tau = 0; tau < end - c.start; tau += DT) {
      const step = Math.min(DT, end - c.start - tau);
      ang += (basketRpm(c, tau + step / 2, motion) / 60) * Math.PI * 2 * step;
    }
  }
  return ang;
}

// ---------------- 面板 ----------------
export interface PanelState { on: boolean; level: number; digits?: string; active: string | null; ripple?: { key: string; phase: number } }
export function panelAt(p: Project, t: number): PanelState {
  const clips = clipsOf(p, 'product').filter((c) => c.kind === 'panel');
  let st: PanelState = { on: false, level: 0, active: null };
  let onT = -1;
  for (const c of clips) {
    if (c.start > t) break;
    const on = c.params.power !== false;
    if (on && !st.on) onT = c.start;
    const prev = st;
    const pre = (c.params.tapAt ?? 0.35) < 0; // 预选：片段开始即为选中状态，无触控涟漪
    const tapAt = pre ? c.start : c.start + (c.params.tapAt ?? 0.35);
    const tapped = t >= tapAt;
    st = { on, level: 0, digits: tapped ? c.params.digits ?? prev.digits : prev.digits, active: tapped ? c.params.program ?? null : prev.active };
    if (!pre && t >= tapAt && t < tapAt + 0.6) st.ripple = { key: c.params.program || 'power', phase: +((t - tapAt) / 0.6).toFixed(2) };
  }
  st.level = st.on ? +Math.min(1, (t - onT) / 0.45).toFixed(3) : 0;
  return st;
}

// ---------------- 画面状态 ----------------
export interface LabelState { id: string; text: string; part?: number; point?: Vec3; opacity: number; side: 'left' | 'right' }
export interface CaptionState { clip: Clip; opacity: number; local: number }
export interface FrameState {
  t: number;
  yawDeg: number;
  lidDeg: number;
  basketAngle: number;
  basketRpm: number;
  panel: PanelState;
  xray: { mix: number; focus: number[]; semi: number[] };
  heaterGlow: number;
  ptcGlow: number;
  water: { level: number; warm: number; visible: number };
  temp: { value: number; target: number; visible: number; label: string } | null;
  air: { opacity: number; reveal: number; flow: number; supply: number; exhaust: number; recirc: number };
  convection: { opacity: number; flow: number };
  labels: LabelState[];
  captions: CaptionState[];
  sweep: { pos: number; strength: number } | null;
  rim: number;
  sceneId: string;
  sceneParams: SceneParams;
  camera: { clip: Clip; u: number } | null;
}

/** camHold：转场把手帧沿用指定（离场）镜头片段并停在末姿态，使淡入淡出是真正的叠化而不是提前切到下一机位 */
export function evaluate(p: Project, product: ProductDef, t: number, camHold?: string): FrameState {
  const prod = clipsOf(p, 'product');
  const fx = activeClips(p, 'fx', t);
  const yawDeg = heldValue(prod.filter((c) => c.kind === 'turntable'), t, (c) => c.params.from ?? 0, (c) => c.params.to ?? 360, 0, c0(prod, 'turntable')?.params.ease ?? 'inOut');
  const lidDeg = heldValue(prod.filter((c) => c.kind === 'lid'), t, (c) => c.params.from ?? 0, (c) => c.params.to ?? 95, 0, 'inOut');
  let rpm = 0;
  for (const c of prod) if (t >= c.start && t < c.end) rpm += basketRpm(c, t - c.start, product.motion);

  const st: FrameState = {
    t, yawDeg, lidDeg: Math.min(lidDeg, product.rig?.lid.maxDeg ?? 100), basketAngle: basketAngle(p, t, product.motion), basketRpm: rpm,
    panel: panelAt(p, t),
    xray: { mix: 0, focus: [], semi: [] }, heaterGlow: 0, ptcGlow: 0,
    water: { level: 0, warm: 0, visible: 0 }, temp: null,
    air: { opacity: 0, reveal: 0, flow: 0, supply: 0, exhaust: 0, recirc: 0 },
    convection: { opacity: 0, flow: 0 },
    labels: [], captions: [], sweep: null, rim: 1,
    sceneId: p.sceneId, sceneParams: { ...(p.sceneParams || {}) }, camera: null,
  };
  const F = product.fx;
  const semi = F?.xraySemi || [];

  for (const c of fx) {
    const tau = t - c.start, len = c.end - c.start;
    const fd = Math.min(0.6, len / 4);   // params.fadeIn / fadeOut（秒）可覆盖；写实版 allCut 在硬切边界设 0，X 光整镜保持
    const win = fadeWindow2(t, c.start, c.end, c.params.fadeIn ?? fd, c.params.fadeOut ?? fd);
    if (c.kind === 'heat' && F) {
      const target = c.params.target ?? 45, from = c.params.from ?? 25;
      if (c.params.xray !== false) mergeXray(st, win, [...F.heater.parts], semi);
      const fillEnd = 1.6, heatStart = 1.0, rampEnd = Math.max(fillEnd + 0.5, len - 1.0);
      st.water.visible = Math.max(st.water.visible, win);
      st.water.level = Math.max(st.water.level, ease.inOut(clamp01((tau - 0.3) / (fillEnd - 0.3))));
      const temp = from + (target - from) * ease.inOut(clamp01((tau - fillEnd) / (rampEnd - fillEnd)));
      st.water.warm = Math.max(st.water.warm, clamp01((temp - 20) / 75));
      st.heaterGlow = Math.max(st.heaterGlow, win * clamp01((tau - heatStart) / 0.5));
      st.convection = { opacity: win * clamp01((tau - fillEnd) / 0.6) * (c.params.convection === false ? 0 : 1), flow: tau };
      if (c.params.thermo !== false) st.temp = { value: temp, target, visible: fadeWindow(t, c.start + 0.8, c.end, 0.35), label: '水温' };
      if (c.params.labels !== false) st.labels.push({ id: c.id + ':heater', text: F.heater.label, part: F.heater.parts[0], opacity: fadeWindow(t, c.start + 0.9, c.end - 0.2, 0.3), side: 'right' });
    }
    if (c.kind === 'drying' && F) {
      const D = F.drying;
      if (c.params.xray !== false) mergeXray(st, win, [...D.fan, ...D.ptc, ...D.housing, ...D.flaps], semi);
      st.ptcGlow = Math.max(st.ptcGlow, win * clamp01((tau - 0.4) / 0.5));
      st.air = {
        opacity: win, reveal: clamp01((tau - 0.5) / 1.4), flow: tau,
        supply: 1, exhaust: c.params.exhaust === false ? 0 : clamp01((tau - (c.params.branchAt ?? 1.6)) / 0.8),
        recirc: c.params.recirc === false ? 0 : clamp01((tau - (c.params.branchAt ?? 1.6) - 0.3) / 0.8),
      };
      if (c.params.labels !== false) {
        const L = (id: string, text: string, at: number, extra: Partial<LabelState>) => st.labels.push({ id: c.id + ':' + id, text, opacity: fadeWindow(t, c.start + at, c.end - 0.2, 0.3), side: 'right', ...extra });
        if (c.params.labelSet !== 'branch') {
          L('fan', '风机送风', 0.6, { part: D.fan[0], side: 'left' });
          L('ptc', 'PTC 加热', 1.0, { part: D.ptc[0] });
          L('out', '上盖出风口', 1.5, { point: D.supply[5], side: 'left' });
        }
        if (st.air.exhaust > 0) L('ex', '湿热空气 侧方排出', (c.params.branchAt ?? 1.6) + 0.5, { point: D.exhaust[D.exhaust.length - 2] });
        if (st.air.recirc > 0) L('rc', '部分循环利用', (c.params.branchAt ?? 1.6) + 0.9, { point: D.recirc[1], side: 'left' });
      }
    }
    if (c.kind === 'xray') mergeXray(st, win * (c.params.mix ?? 1), (c.params.focus as number[]) || [], semi);
    if (c.kind === 'water') {
      st.water.visible = Math.max(st.water.visible, win);
      st.water.level = Math.max(st.water.level, c.params.level ?? 0.8);
    }
    if (c.kind === 'waterIn' || c.kind === 'drain') {
      const u = ease.inOut(clamp01(tau / Math.max(0.5, len - 0.3)));
      st.water.visible = Math.max(st.water.visible, Math.min(1, tau / 0.2, (len - tau) / 0.2 + (c.kind === 'waterIn' ? 1 : 0)));
      st.water.level = Math.max(st.water.level, c.kind === 'waterIn' ? u * (c.params.level ?? 0.8) : (1 - u) * (c.params.level ?? 0.8));
    }
    if (c.kind === 'label') {
      st.labels.push({ id: c.id, text: c.params.text || '标注', part: c.params.part, point: c.params.point, opacity: win, side: c.params.side || 'right' });
    }
  }

  for (const c of activeClips(p, 'caption', t)) st.captions.push({ clip: c, opacity: fadeWindow(t, c.start, c.end, Math.min(0.3, (c.end - c.start) / 4)), local: t - c.start });
  for (const c of activeClips(p, 'light', t)) {
    const u = clamp01((t - c.start) / (c.end - c.start));
    if (c.kind === 'sweep') st.sweep = { pos: c.params.dir === 'rl' ? 1 - u : u, strength: (c.params.strength ?? 1) * Math.sin(Math.PI * u) };
    if (c.kind === 'rim') st.rim = c.params.intensity ?? 1.6;
  }
  const heldCam = camHold ? clipsOf(p, 'camera').find((c) => c.id === camHold) : undefined;
  const sc = activeClips(p, 'scene', heldCam ? Math.min(t, heldCam.end - 0.001) : t)[0];   // 把手帧：场景也沿用离场镜头
  if (sc) {
    st.sceneId = sc.params.sceneId || p.sceneId;
    const { sceneId: _ignored, ...rest } = sc.params;
    st.sceneParams = { ...st.sceneParams, ...rest };
  }
  const held = camHold ? clipsOf(p, 'camera').find((c) => c.id === camHold) : undefined;
  const cam = held || activeClips(p, 'camera', t)[0] || clipsOf(p, 'camera').filter((c) => c.start <= t).pop() || clipsOf(p, 'camera')[0];
  if (cam) st.camera = { clip: cam, u: clamp01((t - cam.start) / (cam.end - cam.start)) };
  return st;
}

function c0(clips: Clip[], kind: string) { return clips.find((c) => c.kind === kind); }
function mergeXray(st: FrameState, mix: number, focus: number[], semi: number[]) {
  if (mix > st.xray.mix) st.xray = { mix, focus: [...new Set([...st.xray.focus, ...focus])], semi };
  else st.xray.focus = [...new Set([...st.xray.focus, ...focus])];
}

/** 镜头切点（用于 3D 分段渲染与转场） */
export function shotsOf(p: Project) {
  return clipsOf(p, 'camera').map((c, i, arr) => ({ clip: c, index: i, next: arr[i + 1] || null }));
}
