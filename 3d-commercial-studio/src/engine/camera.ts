// 专业镜头预设（关键帧 + 缓动），机位单位米、产品坐标（正面 +Z）。数值取自已审核通过的功能演示分镜。
// 画幅适配：竖屏/方屏保持“短边”取景一致，并做纵向镜头位移让产品避开底部字幕区（智能重构画面）。
import * as THREE from 'three';
import type { AspectId, Clip, Vec3 } from '../shared/types';
import { ease, type EaseName } from '../shared/timeline';
import { sceneCamera, sceneDefById, SHOT_NAMES, type ShotKey } from '../shared/sceneLibrary';
import { lerpPhotoCam, photoLookAt, photoShiftNdc, photoVFov, type PhotoCam } from '../shared/photoCam';

interface Key { pos: Vec3; target: Vec3; fov: number }
interface Preset { name: string; from: Key; to: Key; ease?: EaseName; interior?: number; orbit?: boolean; macro?: boolean; fixedZoom?: boolean }

export const CAMERA_PRESETS: Record<string, Preset> = {
  // 60 秒母版开场机位：正面偏左 34°→26°、俯角 6°→9° 的低机位（Blender ad_15s.json camera keys），产品约占画宽 60%
  heroLow: { name: '低机位英雄镜头（同母版开场）', from: { pos: [-0.437, 0.282, 0.647], target: [0, 0.2, 0], fov: 36 }, to: { pos: [-0.334, 0.317, 0.686], target: [0, 0.2, 0], fov: 36 }, ease: 'linear', fixedZoom: true },
  hero: { name: '主视角缓推', from: { pos: [0.36, 0.5, 0.82], target: [0, 0.14, 0], fov: 27 }, to: { pos: [0.33, 0.47, 0.76], target: [0, 0.15, 0], fov: 27 }, ease: 'linear' },
  pushIn: { name: '缓慢推进', from: { pos: [0.42, 0.42, 0.98], target: [0, 0.15, 0], fov: 27 }, to: { pos: [0.3, 0.38, 0.7], target: [0, 0.16, 0], fov: 27 }, ease: 'out' },
  orbit: { name: '360° 环绕', from: { pos: [0, 0.42, 0.95], target: [0, 0.15, 0], fov: 27 }, to: { pos: [0, 0.42, 0.95], target: [0, 0.15, 0], fov: 27 }, orbit: true },
  lowAngle: { name: '低角度仰拍', from: { pos: [0.32, 0.12, 0.8], target: [0, 0.19, 0], fov: 30 }, to: { pos: [0.28, 0.1, 0.72], target: [0, 0.19, 0], fov: 30 } },
  topDown: { name: '顶部俯拍', from: { pos: [0.05, 0.95, 0.35], target: [0, 0.2, 0], fov: 30 }, to: { pos: [0.03, 0.9, 0.25], target: [0, 0.2, 0], fov: 30 } },
  lidFollow: { name: '开盖跟拍', from: { pos: [0.3, 0.62, 0.86], target: [0, 0.2, -0.02], fov: 27 }, to: { pos: [0.27, 0.6, 0.78], target: [0, 0.21, -0.02], fov: 27 }, ease: 'linear' },
  basketMacro: { name: '内桶微距', from: { pos: [0.14, 0.66, 0.42], target: [0, 0.18, -0.02], fov: 30 }, to: { pos: [0.05, 0.52, 0.17], target: [0, 0.16, -0.02], fov: 34 }, interior: 2.6, macro: true },
  washTop: { name: '桶内俯视', from: { pos: [0.16, 0.74, 0.55], target: [0, 0.2, 0], fov: 28 }, to: { pos: [0.07, 0.78, 0.42], target: [0, 0.2, 0], fov: 28 }, interior: 1.6 },
  panelMacro: { name: '控制面板特写', from: { pos: [0.02, 0.73, 0.2], target: [0, 0.33, -0.012], fov: 28 }, to: { pos: [0.015, 0.71, 0.19], target: [0, 0.33, -0.012], fov: 28 }, ease: 'linear', macro: true },
  heaterXray: { name: '桶底透视', from: { pos: [0.46, 0.44, 0.58], target: [0, 0.13, 0], fov: 30 }, to: { pos: [0.43, 0.42, 0.53], target: [0, 0.13, 0], fov: 30 }, ease: 'linear' },
  dryerXray: { name: '上盖透视', from: { pos: [0.5, 0.66, 0.62], target: [0, 0.26, 0], fov: 28 }, to: { pos: [0.44, 0.6, 0.54], target: [0, 0.26, 0], fov: 28 }, ease: 'linear' },
  dryerXraySide: { name: '侧向透视', from: { pos: [0.66, 0.52, 0.36], target: [0.03, 0.27, 0], fov: 28 }, to: { pos: [0.6, 0.5, 0.28], target: [0.03, 0.27, 0], fov: 28 }, ease: 'linear' },
  topXray: { name: '俯视透视', from: { pos: [0.08, 0.95, 0.3], target: [0, 0.22, 0], fov: 28 }, to: { pos: [0.05, 0.92, 0.22], target: [0, 0.22, 0], fov: 28 }, ease: 'linear' },
  rear: { name: '背面接口', from: { pos: [-0.35, 0.42, -0.75], target: [0, 0.14, 0], fov: 28 }, to: { pos: [-0.3, 0.38, -0.68], target: [0, 0.14, 0], fov: 28 } },
  endHero: { name: '收尾定格', from: { pos: [0.4, 0.42, 0.86], target: [0, 0.16, 0], fov: 27 }, to: { pos: [0.36, 0.4, 0.8], target: [0, 0.16, 0], fov: 27 }, ease: 'out' },
};

/** 画幅适配：zoom = 竖屏退远（产品约占画宽 3/4），lensShift = 纵向镜头位移（负值上移产品，让出底部字幕区） */
/** heroZoom = 低机位英雄镜头（开场，上方大标题）的退远倍数；lowShift = 产品偏下构图的纵向位移（NDC，正值下移） */
/** macroZoom = 特写镜头退远倍数：方屏/横屏时面板特写底部会被字幕压住（10-19 已知问题 1），退远并上移面板让出字幕区 */
export const ASPECT_FRAMING: Record<AspectId, { lensShift: number; zoom: number; heroZoom: number; lowShift: number; macroZoom: number; macroShift: number }> = {
  '9:16': { lensShift: -0.19, zoom: 1.22, heroZoom: 1.0, lowShift: 0.114, macroZoom: 1.0, macroShift: -0.095 },
  '3:4': { lensShift: -0.12, zoom: 1.1, heroZoom: 1.25, lowShift: 0.17, macroZoom: 1.1, macroShift: -0.1 },
  '1:1': { lensShift: -0.07, zoom: 1.0, heroZoom: 1.45, lowShift: 0.22, macroZoom: 1.22, macroShift: -0.16 },
  '16:9': { lensShift: -0.04, zoom: 1.0, heroZoom: 1.5, lowShift: 0.22, macroZoom: 1.3, macroShift: -0.16 },
};
/** 构图位置：high = 产品偏上（下方字幕），low = 产品偏下（上方大标题），center = 居中 */
export type FramePos = 'high' | 'low' | 'center';

const v = (a: Vec3) => new THREE.Vector3(...a);

/** 场景机位（与产品无关）：按场景库的机位比例 × 当前产品尺寸求解，超出房间自动拉近 */
export const SCENE_SHOTS: Record<string, ShotKey> = { sceneWide: 'wide', sceneMid: 'mid', sceneClose: 'close', sceneHero: 'hero', sceneEnd: 'end' };
export const SCENE_SHOT_NAMES: Record<string, string> = Object.fromEntries(Object.entries(SCENE_SHOTS).map(([k, v]) => [k, '场景 · ' + SHOT_NAMES[v]]));
export interface CamCtx { sceneId: string; dims: { w: number; d: number; h: number }; yaw?: number; dist?: number }

export function evalCamera(clip: Clip, u: number, aspectId: AspectId | null = null, ctx?: CamCtx) {
  // 写实版 photo cam：与 Blender Cycles 渲染同一相机定义（焦距/水平俯仰/镜头位移）
  if (clip.kind === 'photo' && clip.params.from) {
    const e = ease[(clip.params.ease as EaseName) || 'inOut'](u);
    const pc = lerpPhotoCam(clip.params.from as PhotoCam, clip.params.to as PhotoCam | undefined, e);
    return { pos: v(pc.pos), target: v(photoLookAt(pc)), fov: pc.focal, interior: 0, macro: false, photo: pc };
  }
  const shot = SCENE_SHOTS[clip.kind];
  if (shot && ctx) {
    const def = sceneDefById(ctx.sceneId === 'studio-dark-stage' ? 'studio-dark' : ctx.sceneId) || sceneDefById('studio-dark')!;
    const ps = def.photo?.shots[shot];
    if (ps) {   // 写实版：photo cam，按产品尺寸相对 refDims 缩放相机偏移（同一产品时与 Blender 完全一致）
      const e = ease[((clip.params.ease || ps.ease || 'inOut') as EaseName)](u);
      const pc = lerpPhotoCam(ps.from, ps.to, e);
      const R = def.photo!.refDims, kd = Math.max(ctx.dims.w, ctx.dims.d) / Math.max(R.w, R.d), kh = ctx.dims.h / R.h;
      const sc = (p: Vec3, t: Vec3): Vec3 => [t[0] * kd + (p[0] - t[0]) * kd, t[1] * kh + (p[1] - t[1]) * kd, t[2] * kd + (p[2] - t[2]) * kd];
      const tg: Vec3 = [pc.target[0] * kd, pc.target[1] * kh, pc.target[2] * kd];
      const pcs = { ...pc, pos: sc(pc.pos, pc.target), target: tg };
      return { pos: v(pcs.pos), target: v(photoLookAt(pcs)), fov: pcs.focal, interior: 0, macro: false, photo: pcs };
    }
    const S = def.cameras[shot];
    const e = ease[(clip.params.ease as EaseName) || S.ease || 'inOut'](u);
    const az = aspectId ? ASPECT_FRAMING[aspectId].zoom : 1;
    const c = sceneCamera(def, shot, e, ctx.dims, { yaw: (ctx.yaw || 0) + (clip.params.az || 0), dist: (ctx.dist || 1) * (clip.params.zoom || 1) * az });
    return { pos: new THREE.Vector3(...c.pos), target: new THREE.Vector3(...c.target), fov: c.fov, interior: 0, macro: false, clamped: c.clamped };
  }
  const P = CAMERA_PRESETS[clip.kind] || CAMERA_PRESETS.hero;
  const e = ease[(clip.params.ease as EaseName) || P.ease || 'inOut'](u);
  let pos: THREE.Vector3, target: THREE.Vector3, fov: number;
  if (P.orbit) {
    const az = THREE.MathUtils.degToRad((clip.params.azFrom ?? 20) + ((clip.params.azTo ?? 380) - (clip.params.azFrom ?? 20)) * ease[(clip.params.ease as EaseName) || 'inOut'](u));
    const tg = v(P.from.target), r = 0.95, h = 0.42;
    pos = new THREE.Vector3(tg.x + Math.sin(az) * r, h, tg.z + Math.cos(az) * r); target = tg; fov = P.from.fov;
  } else {
    pos = v(P.from.pos).lerp(v(P.to.pos), e); target = v(P.from.target).lerp(v(P.to.target), e); fov = P.from.fov + (P.to.fov - P.from.fov) * e;
  }
  // 参数：方位角偏移（绕目标竖轴）、推拉倍数
  const off = pos.clone().sub(target);
  if (clip.params.az) off.applyAxisAngle(new THREE.Vector3(0, 1, 0), THREE.MathUtils.degToRad(clip.params.az));
  const az = !aspectId ? 1 : P.macro ? ASPECT_FRAMING[aspectId].macroZoom : P.fixedZoom ? ASPECT_FRAMING[aspectId].heroZoom : ASPECT_FRAMING[aspectId].zoom;
  off.multiplyScalar((clip.params.zoom || 1) * az);
  pos = target.clone().add(off);
  return { pos, target, fov, interior: P.interior ?? 0, macro: !!P.macro };
}

/** 应用到相机：短边取景一致 + 纵向镜头位移 */
export function applyCamera(camera: THREE.PerspectiveCamera, c: { pos: THREE.Vector3; target: THREE.Vector3; fov: number; macro?: boolean; photo?: PhotoCam }, aspect: number, aspectId: AspectId | null, frame: FramePos = 'high') {
  camera.position.copy(c.pos); camera.lookAt(c.target);
  if (c.photo) {
    camera.fov = photoVFov(c.photo.focal, aspect); camera.aspect = aspect; camera.updateProjectionMatrix();
    const [sx, sy] = photoShiftNdc(c.photo, aspect);
    camera.projectionMatrix.elements[8] = sx; camera.projectionMatrix.elements[9] = sy;
    camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert(); camera.updateMatrixWorld(true);
    return;
  }
  camera.fov = aspect < 1 ? THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(c.fov) / 2) / aspect)) : c.fov;
  camera.aspect = aspect;
  camera.updateProjectionMatrix();
  const F = aspectId ? ASPECT_FRAMING[aspectId] : null;
  // 特写镜头位移减半，避免面板顶部被裁；产品偏下（上方大标题）按画幅单独取值
  const shift = !F ? 0 : frame === 'low' ? F.lowShift : frame === 'center' ? 0 : c.macro ? F.macroShift : F.lensShift;
  camera.projectionMatrix.elements[9] = shift;
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
  camera.updateMatrixWorld(true);
}
