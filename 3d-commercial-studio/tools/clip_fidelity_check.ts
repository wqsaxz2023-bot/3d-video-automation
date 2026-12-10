// 片段预览忠实度检查：enqueue --clip（三维轨道只平移不裁剪）的子工程逐帧状态应与完整时间线同一时刻一致；同时列出 30 秒的分段/转场。用法：npx tsx tools/clip_fidelity_check.ts（需服务器在 5273）
import type { PlatformPreset, ProductDef } from '../src/shared/types';
import { generateProject, templateById } from '../src/shared/templates';
import { evaluate } from '../src/shared/timeline';
import { evalCamera } from '../src/engine/camera';
import { planSegments } from '../server/plates';
const boot = await (await fetch('http://127.0.0.1:5273/api/bootstrap')).json() as { products: ProductDef[]; platforms: PlatformPreset[] };
const product = boot.products.find((p) => p.id === '07kg-xihong')!;
const gen = () => generateProject({ template: templateById('scene-ad')!, product, platform: boot.platforms.find((p) => p.id === 'douyin')!, duration: 30, aspect: '9:16', sceneId: 'room-a-real3' }).project;
const full = gen(); const dims = { w: 0.319, d: 0.319, h: 0.3387 };
for (const s of planSegments(full, product, 30, { w: 1080, h: 1920 }, 'high')) console.log(`seg ${s.index + 1} ${s.renderer} ${(s.startF / 30).toFixed(1)}–${(s.endF / 30).toFixed(1)} handle ${s.handleF} in:${s.transitionIn}`);
for (const [a, b] of [[9, 11], [21, 23]]) {
  const sub = structuredClone(full); const faithful = new Set(['camera', 'product', 'fx', 'scene', 'light']);
  for (const tr of sub.tracks) tr.clips = tr.clips.filter((c) => c.end > a && c.start < b).map((c) => faithful.has(tr.type) ? { ...c, start: c.start - a, end: c.end - a } : { ...c, start: +(Math.max(a, c.start) - a).toFixed(3), end: +(Math.min(b, c.end) - a).toFixed(3) });
  sub.duration = b - a;
  const segS = planSegments(sub, product, 30, { w: 1080, h: 1920 }, 'high'), segF = planSegments(full, product, 30, { w: 1080, h: 1920 }, 'high');
  let maxd = 0, mism = 0, n = 0;
  for (const s of segS) for (let k = 0; k < s.endF - s.startF + s.handleF; k++) {
    const fS = s.startF + k, fF = fS + a * 30, hold = k >= s.endF - s.startF ? s.id : undefined;
    const fseg = segF.find((x) => x.id === s.id)!; const kF = fF - fseg.startF; const holdF = kF >= fseg.endF - fseg.startF ? fseg.id : undefined;
    const A = evaluate(sub, product, fS / 30, hold), B = evaluate(full, product, fF / 30, holdF);
    const ca: any = evalCamera(A.camera!.clip, A.camera!.u, '9:16', { sceneId: A.sceneId, dims }), cb: any = evalCamera(B.camera!.clip, B.camera!.u, '9:16', { sceneId: B.sceneId, dims });
    const d = Math.max(...[...ca.pos.toArray(), ...ca.target.toArray()].map((v: number, i: number) => Math.abs(v - [...cb.pos.toArray(), ...cb.target.toArray()][i])));
    maxd = Math.max(maxd, d, Math.abs(A.xray.mix - B.xray.mix), Math.abs(A.air.opacity - B.air.opacity), Math.abs(A.panel.level - B.panel.level));
    if (A.sceneId !== B.sceneId || A.camera!.clip.kind !== B.camera!.clip.kind || A.panel.digits !== B.panel.digits) mism++;
    n++;
  }
  console.log(`clip ${a}-${b}: ${n} 帧（含把手）对照完整时间线，相机/X光/气流/面板最大差 ${maxd.toExponential(2)}，类别不一致 ${mism} 帧；子工程分段 ${segS.map((s) => `${s.renderer}:${s.startF}-${s.endF}+${s.handleF}/${s.transitionIn}`).join(' ')}`);
}
