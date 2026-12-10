// 0.9kg 单滚筒产品 PBR 材质：复制自 单筒洗衣机_功能演示/web/js/materials.js（SHA256 973fc082…），只改机身色与光泽。
// 颜色依据实拍（IMG_5948/5949、内桶实拍_01/02），不使用 MTL 历史工程色。
import * as THREE from 'three';

const lin = (r, g, b) => new THREE.Color().setRGB(r, g, b, THREE.LinearSRGBColorSpace);

// 机身白色：用户 2026-11-03 要求白色外观并发来实拍：实物是略带奶油调的暖白、缎面光泽。
// 原工程瓷白 [0.81, 0.79, 0.795]；v1 中性纯白 [0.87, 0.87, 0.86]；v2 按实拍改为暖白（线性值）。
// 提升筋、铰链支架沿用同一底色（提升筋与机身同色是硬约束）。
export const BODY_WHITE_LINEAR = [0.85, 0.835, 0.81];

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

export function createMaterials() {
  const body = new THREE.MeshPhysicalMaterial({
    name: 'body_white', color: lin(...BODY_WHITE_LINEAR), roughness: 0.42,   // 实拍为缎面：高光宽而柔，不是镜面
    clearcoat: 0.2, clearcoatRoughness: 0.3, side: THREE.DoubleSide,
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
      normalMap: diamondNormalMap(), normalScale: new THREE.Vector2(0.55, 0.55), side: THREE.DoubleSide,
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
    rearShell: body,
  };
  return M;
}

// 审核着色：按角色显示伪彩色，便于核对零件分组
export const ROLE_REVIEW_COLORS = {
  body: '#d8d4cc', lifter: '#ff8a00', doorGlass: '#1d2a6b', doorSurround: '#3a3a3a', chrome: '#9ad0ff',
  rubber: '#111111', steelPolished: '#2fb5ff', steelDiamond: '#00e1c4', screw: '#7a7aff', hingeClear: '#e64bff', hingeWhite: '#f0c0ff',
  hingeMetal: '#b000b5', interior: '#4a3b2a', blueLightModule: '#2f5bff',
};
