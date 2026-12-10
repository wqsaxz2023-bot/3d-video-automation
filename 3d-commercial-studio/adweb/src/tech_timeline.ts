// 0.7kg 科技感短片（分镜 v6，output/0.7kg科技感脚本/0.7kg洗衣机_科技感视频脚本与分镜_v6.md）时间轴。
// 所有状态都由时间 t（秒）求值，逐帧渲染可从任意帧开始，结果确定。
// 爆炸分组与位移取自 output/0.7kg科技感脚本/爆炸组装核查/scripts/design_v5.json（几何核查见同目录报告第 9、10 节）；
// 机位 E / E6 与时间线取自 s8_camera_path.py（v6 时间线，逐帧核查 284 帧通过）。
export type V3 = [number, number, number];
export const DURATION = 30;

const cl = (x: number) => Math.min(1, Math.max(0, x));
export const ss = (x: number) => { x = cl(x); return x * x * (3 - 2 * x); };
const cosE = (u: number) => (1 - Math.cos(Math.PI * cl(u))) / 2;   // 与 design_v5 的 ease=cosine 相同
const ramp = (t: number, a: number, b: number) => ss((t - a) / (b - a));

// ---------------- 爆炸组装（design_v5.json） ----------------
export const SHELL_EXTRA = [87, 60, 61, 50, 51];          // 外壳总成中不在上盖铰链枢轴下的零件（上盖 22 件随枢轴整体移动）
export const RING = [77];
export const BASKET_BODY = [36, 34, 38, 35];              // 内桶本体；联轴件 68/69/96 留在原位
const G = {
  S: { dy: 0.450, out: [13.0, 15.0], back: [20.5, 22.5] },
  C: { dy: 0.150, out: [14.0, 15.6], back: [20.0, 21.6] },
  D: { dy: 0.100, out: [14.6, 16.2], back: [19.5, 21.1] },
} as const;
function off(g: { dy: number; out: readonly number[]; back: readonly number[] }, t: number) {
  if (t <= g.out[0] || t >= g.back[1]) return 0;      // 区间外严格为 0：最后一帧回到原始变换
  return t < g.back[0] ? g.dy * cosE((t - g.out[0]) / (g.out[1] - g.out[0])) : g.dy * (1 - cosE((t - g.back[0]) / (g.back[1] - g.back[0])));
}
export const explodeAt = (t: number) => ({ S: off(G.S, t), C: off(G.C, t), D: off(G.D, t) });

// ---------------- 内桶转动 ----------------
// S5 洗涤：正转 3/4 圈 → 停顿 → 反转 3/4 圈，11.2 s 回到 0；S6 脱水：单向 3 圈（速度两端为 0），12.9 s 回到 0（爆炸前必须为初始角）
export function basketAt(t: number) {
  if (t >= 9.1 && t < 10.0) return 1.5 * Math.PI * ss((t - 9.1) / 0.9);
  if (t >= 10.0 && t < 10.3) return 1.5 * Math.PI;
  if (t >= 10.3 && t < 11.2) return 1.5 * Math.PI * (1 - ss((t - 10.3) / 0.9));
  if (t >= 11.5 && t < 12.9) { const u = (t - 11.5) / 1.4; return 2 * Math.PI * 3 * (u - Math.sin(2 * Math.PI * u) / (2 * Math.PI)); }
  return 0;
}
export const spinning = (t: number) => t >= 11.6 && t < 12.8;   // 脱水段做多次采样运动模糊
export function washArrow(t: number) {                          // 弧形箭头：方向与透明度
  if (t >= 9.05 && t < 10.05) return { dir: 1, a: Math.min(ramp(t, 9.05, 9.3), 1 - ramp(t, 9.85, 10.05)) };
  if (t >= 10.25 && t < 11.25) return { dir: -1, a: Math.min(ramp(t, 10.25, 10.5), 1 - ramp(t, 11.05, 11.25)) };
  return { dir: 0, a: 0 };
}

// ---------------- 剖视 / 发光 ----------------
export const bodyGhostAt = (t: number) => (t < 12 ? ramp(t, 7.6, 8.8) : 1 - ramp(t, 23.1, 24.3));   // 机身、外桶半透明
export const lidGhostAt = (t: number) => Math.min(ramp(t, 13.2, 14.4), 1 - ramp(t, 22.3, 23.3));   // 上盖半透明（露出烘干模块）
export const heatGlowAt = (t: number) => Math.min(ramp(t, 16.8, 17.4), 1 - ramp(t, 19.2, 19.7));   // 桶底加热器、PTC 罩暖光

// ---------------- 灯光：tech=1 局部冷光（环境压暗）；0 = 家居正常光 ----------------
export const techAt = (t: number) => 1 - ramp(t, 24.6, 27.2);
export const sweepAt = (t: number) => (t < 2.2 ? { x: -0.95 + 1.9 * ss(t / 1.8), on: 1 } : { x: 0.95, on: 0 });   // S1 扫光
export const rimAt = (t: number) => (t < 2 ? ramp(t, 1.2, 1.9) : 1);
export const fadeAt = (t: number) => Math.max(1 - t / 0.35, ramp(t, 29.5, 30.0));

// ---------------- 机位 ----------------
export interface Cam { az: number; el: number; dist: number; ty: number; fov: number }
const E: Cam = { az: 35, el: 35, dist: 1.2593, ty: 0.26, fov: 34 };
const E6: Cam = { az: 35, el: 50, dist: 1.4659, ty: 0.42, fov: 38 };
const lerpC = (a: Cam, b: Cam, w: number): Cam => ({ az: a.az + (b.az - a.az) * w, el: a.el + (b.el - a.el) * w, dist: a.dist + (b.dist - a.dist) * w, ty: a.ty + (b.ty - a.ty) * w, fov: a.fov + (b.fov - a.fov) * w });
export function camPose(c: Cam): { pos: V3; target: V3; fov: number } {
  const a = (c.az * Math.PI) / 180, e = (c.el * Math.PI) / 180;
  return { pos: [Math.sin(a) * Math.cos(e) * c.dist, c.ty + Math.sin(e) * c.dist, Math.cos(a) * Math.cos(e) * c.dist], target: [0, c.ty, 0], fov: c.fov };
}
export function camAt(t: number): { pos: V3; target: V3; fov: number } {
  if (t < 2.0) return camPose(lerpC({ az: 25, el: 15, dist: 1.10, ty: 0.18, fov: 40 }, { az: 25, el: 15, dist: 1.045, ty: 0.18, fov: 40 }, ss(t / 2)));   // 机位 A
  if (t < 5.0) {                                                                                                                    // 机位 B：面板俯拍（v9 S4b 机位）
    const w = 0.75 * ((t - 2) / 3) + 0.25 * ss((t - 2) / 3);
    const p0: V3 = [0.04, 0.84, 0.36], p1: V3 = [0.025, 0.80, 0.335];
    return { pos: [p0[0] + (p1[0] - p0[0]) * w, p0[1] + (p1[1] - p0[1]) * w, p0[2] + (p1[2] - p0[2]) * w], target: [0, 0.31, 0], fov: 42 };
  }
  const Ep = { ...E, dist: E.dist * 0.96 };                       // S3–S4 缓推约 4%
  if (t < 7.5) return camPose(lerpC(E, { ...E, dist: E.dist * 0.97 }, ss((t - 5) / 2.5)));
  if (t < 9.0) return camPose(lerpC({ ...E, dist: E.dist * 0.97 }, Ep, ss((t - 7.5) / 1.5)));
  if (t < 12.0) return camPose(Ep);
  if (t < 13.0) return camPose(lerpC(Ep, E6, cosE((t - 12.0) / 1.0)));
  if (t < 16.5) return camPose(E6);
  if (t < 19.5) return camPose({ ...E6, az: 35 + 6 * Math.sin((2 * Math.PI * (t - 16.5)) / 3.0) });
  if (t < 22.5) return camPose(E6);
  if (t < 23.6) return camPose(lerpC(E6, E, cosE((t - 22.5) / 1.1)));
  if (t < 24.5) return camPose(E);
  return camPose(lerpC(E, { ...E, az: 50, dist: E.dist * 1.05 }, 0.75 * ((t - 24.5) / 5.5) + 0.25 * ss((t - 24.5) / 5.5)));   // S11 环绕 15° 并略后拉
}

// ---------------- 面板 ----------------
// 程序时长为用户 2026-11-02 给定值（加热洗 45 分、除菌洗 1:06）；机器在 12.9 s 停止，爆炸前面板熄灭
export const PANEL_TRACK = {
  steps: [
    { t: 2.05, on: true, active: null, digits: '8:88' },
    { t: 3.5, active: 'heat45', digits: '0:45' },
    { t: 4.2, active: 'heat95', digits: '1:06' },
    { t: 12.9, on: false },
  ],
  taps: [{ t: 3.45, key: 'clover' }, { t: 4.15, key: 'clover' }],
};

// ---------------- 字卡、卡片、标注 ----------------
export interface Caption { id: string; t0: number; t1: number; main: string; sub?: string; small?: string; y: number }
export const CAPTIONS: Caption[] = [
  { id: 'c1', t0: 0.6, t1: 1.95, main: '小件衣物 还在手搓？', y: 0.11 },
  { id: 'c2', t0: 2.2, t1: 3.4, main: '6 种程序 按需选', y: 0.08 },
  { id: 'c3', t0: 5.2, t1: 7.4, main: '0.7kg 小型洗衣机', sub: '约 33×33×35 cm', y: 0.09 },
  { id: 'c4', t0: 9.15, t1: 11.4, main: '整桶正反交替转动', y: 0.09 },
  { id: 'c5', t0: 11.6, t1: 12.95, main: '独立脱水', y: 0.09 },
  { id: 'c6', t0: 16.8, t1: 19.4, main: '洗完直接烘', sub: '烘干风机 + PTC 加热 装在上盖内', y: 0.80 },   // 爆炸停留时画面上部是升起的上盖，字卡放下方
  { id: 'c7', t0: 25.3, t1: 30.1, main: '小件衣服 分开洗', sub: '0.7kg 小型洗衣机 · 高温洗烘款', small: '需接进水、排水和电源', y: 0.09 },
];
export const CARDS = { t0: 3.5, t1: 4.95, items: ['45℃ 加热洗', '95℃ 高温洗'], note: '两个独立程序' };
export const TAG = { t0: 13.0, t1: 23.0, text: '结构展示' };
export const DIMS = { t0: 5.4, t1: 7.3 };
// 标注锚点：零件号（取零件包围盒中心，随爆炸变换），文字在画面左/右
export const LABELS = [
  { id: 'fan', parts: [80], text: '烘干风机', side: -1, warm: true, t0: 16.7 },
  { id: 'ptc', parts: [84, 85], text: 'PTC 加热', side: 1, warm: true, t0: 17.05 },
  { id: 'basket', parts: [36], text: '不锈钢内桶', side: -1, warm: false, t0: 17.4 },
  { id: 'heater', parts: [3], text: '桶底加热器', side: 1, warm: true, t0: 17.75 },
];
export const labelAlpha = (t0: number, t: number) => Math.min(ramp(t, t0, t0 + 0.3), 1 - ramp(t, 19.25, 19.6));
