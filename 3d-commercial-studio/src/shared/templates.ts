// 广告模板：按“节拍”编排，不同时长按优先级重新选取与分配镜头（不是粗暴裁剪长视频）。
// 每个节拍声明依赖的产品功能（features.id），产品资料库中未核验的功能不会被套用。
import { sceneDefById } from './sceneLibrary';
import type { AspectId, Clip, PlatformPreset, ProductDef, Project, Track, TrackType } from './types';

let _n = 0;
export const uid = (p = 'c') => `${p}${Date.now().toString(36)}${(_n++).toString(36)}${Math.random().toString(36).slice(2, 6)}`;

export const TRACK_DEFS: { type: TrackType; name: string }[] = [
  { type: 'camera', name: '镜头' },
  { type: 'product', name: '产品动画' },
  { type: 'fx', name: '功能动画' },
  { type: 'scene', name: '场景' },
  { type: 'light', name: '灯光' },
  { type: 'caption', name: '字幕' },
  { type: 'voice', name: '旁白' },
  { type: 'sfx', name: '音效' },
  { type: 'music', name: '背景音乐' },
];

export function emptyTracks(): Track[] {
  return TRACK_DEFS.map((d) => ({ id: 'trk_' + d.type, type: d.type, name: d.name, clips: [] }));
}

interface BeatCtx {
  s: number; d: number; aspect: AspectId; product: ProductDef; platform?: PlatformPreset; first: boolean; last: boolean;
  add: (type: TrackType, kind: string, a: number, b: number, params?: Record<string, any>, label?: string) => Clip;
}
interface Beat { id: string; name: string; prio: number; min: number; ideal: number; requires?: string[]; build: (c: BeatCtx) => void }
export interface TemplateDef {
  id: string; name: string; category: string; status: 'ready' | 'dev'; description: string;
  defaultDuration: number; durations: number[]; beats: Beat[]; requires: string[];
  sceneId?: string; // 模板默认场景（家居场景模板 = room-a）
  version?: string;
}

const has = (p: ProductDef, f: string) => p.features.some((x) => x.id === f && (x.status === 'verified' || x.status === 'user-stated'));

// ---------- 通用节拍 ----------
const hook = (text: string, sub: string, cam = 'heroLow'): Beat => ({
  id: 'hook', name: '开场', prio: 1, min: 2.4, ideal: 3.2,
  build: ({ add, d }) => {
    add('camera', cam, 0, d, { transition: 'fade', frame: 'low' }, '开场推近');
    add('product', 'turntable', 0, d, { from: -8, to: 4, ease: 'out' });
    add('caption', 'hook', 0.25, d - 0.1, { text, sub });
    add('light', 'sweep', 0.2, Math.min(d, 2.2), { strength: 1, dir: 'lr' });
    add('sfx', 'whoosh', 0, 0.8, { gain: 0.7 });
  },
});
const endCard = (text: string, sub: string): Beat => ({
  id: 'end', name: '收尾', prio: 1, min: 2.2, ideal: 3.2,
  build: ({ add, d }) => {
    add('camera', 'endHero', 0, d, { transition: 'fade', frame: 'low' }, '收尾定格');
    add('scene', 'scene', 0, d, { sceneId: 'studio-dark-stage' }, '展示台亮起');
    add('product', 'turntable', 0, d, { from: 6, to: 28, ease: 'out' });
    add('caption', 'end', 0.3, d, { text, sub });
    add('light', 'sweep', 0.2, Math.min(d, 2.0), { strength: 0.9, dir: 'rl' });
    add('sfx', 'chime', 0.3, 1.8, { gain: 0.6 });
  },
});
const panelBeat = (id: string, program: string, digits: string, text: string, sub: string, prio = 2, prev: string | null = null): Beat => ({
  id, name: '面板 · ' + text, prio, min: 2.0, ideal: 2.8, requires: ['programs'],
  build: ({ add, d }) => {
    add('camera', 'panelMacro', 0, d, { transition: 'cut' }, '控制面板特写');
    add('product', 'panel', 0, d, { program, digits, prevProgram: prev, tapAt: Math.min(0.6, d * 0.25) });
    add('caption', 'lower', 0.2, d - 0.1, { text, sub });
    add('sfx', 'tap', Math.min(0.6, d * 0.25), Math.min(0.6, d * 0.25) + 0.3, { gain: 0.8 });
  },
});

// ---------- V04 PTC 热风烘干原理 ----------
const V04: TemplateDef = {
  id: 'v04-ptc-drying', name: 'V04 · PTC 热风烘干原理', category: '功能技术型', status: 'ready', defaultDuration: 20, durations: [15, 20, 30, 60],
  requires: ['drying'],
  description: '风机送风 → PTC 加热 → 上盖出风口 → 热风进入内桶；湿热空气一部分侧方排出、一部分循环利用。',
  beats: [
    hook('洗完直接烘', '上盖内置 PTC 热风烘干'),
    { ...panelBeat('panel', 'dry', '2:30', '一键烘干', '中央烘干键 · 2:30'), prio: 2 },
    {
      id: 'airflow', name: '热风路径', prio: 1, min: 4.5, ideal: 6.5, requires: ['drying'],
      build: ({ add, d }) => {
        add('camera', 'dryerXray', 0, d, { transition: 'fade' }, '上盖透视');
        add('fx', 'drying', 0, d, { exhaust: false, recirc: false });
        add('product', 'dryTumble', 0, d, {});
        add('product', 'panel', 0, d, { program: 'dry', digits: '2:30', tapAt: -1 });
        add('caption', 'lower', 0.3, d - 0.1, { text: '风机送风 → PTC 加热', sub: '热风经上盖出风口吹入内桶' });
        add('sfx', 'fan', 0, d, { gain: 0.55 });
      },
    },
    {
      id: 'branch', name: '排湿与循环', prio: 2, min: 3.4, ideal: 5, requires: ['drying'],
      build: ({ add, d }) => {
        add('camera', 'dryerXraySide', 0, d, { transition: 'fade' }, '气流分流');
        add('fx', 'drying', 0, d, { branchAt: 0.6, labelSet: 'branch' });
        add('product', 'dryTumble', 0, d, {});
        add('product', 'panel', 0, d, { program: 'dry', digits: '2:30', tapAt: -1 });
        add('caption', 'lower', 0.3, d - 0.1, { text: '湿热空气 一部分侧方排出', sub: '一部分循环利用' });
        add('sfx', 'fan', 0, d, { gain: 0.5 });
      },
    },
    {
      id: 'tumble', name: '内桶同步转动', prio: 3, min: 2.8, ideal: 3.8, requires: ['drying'],
      build: ({ add, d }) => {
        add('camera', 'topXray', 0, d, { transition: 'fade' }, '俯视透视');
        add('fx', 'drying', 0, d, { labels: false, branchAt: 0.2 });
        add('fx', 'xray', 0, d, { focus: [36, 34], mix: 1 });
        add('product', 'dryTumble', 0, d, {});
        add('product', 'panel', 0, d, { program: 'dry', digits: '2:30', tapAt: -1 });
        add('caption', 'lower', 0.3, d - 0.1, { text: '烘干时内桶同步转动', sub: '边转动边烘干' });
        add('sfx', 'fan', 0, d, { gain: 0.45 });
      },
    },
    { ...panelBeat('combo', 'std', '0:35', '6 种程序都能加烘干', '也可单独烘干', 4), requires: ['programs', 'drying'] },
    {
      id: 'showcase', name: '产品展示', prio: 4, min: 3, ideal: 5,
      build: ({ add, d }) => {
        add('camera', 'orbit', 0, d, { transition: 'fade', azFrom: 30, azTo: 120 }, '环绕展示');
        add('product', 'turntable', 0, d, { from: 0, to: 0 });
        add('caption', 'lower', 0.3, d - 0.1, { text: '0.7kg 洗烘一体', sub: '上开盖 · 不锈钢内桶' });
      },
    },
    endCard('0.7kg 洗烘一体', '洗完直接烘 · 一键烘干'),
  ],
};

// ---------- V05 底部加热洗涤原理 ----------
const heatBeat = (id: string, target: number, text: string, sub: string, prio = 1): Beat => ({
  id, name: `加热 ${target}℃`, prio, min: 4.6, ideal: 6.2, requires: [target === 45 ? 'heat45' : 'heat95'],
  build: ({ add, d }) => {
    add('camera', 'heaterXray', 0, d, { transition: 'fade' }, '桶底透视');
    add('fx', 'heat', 0, d, { target, from: 25 });
    add('product', 'wash', 0.4, d, {});
    add('product', 'panel', 0, d, { program: target === 45 ? 'heat45' : 'heat95', digits: target === 45 ? '0:45' : '1:05', tapAt: -1 });
    add('caption', 'lower', 0.3, d - 0.1, { text, sub });
    add('sfx', 'heat', 0.8, d, { gain: 0.45 });
    add('sfx', 'wash', 0.4, d, { gain: 0.4 });
  },
});
const V05: TemplateDef = {
  id: 'v05-bottom-heating', name: 'V05 · 底部加热洗涤原理', category: '功能技术型', status: 'ready', defaultDuration: 20, durations: [15, 20, 30, 60],
  requires: ['heat45'],
  description: '桶底独立加热装置 → 洗涤水升温 → 动态水温 → 达到目标温度。45℃ 加热洗与 95℃ 除菌洗为两个独立程序。',
  beats: [
    hook('小件衣物 加热洗', '桶底独立加热装置'),
    panelBeat('panel45', 'heat45', '0:45', '加热洗 45℃', '分解污渍', 2),
    heatBeat('heat45', 45, '桶底加热 洗涤水升温', '水温升至约 45℃'),
    panelBeat('panel95', 'heat95', '1:05', '需要除菌时选', '另一个程序 · 除菌洗 95℃', 2, 'heat45'),
    heatBeat('heat95', 95, '除菌洗 95℃', '独立程序 · 高温洗涤'),
    {
      id: 'washing', name: '正反转洗涤', prio: 4, min: 3, ideal: 4.5, requires: ['wash'],
      build: ({ add, d }) => {
        add('camera', 'washTop', 0, d, { transition: 'fade' }, '桶内俯视');
        add('product', 'lid', 0, Math.min(1.2, d * 0.3), { from: 0, to: 95 });
        add('product', 'wash', 0.4, d, {});
        add('fx', 'water', 0, d, { level: 0.75 });
        add('caption', 'lower', 0.3, d - 0.1, { text: '内桶正反交替转动', sub: '温水洗涤' });
        add('sfx', 'wash', 0.4, d, { gain: 0.45 });
      },
    },
    endCard('0.7kg 洗烘一体', '45℃ 加热洗 · 95℃ 除菌洗'),
  ],
};

// ---------- V01 功能总览 ----------
const V01: TemplateDef = {
  id: 'v01-overview', name: 'V01 · 洗烘版功能总览', category: '商品详情型', status: 'ready', defaultDuration: 60, durations: [15, 30, 60],
  requires: [],
  description: '360° 展示 → 上开盖 → 不锈钢内桶 → 洗涤 → 脱水 → 45℃/95℃ → 烘干 → 收尾。',
  beats: [
    hook('0.7kg 洗烘一体', '小件衣物 单独洗', 'hero'),
    {
      id: 'lid', name: '上开盖', prio: 2, min: 2.6, ideal: 3.6, requires: ['toplid'],
      build: ({ add, d }) => {
        add('camera', 'lidFollow', 0, d, { transition: 'fade' }, '开盖跟拍');
        add('product', 'lid', 0.2, Math.min(d, 2.2), { from: 0, to: 95 });
        add('caption', 'lower', 0.3, d - 0.1, { text: '上开盖', sub: '后侧铰链 · 约 95°' });
        add('sfx', 'lid', 0.2, 1.0, { gain: 0.6 });
      },
    },
    {
      id: 'steel', name: '不锈钢内桶', prio: 2, min: 2.6, ideal: 3.6, requires: ['steel'],
      build: ({ add, d }) => {
        add('camera', 'basketMacro', 0, d, { transition: 'fade' }, '内桶特写');
        add('product', 'lid', 0, d, { from: 95, to: 95 });
        add('caption', 'lower', 0.3, d - 0.1, { text: '不锈钢内桶', sub: '菱形压纹桶壁' });
      },
    },
    {
      id: 'wash', name: '正反转洗涤', prio: 1, min: 2.8, ideal: 4.2, requires: ['wash'],
      build: ({ add, d }) => {
        add('camera', 'washTop', 0, d, { transition: 'fade' }, '桶内俯视');
        add('product', 'lid', 0, d, { from: 95, to: 95 });
        add('product', 'wash', 0.2, d, {});
        add('fx', 'water', 0, d, { level: 0.75 });
        add('caption', 'lower', 0.3, d - 0.1, { text: '正反转洗涤', sub: '内桶正反交替转动' });
        add('sfx', 'wash', 0.2, d, { gain: 0.45 });
      },
    },
    {
      id: 'spin', name: '独立脱水', prio: 2, min: 2.6, ideal: 3.6, requires: ['spin'],
      build: ({ add, d }) => {
        add('camera', 'washTop', 0, d, { transition: 'cut' }, '脱水');
        add('product', 'lid', 0, d, { from: 95, to: 95 });
        add('product', 'spin', 0.1, d, {});
        add('caption', 'lower', 0.3, d - 0.1, { text: '独立脱水', sub: '内桶高速旋转' });
        add('sfx', 'spin', 0.1, d, { gain: 0.5 });
      },
    },
    {
      id: 'close', name: '关盖 · 面板', prio: 3, min: 2.4, ideal: 3.2, requires: ['programs'],
      build: ({ add, d }) => {
        add('camera', 'lidFollow', 0, d, { transition: 'fade' }, '关盖');
        add('product', 'lid', 0, Math.min(1.4, d * 0.5), { from: 95, to: 0 });
        add('product', 'panel', Math.min(1.5, d * 0.55), d, { program: 'std', digits: '0:35' });
        add('caption', 'lower', 0.3, d - 0.1, { text: '6 种程序', sub: '玻璃触控面板' });
        add('sfx', 'lid', 0.9, 1.4, { gain: 0.6 });
      },
    },
    { ...heatBeat('heat45', 45, '加热洗 45℃', '分解污渍'), min: 3.4 },
    { ...heatBeat('heat95', 95, '除菌洗 95℃', '独立程序 · 高温洗涤', 2), min: 3.4 },
    {
      id: 'dry', name: '一键烘干', prio: 1, min: 3.4, ideal: 5.5, requires: ['drying'],
      build: ({ add, d }) => {
        add('camera', 'dryerXray', 0, d, { transition: 'fade' }, '烘干透视');
        add('fx', 'drying', 0, d, { branchAt: Math.min(2.2, d * 0.45) });
        add('product', 'dryTumble', 0, d, {});
        add('product', 'panel', 0, d, { program: 'dry', digits: '2:30', tapAt: 0.2, prevProgram: null });
        add('caption', 'lower', 0.3, d - 0.1, { text: '一键烘干', sub: '风机送风 → PTC 加热 → 热风入桶' });
        add('sfx', 'fan', 0, d, { gain: 0.5 });
      },
    },
    {
      id: 'rear', name: '背面接口', prio: 3, min: 2.6, ideal: 3.6, requires: ['autowater'],
      build: ({ add, d }) => {
        add('camera', 'rear', 0, d, { transition: 'fade' }, '背面');
        add('product', 'turntable', 0, d, { from: 0, to: 0 });
        add('caption', 'lower', 0.3, d - 0.1, { text: '自动进排水', sub: '排水口 · 电源线 · 进水口' });
      },
    },
    endCard('0.7kg 洗烘一体', '洗 · 脱 · 烘 一机完成'),
  ],
};

// ---------- 家居场景商业广告（A/B/C 通用，默认 A）----------
const sceneBeat = (id: string, name: string, prio: number, min: number, ideal: number, requires: string[], build: Beat['build']): Beat => ({ id, name, prio, min, ideal, requires, build });
const SCENE_AD: TemplateDef = {
  id: 'scene-ad', name: 'S1 · 家居场景商业广告', category: '产品质感型', status: 'ready', defaultDuration: 30, durations: [15, 20, 30],
  requires: ['drying'], sceneId: 'room-a', version: 'scene-ad@1',
  description: '真实家居环境建立 → 产品与材质近景 → 加热洗/一键烘干功能透视（在同一环境中过渡）→ 回到环境英雄镜头与收尾。产品固定在台面，不做长时间转台。',
  beats: [
    sceneBeat('env', '环境建立', 1, 3.2, 4, [], ({ add, d }) => {
      add('camera', 'sceneWide', 0, d, { transition: 'fade' }, '环境建立');
      add('caption', 'hook', 0.3, d - 0.1, { text: '内裤袜子 单独洗烘', sub: '0.7kg 小型洗衣机' });
      add('sfx', 'whoosh', 0, 0.8, { gain: 0.5 });
    }),
    sceneBeat('product', '产品近景', 1, 2.4, 3, [], ({ add, d }) => {
      add('camera', 'sceneMid', 0, d, { transition: 'fade' }, '产品近景');
      add('caption', 'lower', 0.3, d - 0.1, { text: '0.7kg 洗烘一体', sub: '石墨灰机身 · 黑色玻璃上盖' });
    }),
    sceneBeat('material', '材质特写', 3, 2.4, 3, ['programs'], ({ add, d }) => {
      add('camera', 'sceneClose', 0, d, { transition: 'fade' }, '材质特写');
      add('product', 'panel', Math.max(0.2, d - 1.2), d, { program: null, digits: '0:35', tapAt: 0.3 });
      add('light', 'sweep', 0.1, Math.min(d, 2.0), { strength: 0.8, dir: 'lr' });
      add('caption', 'lower', 0.3, d - 0.1, { text: '玻璃触控面板', sub: '6 种程序 + 中央烘干键' });
      add('sfx', 'tap', Math.max(0.5, d - 0.9), Math.max(0.8, d - 0.6), { gain: 0.7 });
    }),
    sceneBeat('panel45', '面板 · 加热洗 45℃', 2, 1.8, 2, ['heat45'], ({ add, d }) => {
      add('camera', 'panelMacro', 0, d, { transition: 'cut' }, '面板特写');
      add('product', 'panel', 0, d, { program: 'heat45', digits: '0:45', tapAt: 0.4 });
      add('caption', 'lower', 0.2, d - 0.1, { text: '加热洗 45℃', sub: '分解污渍' });
      add('sfx', 'tap', 0.4, 0.7, { gain: 0.8 });
    }),
    sceneBeat('heat45', '桶底加热（透视）', 1, 3.4, 4, ['heat45'], ({ add, d }) => {
      add('camera', 'heaterXray', 0, d, { transition: 'fade' }, '桶底透视');
      add('fx', 'heat', 0, d, { target: 45, from: 25 });
      add('product', 'wash', 0.4, d, {});
      add('product', 'panel', 0, d, { program: 'heat45', digits: '0:45', tapAt: -1 });
      add('caption', 'lower', 0.3, d - 0.1, { text: '桶底加热 洗涤水升温', sub: '水温升至约 45℃' });
      add('sfx', 'heat', 0.6, d, { gain: 0.4 }); add('sfx', 'wash', 0.4, d, { gain: 0.35 });
    }),
    sceneBeat('panelDry', '面板 · 一键烘干', 2, 1.8, 2, ['drying'], ({ add, d }) => {
      add('camera', 'panelMacro', 0, d, { transition: 'cut' }, '面板特写');
      add('product', 'panel', 0, d, { program: 'dry', digits: '2:30', tapAt: 0.4, prevProgram: 'heat45' });
      add('caption', 'lower', 0.2, d - 0.1, { text: '一键烘干', sub: '中央烘干键 · 2:30' });
      add('sfx', 'tap', 0.4, 0.7, { gain: 0.8 });
    }),
    sceneBeat('dry', '热风烘干（透视）', 1, 3.4, 4, ['drying'], ({ add, d }) => {
      add('camera', 'dryerXray', 0, d, { transition: 'fade' }, '上盖透视');
      add('fx', 'drying', 0, d, { branchAt: Math.min(2.0, d * 0.5) });
      add('product', 'dryTumble', 0, d, {});
      add('product', 'panel', 0, d, { program: 'dry', digits: '2:30', tapAt: -1 });
      add('caption', 'lower', 0.3, d - 0.1, { text: '风机送风 → PTC 加热', sub: '湿热空气一部分侧方排出' });
      add('sfx', 'fan', 0, d, { gain: 0.45 });
    }),
    sceneBeat('hero', '环境英雄镜头', 1, 3.6, 5, [], ({ add, d }) => {
      add('camera', 'sceneHero', 0, d, { transition: 'fade' }, '环境英雄镜头');
      add('product', 'panel', 0, d, { program: 'dry', digits: '2:30', tapAt: -1 });
      add('light', 'sweep', 0.3, Math.min(d, 2.4), { strength: 0.6, dir: 'rl' });
      add('caption', 'lower', 0.4, d - 0.1, { text: '洗完直接烘', sub: '45℃ 加热洗 · 95℃ 除菌洗 · 一键烘干' });
    }),
    sceneBeat('end', '收尾', 1, 2.4, 3, [], ({ add, d }) => {
      add('camera', 'sceneEnd', 0, d, { transition: 'fade', frame: 'low' }, '家居收尾');
      add('product', 'panel', 0, d, { program: 'dry', digits: '2:30', tapAt: -1 });
      add('caption', 'end', 0.3, d, { text: '0.7kg 洗烘一体', sub: '洗 · 脱 · 烘 一机完成' });
      add('sfx', 'chime', 0.3, 1.8, { gain: 0.5 });
    }),
  ],
};

const DEV = (id: string, name: string, category: string, description: string): TemplateDef => ({
  id, name, category, status: 'dev', description, defaultDuration: 15, durations: [15, 30], beats: [], requires: [],
});

export const TEMPLATES: TemplateDef[] = [
  V04, V05, V01, SCENE_AD,
  DEV('pain-close', '痛点成交型', '痛点成交型', '生活问题 → 发现需求 → 产品解决方案 → 真实功能证明 → 购买理由（开发中）'),
  DEV('selling-cuts', '卖点快剪型', '卖点快剪型', '快速镜头突出 3–5 个卖点（开发中）'),
  DEV('usage-flow', '使用流程型', '使用流程型', '放入衣物 → 选程序 → 结束（需衣物模型，开发中）'),
  DEV('capacity', '真实容量型', '真实容量型', '需实测装载数据（开发中）'),
  DEV('compare', '版本对比型', '版本对比型', '需多个 SKU 接入（开发中）'),
  DEV('premium', '产品质感型', '产品质感型', '高端灯光与特写（开发中）'),
  DEV('lab', '实验验证型', '实验验证型', '需真实测试数据（开发中）'),
  DEV('short-ad', '短视频广告型', '短视频广告型', '强化前三秒（开发中）'),
];

export function templateById(id: string | null | undefined) { return TEMPLATES.find((t) => t.id === id); }

/** 按时长选择节拍并分配时间 */
export function planBeats(tpl: TemplateDef, product: ProductDef, duration: number) {
  let beats = tpl.beats.filter((b) => (b.requires || []).every((f) => has(product, f)));
  const skipped = tpl.beats.filter((b) => !beats.includes(b)).map((b) => ({ id: b.id, name: b.name, reason: '产品资料库中该功能未核验' }));
  // 去掉低优先级节拍直到最短时长之和放得下
  while (beats.reduce((a, b) => a + b.min, 0) > duration) {
    const worst = [...beats].sort((a, b) => b.prio - a.prio || a.ideal - b.ideal)[0];
    if (!worst || worst.prio <= 1 && beats.filter((b) => b.prio <= 1).length === beats.length) break;
    beats = beats.filter((b) => b !== worst);
    skipped.push({ id: worst.id, name: worst.name, reason: `时长 ${duration}s 放不下（优先级 ${worst.prio}）` });
  }
  // 分配：先给 min，富余按 (ideal-min) 比例，超过 ideal 再按 ideal 比例；只剩必选节拍仍超长时按比例压缩
  const sumMin = beats.reduce((a, b) => a + b.min, 0);
  let spare = Math.max(0, duration - sumMin);
  const squeeze = sumMin > duration ? duration / sumMin : 1;
  const dur = beats.map((b) => b.min * squeeze);
  const wantIdeal = beats.map((b) => b.ideal - b.min);
  const sumWant = wantIdeal.reduce((a, b) => a + b, 0);
  const k1 = sumWant > 0 ? Math.min(1, spare / sumWant) : 0;
  beats.forEach((_, i) => (dur[i] += wantIdeal[i] * k1));
  spare -= sumWant * k1;
  if (spare > 1e-6) {
    const sumIdeal = beats.reduce((a, b) => a + b.ideal, 0);
    beats.forEach((b, i) => (dur[i] += (spare * b.ideal) / sumIdeal));
  }
  // 量化到 0.1s，并让总时长精确等于 duration
  const q = dur.map((d) => Math.round(d * 10) / 10);
  const diff = Math.round((duration - q.reduce((a, b) => a + b, 0)) * 10) / 10;
  if (q.length) q[q.length - 1] = Math.round((q[q.length - 1] + diff) * 10) / 10;
  return { beats, durations: q, skipped };
}

export function generateProject(opts: {
  template: TemplateDef; product: ProductDef; platform: PlatformPreset; duration: number; aspect: AspectId; name?: string; sceneId?: string;
}): { project: Project; skipped: { id: string; name: string; reason: string }[] } {
  const { template, product, platform, duration, aspect } = opts;
  const tracks = emptyTracks();
  const byType = (t: TrackType) => tracks.find((x) => x.type === t)!;
  const plan = planBeats(template, product, duration);
  let s = 0;
  plan.beats.forEach((b, i) => {
    const d = plan.durations[i];
    const ctx: BeatCtx = {
      s, d, aspect, product, platform, first: i === 0, last: i === plan.beats.length - 1,
      add: (type, kind, a, bb, params = {}, label) => {
        const c: Clip = { id: uid(), start: round3(s + Math.max(0, a)), end: round3(s + Math.min(d, Math.max(a + 0.1, bb))), kind, params: { ...params }, label: label || b.name };
        byType(type).clips.push(c);
        return c;
      },
    };
    b.build(ctx);
    s = round3(s + d);
  });
  // 写实版场景：非场景机位（面板特写/透视等功能镜头）统一切到 photo.functionScene（剖面示意），避免半写实房间与 Cycles 镜头质感落差
  const sdef = sceneDefById(opts.sceneId || template.sceneId || '');
  if (sdef?.photo?.functionScene) {
    const isPhoto = (c: Clip) => ['sceneWide', 'sceneMid', 'sceneClose', 'sceneHero', 'sceneEnd'].includes(c.kind);
    for (const c of byType('camera').clips) if (!isPhoto(c)) byType('scene').clips.push({ id: uid(), start: c.start, end: c.end, kind: 'scene', params: { sceneId: sdef.photo.functionScene }, label: '剖面示意' });
    // crossCut：Cycles 场景镜头 ↔ 功能镜头的交界改为硬切（不同机位的跨渲染器叠化会出现产品重影 / 大小错位）
    if (sdef.photo.crossCut || sdef.photo.allCut) byType('camera').clips.forEach((c, i, arr) => { if (i > 0 && (sdef.photo!.allCut || isPhoto(arr[i - 1]) !== isPhoto(c))) c.params = { ...c.params, transition: 'cut' }; });
    // allCut：功能效果（X 光等）的起止若落在硬切边界上，不做淡入 / 淡出 → 整镜保持（避免叠化把手帧串入下一镜效果、及 X 光分段跳变）
    if (sdef.photo.allCut) {
      const edges = byType('camera').clips.flatMap((c) => [c.start, c.end]);
      const on = (x: number) => edges.some((e) => Math.abs(e - x) < 1e-6);
      for (const f of byType('fx').clips) f.params = { ...f.params, ...(on(f.start) ? { fadeIn: 0 } : {}), ...(on(f.end) ? { fadeOut: 0 } : {}) };
    }
  }
  byType('music').clips.push({ id: uid(), start: 0, end: duration, kind: 'music', params: { preset: 'calm-tech', gain: 0.55, fadeIn: 0.6, fadeOut: 1.4 }, label: '背景音乐' });
  const now = new Date().toISOString();
  const project: Project = {
    id: uid('p'), name: opts.name || `${product.shortName} · ${template.name.replace(/^V\d+ · /, '')} · ${platform.name} ${aspect} ${duration}s`,
    productId: product.id, templateId: template.id, platformId: platform.id, aspect, duration, fps: 30,
    sceneId: opts.sceneId || template.sceneId || 'studio-dark', tracks, createdAt: now, updatedAt: now, rev: 0,
  };
  return { project, skipped: plan.skipped };
}

const round3 = (x: number) => Math.round(x * 1000) / 1000;
