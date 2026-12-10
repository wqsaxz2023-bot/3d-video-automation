// 无头逐帧渲染页：服务器用 Playwright 打开 /render.html?job=…&w=…&h=…，逐帧调用 window.__plate.renderAt(t) 后截取画布。
// 与编辑器共用 Scene3D / StudioRuntime（同一份求值与渲染代码），不含任何 UI 与字幕（字幕由 Remotion 合成）。
import { createRoot } from 'react-dom/client';
import { Canvas } from '@react-three/fiber';
import type { ProductDef, Project } from '../shared/types';
import { Scene3D, type SceneHandle } from '../ui/Scene3D';
import type { Quality } from '../engine/runtime';

const Q = new URLSearchParams(location.search);
const W = +(Q.get('w') || 1080), H = +(Q.get('h') || 1920);
const quality = (Q.get('quality') || 'standard') as Quality;

declare global { interface Window { __plate: any } }
const plate: any = (window.__plate = { ready: false, error: null as string | null, logs: [] as string[] });
const log = (s: string) => { plate.logs.push(s); };
window.addEventListener('error', (e) => log('error: ' + e.message));

async function main() {
  const jobId = Q.get('job')!;
  const [boot, project] = await Promise.all([
    fetch('/api/bootstrap').then((r) => r.json()),
    // ?project=<id>：直接按工程渲染（单帧导出/前后对比工具用，与导出同一渲染页）
    fetch(Q.get('project') ? `/api/projects/${Q.get('project')}` : `/api/jobs/${jobId}/project`).then((r) => r.json()) as Promise<Project>,
  ]);
  const product: ProductDef = boot.products.find((p: ProductDef) => p.id === project.productId);
  await Promise.all([['LTH-Demi', '/fonts/LantingheiSC-Demibold.ttf'], ['LTH-Heavy', '/fonts/LantingheiSC-Heavy.ttf']].map(([n, u]) => new FontFace(n, `url(${u})`).load().then((f) => document.fonts.add(f)).catch(() => undefined)));
  const root = document.getElementById('root')!;
  root.style.cssText = `width:${W}px;height:${H}px;position:relative;overflow:hidden`;
  createRoot(root).render(
    <Canvas frameloop="never" dpr={1} gl={{ antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' }} camera={{ fov: 28, near: 0.01, far: 30 }} style={{ width: W, height: H }}>
      <Scene3D
        product={product}
        mode="render"
        getProject={() => project}
        getTime={() => 0}
        view={() => ({ review: 'normal', freeCam: false, aspectId: project.aspect, quality, hidden: [] })}
        onProgress={(p) => { plate.progress = p; }}
        onError={(e) => { plate.error = e.message; log('engine: ' + e.message); }}
        onReady={(h: SceneHandle, eng) => {
          plate.info = { stats: eng.stats, validation: eng.validation, dims: eng.dims };
          plate.renderAt = async (t: number, camHold?: string) => {
            const r = h.renderAt(t, camHold);
            const gl = h.runtime.gl.getContext();
            gl.finish();
            await new Promise((res) => requestAnimationFrame(() => requestAnimationFrame(res)));
            return { labels: r.labels.map((l) => ({ id: l.id, text: l.text, x: +l.x.toFixed(4), y: +l.y.toFixed(4), opacity: +l.opacity.toFixed(3), side: l.side, behind: l.behind })) };
          };
          // 写实版（Cycles）镜头：取当前帧面板发光层（与预览同一份 panel07 绘制），交给 Blender 作发光贴图
          plate.panelGlow = () => { const c = (eng as any).panel?.panels?.lid?.canvas as HTMLCanvasElement | undefined; return c ? c.toDataURL('image/png') : null; };
          plate.ready = true;
        }}
      />
    </Canvas>,
  );
}
main().catch((e) => { plate.error = String(e?.message || e); });
