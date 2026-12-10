// 30 秒家居洗护短片 v1 时间轴（与 output/30秒家居洗护短片/分镜_v1.md 一致）。
// 所有状态都由时间 t（秒）求值，逐帧渲染可从任意帧开始，结果确定。
export type V3 = [number, number, number];
export interface CamKey { t: number; pos: V3; target: V3; fov: number; focus?: number; aperture?: number }
export type ClothMode =
  | { kind: 'hidden' }
  | { kind: 'display'; layout: 'before' | 'after' }          // 台面平铺（原网格静止形态，刚体摆放）
  | { kind: 'clip'; clip: ClipId; tc: number }                // 已烘焙缓存，tc = 缓存内时间（秒）
  | { kind: 'rigid'; clip: ClipId; frame: number; turn: number }; // 某帧形态随内桶刚体转动（烘干慢转）
// pilot = scene_pilot_cloth.blend 第 1–300 帧（落桶 → 合盖 → 进水 → ±40rpm 观感正反转，同一次解算）
// wash250 = scene_wash250.blend（从 pilot 第 140 帧接续；“250”是缓存名 / 动画关键帧观感值，不是实测转速）——v1 只用于 S5 对比
export type ClipId = 'pilot' | 'wash250' | 'drop';

export interface Shot {
  id: string; t0: number; t1: number; name: string;
  cams: CamKey[];
  lid: (t: number) => number;            // 上盖角度（度）
  basket: (t: number) => number;         // 内桶转角（弧度）
  cloth: (t: number) => ClothMode;
  xray: (t: number) => number;           // 合盖 X 光透视 0..1：外壳只留轮廓光边，盖内结构/铰链隐藏，内桶与衣物照常
  water: (t: number) => number;          // 水体 0..1
  sweep?: (t: number) => number;         // 窗口面光源 z 位置（光影扫过机身），缺省 0.25
  dip?: number;                          // 与前一镜头之间“淡出到暗再淡入”的半时长（秒），缺省硬切。不用叠化：同一台机器两个机位叠在一起会像两台
  // 路径追踪静帧镜头：显示 library 下的静帧图片，用 CSS 做 2D 缓推/缓拉（scale 倍率，x/y 为画面宽高的百分比平移）；此时不渲染 WebGL
  still?: { src: string; from: [number, number, number]; to: [number, number, number] };
  // timelapse：同一镜头内光线从早晨插值到午后（表现时间流逝），见 main.ts
  light: 'morning' | 'afternoon' | 'timelapse';
  dof?: boolean;
  fill?: number;                         // 镜头侧补光强度（缺省 0.05）；v9 开盖/合盖镜头加大，减小与静帧切镜时的机身明暗跳变
}

export const FPS_CACHE = 30;
// ?sample=drop：只渲染投放小样（重新解算的 drop 缓存），不含字卡
export const SAMPLE = typeof location !== 'undefined' ? new URLSearchParams(location.search).get('sample') : null;
export const DURATION = SAMPLE === 'drop' ? 4.5 : 30;

const ss = (x: number) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const ramp = (t: number, a: number, b: number) => ss((t - a) / (b - a));
const C = (v: number) => () => v;

// 缓存内桶转角（export_clothes.py 从 BASKET_AXIS 逐帧读出），运行时注入
export const clipAngle: Record<ClipId, number[]> = { pilot: [], wash250: [], drop: [] };
export function angleAt(clip: ClipId, tc: number) {
  const a = clipAngle[clip]; if (!a.length) return 0;
  const f = Math.min(a.length - 1, Math.max(0, tc * FPS_CACHE)), i = Math.floor(f), k = f - i;
  return a[i] + (a[Math.min(a.length - 1, i + 1)] - a[i]) * k;
}

// S5 洗涤：默认 pilot 缓存 5.70–9.70 s（原速，不重定时；±40rpm 观感，正转→停→反转…）。对比版 ?wash=w250：wash250 缓存同步慢放 0.4 倍
const Q = typeof location !== 'undefined' ? new URLSearchParams(location.search) : new URLSearchParams();
export const WASH_VARIANT = Q.get('wash') === 'w250' ? 'w250' : 'pilot';
const WASH_T0 = 15.0;
export const washClip = (t: number): { clip: ClipId; tc: number } => (WASH_VARIANT === 'w250' ? { clip: 'wash250', tc: 0.9 + 0.4 * (t - WASH_T0) } : { clip: 'pilot', tc: 5.70 + (t - WASH_T0) });
// S3b 入桶：pilot 缓存 1.30 s 起（衣物已落定，只有轻微余动）。0.17–0.77 s 的落入过程与真实桶口零件（60/61/77）距离 <2.5mm，
// 旧试验片的隐形漏斗碰撞体与 OBJ 桶口内缘（约 r=0.078m）不一致，有穿插风险，不上画面（adweb/tools/rim_check.mjs）
const IN_C0 = 1.30;   // v2：只展示已放好、基本静止的衣物（硬切后不出现下坠动作）
const SETTLED = 4.6;                     // 合盖后静止形态（pilot 4.6 s，进水前）

// v6（2026-11-03）：混合方案——开场、产品英雄、片尾为路径追踪静帧（library/stills/30s_v6，固定版本 fz-20261103b 渲染）+ CSS 2D 运镜；
// 功能镜头（开盖、桶内、合盖、面板、细节、烘干）为实时渲染，场景加入同一套挂起内裤，外观向静帧对齐
const STILLS = '/library/stills/30s_v8/';   // v8：机位抬高、盖面更黑的新静帧（v6 静帧保留在 30s_v6）
const FULL_SHOTS: Shot[] = [
  {
    id: 'S1', t0: 0, t1: 3.5, name: '洗护角·挂衣（静帧）', light: 'morning',
    cams: [{ t: 0, pos: [0.3, 0.8, 1.1], target: [-0.1, 0.3, -0.08], fov: 42 }],
    still: { src: STILLS + 'est7_1080x1920_200spp.png', from: [1.0, 0, 0], to: [1.06, -1.0, -1.2] },
    lid: C(0), basket: C(0), cloth: () => ({ kind: 'hidden' }), xray: C(0), water: C(0),
  },
  {
    id: 'S2', t0: 3.5, t1: 7.0, name: '产品英雄（静帧）', light: 'morning',
    cams: [{ t: 0, pos: [0.3, 0.8, 1.1], target: [-0.1, 0.3, -0.08], fov: 42 }],
    still: { src: STILLS + 'hero7_1080x1920_200spp.png', from: [1.07, 1.2, 0.6], to: [1.01, 0, 0] },
    lid: C(0), basket: C(0), cloth: () => ({ kind: 'hidden' }), xray: C(0), water: C(0),
  },
  {
    id: 'S3a', t0: 7.0, t1: 8.6, name: '开盖', light: 'morning', fill: 0.5,
    cams: [
      // 右前侧看上盖绕后铰链打开到约 95°（机位抬高，盖面保持深色）
      { t: 7.0, pos: [0.30, 0.80, 1.12], target: [-0.10, 0.31, -0.08], fov: 42 },
      { t: 8.6, pos: [0.62, 0.55, 0.62], target: [0, 0.27, 0], fov: 44 },
    ],
    lid: (t) => 95 * ramp(t, 7.2, 8.4), basket: C(0), cloth: () => ({ kind: 'hidden' }), xray: C(0), water: C(0),
  },
  {
    id: 'S3b', t0: 8.6, t1: 11.2, name: '入桶', light: 'morning',
    cams: [
      // 硬切：右后侧高位俯看桶内，同一批内裤与袜子已放好（固定一帧），镜头缓推；内桶静止（开盖即停）
      { t: 8.6, pos: [0.19, 0.60, -0.04], target: [0, 0.14, 0.0], fov: 38 },
      { t: 11.2, pos: [0.15, 0.55, -0.01], target: [0, 0.14, 0.0], fov: 38 },
    ],
    lid: C(95), basket: C(0), cloth: () => ({ kind: 'clip', clip: 'pilot', tc: IN_C0 }), xray: C(0), water: C(0),
  },
  {
    id: 'S4a', t0: 11.2, t1: 12.3, name: '合盖', light: 'morning', fill: 0.5,
    cams: [
      { t: 11.2, pos: [0.62, 0.55, 0.62], target: [0, 0.27, 0], fov: 44 },
      { t: 12.3, pos: [0.60, 0.56, 0.60], target: [0, 0.27, 0], fov: 44 },
    ],
    lid: (t) => 95 * (1 - ramp(t, 11.3, 12.2)), basket: C(0), cloth: () => ({ kind: 'clip', clip: 'pilot', tc: SETTLED }), xray: C(0), water: C(0),
  },
  {
    id: 'S4b', t0: 12.3, t1: 15.0, name: '选程序', light: 'morning',
    cams: [
      { t: 12.3, pos: [0.04, 0.84, 0.36], target: [0, 0.31, 0.0], fov: 42 },
      { t: 15.0, pos: [0.02, 0.80, 0.33], target: [0, 0.31, 0.0], fov: 42 },
    ],
    lid: C(0), basket: C(0), cloth: () => ({ kind: 'clip', clip: 'pilot', tc: SETTLED }), xray: C(0), water: C(0),
  },
  {
    id: 'S5a', t0: 15.0, t1: 17.0, name: '运行·已选程序特写', light: 'morning', dof: true,
    cams: [
      { t: 15.0, pos: [0.075, 0.43, 0.055], target: [0.047, 0.336, -0.042], fov: 30, focus: 0.14, aperture: 0.016 },
      { t: 17.0, pos: [0.055, 0.425, 0.06], target: [0.045, 0.336, -0.042], fov: 30, focus: 0.14, aperture: 0.016 },
    ],
    lid: C(0), basket: C(0), cloth: () => ({ kind: 'hidden' }), xray: C(0), water: C(0),
  },
  {
    id: 'S5t', t0: 17.0, t1: 19.5, name: '时间流逝（机器运行中）', light: 'timelapse', dof: true,
    cams: [
      // v9：固定的洗护角中景，机器合盖运行（面板亮着），窗光从早晨过渡到午后——机器在洗，时间留给自己
      { t: 17.0, pos: [0.62, 0.62, 1.55], target: [-0.16, 0.30, -0.08], fov: 44, focus: 1.6, aperture: 0.003 },
      { t: 19.5, pos: [0.60, 0.62, 1.50], target: [-0.16, 0.30, -0.08], fov: 44, focus: 1.55, aperture: 0.003 },
    ],
    lid: C(0), basket: C(0), cloth: () => ({ kind: 'hidden' }), xray: C(0), water: C(0),
  },
  {
    id: 'S6a', t0: 19.5, t1: 21.3, name: '烘干·面板', light: 'afternoon',
    cams: [
      { t: 19.5, pos: [-0.34, 0.68, 0.44], target: [0, 0.31, 0.0], fov: 40 },
      { t: 21.3, pos: [-0.31, 0.66, 0.41], target: [0, 0.31, 0.0], fov: 40 },
    ],
    lid: C(0), basket: C(0), cloth: () => ({ kind: 'hidden' }), xray: C(0), water: C(0),
  },
  {
    id: 'S6b', t0: 21.3, t1: 23.5, name: '烘干·家居层次', light: 'afternoon', dof: true,
    cams: [
      // 左侧，前景毛巾虚化，中景合盖机器与墙上挂衣，午后暖光
      { t: 21.0, pos: [-0.72, 0.73, 1.42], target: [-0.05, 0.30, -0.10], fov: 44, focus: 1.6, aperture: 0.003 },
      { t: 23.5, pos: [-0.53, 0.83, 1.51], target: [-0.05, 0.30, -0.10], fov: 44, focus: 1.7, aperture: 0.003 },
    ],
    lid: C(0), basket: C(0), cloth: () => ({ kind: 'hidden' }), xray: C(0), water: C(0),
  },
  {
    id: 'S7', t0: 23.5, t1: 30, name: '生活收尾（静帧）', light: 'afternoon', dip: 0.25,
    cams: [{ t: 0, pos: [0.3, 0.8, 1.1], target: [-0.1, 0.3, -0.08], fov: 42 }],
    still: { src: STILLS + 'end7_1080x1920_200spp.png', from: [1.09, 0.8, 1.2], to: [1.0, 0, 0] },
    lid: C(0), basket: C(0), cloth: () => ({ kind: 'hidden' }), xray: C(0), water: C(0),
  },
];

// 投放小样：右前高位看开盖桶口，四件衣物从画面上方依次落入（drop 缓存 0–2.4 s，内桶静止 = 开盖即停）；再切俯拍看落定后的形态
const DROP_SHOTS: Shot[] = [
  {
    id: 'D1', t0: 0, t1: 3.0, name: '投放', light: 'morning',
    cams: [
      { t: 0, pos: [0.40, 0.66, 0.58], target: [0, 0.30, 0], fov: 42 },
      { t: 3.0, pos: [0.36, 0.62, 0.54], target: [0, 0.27, 0], fov: 42 },
    ],
    lid: C(95), basket: C(0), cloth: (t) => ({ kind: 'clip', clip: 'drop', tc: Math.min(2.36, t) }), xray: C(0), water: C(0),
  },
  {
    id: 'D2', t0: 3.0, t1: 4.5, name: '落定', light: 'morning',
    cams: [
      { t: 3.0, pos: [0.19, 0.60, -0.04], target: [0, 0.14, 0.0], fov: 38 },
      { t: 4.5, pos: [0.16, 0.56, -0.02], target: [0, 0.14, 0.0], fov: 38 },
    ],
    lid: C(95), basket: C(0), cloth: () => ({ kind: 'clip', clip: 'drop', tc: 2.36 }), xray: C(0), water: C(0),
  },
];
export const SHOTS: Shot[] = SAMPLE === 'drop' ? DROP_SHOTS : FULL_SHOTS;

export interface Caption { id: string; t0: number; t1: number; main: string; sub?: string; theme: 'dark' | 'light'; y: number }
// v9 主题：小件衣服分开洗，时间留给自己（用户 2026-11-03）
const FULL_CAPTIONS: Caption[] = [
  { id: 'c1', t0: 0.5, t1: 3.4, main: '小件衣服 分开洗', theme: 'dark', y: 0.10 },
  { id: 'c2', t0: 3.9, t1: 6.9, main: '0.7kg 小型洗衣机', theme: 'dark', y: 0.31 },
  { id: 'c3', t0: 8.9, t1: 11.1, main: '内裤袜子 单独洗', theme: 'light', y: 0.09 },
  { id: 'c4', t0: 12.6, t1: 14.95, main: '95℃ 高温洗', theme: 'dark', y: 0.12 },
  { id: 'c5', t0: 15.2, t1: 16.95, main: '6 种程序 按需选', theme: 'light', y: 0.09 },
  { id: 'c6', t0: 19.8, t1: 23.3, main: '洗完直接烘', theme: 'dark', y: 0.12 },
  { id: 'c7', t0: 25.8, t1: 30.2, main: '小件衣服分开洗<br>时间留给自己', sub: '0.7kg 小型洗衣机 · 洗烘一体', theme: 'dark', y: 0.13 },
];

// 面板：电源 → 程序键依次切换（数码管显示用户 2026-11-02 给定的程序时长）→ 启动；烘干 2:30
export const CAPTIONS: Caption[] = SAMPLE === 'drop' ? [] : FULL_CAPTIONS;

export const PANEL_TRACK = {
  // v9：S4b 已选好“除菌洗”（1:06），14.3 s 按启动；S5t 运行中面板亮着；S6a 19.9 s 按中间“烘干”显示 2:30；收尾前关机
  steps: [
    { t: 12.25, on: true, active: 'heat95', digits: '1:06' },
    { t: 20.05, active: 'dry', digits: '2:30' },
    { t: 24.0, on: false },
  ],
  taps: [{ t: 14.3, key: 'playPause' }, { t: 19.9, key: 'dry' }],
};

export const shotAt = (t: number) => SHOTS.find((s) => t >= s.t0 && t < s.t1) || SHOTS[SHOTS.length - 1];

export function camAt(s: Shot, t: number) {
  const K = s.cams;
  if (t <= K[0].t) return K[0];
  for (let i = 0; i < K.length - 1; i++) {
    const a = K[i], b = K[i + 1];
    if (t <= b.t) {
      // 段内以匀速为主、首尾略缓（0.75 线性 + 0.25 smoothstep），避免机位停顿感
      const u = (t - a.t) / (b.t - a.t);
      const w = 0.75 * u + 0.25 * ss(u);
      const L = (x: number, y: number) => x + (y - x) * w;
      const LV = (x: V3, y: V3): V3 => [L(x[0], y[0]), L(x[1], y[1]), L(x[2], y[2])];
      return { t, pos: LV(a.pos, b.pos), target: LV(a.target, b.target), fov: L(a.fov, b.fov), focus: a.focus !== undefined && b.focus !== undefined ? L(a.focus, b.focus) : a.focus, aperture: a.aperture !== undefined && b.aperture !== undefined ? L(a.aperture, b.aperture) : a.aperture };
    }
  }
  return K[K.length - 1];
}
