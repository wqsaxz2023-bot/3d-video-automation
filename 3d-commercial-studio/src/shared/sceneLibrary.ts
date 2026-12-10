// 场景库（与产品无关，纯数据）：每套场景记录版本、分类、适用产品类别与尺寸范围、摆放锚点/接触平面、可用台面与净空、
// 相机活动范围、按产品尺寸计算的机位（全景/中景/特写/英雄/收尾）与三种画幅构图说明。产品放在锚点原点（底面接触 y=0）。
// 机位不写死任何产品尺寸：距离 = max(minDist, distK × 产品包围半径 R)，目标高度 = tk × 产品高度 H；超出房间时自动拉近并提示。
import type { AspectId } from './types';

export type Placement = 'counter' | 'floor' | 'ground' | 'pedestal';
export type SceneStatus = 'implemented' | 'rendered' | 'pending';
export interface CamRig { az: number; el: number; distK: number; minDist: number; tk: number; fov: number }
export interface CamShot { from: CamRig; to: CamRig; ease?: 'linear' | 'inOut' | 'out' | 'in' }
export type ShotKey = 'wide' | 'mid' | 'close' | 'hero' | 'end';
export const SHOT_NAMES: Record<ShotKey, string> = { wide: '全景（环境建立）', mid: '中景（产品与环境）', close: '特写（材质）', hero: '英雄镜头', end: '收尾' };

import roomAReal from '../../library/scenes/realistic/room-a_realistic-v1.json';
import roomAReal2 from '../../library/scenes/realistic/room-a_realistic-v2.json';
import roomBReal from '../../library/scenes/realistic/room-b_realistic-v1.json';
import roomCReal from '../../library/scenes/realistic/room-c_realistic-v1.json';
import roomAReal3 from '../../library/scenes/realistic/room-a_realistic-v3.json';
import roomBReal2 from '../../library/scenes/realistic/room-b_realistic-v2.json';
import roomCReal2 from '../../library/scenes/realistic/room-c_realistic-v2.json';
import type { PhotoCam } from './photoCam';

/** 写实版机位：photo cam（焦距/水平俯仰/位移，与 Blender Cycles 同一定义）；refDims = 机位设计时的产品尺寸 */
export interface PhotoShots { config: string; renderer: string; refDims: { w: number; d: number; h: number }; shots: Partial<Record<ShotKey, { from: PhotoCam; to?: PhotoCam; ease?: string }>>; functionScene?: string; /** 10-20：Cycles 场景镜头与 Three.js 功能镜头的交界一律硬切（跨渲染器叠化在不同机位间会出现产品重影）；旧版本不设，保持原叠化 */ crossCut?: boolean; /** 10-21：所有镜头之间硬切（同渲染器叠化在不同机位间同样出现产品重影），且硬切边界上的功能效果不淡入淡出；旧版本不设 */ allCut?: boolean }

export interface SceneDef {
  id: string;
  version: string;
  name: string;
  short: string; // 字母编号
  category: '家居室内' | '摄影棚' | '展示空间' | '户外';
  builder: string; // 引擎构建器
  productCategories: string[];
  sizeRange: { maxW: number; maxD: number; maxH: number; note: string };
  placement: { type: Placement; surfaceX: [number, number]; surfaceZ: [number, number]; backGap: number; clearanceH: number; desc: string };
  camBounds: { x: [number, number]; y: [number, number]; z: [number, number] };
  cameras: Record<ShotKey, CamShot>;
  aspects: Record<AspectId, string>;
  lighting: string;
  props: string[];
  thumbnail: string;
  notes?: string;
  photo?: PhotoShots; // 有则场景机位走 photo cam，成片由 photo.renderer 渲染
}

const rig = (az: number, el: number, distK: number, minDist: number, tk: number, fov: number): CamRig => ({ az, el, distK, minDist, tk, fov });
/** 室内台面场景通用机位（由 A 场景对 0.7kg 的手调机位换算为产品尺寸比例：R≈0.284m、H≈0.339m） */
const COUNTER_CAMS: Record<ShotKey, CamShot> = {
  wide: { from: rig(25, 21, 7.0, 1.7, 1.15, 36), to: rig(23, 19, 5.8, 1.4, 1.05, 36), ease: 'out' },
  mid: { from: rig(-40, 12.7, 3.7, 0.75, 0.5, 28), to: rig(-14, 10.7, 3.6, 0.75, 0.5, 28), ease: 'inOut' },
  close: { from: rig(38, 20, 2.2, 0.45, 0.86, 30), to: rig(34, 21, 1.7, 0.36, 0.88, 30), ease: 'linear' },
  hero: { from: rig(-30, 10.5, 6.7, 1.4, 0.44, 32), to: rig(-26, 11, 5.4, 1.15, 0.44, 32), ease: 'out' },
  end: { from: rig(18, 10.4, 5.9, 1.25, 0.47, 32), to: rig(17, 10.6, 5.4, 1.15, 0.47, 32), ease: 'out' },
};
const STUDIO_CAMS: Record<ShotKey, CamShot> = {
  wide: { from: rig(-34, 8, 4.4, 0.9, 0.55, 30), to: rig(-24, 9, 4.0, 0.85, 0.55, 30), ease: 'out' },
  mid: { from: rig(-40, 12, 3.4, 0.7, 0.5, 28), to: rig(-12, 11, 3.3, 0.7, 0.5, 28) },
  close: { from: rig(38, 20, 2.2, 0.45, 0.86, 30), to: rig(34, 21, 1.7, 0.36, 0.88, 30), ease: 'linear' },
  hero: { from: rig(-30, 7, 4.2, 0.9, 0.5, 30), to: rig(-22, 8, 3.8, 0.85, 0.5, 30), ease: 'out' },
  end: { from: rig(24, 12, 4.4, 0.95, 0.5, 30), to: rig(20, 12, 4.1, 0.9, 0.5, 30), ease: 'out' },
};
const FLOOR_CAMS: Record<ShotKey, CamShot> = {
  wide: { from: rig(28, 14, 6.5, 2.6, 0.42, 36), to: rig(24, 13, 5.6, 2.2, 0.42, 36), ease: 'out' },
  mid: { from: rig(-38, 12, 3.6, 1.2, 0.5, 30), to: rig(-12, 11, 3.4, 1.15, 0.5, 30) },
  close: { from: rig(36, 16, 2.0, 0.7, 0.8, 30), to: rig(32, 17, 1.7, 0.6, 0.82, 30), ease: 'linear' },
  hero: { from: rig(-30, 9, 5.0, 2.0, 0.45, 34), to: rig(-24, 10, 4.4, 1.8, 0.45, 34), ease: 'out' },
  end: { from: rig(20, 10, 5.0, 2.0, 0.47, 34), to: rig(18, 10, 4.6, 1.8, 0.47, 34), ease: 'out' },
};
const GROUND_CAMS: Record<ShotKey, CamShot> = {
  wide: { from: rig(32, 16, 5.5, 4.0, 0.35, 40), to: rig(26, 14, 4.8, 3.4, 0.35, 40), ease: 'out' },
  mid: { from: rig(-45, 12, 3.2, 2.2, 0.45, 32), to: rig(-15, 10, 3.0, 2.0, 0.45, 32) },
  close: { from: rig(40, 14, 1.8, 1.1, 0.6, 30), to: rig(34, 15, 1.6, 1.0, 0.62, 30), ease: 'linear' },
  hero: { from: rig(-28, 6, 4.0, 2.6, 0.4, 34), to: rig(-20, 7, 3.6, 2.4, 0.4, 34), ease: 'out' },
  end: { from: rig(22, 9, 4.2, 2.8, 0.42, 36), to: rig(18, 9, 3.9, 2.6, 0.42, 36), ease: 'out' },
};
const ASPECT_NOTES: Record<AspectId, string> = {
  '9:16': '竖屏：产品约占画宽 3/4，偏上构图让出底部字幕区；全景保留台面与墙面纵深',
  '1:1': '方屏：产品居中略低，上方留标题位；全景收窄到台面与一侧道具',
  '3:4': '竖版：介于两者之间，道具保留一侧',
  '16:9': '横屏：环境横向展开，产品位于三分线，道具在另一侧',
};
const INDOOR_SMALL = ['mini-washer', 'small-appliance'];

export const SCENE_LIBRARY: SceneDef[] = [
  {
    id: 'room-a', version: 'room-a@1', short: 'A', name: '现代洗衣区 / 卫生间干区', category: '家居室内', builder: 'room-a',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.7, maxD: 0.5, maxH: 1.2, note: '台面宽 1.7m、深 0.62m；产品左右需留 ≥0.2m 给道具' },
    placement: { type: 'counter', surfaceX: [-0.83, 0.83], surfaceZ: [-0.3, 0.3], backGap: 0.14, clearanceH: 1.7, desc: '哑光石材台面中央，背面离墙 ≥14cm' },
    camBounds: { x: [-1.15, 3], y: [-0.7, 1.65], z: [0.05, 3] },
    cameras: COUNTER_CAMS, aspects: ASPECT_NOTES,
    lighting: '左侧磨砂窗柔光（暖白）+ 天光 + 房间反射环境；接触阴影', props: ['层板 ×2', '毛巾（层板/台面）', '绿植', '编织衣篮'], thumbnail: 'library/scenes/thumbs/room-a.jpg',
  },
  {
    id: 'room-a-real', version: (roomAReal as any).version, short: 'A★', name: 'A 现代洗衣区 · 写实版 realistic-v1', category: '家居室内', builder: 'room-a-real',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.7, maxD: 0.5, maxH: 1.0, note: '台面 2.05m（左端到墙、右端到高柜），深 0.62m；层板在左侧 x≤−0.42m' },
    placement: { type: 'counter', surfaceX: [-1.18, 0.83], surfaceZ: [-0.3, 0.3], backGap: 0.14, clearanceH: 1.6, desc: '30mm 石英台面，产品居原点，背面离墙 ≥14cm' },
    camBounds: { x: [-1.15, 1.4], y: [-0.8, 1.6], z: [0.05, 4.1] },
    cameras: COUNTER_CAMS, aspects: ASPECT_NOTES,
    lighting: '左墙磨砂窗大面积漫射日光（6200K）+ 墙面间接反弹 + 相机侧弱暖补光；Cycles 全局光照、AgX', props: ['橡木层板 ×2', '折叠毛巾（层板/台面）', '编织衣篮', '琥珀玻璃瓶', '陶瓷罐'], thumbnail: 'library/scenes/thumbs/room-a-real.jpg',
    notes: '写实版：成片由 Blender Cycles 渲染（blender/realistic/），编辑器里是同布局轻量预览；旧版 room-a@1 保留',
    photo: { config: 'library/scenes/realistic/room-a_realistic-v1.json', renderer: (roomAReal as any).renderer, refDims: (roomAReal as any).refDims, shots: (roomAReal as any).shots },
  },
  {
    id: 'room-a-real2', version: (roomAReal2 as any).version, short: 'A★2', name: 'A 现代洗衣区 · 写实版 realistic-v2', category: '家居室内', builder: 'room-a-real2',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.6, maxD: 0.5, maxH: 1.0, note: '台面 2.05m；左侧毛巾/按压瓶在 x≤−0.33m，右侧衣篮在 x≥0.35m，产品宽需 ≤0.6m' },
    placement: { type: 'counter', surfaceX: [-1.18, 0.83], surfaceZ: [-0.3, 0.3], backGap: 0.14, clearanceH: 1.6, desc: '30mm 石英台面，产品居原点，背面离墙 ≥14cm' },
    camBounds: { x: [-1.15, 1.4], y: [-0.8, 1.6], z: [0.05, 4.1] },
    cameras: COUNTER_CAMS, aspects: ASPECT_NOTES,
    lighting: '真实天光：Poly Haven CC0 实拍 HDRI（窗外）+ 太阳斜射 + 相机侧暖色补光；Cycles 全局光照、AgX、白平衡 6000K', props: ['橡木层板 ×2（真实木纹 + 端面）', '毛巾三种折法', '扫描藤编衣篮', '陶瓷按压瓶', '扫描芦荟盆栽'], thumbnail: 'library/scenes/thumbs/room-a-real2.jpg',
    notes: '写实版 v2：场景镜头 Cycles 渲染；功能镜头统一为“剖面示意 · 暖白”（cutaway-warm）。v1 保留',
    photo: { config: 'library/scenes/realistic/room-a_realistic-v2.json', renderer: (roomAReal2 as any).renderer, refDims: (roomAReal2 as any).refDims, shots: (roomAReal2 as any).shots, functionScene: 'cutaway-warm' },
  },
  {
    id: 'room-a-real3', version: (roomAReal3 as any).version, short: 'A★3', name: 'A 现代洗衣区 · 写实版 realistic-v3', category: '家居室内', builder: 'room-a-real3',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.6, maxD: 0.5, maxH: 1.0, note: '台面 2.05m；左侧毛巾/按压瓶在 x≤−0.33m，右侧衣篮在 x≥0.35m，产品宽需 ≤0.6m' },
    placement: { type: 'counter', surfaceX: [-1.18, 0.83], surfaceZ: [-0.3, 0.3], backGap: 0.14, clearanceH: 1.6, desc: '30mm 石英台面，产品居原点，背面离墙 ≥14cm' },
    camBounds: { x: [-1.15, 1.4], y: [-0.8, 1.6], z: [0.05, 4.1] },
    cameras: COUNTER_CAMS, aspects: ASPECT_NOTES,
    lighting: '真实天光：Poly Haven CC0 实拍 HDRI（窗外）+ 太阳斜射 + 相机侧暖色补光；Cycles 全局光照、AgX、白平衡 6000K', props: ['橡木层板 ×2（真实木纹 + 端面）', '毛巾三种折法', '扫描藤编衣篮', '陶瓷按压瓶', '扫描芦荟盆栽'], thumbnail: 'library/scenes/thumbs/room-a-real3.jpg',
    notes: '写实版 v3（用户 10-20 二次审核）：实拍校准缎面漆、毛巾真实厚度+绒面、台面去污点；v1/v2 可回退',
    photo: { config: 'library/scenes/realistic/room-a_realistic-v3.json', renderer: (roomAReal3 as any).renderer, refDims: (roomAReal3 as any).refDims, shots: (roomAReal3 as any).shots, functionScene: 'cutaway-warm', crossCut: true, allCut: true },
  },
  {
    id: 'room-b-real', version: (roomBReal as any).version, short: 'B★', name: 'B 公寓封闭阳台 · 写实版 realistic-v1', category: '家居室内', builder: 'room-b-real',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.6, maxD: 0.5, maxH: 1.2, note: '洗衣柜台面 1.72m，窗台矮墙高出台面 0.12m；左侧毛巾/按压瓶 x≤−0.37m，右侧衣篮/盆栽 x≥0.36m' },
    placement: { type: 'counter', surfaceX: [-0.85, 0.85], surfaceZ: [-0.28, 0.3], backGap: 0.14, clearanceH: 1.3, desc: '白石英台面中央，背靠阳台推拉窗' },
    camBounds: { x: [-1.4, 1.6], y: [-0.8, 1.6], z: [0.05, 2.5] },
    cameras: COUNTER_CAMS, aspects: ASPECT_NOTES,
    lighting: '整面推拉窗：CC0 实拍 HDRI 窗外天光 + 太阳 + 门户；客厅门洞方向补光；Cycles、AgX', props: ['毛巾', '陶瓷按压瓶', '扫描藤编衣篮', '扫描芦荟', '升降晾衣杆与衣架'], thumbnail: 'library/scenes/thumbs/room-b-real.jpg',
    notes: '写实版 v1（可回退）：成片 Cycles；编辑器预览 B2 = 与 Cycles 同布局/道具/机位的实时近似（光照为近似）', photo: { config: 'library/scenes/realistic/room-b_realistic-v1.json', renderer: (roomBReal as any).renderer, refDims: (roomBReal as any).refDims, shots: (roomBReal as any).shots, functionScene: 'cutaway-warm' },
  },
  {
    id: 'room-b-real2', version: (roomBReal2 as any).version, short: 'B★2', name: 'B 公寓封闭阳台 · 写实版 realistic-v2', category: '家居室内', builder: 'room-b-real2',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.6, maxD: 0.5, maxH: 1.2, note: '洗衣柜台面 1.72m，窗台矮墙高出台面 0.12m；左侧毛巾/按压瓶 x≤−0.37m，右侧衣篮/盆栽 x≥0.36m' },
    placement: { type: 'counter', surfaceX: [-0.85, 0.85], surfaceZ: [-0.28, 0.3], backGap: 0.14, clearanceH: 1.3, desc: '白石英台面中央，背靠阳台推拉窗' },
    camBounds: { x: [-1.4, 1.6], y: [-0.8, 1.6], z: [0.05, 2.5] },
    cameras: COUNTER_CAMS, aspects: ASPECT_NOTES,
    lighting: '整面推拉窗：CC0 实拍 HDRI 窗外天光 + 太阳 + 门户；客厅门洞方向补光；Cycles、AgX', props: ['毛巾', '陶瓷按压瓶', '扫描藤编衣篮', '扫描芦荟', '升降晾衣杆与衣架'], thumbnail: 'library/scenes/thumbs/room-b-real2.jpg',
    notes: '写实版 v2：纱帘压低窗景、产品更大、盖板不反白、毛巾真实厚度+绒面；预览 B3 同布局实时近似；v1 可回退', photo: { config: 'library/scenes/realistic/room-b_realistic-v2.json', renderer: (roomBReal2 as any).renderer, refDims: (roomBReal2 as any).refDims, shots: (roomBReal2 as any).shots, functionScene: 'cutaway-warm', crossCut: true, allCut: true },
  },
  {
    id: 'room-c-real', version: (roomCReal as any).version, short: 'C★', name: 'C 温暖洗衣角 · 写实版 realistic-v1', category: '家居室内', builder: 'room-c-real',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.6, maxD: 0.5, maxH: 1.0, note: '橡木下柜台面 2.25m；层板在左侧 x≤−0.5m' },
    placement: { type: 'counter', surfaceX: [-1.38, 0.84], surfaceZ: [-0.28, 0.3], backGap: 0.14, clearanceH: 1.5, desc: '暖白石英台面，右侧窗射入午后暖阳' },
    camBounds: { x: [-1.3, 1.0], y: [-0.8, 1.6], z: [0.05, 2.7] },
    cameras: COUNTER_CAMS, aspects: ASPECT_NOTES,
    lighting: '右墙窗午后低角度暖阳（4300K）+ CC0 实拍 HDRI 天光 + 相机侧补光；Cycles、AgX、白平衡 5600K', props: ['橡木门板', '橡木层板', '毛巾（三折/对折/卷）', '扫描藤篮', '扫描陶瓷瓶', '扫描芦荟', '陶瓷按压瓶（黄铜泵头）'], thumbnail: 'library/scenes/thumbs/room-c-real.jpg',
    notes: '写实版 v1（可回退）：成片 Cycles；编辑器预览 C2 = 与 Cycles 同布局/道具/机位的实时近似（光照为近似）', photo: { config: 'library/scenes/realistic/room-c_realistic-v1.json', renderer: (roomCReal as any).renderer, refDims: (roomCReal as any).refDims, shots: (roomCReal as any).shots, functionScene: 'cutaway-warm' },
  },
  {
    id: 'room-c-real2', version: (roomCReal2 as any).version, short: 'C★2', name: 'C 温暖洗衣角 · 写实版 realistic-v2', category: '家居室内', builder: 'room-c-real2',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.6, maxD: 0.5, maxH: 1.0, note: '橡木下柜台面 2.25m；层板在左侧 x≤−0.5m' },
    placement: { type: 'counter', surfaceX: [-1.38, 0.84], surfaceZ: [-0.28, 0.3], backGap: 0.14, clearanceH: 1.5, desc: '暖白石英台面，右侧窗射入午后暖阳' },
    camBounds: { x: [-1.3, 1.0], y: [-0.8, 1.6], z: [0.05, 2.7] },
    cameras: COUNTER_CAMS, aspects: ASPECT_NOTES,
    lighting: '右墙窗午后低角度暖阳（4300K）+ CC0 实拍 HDRI 天光 + 相机侧补光；Cycles、AgX、白平衡 5600K', props: ['橡木门板', '橡木层板', '毛巾（三折/对折/卷）', '扫描藤篮', '扫描陶瓷瓶', '扫描芦荟', '陶瓷按压瓶（黄铜泵头）'], thumbnail: 'library/scenes/thumbs/room-c-real2.jpg',
    notes: '写实版 v2：控制曝光/白平衡、毛巾真实厚度+绒面；预览 C2 同布局实时近似；v1 可回退', photo: { config: 'library/scenes/realistic/room-c_realistic-v2.json', renderer: (roomCReal2 as any).renderer, refDims: (roomCReal2 as any).refDims, shots: (roomCReal2 as any).shots, functionScene: 'cutaway-warm', crossCut: true, allCut: true },
  },
  {
    id: 'room-b', version: 'room-b@1', short: 'B', name: '公寓生活阳台（日光）', category: '家居室内', builder: 'room-b',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.7, maxD: 0.5, maxH: 1.2, note: '收纳柜台面宽 1.5m；窗台高度以上为窗户' },
    placement: { type: 'counter', surfaceX: [-0.73, 0.73], surfaceZ: [-0.32, 0.28], backGap: 0.15, clearanceH: 1.4, desc: '白色收纳柜石英台面中央，窗前' },
    camBounds: { x: [-1.85, 3], y: [-0.7, 1.7], z: [0.05, 3] },
    cameras: COUNTER_CAMS, aspects: ASPECT_NOTES,
    lighting: '窗外柔和日光（逆光暖白）+ 窗框投影 + 天光补光', props: ['落地绿植', '毛巾', '落地衣篮'], thumbnail: 'library/scenes/thumbs/room-b.jpg',
  },
  {
    id: 'room-c', version: 'room-c@1', short: 'C', name: '温暖简约家居洗衣角', category: '家居室内', builder: 'room-c',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.6, maxD: 0.5, maxH: 0.9, note: '上层板距台面 1.0m（产品连开盖需 ≤0.95m）；收纳层板在左侧 x≤−0.32m，产品宽需 ≤0.6m' },
    placement: { type: 'counter', surfaceX: [-0.78, 0.78], surfaceZ: [-0.32, 0.27], backGap: 0.15, clearanceH: 0.98, desc: '橡木柜暖白台面中央，左侧层板放分类收纳筐' },
    camBounds: { x: [-3, 1.2], y: [-0.7, 1.75], z: [0.05, 3] },
    cameras: { ...COUNTER_CAMS, hero: { from: rig(30, 10.5, 6.7, 1.4, 0.44, 32), to: rig(24, 11, 5.4, 1.15, 0.44, 32), ease: 'out' } }, aspects: ASPECT_NOTES,
    lighting: '右侧窗口暖光 + 暖色天光，低对比', props: ['木层板 ×2', '分类收纳筐 ×3', '毛巾', '绿植', '落地衣篮'], thumbnail: 'library/scenes/thumbs/room-c.jpg',
  },
  {
    id: 'studio-white', version: 'studio-white@1', short: 'D', name: '极简白棚', category: '摄影棚', builder: 'studio-white',
    productCategories: ['mini-washer', 'small-appliance', 'floor-appliance', 'ride-on-toy'], sizeRange: { maxW: 2.0, maxD: 2.0, maxH: 1.6, note: '无缝背景，尺寸不限（相机随产品退远）' },
    placement: { type: 'floor', surfaceX: [-2, 2], surfaceZ: [-2, 2], backGap: 0, clearanceH: 5, desc: '无缝白地面' },
    camBounds: { x: [-6, 6], y: [-0.3, 4], z: [-6, 6] }, cameras: STUDIO_CAMS, aspects: ASPECT_NOTES,
    lighting: '大顶光 + 侧条灯 + 阴影捕捉地面', props: [], thumbnail: 'library/scenes/thumbs/studio-white.jpg',
  },
  {
    id: 'studio-dark', version: 'studio-dark@3', short: 'E', name: '高级黑棚（同 60 秒母版）', category: '摄影棚', builder: 'studio-dark',
    productCategories: ['mini-washer', 'small-appliance', 'floor-appliance'], sizeRange: { maxW: 0.66, maxD: 0.66, maxH: 1.4, note: '圆台半径 0.34m，产品占地需在圆台内' },
    placement: { type: 'pedestal', surfaceX: [-0.33, 0.33], surfaceZ: [-0.33, 0.33], backGap: 0, clearanceH: 5, desc: '黑色圆台台面' },
    camBounds: { x: [-6, 6], y: [-0.3, 4], z: [-6, 6] }, cameras: STUDIO_CAMS, aspects: ASPECT_NOTES,
    lighting: 'Blender 母版布光：后方冷白轮廓灯条、前左主光、细条扫光、发光边环；配色按用户 10-19 截图校准', props: ['圆台 + 发光边环'], thumbnail: 'library/scenes/thumbs/studio-dark.jpg',
  },
  {
    id: 'studio-concrete', version: 'studio-concrete@1', short: 'F', name: '暖灰水泥棚', category: '摄影棚', builder: 'studio-concrete',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.85, maxD: 0.5, maxH: 1.6, note: '水泥展台 0.9×0.52m，台面高 0.45m' },
    placement: { type: 'counter', surfaceX: [-0.45, 0.45], surfaceZ: [-0.26, 0.26], backGap: 0, clearanceH: 3, desc: '弧形水泥背景前的水泥展台台面' },
    camBounds: { x: [-4, 4], y: [-0.4, 3], z: [-1.0, 5] }, cameras: STUDIO_CAMS, aspects: ASPECT_NOTES,
    lighting: '左前上方暖色柔光 + 弧形背景漫反射，低饱和暖灰', props: ['水泥方块 ×2', '陶瓷花器与干枝'], thumbnail: 'library/scenes/thumbs/studio-concrete.jpg',
  },
  {
    id: 'tabletop-wood', version: 'tabletop-wood@1', short: 'G', name: '木质家居台面', category: '家居室内', builder: 'tabletop-wood',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.7, maxD: 0.6, maxH: 1.5, note: '胡桃木桌面 1.5×0.76m，桌高 0.75m' },
    placement: { type: 'counter', surfaceX: [-0.75, 0.75], surfaceZ: [-0.38, 0.38], backGap: 0, clearanceH: 2.2, desc: '胡桃木桌面中央，客厅虚化背景' },
    camBounds: { x: [-2.5, 3], y: [-0.6, 2.2], z: [-1.4, 4] }, cameras: COUNTER_CAMS, aspects: ASPECT_NOTES,
    lighting: '左侧大窗暖光 + 落地灯暖色点缀，客厅纵深', props: ['水杯与书', '小盆栽', '沙发/挂画/落地灯（背景）'], thumbnail: 'library/scenes/thumbs/tabletop-wood.jpg',
  },
  {
    id: 'laundry-small', version: 'laundry-small@1', short: 'H', name: '小户型独立洗衣间', category: '家居室内', builder: 'laundry-small',
    productCategories: INDOOR_SMALL, sizeRange: { maxW: 0.6, maxD: 0.5, maxH: 0.7, note: '房间净宽 1.56m；右上吊柜底 0.75m，产品连开盖需 ≤0.7m' },
    placement: { type: 'counter', surfaceX: [-0.76, 0.76], surfaceZ: [-0.3, 0.28], backGap: 0.14, clearanceH: 0.72, desc: '窄间通长台面中央，背面离墙 ≥14cm' },
    camBounds: { x: [-0.72, 0.72], y: [-0.8, 1.55], z: [0.05, 2.8] }, cameras: { ...COUNTER_CAMS, wide: { from: rig(14, 21, 7.0, 1.7, 1.15, 40), to: rig(12, 19, 5.8, 1.4, 1.05, 40), ease: 'out' }, hero: { from: rig(-16, 10.5, 6.7, 1.4, 0.44, 36), to: rig(-12, 11, 5.4, 1.15, 0.44, 36), ease: 'out' } }, aspects: ASPECT_NOTES,
    lighting: '顶部面板灯冷白主光 + 墙面反射，窄间纵深', props: ['右上吊柜', '晾衣杆与衣架', '毛巾', '落地衣篮'], thumbnail: 'library/scenes/thumbs/laundry-small.jpg',
    notes: '相机活动范围被两侧墙限制，宽产品时全景会自动拉近',
  },
  {
    id: 'showroom-floor', version: 'showroom-floor@1', short: 'I', name: '落地家电展示区', category: '展示空间', builder: 'showroom-floor',
    productCategories: ['floor-appliance', 'mini-washer', 'small-appliance'], sizeRange: { maxW: 1.2, maxD: 1.0, maxH: 2.0, note: '展台 1.4×1.1m，高 6cm；落地家电优先' },
    placement: { type: 'floor', surfaceX: [-0.7, 0.7], surfaceZ: [-0.5, 0.6], backGap: 0, clearanceH: 3, desc: '低展台台面，木格栅灯带背墙' },
    camBounds: { x: [-4, 4], y: [-0.05, 3], z: [-1.0, 6] }, cameras: FLOOR_CAMS, aspects: ASPECT_NOTES,
    lighting: '前右上方冷白主光 + 背墙竖向灯带 + 抛光地坪反射', props: ['两侧大盆栽', '木格栅背墙'], thumbnail: 'library/scenes/thumbs/showroom-floor.jpg',
  },
  {
    id: 'outdoor-courtyard', version: 'outdoor-courtyard@1', short: 'J', name: '户外庭院', category: '户外', builder: 'outdoor-courtyard',
    productCategories: ['ride-on-toy'], sizeRange: { maxW: 1.6, maxD: 2.4, maxH: 1.6, note: '石材铺地 14×14m；用于童车/拖拉机/卡丁车（真实模型待接入）' },
    placement: { type: 'ground', surfaceX: [-3, 3], surfaceZ: [-2.2, 4], backGap: 0, clearanceH: 5, desc: '庭院铺地中央，后方矮墙与种植池' },
    camBounds: { x: [-4, 6], y: [0.15, 5], z: [-2.5, 8] }, cameras: GROUND_CAMS, aspects: ASPECT_NOTES,
    lighting: '逆光暖色日光 + 天空光', props: ['矮石墙', '种植池灌木', '树'], thumbnail: 'library/scenes/thumbs/outdoor-courtyard.jpg',
  },
  {
    id: 'outdoor-lawn', version: 'outdoor-lawn@1', short: 'K', name: '公园草地', category: '户外', builder: 'outdoor-lawn',
    productCategories: ['ride-on-toy'], sizeRange: { maxW: 1.6, maxD: 2.4, maxH: 1.6, note: '草坪 40×40m；真实模型待接入' },
    placement: { type: 'ground', surfaceX: [-6, 6], surfaceZ: [-6, 6], backGap: 0, clearanceH: 5, desc: '草坪中央，右侧砾石小径' },
    camBounds: { x: [-8, 8], y: [0.15, 5], z: [-6, 10] }, cameras: GROUND_CAMS, aspects: ASPECT_NOTES,
    lighting: '前右侧阳光 + 天空光 + 草地反光', props: ['远处树林'], thumbnail: 'library/scenes/thumbs/outdoor-lawn.jpg',
  },
  {
    id: 'outdoor-track', version: 'outdoor-track@1', short: 'L', name: '封闭平整骑行展示场地', category: '户外', builder: 'outdoor-track',
    productCategories: ['ride-on-toy'], sizeRange: { maxW: 1.6, maxD: 2.4, maxH: 1.6, note: '沥青场地 18×12m，有围栏；真实模型待接入' },
    placement: { type: 'ground', surfaceX: [-6, 6], surfaceZ: [-3.4, 2.4], backGap: 0, clearanceH: 5, desc: '封闭场地中线附近，锥桶围合' },
    camBounds: { x: [-8, 8], y: [0.15, 5], z: [-5, 9] }, cameras: GROUND_CAMS, aspects: ASPECT_NOTES,
    lighting: '高位日光 + 天空光，地面硬阴影', props: ['锥桶 ×4', '围栏', '远处树'], thumbnail: 'library/scenes/thumbs/outdoor-track.jpg',
  },
];


export const sceneDefById = (id: string) => SCENE_LIBRARY.find((s) => s.id === id);

export interface ProductDims { w: number; d: number; h: number; category: string }
/** 兼容性：类别不符、超出台面/圆台、超出净空 → 不兼容（block）；接近边界 → 提示（warn） */
export function checkCompat(s: SceneDef, p: ProductDims) {
  const issues: { level: 'block' | 'warn'; text: string }[] = [];
  if (!s.productCategories.includes(p.category)) issues.push({ level: 'block', text: `该场景适用于 ${s.productCategories.join(' / ')}，当前产品类别为 ${p.category}` });
  const W = s.placement.surfaceX[1] - s.placement.surfaceX[0], D = s.placement.surfaceZ[1] - s.placement.surfaceZ[0];
  if (p.w > Math.min(W, s.sizeRange.maxW) || p.d > Math.min(D, s.sizeRange.maxD)) issues.push({ level: 'block', text: `产品占地 ${Math.round(p.w * 1000)}×${Math.round(p.d * 1000)}mm 超出可用摆放面 ${Math.round(Math.min(W, s.sizeRange.maxW) * 1000)}×${Math.round(Math.min(D, s.sizeRange.maxD) * 1000)}mm` });
  if (p.h > Math.min(s.placement.clearanceH, s.sizeRange.maxH)) issues.push({ level: 'block', text: `产品高 ${Math.round(p.h * 1000)}mm 超出净空 ${Math.round(Math.min(s.placement.clearanceH, s.sizeRange.maxH) * 1000)}mm` });
  else if (p.h > Math.min(s.placement.clearanceH, s.sizeRange.maxH) * 0.85) issues.push({ level: 'warn', text: '产品接近上方净空，开盖镜头需核对' });
  return { ok: !issues.some((i) => i.level === 'block'), issues };
}

/** 机位：按产品尺寸与场景活动范围求相机位置（u ∈ [0,1]） */
export function sceneCamera(s: SceneDef, shot: ShotKey, u: number, dims: { w: number; d: number; h: number }, adj: { yaw?: number; dist?: number } = {}) {
  const S = s.cameras[shot];
  const R = 0.5 * Math.hypot(dims.w, dims.d, dims.h);
  const k = u;
  const lerp = (a: number, b: number) => a + (b - a) * k;
  const az = ((lerp(S.from.az, S.to.az) + (adj.yaw || 0)) * Math.PI) / 180, el = (lerp(S.from.el, S.to.el) * Math.PI) / 180;
  let dist = Math.max(lerp(S.from.minDist, S.to.minDist), lerp(S.from.distK, S.to.distK) * R) * (adj.dist || 1);
  const target: [number, number, number] = [0, lerp(S.from.tk, S.to.tk) * dims.h, 0];
  const dir: [number, number, number] = [Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el)];
  const B = s.camBounds;
  let clamped = false;
  for (let i = 0; i < 24; i++) {
    const p = [target[0] + dir[0] * dist, target[1] + dir[1] * dist, target[2] + dir[2] * dist];
    if (p[0] >= B.x[0] && p[0] <= B.x[1] && p[1] >= B.y[0] && p[1] <= B.y[1] && p[2] >= B.z[0] && p[2] <= B.z[1]) break;
    dist *= 0.94; clamped = true;
  }
  return { pos: [target[0] + dir[0] * dist, target[1] + dir[1] * dist, target[2] + dir[2] * dist] as [number, number, number], target, fov: lerp(S.from.fov, S.to.fov), clamped };
}
