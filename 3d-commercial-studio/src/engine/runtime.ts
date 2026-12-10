// 渲染运行时：把“时间轴求值结果”应用到三维场景并渲染。编辑器视口与无头逐帧导出共用同一份代码，保证预览 = 成片。
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { SMAAPass } from 'three/addons/postprocessing/SMAAPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import type { AspectId, Project } from '../shared/types';
import { evaluate, type FrameState } from '../shared/timeline';
import type { ProductEngine, ReviewMode } from './product';
import { FxSystem } from './fx';
import { Studio } from './studio';
import { applyCamera, evalCamera } from './camera';

export type Quality = 'fast' | 'standard' | 'high';
export interface ScreenLabel { id: string; text: string; x: number; y: number; opacity: number; side: 'left' | 'right'; behind: boolean }
export interface RenderOpts { camHold?: string; review: ReviewMode; freeCam: boolean; aspectId: AspectId | null }

export class StudioRuntime {
  readonly fx: FxSystem;
  readonly studio: Studio;
  private composer: EffectComposer;
  private gtao: GTAOPass;
  private smaa: SMAAPass;
  private bloom: UnrealBloomPass;
  quality: Quality = 'standard';
  last: FrameState | null = null;
  private target = new THREE.Vector3(0, 0.17, 0);

  constructor(readonly gl: THREE.WebGLRenderer, readonly scene: THREE.Scene, readonly camera: THREE.PerspectiveCamera, readonly engine: ProductEngine) {
    gl.outputColorSpace = THREE.SRGBColorSpace;
    gl.toneMapping = THREE.NeutralToneMapping;
    gl.shadowMap.enabled = true;
    gl.shadowMap.type = THREE.VSMShadowMap;
    scene.add(engine.turntable);
    this.fx = new FxSystem(engine);
    this.studio = new Studio(gl, scene, engine.turntable);
    this.studio.productDims = engine.dims;
    const size = gl.getDrawingBufferSize(new THREE.Vector2());
    const rt = new THREE.WebGLRenderTarget(size.x, size.y, { type: THREE.HalfFloatType, samples: 4 });
    this.composer = new EffectComposer(gl, rt);
    this.composer.addPass(new RenderPass(scene, camera));
    this.gtao = new GTAOPass(scene, camera, size.x, size.y);
    this.gtao.updateGtaoMaterial({ radius: 0.035, distanceExponent: 1.4, thickness: 1.0, scale: 1.0, samples: 16, distanceFallOff: 1, screenSpaceRadius: false });
    this.gtao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, rings: 2, samples: 16 });
    this.gtao.blendIntensity = 0.85;
    this.composer.addPass(this.gtao);
    // 辉光（对应 Blender 合成里的 Glare/Bloom）：只让高光与发光环轻微泛光
    this.bloom = new UnrealBloomPass(new THREE.Vector2(size.x, size.y), 0.22, 0.35, 0.92);
    this.composer.addPass(this.bloom);
    this.composer.addPass(new OutputPass());
    this.smaa = new SMAAPass();
    this.composer.addPass(this.smaa);
    this.setQuality('standard');
  }

  setQuality(q: Quality) {
    this.quality = q;
    this.gtao.enabled = q === 'high';
    this.smaa.enabled = q !== 'fast';
    for (const rt of [this.composer.renderTarget1, this.composer.renderTarget2]) {
      const n = q === 'fast' ? 0 : 4;
      if (rt.samples !== n) { rt.samples = n; rt.dispose(); } // 改采样数需重建帧缓冲
    }
  }

  setSize(w: number, h: number, dpr: number) {
    this.composer.setPixelRatio(dpr);
    this.composer.setSize(w, h);
  }

  private envTargets() {
    const m = this.engine.materials as any;
    const list: THREE.Material[] = [];
    const steel = this.engine.def.steelEnvIntensity || {};
    for (const [k, I] of Object.entries(steel)) if (m[k]) { m[k].envMapIntensity = I; list.push(m[k]); }
    const panel = this.engine.def.panel ? this.engine.parts.get(this.engine.def.panel.glassPart)?.userData.panelMat : null;
    if (panel) list.push(panel);
    return list;
  }

  /** 求值并应用时间 t 的画面状态；返回状态（供叠加层） */
  apply(project: Project, t: number, o: RenderOpts): FrameState {
    const eng = this.engine;
    const st = evaluate(project, eng.def, t, o.camHold);
    this.studio.setScene(st.sceneId, this.envTargets(), st.sceneParams);
    this.bloom.strength = this.studio.preset.bloom;
    this.bloom.enabled = this.studio.preset.bloom > 0 && this.quality !== 'fast';
    eng.turntable.visible = st.sceneParams.showProduct !== false; // 场景空景预览（适配产品尚未接入时）
    eng.turntable.rotation.y = THREE.MathUtils.degToRad(st.yawDeg);
    eng.lid?.set(st.lidDeg);
    eng.basket?.set(st.basketAngle);
    eng.panel?.set('lid', st.panel, 1);
    this.fx.apply(st, o.review, this.studio.preset.xray);
    let interior = 0;
    if (!o.freeCam && st.camera) {
      const c = evalCamera(st.camera.clip, st.camera.u, o.aspectId, { sceneId: st.sceneId, dims: eng.dims, yaw: st.sceneParams.camYaw, dist: st.sceneParams.camDist });
      const dom = this.gl.domElement;
      applyCamera(this.camera, c, dom.width / dom.height, o.aspectId, st.camera.clip.params.frame || 'high');
      this.target.copy(c.target);
      interior = c.interior;
    }
    this.studio.update(st, this.camera, this.target, interior);
    eng.turntable.updateMatrixWorld(true);
    this.last = st;
    return st;
  }

  render() { this.composer.render(); }

  /** 标注锚点 → 归一化屏幕坐标（0..1） */
  labels(st: FrameState): ScreenLabel[] {
    const eng = this.engine, out: ScreenLabel[] = [];
    const cy = eng.def.fx?.basketCenterY ?? 0;
    const v = new THREE.Vector3();
    for (const L of st.labels) {
      if (L.opacity <= 0.001) continue;
      if (L.part !== undefined && eng.parts.has(L.part)) {
        const m = eng.parts.get(L.part)!;
        m.geometry.boundingBox!.getCenter(v); m.localToWorld(v);
      } else if (L.point) eng.root.localToWorld(v.set(L.point[0], L.point[1] + cy, L.point[2]));
      else continue;
      const p = v.clone().project(this.camera);
      out.push({ id: L.id, text: L.text, x: p.x * 0.5 + 0.5, y: -p.y * 0.5 + 0.5, opacity: L.opacity, side: L.side, behind: p.z > 1 });
    }
    return out;
  }

  info() {
    return { calls: this.gl.info.render.calls, triangles: this.gl.info.render.triangles, geometries: this.gl.info.memory.geometries, textures: this.gl.info.memory.textures };
  }
}
