// @ts-nocheck — 原样移植自 波轮洗衣机0.7kg_功能演示/web/js/materials.js（0.7kg 主图工程定稿配色），不使用 MTL 历史色
// 产品 PBR 材质。0.7kg 波轮：颜色依据产品图与主图工程定稿（石墨灰机身、黑底座、浅灰口沿、黑玻璃盖），不使用 MTL 历史工程色。
import * as THREE from 'three';

const lin = (r, g, b) => new THREE.Color().setRGB(r, g, b, THREE.LinearSRGBColorSpace);

// 机身瓷白：沿用 2026-10-06 实拍校色 GLB 的 baseColorFactor（线性值）
export const BODY_WHITE_LINEAR = [0.81, 0.79, 0.795];

// 不锈钢内桶侧壁菱形压纹（实拍可见；CAD 侧壁为光面多孔圆柱）→ 程序化法线贴图，不改几何
function diamondNormalMap(size = 512, cells = 4) {
  const c = document.createElement('canvas');
  c.width = c.height = size;
  const g = c.getContext('2d');
  const img = g.createImageData(size, size);
  const cell = size / cells;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      // 旋转 45° 的枕形凸起：h = sin(u)·sin(v)
      const u = ((x + y) / cell) * Math.PI;
      const v = ((x - y) / cell) * Math.PI;
      const du = Math.cos(u) * Math.sin(v);
      const dv = Math.sin(u) * Math.cos(v);
      const s = 0.55;
      let nx = -(du + dv) * s, ny = -(du - dv) * s, nz = 1;
      const l = Math.hypot(nx, ny, nz);
      const i = (y * size + x) * 4;
      img.data[i] = (nx / l * 0.5 + 0.5) * 255;
      img.data[i + 1] = (ny / l * 0.5 + 0.5) * 255;
      img.data[i + 2] = (nz / l * 0.5 + 0.5) * 255;
      img.data[i + 3] = 255;
    }
  }
  g.putImageData(img, 0, 0);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.colorSpace = THREE.NoColorSpace;
  t.anisotropy = 8;
  return t;
}

// 菱形压纹的环境遮蔽：凹槽略暗，压纹在均匀反射下也能看出（0.7kg 内桶实拍为明显的菱形格）
function diamondAOMap(size = 512, cells = 4) {
  const c = document.createElement('canvas');
  c.width = c.height = size;
  const g = c.getContext('2d');
  const img = g.createImageData(size, size);
  const cell = size / cells;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const u = ((x + y) / cell) * Math.PI, v = ((x - y) / cell) * Math.PI;
      const h = Math.abs(Math.sin(u) * Math.sin(v));              // 0 = 棱线/凹槽，1 = 枕形顶面
      const k = Math.round(255 * (0.5 + 0.5 * Math.pow(h, 0.45)));
      const i = (y * size + x) * 4;
      img.data[i] = img.data[i + 1] = img.data[i + 2] = k; img.data[i + 3] = 255;
    }
  }
  g.putImageData(img, 0, 0);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.NoColorSpace; t.anisotropy = 8;
  return t;
}

export function createMaterials() {
  const body = new THREE.MeshPhysicalMaterial({
    name: 'body_white', color: lin(...BODY_WHITE_LINEAR), roughness: 0.34,
    clearcoat: 0.35, clearcoatRoughness: 0.22, side: THREE.DoubleSide,
  });
  const M = {
    body,
    // 提升筋：与机身完全相同的底色（硬约束），乳白塑料略更哑光
    lifter: new THREE.MeshPhysicalMaterial({
      name: 'lifter_body_color', color: lin(...BODY_WHITE_LINEAR), roughness: 0.42,
      clearcoat: 0.15, clearcoatRoughness: 0.35, sheen: 0.2, sheenColor: lin(0.9, 0.9, 0.88), side: THREE.DoubleSide,
    }),
    doorGlass: new THREE.MeshPhysicalMaterial({
      name: 'door_black_glass', color: lin(0.004, 0.004, 0.005), roughness: 0.04, metalness: 0, envMapIntensity: 0.4,
      clearcoat: 0.6, clearcoatRoughness: 0.03, ior: 1.52, specularIntensity: 0.6, side: THREE.DoubleSide,
    }),
    doorSurround: new THREE.MeshPhysicalMaterial({
      name: 'door_dark_surround', color: lin(0.008, 0.009, 0.012), roughness: 0.18, side: THREE.DoubleSide,
    }),
    chrome: new THREE.MeshPhysicalMaterial({
      name: 'chrome_edge', color: lin(0.80, 0.80, 0.79), metalness: 1, roughness: 0.1, side: THREE.DoubleSide,
    }),
    rubber: new THREE.MeshStandardMaterial({
      name: 'gasket_black_rubber', color: lin(0.014, 0.015, 0.017), roughness: 0.62, side: THREE.DoubleSide,
    }),
    steelPolished: new THREE.MeshPhysicalMaterial({
      name: 'stainless_polished', color: lin(0.86, 0.86, 0.85), metalness: 1, roughness: 0.11, envMapIntensity: 0.62, side: THREE.DoubleSide,
    }),
    steelDiamond: new THREE.MeshPhysicalMaterial({
      name: 'stainless_drum_wall', color: lin(0.86, 0.86, 0.85), metalness: 1, roughness: 0.18, envMapIntensity: 0.55,
      normalMap: diamondNormalMap(), normalScale: new THREE.Vector2(1.0, 1.0), aoMap: diamondAOMap(), aoMapIntensity: 0.85, side: THREE.DoubleSide, // 0.7kg 内桶实拍菱形压纹较明显
    }),
    screw: new THREE.MeshStandardMaterial({
      name: 'screw_steel', color: lin(0.7, 0.7, 0.7), metalness: 1, roughness: 0.28, side: THREE.DoubleSide,
    }),
    hingeClear: new THREE.MeshPhysicalMaterial({
      name: 'hinge_clear_plastic', color: lin(0.85, 0.88, 0.9), roughness: 0.22, transparent: true, opacity: 0.6,
      clearcoat: 0.5, side: THREE.DoubleSide, depthWrite: false,
    }),
    hingeWhite: new THREE.MeshPhysicalMaterial({
      name: 'hinge_white_plastic', color: lin(...BODY_WHITE_LINEAR), roughness: 0.4, clearcoat: 0.1, side: THREE.DoubleSide,
    }),
    hingeMetal: new THREE.MeshStandardMaterial({
      name: 'hinge_metal', color: lin(0.55, 0.55, 0.56), metalness: 0.9, roughness: 0.3, side: THREE.DoubleSide,
    }),
    interior: new THREE.MeshStandardMaterial({
      name: 'interior_dark_plastic', color: lin(0.05, 0.052, 0.056), roughness: 0.65, side: THREE.DoubleSide,
    }),
    blueLightModule: new THREE.MeshPhysicalMaterial({
      name: 'blue_light_module', color: lin(0.78, 0.78, 0.8), roughness: 0.38, clearcoat: 0.1, side: THREE.DoubleSide,
    }),
    // ---- 0.7kg 波轮（主图工程 MATERIALS 定稿值）----
    bodyGraphite: new THREE.MeshPhysicalMaterial({ name: 'body_graphite', color: '#6b6d71', metalness: 0.4, roughness: 0.38, clearcoat: 0.45, clearcoatRoughness: 0.18, side: THREE.DoubleSide }),
    baseBlack: new THREE.MeshPhysicalMaterial({ name: 'base_black', color: '#08090a', metalness: 0, roughness: 0.5, clearcoat: 0.08, clearcoatRoughness: 0.4, side: THREE.DoubleSide }),
    lidEdge: new THREE.MeshPhysicalMaterial({ name: 'lid_edge_black_gloss', color: '#0b0c0e', metalness: 0, roughness: 0.2, clearcoat: 0.8, clearcoatRoughness: 0.08, side: THREE.DoubleSide }),
    trimGrey: new THREE.MeshPhysicalMaterial({ name: 'trim_light_grey', color: '#d4d5d7', metalness: 0, roughness: 0.36, clearcoat: 0.3, clearcoatRoughness: 0.3, side: THREE.DoubleSide }),
    lidGlass: new THREE.MeshPhysicalMaterial({ name: 'lid_black_glass', color: '#050506', metalness: 0, roughness: 0.02, clearcoat: 1, clearcoatRoughness: 0.01, ior: 1.52, side: THREE.DoubleSide }),
    tubWhite: new THREE.MeshPhysicalMaterial({ name: 'tub_white_plastic', color: lin(0.82, 0.82, 0.83), roughness: 0.42, clearcoat: 0.12, side: THREE.DoubleSide }),
    hingeDark: new THREE.MeshStandardMaterial({ name: 'hinge_dark_plastic', color: '#141517', roughness: 0.5, side: THREE.DoubleSide }),
    rearShell: body,
  };
  return M;
}

// 审核着色：按角色显示伪彩色，便于核对零件分组
export const ROLE_REVIEW_COLORS = {
  body: '#d8d4cc', lifter: '#ff8a00', doorGlass: '#1d2a6b', doorSurround: '#3a3a3a', chrome: '#9ad0ff',
  rubber: '#111111', steelPolished: '#2fb5ff', steelDiamond: '#00e1c4', screw: '#7a7aff', hingeClear: '#e64bff', hingeWhite: '#f0c0ff',
  hingeMetal: '#b000b5', interior: '#4a3b2a', blueLightModule: '#2f5bff',
  bodyGraphite: '#6b6d71', baseBlack: '#222', lidEdge: '#3a3a3a', trimGrey: '#e0e0e0', lidGlass: '#1d2a6b', tubWhite: '#fff4c2', hingeDark: '#7a7aff',
};
