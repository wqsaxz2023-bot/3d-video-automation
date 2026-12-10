// 素材库：每种片段的默认参数与属性面板字段（右侧属性栏按此生成表单）。
import type { TrackType } from '../shared/types';
import { CAMERA_PRESETS, SCENE_SHOT_NAMES } from '../engine/camera';

export interface Field { key: string; label: string; type: 'number' | 'text' | 'select' | 'bool' | 'parts'; options?: [string | number, string][]; min?: number; max?: number; step?: number; hint?: string }
export interface LibItem { type: TrackType; kind: string; name: string; len: number; params: Record<string, any>; fields: Field[]; dev?: string; desc?: string }

const PROGRAMS: [string, string][] = [['std', '标准洗'], ['fast', '快速洗'], ['soak', '浸泡洗'], ['heat45', '加热洗 45℃'], ['heat95', '除菌洗 95℃'], ['spin', '脱水'], ['dry', '烘干']];
const camFields: Field[] = [
  { key: 'transition', label: '入场转场', type: 'select', options: [['fade', '交叉淡化'], ['cut', '硬切']] },
  { key: 'az', label: '方位偏移°', type: 'number', min: -180, max: 180, step: 1 },
  { key: 'zoom', label: '推拉倍数', type: 'number', min: 0.5, max: 2, step: 0.05, hint: '1 = 预设距离（竖屏自动退远）' },
  { key: 'frame', label: '构图位置', type: 'select', options: [['high', '产品偏上（下方字幕）'], ['low', '产品偏下（上方大标题）'], ['center', '居中']] },
  { key: 'ease', label: '缓动', type: 'select', options: [['', '预设'], ['linear', '线性'], ['inOut', '缓入缓出'], ['out', '缓出'], ['in', '缓入']] },
];

export const LIBRARY: LibItem[] = [
  ...Object.entries(CAMERA_PRESETS).map(([kind, p]) => ({
    type: 'camera' as const, kind, name: p.name, len: 3, params: { transition: 'fade', ...(p.orbit ? { azFrom: 20, azTo: 380 } : {}) },
    fields: p.orbit ? [...camFields, { key: 'azFrom', label: '起始方位°', type: 'number' as const, step: 5 }, { key: 'azTo', label: '结束方位°', type: 'number' as const, step: 5 }] : camFields,
  })),
  ...Object.entries(SCENE_SHOT_NAMES).map(([kind, name]) => ({ type: 'camera' as const, kind, name, len: 3, params: { transition: 'fade' }, fields: camFields, desc: '按当前场景与产品尺寸自动求解机位' })),
  { type: 'camera', kind: 'explode', name: '产品爆炸分解', len: 3, params: {}, fields: [], dev: '需零件装配关系核对' },
  { type: 'camera', kind: 'path', name: '路径跟踪', len: 3, params: {}, fields: [], dev: '开发中' },

  { type: 'product', kind: 'lid', name: '开盖 / 关盖', len: 1.8, params: { from: 0, to: 95 }, fields: [{ key: 'from', label: '起始角°', type: 'number', min: 0, max: 100 }, { key: 'to', label: '结束角°', type: 'number', min: 0, max: 100, hint: '铰链实测上限 100°' }] },
  { type: 'product', kind: 'turntable', name: '转台旋转', len: 4, params: { from: 0, to: 360 }, fields: [{ key: 'from', label: '起始°', type: 'number' }, { key: 'to', label: '结束°', type: 'number' }, { key: 'ease', label: '缓动', type: 'select', options: [['inOut', '缓入缓出'], ['linear', '线性'], ['out', '缓出']] }] },
  { type: 'product', kind: 'wash', name: '正反转洗涤', len: 4, params: {}, fields: [{ key: 'rpm', label: '画面转速', type: 'number', min: 10, max: 400, hint: '默认 250（用户 10-17）；画面不标数字' }, { key: 'reverseS', label: '换向间隔 s', type: 'number', min: 1, max: 8, step: 0.5 }] },
  { type: 'product', kind: 'spin', name: '高速脱水', len: 3, params: {}, fields: [{ key: 'rpm', label: '画面转速', type: 'number', min: 50, max: 800, hint: '默认 350 观感；实测约 720 不上屏' }] },
  { type: 'product', kind: 'dryTumble', name: '烘干时内桶转动', len: 4, params: {}, fields: [{ key: 'rpm', label: '画面转速', type: 'number', min: 5, max: 200 }, { key: 'reverseS', label: '换向间隔 s', type: 'number', min: 1, max: 10, step: 0.5 }] },
  { type: 'product', kind: 'panel', name: '面板选择程序', len: 2.5, params: { program: 'dry', digits: '2:30', tapAt: 0.4 }, fields: [{ key: 'program', label: '程序', type: 'select', options: PROGRAMS }, { key: 'digits', label: '显示数字', type: 'text', hint: '烘干 2:30 已核实；其余倒计时未核实' }, { key: 'tapAt', label: '点击时刻 s', type: 'number', step: 0.1, hint: '负数 = 已选中（无点击）' }, { key: 'power', label: '电源开', type: 'bool' }] },

  { type: 'fx', kind: 'drying', name: 'PTC 热风烘干', len: 6, params: { branchAt: 1.6 }, fields: [{ key: 'exhaust', label: '侧方排湿', type: 'bool' }, { key: 'recirc', label: '部分循环', type: 'bool' }, { key: 'branchAt', label: '分流出现 s', type: 'number', step: 0.1 }, { key: 'labels', label: '标注', type: 'bool' }, { key: 'xray', label: 'X 光透视', type: 'bool' }] },
  { type: 'fx', kind: 'heat', name: '桶底加热（45℃ / 95℃）', len: 6, params: { target: 45, from: 25 }, fields: [{ key: 'target', label: '目标水温', type: 'select', options: [[45, '45℃ 加热洗'], [95, '95℃ 除菌洗']] }, { key: 'from', label: '起始水温', type: 'number' }, { key: 'thermo', label: '水温显示', type: 'bool' }, { key: 'convection', label: '加热对流', type: 'bool' }, { key: 'labels', label: '标注', type: 'bool' }, { key: 'xray', label: 'X 光透视', type: 'bool' }] },
  { type: 'fx', kind: 'xray', name: 'X 光透视', len: 3, params: { focus: [36], mix: 1 }, fields: [{ key: 'focus', label: '不透明零件', type: 'parts' }, { key: 'mix', label: '强度', type: 'number', min: 0, max: 1, step: 0.05 }] },
  { type: 'fx', kind: 'waterIn', name: '自动进水', len: 3, params: { level: 0.8 }, fields: [{ key: 'level', label: '水位', type: 'number', min: 0.1, max: 1, step: 0.05 }] },
  { type: 'fx', kind: 'drain', name: '自动排水', len: 3, params: { level: 0.8 }, fields: [{ key: 'level', label: '起始水位', type: 'number', min: 0.1, max: 1, step: 0.05 }] },
  { type: 'fx', kind: 'water', name: '桶内水体', len: 3, params: { level: 0.75 }, fields: [{ key: 'level', label: '水位', type: 'number', min: 0.1, max: 1, step: 0.05 }] },
  { type: 'fx', kind: 'label', name: '零件标注', len: 3, params: { text: '标注', part: 36, side: 'right' }, fields: [{ key: 'text', label: '文字', type: 'text' }, { key: 'part', label: '零件编号', type: 'number' }, { key: 'side', label: '方向', type: 'select', options: [['right', '右'], ['left', '左']] }] },
  { type: 'fx', kind: 'fanSpin', name: '风机旋转', len: 3, params: {}, fields: [], dev: '风机转轴未核对' },
  { type: 'fx', kind: 'section', name: '透明剖面', len: 3, params: {}, fields: [], dev: '开发中' },

  { type: 'scene', kind: 'scene', name: '场景切换', len: 4, params: { sceneId: 'room-a' }, fields: [
    { key: 'sceneId', label: '场景', type: 'select', options: [['room-a', 'A 现代洗衣区 / 卫生间干区'], ['room-b', 'B 公寓生活阳台'], ['room-c', 'C 温暖简约家居洗衣角'], ['studio-dark', '暗场商业棚（同母版）'], ['studio-dark-stage', '暗场 · 展示台亮起'], ['studio-white', '极简白色摄影棚']] },
    { key: 'exposure', label: '曝光倍数', type: 'number', min: 0.5, max: 1.6, step: 0.05, hint: '仅家居场景；1 = 标定值' },
    { key: 'towels', label: '毛巾', type: 'bool' }, { key: 'basket', label: '衣篮', type: 'bool' }, { key: 'shelf', label: '层板', type: 'bool' }, { key: 'plant', label: '绿植', type: 'bool' }, { key: 'bins', label: '分类收纳筐', type: 'bool' },
  ] },
  { type: 'light', kind: 'sweep', name: '光线扫过', len: 2, params: { strength: 1, dir: 'lr' }, fields: [{ key: 'strength', label: '强度', type: 'number', min: 0, max: 3, step: 0.1 }, { key: 'dir', label: '方向', type: 'select', options: [['lr', '左→右'], ['rl', '右→左']] }] },
  { type: 'light', kind: 'rim', name: '轮廓光增强', len: 3, params: { intensity: 1.6 }, fields: [{ key: 'intensity', label: '倍数', type: 'number', min: 0, max: 4, step: 0.1 }] },

  { type: 'caption', kind: 'hook', name: '开场大标题', len: 3, params: { text: '标题', sub: '副标题' }, fields: [{ key: 'text', label: '标题', type: 'text' }, { key: 'sub', label: '副标题', type: 'text' }] },
  { type: 'caption', kind: 'lower', name: '功能字幕', len: 3, params: { text: '字幕', sub: '' }, fields: [{ key: 'text', label: '主字幕', type: 'text' }, { key: 'sub', label: '副字幕', type: 'text' }] },
  { type: 'caption', kind: 'badge', name: '角标', len: 3, params: { text: '洗烘一体' }, fields: [{ key: 'text', label: '文字', type: 'text' }] },
  { type: 'caption', kind: 'end', name: '收尾标题', len: 3, params: { text: '0.7kg 洗烘一体', sub: '' }, fields: [{ key: 'text', label: '标题', type: 'text' }, { key: 'sub', label: '副标题', type: 'text' }] },

  { type: 'voice', kind: 'tts', name: '旁白配音', len: 3, params: {}, fields: [], dev: '已停用：2026-10-16 起不做解说版' },

  ...([['tap', '面板点击'], ['lid', '上盖开合'], ['water', '进水水流'], ['wash', '洗涤水声'], ['spin', '脱水运转'], ['fan', '烘干风声'], ['heat', '加热低鸣'], ['whoosh', '转场呼啸'], ['chime', '收尾提示音']] as const).map(([kind, name]) => ({
    type: 'sfx' as const, kind, name, len: ['tap', 'lid', 'whoosh', 'chime'].includes(kind) ? 1 : 3, params: { gain: 0.6 },
    fields: [{ key: 'gain', label: '音量', type: 'number' as const, min: 0, max: 1.5, step: 0.05 }],
  })),
  { type: 'music', kind: 'music', name: '背景音乐', len: 15, params: { preset: 'calm-tech', gain: 0.55, fadeIn: 0.6, fadeOut: 1.4 }, fields: [{ key: 'preset', label: '曲风', type: 'select', options: [['calm-tech', '科技舒缓'], ['bright', '明快轻盈']] }, { key: 'gain', label: '音量', type: 'number', min: 0, max: 1.2, step: 0.05 }, { key: 'fadeIn', label: '淡入 s', type: 'number', step: 0.1 }, { key: 'fadeOut', label: '淡出 s', type: 'number', step: 0.1 }] },
];

export const libItem = (type: TrackType, kind: string) => LIBRARY.find((x) => x.type === type && x.kind === kind);
export const TRACK_LABEL: Record<TrackType, string> = { camera: '镜头', product: '产品动画', fx: '功能动画', scene: '场景', light: '灯光', caption: '字幕', voice: '旁白', sfx: '音效', music: '背景音乐' };
export const TRACK_COLOR: Record<TrackType, string> = { camera: '#4c8dff', product: '#2fbf8f', fx: '#ff7a3d', scene: '#8c7cff', light: '#e6c14a', caption: '#e8e9ec', voice: '#666', sfx: '#3fc5d9', music: '#d65db1' };
