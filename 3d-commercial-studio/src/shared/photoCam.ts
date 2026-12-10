// photo cam：写实版（Blender Cycles）与 Three.js 轻量预览共用的相机定义（纯 TS，无 three 依赖）。
// 坐标为 Studio 产品坐标（米，Y 上，正面 +Z）。focal 为 35mm 全画幅等效：36mm 对应画幅长边（竖屏为高、横屏为宽）。
// level=true：俯仰 0，竖线保持竖直，构图靠 shiftY（与 Blender 相机 shift 同义：单位 = 画幅长边，正值视野上移）。
import type { Vec3 } from './types';

export interface PhotoCam {
  pos: Vec3;
  target: Vec3;
  level?: boolean;
  pitchMax?: number; // level=false 时俯仰角上限（度）
  focal: number;
  shiftX?: number;
  shiftY?: number;
  fstop?: number; // 景深（仅 Cycles；预览不模拟）
  focus?: Vec3;
}

const lerp = (a: number, b: number, e: number) => a + (b - a) * e;
const lerp3 = (a: Vec3, b: Vec3, e: number): Vec3 => [lerp(a[0], b[0], e), lerp(a[1], b[1], e), lerp(a[2], b[2], e)];

export function lerpPhotoCam(a: PhotoCam, b: PhotoCam | undefined, e: number): PhotoCam {
  if (!b) return a;
  return {
    ...a,
    pos: lerp3(a.pos, b.pos, e), target: lerp3(a.target, b.target, e), focal: lerp(a.focal, b.focal, e),
    shiftX: lerp(a.shiftX || 0, b.shiftX || 0, e), shiftY: lerp(a.shiftY || 0, b.shiftY || 0, e),
    focus: a.focus && b.focus ? lerp3(a.focus, b.focus, e) : a.focus,
  };
}

/** 实际朝向点：level 时与相机同高；否则俯仰限制在 pitchMax 内（与 blender/realistic/lib.py set_photo_cam 相同） */
export function photoLookAt(c: PhotoCam): Vec3 {
  const dx = c.target[0] - c.pos[0], dy = c.target[1] - c.pos[1], dz = c.target[2] - c.pos[2];
  const hz = Math.hypot(dx, dz) || 1e-6;
  let pitch = c.level !== false ? 0 : Math.atan2(dy, hz);
  if (c.level === false && c.pitchMax != null) { const m = (c.pitchMax * Math.PI) / 180; pitch = Math.max(-m, Math.min(m, pitch)); }
  return [c.pos[0] + dx / hz, c.pos[1] + Math.tan(pitch), c.pos[2] + dz / hz];
}

/** 竖直视角（度），aspect = 宽/高 */
export function photoVFov(focal: number, aspect: number) {
  const half = Math.atan(18 / focal);
  return ((aspect < 1 ? 2 * half : 2 * Math.atan(Math.tan(half) / aspect)) * 180) / Math.PI;
}

/** Blender shift → three 投影矩阵 elements[8] / elements[9]（NDC 偏移；正值 = 视野右/上移） */
export function photoShiftNdc(c: PhotoCam, aspect: number): [number, number] {
  const maxOverW = aspect < 1 ? 1 / aspect : 1, maxOverH = aspect < 1 ? 1 : aspect;
  return [2 * (c.shiftX || 0) * maxOverW, 2 * (c.shiftY || 0) * maxOverH];
}
