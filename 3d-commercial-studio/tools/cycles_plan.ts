// 写实版镜头规划检查（不渲染）：列出每个镜头走 Three.js 还是 Cycles、帧数、首末帧相机
// 用法：npx tsx tools/cycles_plan.ts --template scene-ad --scene room-a-real --duration 30 --aspect 9:16
import type { AspectId, PlatformPreset, ProductDef } from '../src/shared/types';
import { generateProject, templateById } from '../src/shared/templates';
import { planSegments } from '../server/plates';
import { evaluate } from '../src/shared/timeline';
import { evalCamera } from '../src/engine/camera';
const arg = (k: string, d: string) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; };
const boot = await (await fetch('http://127.0.0.1:5273/api/bootstrap')).json() as { products: ProductDef[]; platforms: PlatformPreset[] };
const product = boot.products.find((p) => p.id === '07kg-xihong')!;
const { project } = generateProject({ template: templateById(arg('template', 'scene-ad'))!, product, platform: boot.platforms.find((p) => p.id === 'douyin')!, duration: +arg('duration', '30'), aspect: arg('aspect', '9:16') as AspectId, sceneId: arg('scene', 'room-a-real') });
const fps = 30, segs = planSegments(project, product, fps, { w: 1080, h: 1920 }, 'high');
const dims = { w: 0.319, d: 0.319, h: 0.3387 };
let cyc = 0;
for (const s of segs) {
  const n = s.endF - s.startF + s.handleF;
  const cams = [s.startF, s.startF + n - 1].map((f) => { const st = evaluate(project, product, f / fps, f >= s.endF ? s.id : undefined); const c: any = evalCamera(st.camera!.clip, st.camera!.u, project.aspect, { sceneId: st.sceneId, dims }); return `${st.camera!.clip.kind}${c.photo ? ` f${c.photo.focal.toFixed(0)} pos(${c.photo.pos.map((v: number) => v.toFixed(2)).join(',')})` : ''}`; });
  if (s.renderer === 'cycles') cyc += n;
  console.log(`${s.index + 1}. ${s.renderer?.padEnd(6)} ${(s.startF / fps).toFixed(2)}–${(s.endF / fps).toFixed(2)}s  ${n} 帧  ${cams.join(' → ')}`);
}
console.log(`Cycles 帧合计 ${cyc}`);
