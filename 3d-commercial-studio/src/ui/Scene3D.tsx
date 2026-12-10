// R3F 三维场景：编辑器视口与无头导出页共用。产品引擎与运行时是命令式 Three.js（沿用已审核的功能演示代码），
// R3F 负责画布生命周期、尺寸与交互（Drei OrbitControls / GizmoHelper）。
import { useEffect, useRef, useState } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import { GizmoHelper, GizmoViewport, OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import type { AspectId, ProductDef, Project } from '../shared/types';
import { loadProductEngine, type LoadProgress, type ProductEngine, type ReviewMode } from '../engine/product';
import { StudioRuntime, type Quality, type ScreenLabel } from '../engine/runtime';

const engines = new Map<string, Promise<ProductEngine>>();
export function getEngine(def: ProductDef, onProgress?: (p: LoadProgress) => void) {
  if (!engines.has(def.id)) {
    const p = loadProductEngine(def, onProgress);
    p.catch(() => engines.delete(def.id));
    engines.set(def.id, p);
  }
  return engines.get(def.id)!;
}

export interface SceneHandle {
  runtime: StudioRuntime;
  renderAt: (t: number, camHold?: string) => { labels: ScreenLabel[]; state: ReturnType<StudioRuntime['apply']> };
}

export interface Scene3DProps {
  product: ProductDef;
  mode: 'editor' | 'render';
  getProject: () => Project | null;
  getTime: () => number;
  view: () => { review: ReviewMode; freeCam: boolean; aspectId: AspectId | null; quality: Quality; hidden: number[] };
  onTick?: (dt: number) => void;
  onFrame?: (labels: ScreenLabel[]) => void;
  onProgress?: (p: LoadProgress) => void;
  onReady?: (h: SceneHandle, eng: ProductEngine) => void;
  onError?: (e: Error) => void;
}

export function Scene3D(props: Scene3DProps) {
  const { gl, scene, camera, size, viewport } = useThree();
  const [rt, setRt] = useState<StudioRuntime | null>(null);
  const propsRef = useRef(props); propsRef.current = props;
  const controls = useRef<any>(null);
  const freeCam = props.mode === 'editor' && props.view().freeCam;

  useEffect(() => {
    let alive = true;
    getEngine(props.product, (p) => propsRef.current.onProgress?.(p)).then((eng) => {
      if (!alive) return;
      const runtime = new StudioRuntime(gl, scene, camera as THREE.PerspectiveCamera, eng);
      runtime.setSize(size.width, size.height, viewport.dpr);
      setRt(runtime);
      const handle: SceneHandle = {
        runtime,
        renderAt: (t: number, camHold?: string) => {
          const P = propsRef.current, p = P.getProject()!, v = P.view();
          eng.hidden = new Set(v.hidden);
          runtime.setQuality(v.quality);
          const state = runtime.apply(p, t, { review: v.review, freeCam: false, aspectId: v.aspectId, camHold });
          runtime.render();
          return { labels: runtime.labels(state), state };
        },
      };
      propsRef.current.onReady?.(handle, eng);
    }).catch((e) => propsRef.current.onError?.(e));
    return () => {
      alive = false;
      // 引擎对象跨工程复用：只从场景移除，不销毁几何
      getEngine(props.product).then((eng) => scene.remove(eng.turntable)).catch(() => undefined);
    };
  }, [props.product.id]);

  useEffect(() => { rt?.setSize(size.width, size.height, viewport.dpr); }, [rt, size.width, size.height, viewport.dpr]);

  // 编辑器：每帧求值并渲染（priority 1 接管 R3F 默认渲染）。导出模式由 renderAt 手动驱动。
  useFrame((_, dt) => {
    if (!rt || props.mode !== 'editor') return;
    const P = propsRef.current;
    P.onTick?.(dt);
    const p = P.getProject(); if (!p) return;
    const v = P.view();
    rt.engine.hidden = new Set(v.hidden);
    if (rt.quality !== v.quality) rt.setQuality(v.quality);
    const st = rt.apply(p, P.getTime(), { review: v.review, freeCam: v.freeCam, aspectId: v.aspectId });
    if (v.freeCam) controls.current?.update();
    rt.render();
    P.onFrame?.(rt.labels(st));
  }, 1);

  // 进入自由视角时，从当前镜头位置开始
  useEffect(() => {
    if (freeCam && controls.current && rt?.last?.camera) controls.current.target.set(0, 0.2, 0);
  }, [freeCam, rt]);

  if (props.mode !== 'editor') return null;
  return (
    <>
      {freeCam && <OrbitControls ref={controls} makeDefault enableDamping target={[0, 0.2, 0]} minDistance={0.15} maxDistance={4} />}
      {freeCam && (
        <GizmoHelper alignment="top-right" margin={[64, 64]} renderPriority={2}>
          <GizmoViewport axisColors={['#ff5a4e', '#5ad15a', '#4e8cff']} labelColor="#fff" />
        </GizmoHelper>
      )}
    </>
  );
}
