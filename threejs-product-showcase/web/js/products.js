// 三款产品适配器：把“语义角色”接到 parts_map 里的真实零件 ID（source_group_id），并定义
// 视图预设（实体 / 结构示意）、时间轴通道及其默认值、示意特效。不虚构任何节点名或内部结构。
import * as THREE from 'three';
import { createFx } from './fx.js';

const LOOK_CH = { lookExposure: 1, lookKey: 1, lookRim: 1, lookFill: 1, lookEnv: 1, lookEnvRot: 0, lookBlob: 1, ghostGain: 1 };

function flatGroups(map) {
  const g = {};
  for (const [name, v] of Object.entries(map.groups || {})) {
    if (Array.isArray(v)) g[name] = v;
    else for (const [k, ids] of Object.entries(v)) g[`${name}_${k}`] = ids;
  }
  return g;
}

// —— 配色（导演补丁 08）：只替换白名单外壳零件上“机身色”子网格的材质副本；黑玻璃/不锈钢/提升筋/屏幕/橡胶/饰件都不动。
// 灰色取 A 款实拍（哑光中灰塑料）同一配方，三款一致；白色各取已有校色。均为预览示意，尚未按新实物色卡校准。
const lin = (r, g, b) => new THREE.Color().setRGB(r, g, b, THREE.LinearSRGBColorSpace);
export const PALETTE = {
  gray: { color: new THREE.Color('#626468'), roughness: 0.5, metalness: 0.05, clearcoat: 0.16, clearcoatRoughness: 0.42 },   // 哑光塑料，不是镀铬/金属漆
  whiteA: { color: lin(0.83, 0.83, 0.835), roughness: 0.44, metalness: 0, clearcoat: 0.2, clearcoatRoughness: 0.32 },
  whiteB: { color: lin(0.85, 0.835, 0.81), roughness: 0.42, metalness: 0, clearcoat: 0.2, clearcoatRoughness: 0.3 },        // 用户 11/03 实拍校色（暖白缎面）
  whiteC: { color: lin(0.81, 0.79, 0.795), roughness: 0.34, metalness: 0, clearcoat: 0.35, clearcoatRoughness: 0.22 },
};
function shellMaterial(name, spec) {
  return new THREE.MeshPhysicalMaterial({ name, side: THREE.DoubleSide, ...spec, color: spec.color.clone() });
}
// 白名单零件里角色属于 roles 的子网格（多材质零件只取机身色那一块）
function shellMeshes(P, ids, roles) {
  const set = new Set(ids), out = [];
  for (const m of P.meshes) if (set.has(m.userData.partId) && roles.includes(m.userData.role)) out.push(m);
  return out;
}

function boxOf(P, display, ids) {
  display.updateMatrixWorld(true);
  const b = new THREE.Box3();
  for (const id of ids) { const o = P.parts.get(id); if (!o) throw new Error('量取包围盒时零件不存在 g' + id); b.expandByObject(o); }
  return b;
}
const center = (b) => b.getCenter(new THREE.Vector3());

function ground(ctx, lift = 0) {
  // 展示父组：底面落到 y=0（或抬升 lift）。产品坐标系内部不变。
  const { display, box0 } = ctx;
  display.position.y = -box0.min.y + lift;
  display.updateMatrixWorld(true);
  const b = box0.clone().translate(new THREE.Vector3(0, display.position.y, 0));
  return b;
}

// ---------------------------------------------------------------- A · 0.7kg 顶开盖波轮
const A = {
  map: 'config/A_parts_map.json', timeline: 'config/timeline_A.json',
  glb: (map) => map.glb.map((u) => u.replace('assets/base/', 'assets/A/')),
  async setup(ctx) {
    const { P, map, stage, display, E } = ctx;
    const box = ground(ctx);
    const size = box.getSize(new THREE.Vector3());
    stage.extras.blob.scale.set(size.x * 1.55, size.z * 1.55, 1);
    stage.extras.blob.position.set(0, 0.0015, 0);
    // 盖内衬 g79 的周边通风槽：原工程的 lid_overlap 修正（已烘进 GLB）按 0.3mm 体素剔除了贴着黑外壳 g71 的面，
    // 槽孔侧壁的顶端因此是锯齿状的；侧壁又被环境光照成亮白，开盖俯看时槽口就呈“碎线”。实拍里槽孔是背光的深色开口。
    // 处理：不删任何面，只把槽孔内部的侧壁三角面拆成单独网格，换成背光的深色（相当于手工遮蔽），可见的内衬表面不动。
    const slotFix = { part: 79, darkened: 0, total: 0, debug: new URLSearchParams(location.search).get('slotdebug') === '1' };
    {
      P.root.updateMatrixWorld(true);
      const inv = new THREE.Matrix4().copy(P.root.matrixWorld).invert();
      const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), n = new THREE.Vector3();
      const cavity = new THREE.MeshStandardMaterial({ name: 'lid_slot_cavity', color: slotFix.debug ? '#ff0000' : '#17181a', roughness: 0.9, metalness: 0, envMapIntensity: 0.15, side: THREE.DoubleSide });
      const SL = { xMin: 0.0895, xMax: 0.1035, yMin: 0.3108, zMin: -0.092, zMax: 0.086 }; // 槽带范围（闭盖产品坐标，米；由 g79 面片分布量取）
      const list = []; P.parts.get(79).traverse((m) => m.isMesh && list.push(m));
      for (const m of list) {
        const g = m.geometry.index ? m.geometry.toNonIndexed() : m.geometry;
        const M = new THREE.Matrix4().multiplyMatrices(inv, m.matrixWorld);
        const pos = g.attributes.position, nor = g.attributes.normal, keep = [], dark = [];
        const nT = pos.count / 3; slotFix.total += nT;
        for (let t = 0; t < nT; t++) {
          a.fromBufferAttribute(pos, t * 3).applyMatrix4(M); b.fromBufferAttribute(pos, t * 3 + 1).applyMatrix4(M); c.fromBufferAttribute(pos, t * 3 + 2).applyMatrix4(M);
          n.subVectors(b, a).cross(c.clone().sub(a)).normalize();
          const cx = Math.abs((a.x + b.x + c.x) / 3), cy = (a.y + b.y + c.y) / 3, cz = (a.z + b.z + c.z) / 3;
          // 槽带内：侧壁（近竖直）与朝上的残面（只可能从槽孔里看到背面）→ 背光深色；朝下的可见内衬表面保持白色
          (cx > SL.xMin && cx < SL.xMax && cy > SL.yMin && cz > SL.zMin && cz < SL.zMax && n.y > -0.5 ? dark : keep).push(t);
        }
        const take = (ids) => {
          const P2 = new Float32Array(ids.length * 9), N2 = new Float32Array(ids.length * 9);
          ids.forEach((t, k) => { P2.set(pos.array.subarray(t * 9, t * 9 + 9), k * 9); N2.set(nor.array.subarray(t * 9, t * 9 + 9), k * 9); });
          const ng = new THREE.BufferGeometry(); ng.setAttribute('position', new THREE.BufferAttribute(P2, 3)); ng.setAttribute('normal', new THREE.BufferAttribute(N2, 3)); return ng;
        };
        m.geometry = take(keep);
        const dm = new THREE.Mesh(take(dark), cavity);
        dm.userData = { ...m.userData, role: 'lidSlotCavity' }; dm.castShadow = false; dm.receiveShadow = true;
        dm.position.copy(m.position); dm.quaternion.copy(m.quaternion); dm.scale.copy(m.scale);
        m.parent.add(dm); P.meshes.push(dm); slotFix.darkened += dark.length;
      }
    }
    // 上盖玻璃面板（真实丝印版式，代码绘制；本片不点亮）
    const { createPanels } = await import('./lib/panel07.js');
    const panels = await createPanels(P, { ...map.panel, envMap: stage.scene.environment });
    panels.set('lid', { on: false });
    const groups = flatGroups(map);
    groups.shell = [...groups.body, ...groups.base, ...groups.trim_ring_spout, ...groups.feet, ...groups.screws_bosses, ...groups.corner_blocks, ...groups.control_box, ...groups.rear_cord];
    groups.lid_all = map.doors.lid.parts;
    groups.lid_cover = [...groups.lid_glass, ...groups.lid_frame, ...groups.lid_bumpers, ...groups.lid_pins, ...groups.lid_pcb];
    groups.lid_liner = [...groups.lid_inner_shell];
    groups.dry_module = [...groups.dry_fan, ...groups.dry_ptc, ...groups.dry_ptc_housing, ...groups.dry_flaps];
    groups.dry_cover = [85]; // PTC 罩上半（g85）：烘干结构镜头里改为轮廓示意，露出真实 PTC 加热块 g82
    groups.tub = [...groups.outer_tub, ...groups.tub_top_rings];
    groups.basket_all = map.drums.basket.parts;
    groups.underworks = [...groups.suspension, ...groups.motor_shaft, ...groups.drive_flange, ...groups.inlet_elbow, ...groups.inlet_valve, ...groups.level_tube, ...groups.hose_j, ...groups.drain_bellows, ...groups.drain_valve_group, ...groups.sensor, ...groups.misc, ...groups.hinge, ...groups.front_catch];
    groups.heater = [...groups.water_heater, ...groups.water_heater_seal];
    const fx = await createFx(ctx, 'A', { groups, boxOf: (ids) => boxOf(P, display, ids) });
    const anchors = fx.anchors;
    const views = {
      real: {},
      // 结构示意：外壳/上盖/外桶只留菲涅尔轮廓；内桶、桶底加热件、盖内烘干模块保持真实实体
      basket: { ghost: [{ groups: ['shell', 'lid_cover', 'lid_liner'], k: 1 }, { groups: ['tub'], k: 0.55 }], hide: ['dry_module', 'dry_sensor', 'underworks'] },
      heat: { ghost: [{ groups: ['shell', 'lid_cover', 'lid_liner'], k: 1 }, { groups: ['tub'], k: 0.6 }], hide: ['dry_module', 'dry_sensor', 'underworks'] },
      dryLid: { ghost: [{ groups: ['shell', 'lid_cover'], k: 1 }, { groups: ['tub', 'lid_liner', 'dry_cover'], k: 0.6 }], hide: ['dry_sensor', 'underworks'], show: ['dry_ptc'] },
    };
    // 机身 g61：灰色（默认，实拍为哑光中灰塑料）/ 白色（colorAlt=1）。只换 g61；口沿 g60、盖、底座、脚垫保持
    Object.assign(P.materials.bodyGraphite, PALETTE.gray, { color: PALETTE.gray.color.clone() });
    const altWhite = shellMaterial('body_white_variant', PALETTE.whiteA);
    const colorMeshes = shellMeshes(P, [61], ['bodyGraphite']);
    if (!colorMeshes.length) throw new Error('A 配色白名单为空（g61 机身未找到）');
    const channels = { ...LOOK_CH, lidDeg: 0, basketRpm: 0, water: 0, waterSwirl: 0, heatGlow: 0, airflow: 0, airWarm: 1, colorAlt: 0 };
    return {
      groups, views, channels, anchors, info: { box: box.getSize(new THREE.Vector3()).toArray(), slotFix, hiddenUnlessFocus: map.hide_unless_focus, colorWhitelist: { default: 'gray', alt: 'white', parts: [61], meshes: colorMeshes.length }, ...fx.info },
      apply(S) {
        if (S.ch.colorAlt > 0.5 && S.view === 'real') for (const m of colorMeshes) m.material = altWhite;
        P.doors.lid.set(S.ch.lidDeg);
        P.drums.basket.set(S.ang.basket || 0);
        fx.apply(S);
      },
    };
  },
};

// ---------------------------------------------------------------- B · 0.9kg 前开单滚筒
const B = {
  map: 'config/B_parts_map.json', timeline: 'config/timeline_B.json',
  glb: (map) => map.glb.map((u) => u.replace('assets/base/', 'assets/B/')),
  async setup(ctx) {
    const { P, map, stage, display, fps } = ctx;
    // 低矮圆形展台（中性棚拍陈设，不是安装方式）；机身连同展示父组抬到台面上
    const PLINTH_H = 0.035;
    const box = ground(ctx, PLINTH_H);
    const size = box.getSize(new THREE.Vector3());
    const cz = (box.min.z + box.max.z) / 2;
    const plinth = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.3, PLINTH_H, 128), new THREE.MeshPhysicalMaterial({ color: '#efebe4', roughness: 0.5, clearcoat: 0.2, clearcoatRoughness: 0.4, envMapIntensity: 0.7 }));
    plinth.position.set(0, PLINTH_H / 2, cz); plinth.castShadow = true; plinth.receiveShadow = true; stage.set.add(plinth);
    stage.extras.blob.scale.set(0.95, 0.95, 1); stage.extras.blob.position.set(0, 0.0015, cz);
    const blob2 = stage.extras.blob.clone(); blob2.material = stage.extras.blob.material.clone(); blob2.material.opacity = 0.42;
    blob2.scale.set(size.x * 1.25, size.z * 1.2, 1); blob2.position.set(0, PLINTH_H + 0.001, cz); stage.set.add(blob2);
    P.materials.steelDiamond.normalScale.set(0.55, 0.55); P.materials.steelDiamond.aoMapIntensity = 0.5;
    Object.assign(P.materials.doorGlass, { envMap: stage.scene.environment, envMapIntensity: 1.15, roughness: 0.035 });
    // 白色（默认）：用户 11/03 实拍对应的暖白缎面；提升筋/铰链与机身同色。灰色（colorAlt=1）：只换外部主体壳
    for (const k of ['body', 'lifter', 'hingeWhite']) P.materials[k].color.copy(PALETTE.whiteB.color);
    Object.assign(P.materials.body, { roughness: PALETTE.whiteB.roughness, clearcoat: PALETTE.whiteB.clearcoat, clearcoatRoughness: PALETTE.whiteB.clearcoatRoughness });
    const altGray = shellMaterial('body_gray_variant', PALETTE.gray);
    const COLOR_IDS = [0, 19, 5, 37];   // 机壳 g0、前面板 g19、开口面框 g5、后部出风格栅 g37；门内壳 g21、提升筋、铰链保持白色
    const colorMeshes = shellMeshes(P, COLOR_IDS, ['body']);
    if (colorMeshes.length < COLOR_IDS.length) throw new Error('B 配色白名单零件不全');
    const { createPanels, panelStateAt } = await import('./lib/panel_drum.js');
    const panels = createPanels(P, map.panel);
    const groups = flatGroups(map);
    groups.door_all = map.doors.main.parts;
    groups.front = [...groups.front_panel, ...groups.bezel, ...groups.bezel_ring_inner];
    groups.shell = [...groups.cabinet, ...groups.feet, ...groups.outlet_grille];
    groups.drum_all = map.drums.main.parts;
    groups.dry_module = [...groups.fan, ...groups.ptc_cover, ...groups.ptc_block, ...groups.ptc_elbow, ...groups.ptc_plate, ...groups.inlet_flange];
    groups.works = [...groups.control_box, ...groups.motor, ...groups.bearings, ...groups.pump, ...groups.valve, ...groups.hoses, ...groups.blocks, ...groups.bracket_bottom, ...groups.misc, ...groups.blue_light, ...groups.water_ptc, ...groups.water_ptc_seal, ...groups.hinge_block, ...groups.hinge_insert];
    groups.tub = [...groups.outer_tub, ...groups.gasket];
    const fx = await createFx(ctx, 'B', { groups, boxOf: (ids) => boxOf(P, display, ids) });
    const views = {
      real: {},
      drum: { ghost: [{ groups: ['shell', 'front', 'door_all'], k: 1 }, { groups: ['outer_tub'], k: 0.5 }], hide: ['works', 'dry_module', 'gasket'] },
      dry: { ghost: [{ groups: ['shell', 'front', 'door_all'], k: 1 }, { groups: ['outer_tub'], k: 0.55 }], hide: ['works', 'gasket'] },
    };
    const channels = { ...LOOK_CH, doorDeg: 0, drumRpm: 0, clothFrame: -1, water: 0, airflow: 0, airWarm: 1, panelT: -1, colorAlt: 0 };
    const panelTrack = { steps: [], taps: [] };
    return {
      groups, views, channels, anchors: fx.anchors, panelTrack, info: { box: size.toArray(), plinthHeight: PLINTH_H, colorWhitelist: { default: 'white', alt: 'gray', parts: COLOR_IDS, meshes: colorMeshes.length }, ...fx.info },
      setPanelTrack(t) { Object.assign(panelTrack, t); },
      apply(S) {
        if (S.ch.colorAlt > 0.5 && S.view === 'real') for (const m of colorMeshes) m.material = altGray;
        P.doors.main.set(S.ch.doorDeg);
        const cf = S.ch.clothFrame;
        P.drums.main.set(cf >= 0 ? fx.bakedDrumAngle(cf) : (S.ang.drum || 0));
        // 面板：panelT < 0 熄屏；否则按 DS05 面板脚本的绝对时间求值
        const st = S.ch.panelT >= 0 ? fx.panelState(panelStateAt, S.ch.panelT) : { on: false };
        const ghosted = S.view !== 'real';
        panels.set('main', ghosted ? { on: false } : st);
        fx.apply(S);
      },
    };
  },
};

// ---------------------------------------------------------------- C · 上下双滚筒（壁挂）
const C = {
  map: 'config/C_parts_map.json', timeline: 'config/timeline_C.json',
  glb: () => 'assets/C/washer_base.glb',
  detail: (map) => map.detail.map((u) => u.replace('assets/detail/', 'assets/C/detail/')),
  async setup(ctx) {
    const { P, map, stage, display } = ctx;
    const LIFT = stage.extras.wall ? 0.42 : 0; // 机身底面距台面的展示高度（壁挂外观；非安装尺寸承诺）
    const box = ground(ctx, LIFT);
    const size = box.getSize(new THREE.Vector3());
    P.materials.steelDiamond.normalScale.set(0.55, 0.55); P.materials.steelDiamond.aoMapIntensity = 0.5;
    Object.assign(P.materials.doorGlass, { envMap: stage.scene.environment, envMapIntensity: 1.15, roughness: 0.035 });
    // 墙面贴机身背面；台面在下方
    const wallZ = box.min.z - 0.001;
    const blob = stage.extras.blob;
    if (stage.extras.wall) {
      stage.extras.wall.position.set(0, 1.4, wallZ);
      stage.extras.counter.position.set(0, -0.02, wallZ + 0.31);
      stage.extras.cabinet.position.set(0, -0.49, wallZ + 0.29);
      // 接触阴影落在墙上（机身背后一圈柔和压暗）
      blob.rotation.set(0, 0, 0); blob.position.set(0.02, (box.min.y + box.max.y) / 2 - 0.03, wallZ + 0.002);
      blob.scale.set(size.x * 1.7, size.y * 1.32, 1);
    } else blob.scale.set(size.x * 1.5, size.z * 1.5, 1);
    stage.keyLight.shadow.camera.top = 1.5; stage.keyLight.shadow.camera.bottom = -0.6; stage.keyLight.shadow.camera.updateProjectionMatrix();
    stage.keyLight.target.position.set(0, 0.7, 0); stage.rimLight.target.position.set(0, 0.7, 0);
    stage.keyLight.position.set(-1.2, 2.6, 2.4);
    const groups = flatGroups(map);
    for (const k of ['upper', 'lower']) {
      groups[`door_${k}`] = map.doors[k].parts;
      groups[`drum_${k}`] = map.drums[k].parts;
      groups[`tubasm_${k}`] = map.tub_assembly[k];
      const drum = new Set(map.drums[k].parts);
      groups[`tubrest_${k}`] = map.tub_assembly[k].filter((id) => !drum.has(id));
      groups[`front_${k}`] = [...groups[`bezel_${k}`], ...groups[`bezel_screws_${k}`], ...groups[`hinge_block_${k}`], ...groups[`hinge_insert_${k}`], ...groups[`hinge_screws_${k}`]];
    }
    const used = new Set([...map.tub_assembly.upper, ...map.tub_assembly.lower, ...map.doors.upper.parts, ...map.doors.lower.parts, ...groups.front_upper, ...groups.front_lower]);
    groups.shell = [...P.parts.keys()].filter((id) => !used.has(id));
    const fx = await createFx(ctx, 'C', { groups, boxOf: (ids) => boxOf(P, display, ids) });
    const views = {
      real: {},
      upper: { ghost: [{ groups: ['shell', 'front_upper', 'door_upper', 'front_lower'], k: 1 }], hide: ['tubrest_upper', 'tubasm_lower'] },
      lower: { ghost: [{ groups: ['shell', 'front_lower', 'door_lower', 'front_upper'], k: 1 }], hide: ['tubrest_lower', 'tubasm_upper'] },
    };
    // —— 配色：可换色主体 g0、g235（多材质，只换机身色子网格）、面框 g34/g96；门 g21/g238 的白色把手/门内壳、锁舌、黑玻璃、橡胶、钢件、铰链、提升筋保持
    const COLOR_IDS = [0, 235, 34, 96];
    const altGray = shellMaterial('body_gray_variant', PALETTE.gray);
    const colorMeshesV = shellMeshes(P, COLOR_IDS, ['body']);
    if (colorMeshesV.length < COLOR_IDS.length) throw new Error('C 配色白名单零件不全（竖版）');
    // —— 真实横版装配（parts_map.variants.horizontal）：排除 8 项竖版校正、撤销门盖/后壳的竖版固化校正、横版铰链、rear_shell_h，
    // 最后才套 frame（绕正面轴 −90° + 平移）。这是结构适配，不是把竖版整机转 90°。预览只展示关门静止外观，所以桶内细节层不加载。
    const { loadProduct } = await import('./lib/product.js');
    const hv = map.variants.horizontal;
    const mapH = { ...map, variants: { ...map.variants, horizontal: { ...hv, detail: ['assets/C/detail/front_upper.glb', 'assets/C/detail/front_lower.glb', 'assets/C/detail/rear_shell_h.glb'] } } };
    const PH = await loadProduct('assets/C/washer_base.glb', mapH, { useDetail: true, variant: 'horizontal' });
    if (PH.variant.name !== 'horizontal') throw new Error('横版装配未生效');
    const needEx = ['tub_assembly_upper', 'door_fasteners_upper', 'hinge_block_upper', 'bezel_latch_slot_upper', 'tub_assembly_lower', 'door_fasteners_lower', 'hinge_block_lower', 'bezel_latch_slot_lower'];
    for (const id of needEx) if (PH.corrections.includes(id)) throw new Error('横版仍应用了竖版校正 ' + id);
    for (const id of ['undo_door_core_upper', 'undo_door_core_lower', 'undo_rear_shell']) if (!PH.corrections.includes(id)) throw new Error('横版缺少校正 ' + id);
    if (PH.parts.size !== 240) throw new Error('横版零件数量不符 ' + PH.parts.size);
    const hSkipped = (PH.detailReport || []).filter((d) => d.skipped);
    if (hSkipped.length) throw new Error('横版细节层尺寸不符：' + JSON.stringify(hSkipped));
    for (const k of ['steelDiamond']) PH.materials[k].normalScale.set(0.55, 0.55);
    Object.assign(PH.materials.doorGlass, { envMap: stage.scene.environment, envMapIntensity: 1.15, roughness: 0.035 });
    const frameH = new THREE.Group(); frameH.name = 'VARIANT_FRAME_HORIZONTAL';
    frameH.rotation.z = THREE.MathUtils.degToRad(hv.frame.rotate_z_deg); frameH.position.set(...hv.frame.position);
    frameH.add(PH.root);
    const displayH = new THREE.Group(); displayH.name = 'DISPLAY_PARENT_HORIZONTAL'; displayH.add(frameH); stage.scene.add(displayH);
    displayH.updateMatrixWorld(true);
    const boxH = new THREE.Box3(); for (const m of PH.meshes) if (m.visible) boxH.expandByObject(m);
    displayH.position.set(-(boxH.min.x + boxH.max.x) / 2, -boxH.min.y, 0);   // 展示父组：水平居中、底面落在棚内地台
    displayH.updateMatrixWorld(true);
    const sizeH = boxH.getSize(new THREE.Vector3());
    const colorMeshesH = shellMeshes(PH, COLOR_IDS, ['body']);
    if (colorMeshesH.length < COLOR_IDS.length) throw new Error('C 配色白名单零件不全（横版）');
    const blobV = { rot: blob.rotation.clone(), pos: blob.position.clone(), scale: blob.scale.clone() };
    const hz = (boxH.min.z + boxH.max.z) / 2;
    const keyV = { pos: stage.keyLight.position.clone(), tgt: stage.keyLight.target.position.clone() };
    const channels = { ...LOOK_CH, doorUpperDeg: 0, doorLowerDeg: 0, drumUpperRpm: 0, drumLowerRpm: 0, waterUpper: 0, focusUpper: 0, focusLower: 0, colorAlt: 0, variantH: 0 };
    return {
      groups, views, channels, anchors: fx.anchors, extraRoots: [displayH],
      info: { box: size.toArray(), lift: LIFT, wallZ, ...fx.info,
        colorWhitelist: { default: 'white', alt: 'gray', parts: COLOR_IDS, meshesVertical: colorMeshesV.length, meshesHorizontal: colorMeshesH.length },
        horizontal: { parts: PH.parts.size, corrections: PH.corrections, detail: PH.detailReport, box: sizeH.toArray(), frame: hv.frame, hinge: { upper: hv.doors.upper.hinge, lower: hv.doors.lower.hinge }, displayPosition: displayH.position.toArray(), status: hv.status } },
      apply(S) {
        const H = S.ch.variantH > 0.5;
        // 两个实例与两套布景每帧都显式设置（不依赖上一帧）
        display.visible = !H; displayH.visible = H;
        if (stage.extras.wall) {
          stage.extras.wall.visible = stage.extras.counter.visible = stage.extras.cabinet.visible = !H;
          stage.extras.floor.visible = H;
          if (H) { blob.rotation.set(-Math.PI / 2, 0, 0); blob.position.set(0, 0.0015, hz); blob.scale.set(sizeH.x * 1.28, sizeH.z * 1.5, 1); stage.keyLight.position.set(-1.3, 2.3, 2.2); stage.keyLight.target.position.set(0, 0.16, 0); }
          else { blob.rotation.copy(blobV.rot); blob.position.copy(blobV.pos); blob.scale.copy(blobV.scale); stage.keyLight.position.copy(keyV.pos); stage.keyLight.target.position.copy(keyV.tgt); }
          stage.keyLight.target.updateMatrixWorld();
        }
        if (S.ch.colorAlt > 0.5 && S.view === 'real') for (const m of (H ? colorMeshesH : colorMeshesV)) m.material = altGray;
        P.doors.upper.set(S.ch.doorUpperDeg); P.doors.lower.set(S.ch.doorLowerDeg);
        P.drums.upper.set(S.ang.drumUpper || 0); P.drums.lower.set(S.ang.drumLower || 0);
        for (const d of Object.values(PH.doors)) d.set(0);
        for (const d of Object.values(PH.drums)) d.set(0);
        fx.apply(S);
      },
    };
  },
};

export const ADAPTERS = { A, B, C };
