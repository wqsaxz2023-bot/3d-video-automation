// 摄影棚场景：程序化软箱环境（PMREM，供不锈钢/黑玻璃/机身漆面反射）、无缝渐变背景、主光阴影、轮廓光、扫光、随机位补光。
// “暗场商业棚”按 0.7kg Blender 广告 / 60 秒母版的布光复刻（blender/build_scene.py）：近黑世界、后方两条冷白竖条轮廓灯、
// 前左主光与前右补光软箱、细条扫光、缎面黑地 + 圆台 + 发光边环、AgX 色调映射 + 轻微辉光。场景切换不改变产品模型。
import * as THREE from 'three';
import { RectAreaLightUniformsLib } from 'three/addons/lights/RectAreaLightUniformsLib.js';
import type { FrameState } from '../shared/timeline';
import type { SceneParams } from '../shared/types';
import { buildRoom, DEFAULT_PROPS, type Room, type RoomId, type RoomProps } from './scenes';

export interface ScenePreset {
  id: string; name: string; status: 'ready' | 'dev'; bg: [string, string]; dark: boolean;
  tone: 'neutral' | 'agx' | 'aces'; exposure: number; env: number; bloom: number;
  key: number; rim: number; hemi: number; shadow: number; pedestal: boolean;
  world?: number; // 反射环境里的“世界光”颜色（只影响反射/环境光，可见背景仍按 bg）
  room?: RoomId;  // 家居场景（程序化房间几何，见 scenes.ts）
  xray?: { other: number; semi: number }; // X 光透视时外壳/内桶的不透明度
  keyColor?: number; keyPos?: [number, number, number]; hemiGround?: number; warmEnv?: boolean; // 剖面示意·暖白：与 Cycles 写实房间同色温/同方向
  version?: string;
}

export const SCENES: ScenePreset[] = [
  { id: 'studio-dark', name: '暗场商业棚（同 60 秒母版）', status: 'ready', bg: ['#050608', '#010101'], dark: true, tone: 'aces', exposure: 1.2, env: 1.0, bloom: 0.2, key: 0.5, rim: 2.0, hemi: 0.0, shadow: 0.6, pedestal: true, world: 0x050506 },
  { id: 'studio-dark-stage', name: '暗场 · 展示台亮起（收尾，同母版）', status: 'ready', bg: ['#07080a', '#010101'], dark: true, tone: 'aces', exposure: 1.2, env: 1.0, bloom: 0.22, key: 0.6, rim: 2.0, hemi: 0.0, shadow: 0.6, pedestal: true, world: 0x0c0d0f },
  { id: 'studio-white', name: '极简白色摄影棚', status: 'ready', bg: ['#efedea', '#d9d5ce'], dark: false, tone: 'neutral', exposure: 1.12, env: 0.95, bloom: 0, key: 2.4, rim: 0.9, hemi: 0.35, shadow: 0.22, pedestal: false },
  { id: 'room-a', name: 'A 现代洗衣区 / 卫生间干区', status: 'ready', bg: ['#efebe4', '#e2ddd5'], dark: false, tone: 'neutral', exposure: 1.0, env: 1.0, bloom: 0.04, key: 0, rim: 0, hemi: 0, shadow: 0, pedestal: false, room: 'A', xray: { other: 0.2, semi: 0.3 }, version: 'room-a@1' },
  { id: 'room-a-real', name: 'A 写实版 realistic-v1（Cycles）', status: 'ready', bg: ['#efebe4', '#e2ddd5'], dark: false, tone: 'neutral', exposure: 1.0, env: 1.0, bloom: 0.04, key: 0, rim: 0, hemi: 0, shadow: 0, pedestal: false, room: 'A2', xray: { other: 0.2, semi: 0.3 }, version: 'room-a@realistic-v1.0' },
  { id: 'room-a-real2', name: 'A 写实版 realistic-v2（Cycles）', status: 'ready', bg: ['#e9e4dc', '#d9d2c6'], dark: false, tone: 'neutral', exposure: 1.0, env: 1.0, bloom: 0.04, key: 0, rim: 0, hemi: 0, shadow: 0, pedestal: false, room: 'A3', xray: { other: 0.2, semi: 0.3 }, version: 'room-a@realistic-v2.0' },
  { id: 'room-b-real', name: 'B 写实版 realistic-v1（Cycles）', status: 'ready', bg: ['#eef3f6', '#e2ddd5'], dark: false, tone: 'neutral', exposure: 1.0, env: 1.0, bloom: 0.05, key: 0, rim: 0, hemi: 0, shadow: 0, pedestal: false, room: 'B2', xray: { other: 0.2, semi: 0.3 }, version: 'room-b@realistic-v1.0' },
  { id: 'room-c-real', name: 'C 写实版 realistic-v1（Cycles）', status: 'ready', bg: ['#efe6da', '#e2d6c6'], dark: false, tone: 'neutral', exposure: 1.0, env: 1.0, bloom: 0.04, key: 0, rim: 0, hemi: 0, shadow: 0, pedestal: false, room: 'C2', xray: { other: 0.2, semi: 0.3 }, version: 'room-c@realistic-v1.0' },
  { id: 'room-a-real3', name: 'A 写实版 realistic-v3（Cycles）', status: 'ready', bg: ['#e9e4dc', '#d9d2c6'], dark: false, tone: 'neutral', exposure: 1.0, env: 1.0, bloom: 0.04, key: 0, rim: 0, hemi: 0, shadow: 0, pedestal: false, room: 'A3', xray: { other: 0.2, semi: 0.3 }, version: 'room-a@realistic-v3.0' },
  { id: 'room-b-real2', name: 'B 写实版 realistic-v2（Cycles）', status: 'ready', bg: ['#eef3f6', '#e2ddd5'], dark: false, tone: 'neutral', exposure: 1.0, env: 1.0, bloom: 0.05, key: 0, rim: 0, hemi: 0, shadow: 0, pedestal: false, room: 'B3', xray: { other: 0.2, semi: 0.3 }, version: 'room-b@realistic-v2.0' },
  { id: 'room-c-real2', name: 'C 写实版 realistic-v2（Cycles）', status: 'ready', bg: ['#efe6da', '#e2d6c6'], dark: false, tone: 'neutral', exposure: 1.0, env: 1.0, bloom: 0.04, key: 0, rim: 0, hemi: 0, shadow: 0, pedestal: false, room: 'C2', xray: { other: 0.2, semi: 0.3 }, version: 'room-c@realistic-v2.0' },
  // 写实版功能镜头（面板特写 / 透视）的统一外观：不再用半写实房间，改为明确的“剖面示意”暖白背景；色温、亮度按 Cycles v2 房间实测校准（墙约 171/165/154、机身约 70/65/59）
  { id: 'cutaway-warm', name: '剖面示意 · 暖白（写实版功能镜头）', status: 'ready', bg: ['#bfb8ac', '#978f83'], dark: false, tone: 'neutral', exposure: 0.92, env: 0.75, bloom: 0, key: 2.1, rim: 0.0, hemi: 0.42, shadow: 0.25, pedestal: false, xray: { other: 0.18, semi: 0.3 }, version: 'cutaway-warm@1', keyColor: 0xffe9d2, keyPos: [-2.6, 1.9, 0.9], hemiGround: 0x8d8478, warmEnv: true },
  { id: 'room-b', name: 'B 公寓生活阳台', status: 'ready', bg: ['#eef3f6', '#e2ddd5'], dark: false, tone: 'neutral', exposure: 1.0, env: 1.0, bloom: 0.05, key: 0, rim: 0, hemi: 0, shadow: 0, pedestal: false, room: 'B', xray: { other: 0.2, semi: 0.3 }, version: 'room-b@1' },
  { id: 'room-c', name: 'C 温暖简约家居洗衣角', status: 'ready', bg: ['#efe6da', '#e2d6c6'], dark: false, tone: 'neutral', exposure: 1.0, env: 1.0, bloom: 0.04, key: 0, rim: 0, hemi: 0, shadow: 0, pedestal: false, room: 'C', xray: { other: 0.2, semi: 0.3 }, version: 'room-c@1' },
  ...([['studio-concrete', 'F 暖灰水泥棚', 'F', ['#d8d2ca', '#c4bdb3']], ['tabletop-wood', 'G 木质家居台面', 'G', ['#ece6dd', '#ddd3c6']], ['laundry-small', 'H 小户型独立洗衣间', 'H', ['#e7ebe6', '#d9ded8']],
     ['showroom-floor', 'I 落地家电展示区', 'I', ['#e6e3de', '#d2cfca']], ['outdoor-courtyard', 'J 户外庭院', 'J', ['#bcd5ec', '#e8eef2']], ['outdoor-lawn', 'K 公园草地', 'K', ['#b6d3ee', '#e9f0f4']], ['outdoor-track', 'L 封闭平整骑行展示场地', 'L', ['#c0d8ee', '#eaeff3']]] as const).map(([id, name, room, bg]) => ({
    id, name, status: 'ready' as const, bg: [bg[0], bg[1]] as [string, string], dark: false, tone: 'neutral' as const, exposure: 1.0, env: 1.0, bloom: 0.04, key: 0, rim: 0, hemi: 0, shadow: 0, pedestal: false, room: room as RoomId, xray: { other: 0.2, semi: 0.3 }, version: id + '@1',
  })),
  ...['学生宿舍', '出租屋', '婴童洗护区', '工厂车间', '产品实验室', '商品详情页背景'].map((name, i) => ({
    id: 'dev-' + i, name, status: 'dev' as const, bg: ['#ddd', '#ccc'] as [string, string], dark: false, tone: 'neutral' as const, exposure: 1.1, env: 1, bloom: 0, key: 2, rim: 1, hemi: 0.3, shadow: 0.2, pedestal: false,
  })),
];
export const sceneById = (id: string) => SCENES.find((s) => s.id === id && s.status === 'ready') || SCENES[0];

function gradientTexture(top: string, bottom: string) {
  const c = document.createElement('canvas'); c.width = 4; c.height = 512;
  const g = c.getContext('2d')!; const gr = g.createLinearGradient(0, 0, 0, 512);
  gr.addColorStop(0, top); gr.addColorStop(1, bottom); g.fillStyle = gr; g.fillRect(0, 0, 4, 512);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

/** 环境反射：白棚 = 灰房间 + 大软箱；暗场 = 黑房间 + 按 Blender 灯位放置的发光条/软箱（方向一致，距离放大 4.5 倍） */
function studioEnvironment(renderer: THREE.WebGLRenderer, s: ScenePreset) {
  const sc = new THREE.Scene();
  // 暗场：反射环境带一点“世界光”（母版 world 0.22），机身漆面才呈银灰；可见背景仍是纯黑渐变
  const room = new THREE.Mesh(new THREE.BoxGeometry(14, 10, 14), new THREE.MeshBasicMaterial({ color: s.world ?? (s.dark ? 0x020203 : s.warmEnv ? 0x8f877c : 0x8c8a86), side: THREE.BackSide }));
  room.position.y = 3.5; sc.add(room);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), new THREE.MeshBasicMaterial({ color: s.dark ? 0x010101 : 0x4a4846 }));
  floor.rotation.x = -Math.PI / 2; floor.position.y = -0.45; sc.add(floor);
  const panel = (w: number, h: number, p: [number, number, number], look: [number, number, number], k: number, tint = [1, 1, 1]) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(tint[0] * k, tint[1] * k, tint[2] * k), side: THREE.DoubleSide }));
    m.position.set(...p); m.lookAt(...look); sc.add(m);
  };
  if (s.dark) {
    const S = 4.5, T: [number, number, number] = [0, 0.2, 0];
    const at = (x: number, y: number, z: number): [number, number, number] => [x * S, 0.2 + (y - 0.2) * S, z * S];
    panel(0.12 * S, 1.8 * S, at(-0.85, 0.42, -0.75), T, 12.0, [0.88, 0.93, 1.0]);  // RIM_L
    panel(0.26 * S, 1.8 * S, at(0.85, 0.38, -0.7), T, 30.0, [0.88, 0.93, 1.0]);    // RIM_R（右缘亮边，参考图约 230）
    panel(0.7 * S, 1.1 * S, at(-0.9, 0.75, 0.9), T, 0.5, [1.0, 0.97, 0.93]);      // KEY（软箱，亮度远低于轮廓条）
    panel(0.5 * S, 0.8 * S, at(1.0, 0.45, 0.9), T, 0.6, [0.92, 0.95, 1.0]);       // FILL
    panel(0.1 * S, 1.6 * S, at(-0.5, 0.4, 0.95), T, 1.2);                           // 前方细条：漆面竖向高光（母版开场扫光的静态部分）
  } else {
    panel(5, 2.2, [0, 6.5, 0.5], [0, 0, 0], 7.5);
    panel(1.2, 4, [-5.5, 2.5, 2.5], [0, 0.5, 0], 5.0);
    panel(1.2, 4, [5.5, 2.0, -1.5], [0, 0.5, 0], 3.2);
    panel(4, 2.5, [0.5, 2.0, 6.5], [0, 0.5, 0], 1.8);
    panel(3, 0.8, [-2, 1.2, -6], [0, 0.5, 0], 4.0);
  }
  const pm = new THREE.PMREMGenerator(renderer);
  const tex = pm.fromScene(sc, 0.035).texture;
  pm.dispose();
  return tex;
}

let rectInit = false;

export class Studio {
  key = new THREE.DirectionalLight(0xfff6ec, 2.4);
  rimL = new THREE.DirectionalLight(0xe0edff, 0);
  rimR = new THREE.DirectionalLight(0xe0edff, 0.9);
  fill = new THREE.DirectionalLight(0xeef3ff, 0);
  hemi = new THREE.HemisphereLight(0xffffff, 0xd9d2c7, 0.35);
  sweep: THREE.RectAreaLight;
  camLight = new THREE.SpotLight(0xffffff, 0, 3, THREE.MathUtils.degToRad(28), 0.6, 1.2);
  floor: THREE.Mesh;
  contact: THREE.Mesh;
  stage = new THREE.Group();
  private envCache = new Map<string, THREE.Texture>();
  private bgCache = new Map<string, THREE.Texture>();
  current = '';
  paramsKey = '';
  preset: ScenePreset = SCENES[0];
  private rooms = new Map<RoomId, Room>();
  private roomEnv = new Map<RoomId, THREE.Texture>();
  /** 当前产品外形（米），用于道具安全区；由运行时设置 */
  productDims = { w: 0.32, d: 0.32, h: 0.34 };
  /** 因与产品安全区冲突而自动隐藏的道具（供界面提示/报告） */
  safetyHidden: string[] = [];
  private static MAX_ROOMS = 2; // 按需加载，最多同时保留 2 套房间（8GB 内存）

  constructor(private renderer: THREE.WebGLRenderer, private scene: THREE.Scene, turntable: THREE.Object3D) {
    if (!rectInit) { RectAreaLightUniformsLib.init(); rectInit = true; }
    const k = this.key;
    k.position.set(-0.9, 3.0, 1.5); k.castShadow = true;
    k.shadow.mapSize.set(2048, 2048);
    Object.assign(k.shadow.camera, { left: -0.7, right: 0.7, top: 0.9, bottom: -0.4, near: 0.5, far: 6 });
    k.shadow.bias = -0.0004; k.shadow.normalBias = 0.002; k.shadow.radius = 14; (k.shadow as any).blurSamples = 20;
    this.rimL.position.set(-0.85, 0.42, -0.75); this.rimR.position.set(1.6, 1.4, -1.8); this.fill.position.set(1.0, 0.45, 0.9);
    // 扫光：竖向细条面光源（只在漆面/玻璃上留下一道移动高光）
    this.sweep = new THREE.RectAreaLight(0xffffff, 0, 0.06, 1.2);
    scene.add(k, k.target, this.rimL, this.rimR, this.fill, this.hemi, this.sweep, this.camLight, this.camLight.target);
    this.floor = new THREE.Mesh(new THREE.CircleGeometry(2.2, 96), new THREE.ShadowMaterial({ color: 0x3a3226, opacity: 0.22 }));
    this.floor.rotation.x = -Math.PI / 2; this.floor.receiveShadow = true; scene.add(this.floor);
    // 暗场展示台：缎面黑地面 + 圆台（r 0.34m，高 3.5cm，台面 = 产品落地面 y=0）+ 冷白发光边环（Blender stage 参数）
    // 地面无镜面（Blender：Specular IOR Level 0），只接收阴影，不反射灯条
    const ground = new THREE.Mesh(new THREE.CircleGeometry(6, 96), new THREE.MeshLambertMaterial({ color: '#030304' }));
    ground.rotation.x = -Math.PI / 2; ground.position.y = -0.035; ground.receiveShadow = true;
    const ped = new THREE.Mesh(new THREE.CylinderGeometry(0.34, 0.34, 0.035, 160), new THREE.MeshPhysicalMaterial({ color: '#08090a', metalness: 0.3, roughness: 0.5, clearcoat: 0.3, clearcoatRoughness: 0.35, envMapIntensity: 0.18 }));
    ped.position.y = -0.0175; ped.receiveShadow = true;
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.336, 0.0018, 12, 256), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.85, 0.9, 1.0).multiplyScalar(2.2), toneMapped: true }));
    ring.rotation.x = Math.PI / 2; ring.position.y = -0.0008;
    this.stage.add(ground, ped, ring);
    this.stage.name = 'STAGE';
    scene.add(this.stage);
    // 柔和接触阴影（随转台转动）
    const c = document.createElement('canvas'); c.width = c.height = 256;
    const g = c.getContext('2d')!; const gr = g.createRadialGradient(128, 128, 20, 128, 128, 128);
    gr.addColorStop(0, 'rgba(0,0,0,0.85)'); gr.addColorStop(0.55, 'rgba(0,0,0,0.35)'); gr.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = gr; g.fillRect(0, 0, 256, 256);
    this.contact = new THREE.Mesh(new THREE.PlaneGeometry(0.46, 0.46), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(c), transparent: true, opacity: 0.55, depthWrite: false, toneMapped: false }));
    this.contact.rotation.x = -Math.PI / 2; this.contact.position.y = 0.0008; this.contact.renderOrder = -1;
    turntable.add(this.contact);
  }

  setScene(id: string, envTargets: THREE.Material[], params: SceneParams = {}) {
    const s = (this.preset = sceneById(id));
    const pk = s.id + JSON.stringify(params) + JSON.stringify(this.productDims);
    if (this.paramsKey === pk) return;
    this.paramsKey = pk;
    for (const [rid, r] of this.rooms) r.group.visible = rid === s.room;
    if (s.room) { this.applyRoom(s, envTargets, params); return; }
    this.scene.fog = null;
    this.current = s.id;
    if (!this.envCache.has(s.id)) this.envCache.set(s.id, studioEnvironment(this.renderer, s));
    if (!this.bgCache.has(s.id)) this.bgCache.set(s.id, gradientTexture(s.bg[0], s.bg[1]));
    const env = this.envCache.get(s.id)!;
    this.scene.environment = env;
    this.scene.background = this.bgCache.get(s.id)!;
    this.scene.environmentIntensity = s.env;
    // 暗场用 ACES Filmic：three 的 AgX 只有基础曲线（Blender 母版用的是 “AgX - Medium High Contrast”），对比度不够会把石墨灰洗成浅灰
    this.renderer.toneMapping = s.tone === 'agx' ? THREE.AgXToneMapping : s.tone === 'aces' ? THREE.ACESFilmicToneMapping : THREE.NeutralToneMapping;
    this.renderer.toneMappingExposure = s.exposure;
    this.key.intensity = s.key; this.hemi.intensity = s.hemi;
    this.setShadowBox(0.7);
    if (s.dark) {
      this.key.position.set(-0.9, 0.75, 0.9).multiplyScalar(3); this.key.color.set(0xfff4ea);
      this.rimL.intensity = s.rim; this.rimR.position.set(0.85, 0.38, -0.7); this.fill.intensity = 0.25;
      this.hemi.color.set(0xffffff); this.hemi.groundColor.set(0x111111);
    } else {
      this.key.position.set(...(s.keyPos || [-0.9, 3.0, 1.5])); this.key.color.set(s.keyColor ?? 0xfff6ec);
      this.rimL.intensity = 0; this.rimR.position.set(1.6, 1.4, -1.8); this.fill.intensity = 0;
      this.hemi.color.set(s.warmEnv ? 0xfff3e4 : 0xffffff); this.hemi.groundColor.set(s.hemiGround ?? 0xd9d2c7);
    }
    this.floor.visible = !s.pedestal;
    this.stage.visible = s.pedestal;
    (this.floor.material as THREE.ShadowMaterial).opacity = s.shadow;
    (this.contact.material as THREE.MeshBasicMaterial).opacity = s.dark ? 0.8 : 0.55;
    // three r180：未显式指定 envMap 时 envMapIntensity 被 scene.environmentIntensity 覆盖 → 不锈钢/面板/展示台显式指定
    const stageMats: THREE.Material[] = [];
    this.stage.traverse((o: any) => { if (o.isMesh && o.material.isMeshStandardMaterial) stageMats.push(o.material); });
    for (const m of [...envTargets, ...stageMats]) { (m as any).envMap = env; m.needsUpdate = true; }
  }

  private setShadowBox(half: number) {
    const c = this.key.shadow.camera;
    Object.assign(c, { left: -half, right: half, top: half * 1.3, bottom: -half * 0.6, near: 0.3, far: 8 });
    c.updateProjectionMatrix();
  }

  /** 家居场景：程序化房间 + 房间光（窗光/日光 + 天光）+ 房间自身拍摄的环境反射；道具开关与曝光来自场景参数 */
  private applyRoom(s: ScenePreset, envTargets: THREE.Material[], params: SceneParams) {
    const rid = s.room!;
    if (!this.rooms.has(rid)) {
      // LRU：超出上限时释放最久未用的房间（几何/材质/贴图/环境）
      while (this.rooms.size >= Studio.MAX_ROOMS) {
        const [oldId, old] = this.rooms.entries().next().value as [RoomId, Room];
        this.scene.remove(old.group);
        old.group.traverse((o: any) => { if (o.isMesh) { o.geometry.dispose(); for (const m of [].concat(o.material)) { for (const v of Object.values(m as any)) if ((v as any)?.isTexture) (v as any).dispose(); (m as any).dispose(); } } });
        this.roomEnv.get(oldId)?.dispose(); this.roomEnv.delete(oldId); this.rooms.delete(oldId);
      }
      const room = buildRoom(rid);
      this.scene.add(room.group);
      this.rooms.set(rid, room);
      const pm = new THREE.PMREMGenerator(this.renderer);
      this.roomEnv.set(rid, pm.fromScene(room.envScene, 0.02, 0.05, 30).texture);
      pm.dispose();
    }
    const room = this.rooms.get(rid)!;
    this.rooms.delete(rid); this.rooms.set(rid, room); // 标记为最近使用
    room.group.visible = true;
    const L = room.light;
    this.current = s.id;
    const env = this.roomEnv.get(rid)!;
    this.scene.environment = env;
    if (!this.bgCache.has(s.id)) this.bgCache.set(s.id, gradientTexture(s.bg[0], s.bg[1]));
    this.scene.background = this.bgCache.get(s.id)!;
    this.scene.environmentIntensity = s.env;
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    this.renderer.toneMappingExposure = L.exposure * (params.exposure ?? 1);
    this.key.position.copy(L.keyPos); this.key.color.set(L.keyColor); this.key.intensity = L.key;
    this.setShadowBox(L.shadowBox);
    this.hemi.color.set(L.hemiSky); this.hemi.groundColor.set(L.hemiGround); this.hemi.intensity = L.hemi;
    this.rimL.intensity = 0; this.fill.intensity = 0;
    this.rimR.position.set(0.85, 0.6, -0.9); this.rimR.color.set(0xf4f7ff);
    this.floor.visible = false; this.stage.visible = false;
    (this.contact.material as THREE.MeshBasicMaterial).opacity = 0.62;
    // 户外：天空色远景雾，形成空气透视纵深；室内不加
    this.scene.fog = L.sky && ['J', 'K', 'L'].includes(rid) ? new THREE.Fog(L.sky, 9, 32) : null;
    const P: RoomProps = { ...DEFAULT_PROPS };
    for (const k of Object.keys(P) as (keyof RoomProps)[]) if (typeof params[k] === 'boolean') P[k] = params[k] as boolean;
    // 道具安全区：产品占地四周 0.12m、高度 +0.35m（含开盖空间）内不允许道具；冲突的道具自动隐藏并记录
    const D = this.productDims, m = 0.12;
    const safe = new THREE.Box3(new THREE.Vector3(-D.w / 2 - m, -0.01, -D.d / 2 - m), new THREE.Vector3(D.w / 2 + m, D.h + 0.35, D.d / 2 + m));
    this.safetyHidden = [];
    for (const [k, objs] of Object.entries(room.props)) for (const o of objs) {
      const want = P[k as keyof RoomProps];
      // 逐网格检测（成组道具如一排树的整体包围盒会误盖住原点）
      let hit = false;
      if (want) { o.updateWorldMatrix(true, true); o.traverse((c) => { if (!hit && (c as THREE.Mesh).isMesh && new THREE.Box3().setFromObject(c).intersectsBox(safe)) hit = true; }); }
      o.visible = want && !hit;
      if (hit) this.safetyHidden.push(k);
    }
    for (const m of envTargets) { (m as any).envMap = env; m.needsUpdate = true; }
  }

  update(st: FrameState, camera: THREE.PerspectiveCamera, target: THREE.Vector3, interior: number) {
    const s = this.preset;
    const room = s.room ? this.rooms.get(s.room) : null;
    this.rimR.intensity = (room ? room.light.rim : s.dark ? s.rim * 0.9 : s.rim) * st.rim;
    if (s.dark) this.rimL.intensity = s.rim * st.rim;
    if (st.sweep) {
      // 细条灯从左前掠到右前（Blender SWEEP_OPEN：(-0.95,0.32,0.55) → (0.75,0.32,0.95)），朝向产品
      const u = st.sweep.pos;
      this.sweep.position.set(-0.95 + 1.7 * u, 0.32, 0.55 + 0.4 * u);
      this.sweep.lookAt(0, 0.2, 0);
      this.sweep.intensity = (s.dark ? 6 : 4) * st.sweep.strength; // three 的面光源同时有漫反射，强度需远低于 Blender（那里扫光只留镜面）
    } else this.sweep.intensity = 0;
    this.camLight.intensity = interior;
    this.camLight.position.copy(camera.position).add(new THREE.Vector3(0.05, 0.08, 0));
    this.camLight.target.position.copy(target);
  }
}
