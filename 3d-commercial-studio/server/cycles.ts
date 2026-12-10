// 写实版镜头（Blender Cycles）：场景库里带 photo 机位的场景 + 场景机位片段（sceneWide/Mid/Close/Hero/End）→ Cycles 渲染；
// 其余镜头（面板特写、透视功能镜头）仍走 Three.js。相机、时间、面板状态都由共享时间线逐帧求值，与编辑器预览同一份数据。
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawn, type ChildProcess } from 'node:child_process';
import type { Project, ProductDef } from '../src/shared/types';
import { evaluate } from '../src/shared/timeline';
import { sceneDefById } from '../src/shared/sceneLibrary';
import { SCENE_SHOTS, evalCamera } from '../src/engine/camera';
import { ROOT } from './paths';

export const BLENDER = process.env.BLENDER || '$HOME/Documents/Codex/2026-10-05/referenced-chatgpt-conversation-this-is-an/work/电商图片/Blender.app/Contents/MacOS/Blender';

/** 该镜头是否走 Cycles：取镜头中点的场景与机位 */
export function cyclesSceneFor(p: Project, product: ProductDef, startF: number, endF: number, fps: number) {
  const st = evaluate(p, product, (startF + endF) / 2 / fps);
  const def = sceneDefById(st.sceneId);
  if (!def?.photo || !st.camera || !SCENE_SHOTS[st.camera.clip.kind]) return null;
  return def;
}

/** Cycles 镜头缓存键附加项：Blender 脚本 + 写实配置 + 采样设置 */
export function cyclesFingerprint(configRel: string) {
  const h = crypto.createHash('sha1');
  const dir = path.join(ROOT, 'blender/realistic');
  for (const f of fs.readdirSync(dir).filter((f) => f.endsWith('.py')).sort()) h.update(f).update(fs.readFileSync(path.join(dir, f)));
  h.update(fs.readFileSync(path.join(ROOT, configRel)));
  return h.digest('hex').slice(0, 12);
}

export interface CyclesFrame { file: string; pos: number[]; target: number[]; level?: boolean; pitchMax?: number; focal: number; shiftX?: number; shiftY?: number; fstop?: number; focus?: number[]; lidDeg: number; yawDeg: number; panel?: { glow: string; level: number } }

/** 逐帧求相机与面板状态。glowFor(t, key) 返回该面板状态发光层 PNG 路径（由渲染页导出） */
export async function planCyclesFrames(p: Project, product: ProductDef, startF: number, n: number, bodyF: number, camId: string, fps: number, dims: { w: number; d: number; h: number }, glowFor: (t: number, key: string) => Promise<string | null>) {
  const frames: CyclesFrame[] = [];
  for (let k = 0; k < n; k++) {
    const t = (startF + k) / fps;
    const st = evaluate(p, product, t, k >= bodyF ? camId : undefined);   // 把手帧沿用本镜头机位
    const c = evalCamera(st.camera!.clip, st.camera!.u, p.aspect, { sceneId: st.sceneId, dims, yaw: st.sceneParams.camYaw, dist: st.sceneParams.camDist }) as any;
    if (!c.photo) throw new Error(`第 ${k} 帧不是 photo 机位，不能走 Cycles`);
    const pn = st.panel as any;
    let panel: CyclesFrame['panel'];
    if (pn?.on && (pn.level ?? 1) > 0) {
      const key = JSON.stringify({ ...pn, level: undefined });
      const glow = await glowFor(t, key);
      if (glow) panel = { glow, level: pn.level ?? 1 };
    }
    frames.push({ file: `f${String(k).padStart(5, '0')}.png`, ...c.photo, lidDeg: st.lidDeg, yawDeg: st.yawDeg, panel });
  }
  return frames;
}

/** 调 Blender 渲染整段（断点续渲：已存在的帧跳过）。onFrame 收到已完成帧数 */
export function runCycles(configRel: string, seqFile: string, outDir: string, size: { w: number; h: number }, samples: number, threshold: number, onFrame: (done: number) => void, log: (s: string) => void) {
  let proc: ChildProcess | null = null;
  const promise = new Promise<void>((resolve, reject) => {
    const args = ['-b', '--factory-startup', '--python', path.join(ROOT, 'blender/realistic/render.py'), '--', '--config', configRel, '--camseq', seqFile,
      '--samples', String(samples), '--res', `${size.w}x${size.h}`, '--override', JSON.stringify({ render: { adaptiveThreshold: threshold } }), '--outdir', outDir];
    proc = spawn(BLENDER, args, { cwd: ROOT });
    let done = 0, tail = '';
    proc.stdout!.on('data', (d) => {
      const s = String(d); tail = (tail + s).slice(-4000);
      for (const m of s.matchAll(/FRAME (\d+) ([\d.]+)s/g)) { done++; onFrame(done); }
      for (const m of s.matchAll(/(WARN[^\n]*)/g)) log(m[1]);
    });
    proc.stderr!.on('data', (d) => { tail = (tail + String(d)).slice(-4000); });
    proc.on('error', reject);
    proc.on('close', (code) => (code === 0 ? resolve() : reject(new Error(`Blender 退出码 ${code}：${tail.slice(-800)}`))));
  });
  return { promise, kill: () => { try { proc?.kill('SIGTERM'); } catch { /* ignore */ } } };
}
