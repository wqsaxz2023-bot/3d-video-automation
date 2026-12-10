// 家居场景（程序化几何，无外部资产）：A 现代洗衣区/卫生间干区、B 公寓生活阳台、C 温暖简约家居洗衣角。
// 坐标与产品一致：米，Y 上，产品正面 +Z，产品放在台面 y=0 的原点（真实尺寸 约 319×319×350mm）。
// 摆放原则：背面离墙约 14cm 通风；上方 0.7m 内无层板（上盖开到 95° 约到 y≈0.64）；道具与产品左右间距 ≥ 0.2m，不遮挡；
// 不出现进排水管连接（无安装依据），不出现人物/手。所有材质为程序化贴图。
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

/** 写实版预览：道具几何直接用 Cycles 构建器导出的 glTF（export_preview_props.py），轮廓/体积/位置与 Cycles 一致；光照仍是实时近似 */
const PROPS_GLB: Partial<Record<string, string>> = {
  A3: '/library/scenes/realistic/preview_props/room-a_realistic-v3.glb',
  B2: '/library/scenes/realistic/preview_props/room-b_realistic-v1.glb',
  B3: '/library/scenes/realistic/preview_props/room-b_realistic-v2.glb',
  C2: '/library/scenes/realistic/preview_props/room-c_realistic-v2.glb',
};

export type RoomId = 'A' | 'A2' | 'A3' | 'B2' | 'B3' | 'C2' | 'B' | 'C' | 'F' | 'G' | 'H' | 'I' | 'J' | 'K' | 'L';
export interface RoomProps { towels: boolean; basket: boolean; shelf: boolean; plant: boolean; bins: boolean; decor: boolean }
export const DEFAULT_PROPS: RoomProps = { towels: true, basket: true, shelf: true, plant: true, bins: true, decor: true };

export interface Room {
  id: RoomId;
  group: THREE.Group;
  props: Record<keyof RoomProps, THREE.Object3D[]>;
  /** 环境反射用代理场景（同一套几何 + 灯光，从产品位置拍 PMREM） */
  envScene: THREE.Scene;
  light: { keyPos: THREE.Vector3; keyColor: number; key: number; hemiSky: number; hemiGround: number; hemi: number; rim: number; exposure: number; shadowBox: number; sky?: number };
}

// ---------------- 程序化贴图 ----------------
function rng(seed: number) { return () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; }; }
function tex(w: number, h: number, draw: (g: CanvasRenderingContext2D, w: number, h: number) => void, repeat: [number, number] = [1, 1], color = true) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d')!, w, h);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...repeat); t.anisotropy = 8;
  t.colorSpace = color ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  return t;
}
const stoneTex = (base: string, seed: number) => tex(1024, 1024, (g, w, h) => {
  g.fillStyle = base; g.fillRect(0, 0, w, h);
  const r = rng(seed);
  for (let i = 0; i < 9000; i++) { const s = r() * 2.2 + 0.4; g.fillStyle = `rgba(${r() < 0.5 ? '60,58,55' : '255,255,250'},${0.05 + r() * 0.12})`; g.fillRect(r() * w, r() * h, s, s); }
  for (let i = 0; i < 40; i++) { g.fillStyle = `rgba(120,114,106,${0.012 + r() * 0.02})`; g.beginPath(); g.ellipse(r() * w, r() * h, 20 + r() * 60, 8 + r() * 30, r() * 3, 0, 7); g.fill(); }
});
const tileTex = (base: string, grout: string, cols: number, rows: number, seed: number) => tex(1024, 1024, (g, w, h) => {
  g.fillStyle = grout; g.fillRect(0, 0, w, h);
  const r = rng(seed), tw = w / cols, th = h / rows, gap = 3;
  for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
    const k = 0.97 + r() * 0.05;
    const c = new THREE.Color(base).multiplyScalar(k);
    g.fillStyle = `#${c.getHexString()}`; g.fillRect(x * tw + gap, y * th + gap, tw - 2 * gap, th - 2 * gap);
  }
});
const woodTex = (base: string, dark: string, seed: number, planks = 1) => tex(1024, 1024, (g, w, h) => {
  g.fillStyle = base; g.fillRect(0, 0, w, h);
  const r = rng(seed);
  for (let p = 0; p < planks; p++) {
    const x0 = (p * w) / planks, pw = w / planks;
    g.fillStyle = `rgba(${r() < 0.5 ? '255,240,220' : dark},${0.04 + r() * 0.06})`; g.fillRect(x0, 0, pw, h); // 每块板色差
    for (let i = 0; i < 120; i++) {
      g.strokeStyle = `rgba(${dark},${0.025 + r() * 0.05})`; g.lineWidth = 0.6 + r() * 1.6;
      g.beginPath(); const x = x0 + r() * pw; g.moveTo(x, 0);
      for (let y = 0; y <= h; y += 48) g.lineTo(x + Math.sin(y / (260 + r() * 200) + i) * (0.8 + r() * 1.6), y);
      g.stroke();
    }
    if (planks > 1) { g.fillStyle = `rgba(${dark},0.22)`; g.fillRect(x0, 0, 1.5, h); }
  }
});
const weaveTex = () => tex(512, 512, (g, w, h) => {
  g.fillStyle = '#b89a72'; g.fillRect(0, 0, w, h);
  const n = 16, s = w / n;
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const hor = (x + y) % 2 === 0;
    const grd = hor ? g.createLinearGradient(x * s, y * s, x * s, y * s + s) : g.createLinearGradient(x * s, y * s, x * s + s, y * s);
    grd.addColorStop(0, '#8e7150'); grd.addColorStop(0.5, '#cdb48d'); grd.addColorStop(1, '#8e7150');
    g.fillStyle = grd; g.fillRect(x * s + 1, y * s + 1, s - 2, s - 2);
  }
}, [6, 2]);
const fabricTex = (base: string, seed: number) => tex(256, 256, (g, w, h) => {
  g.fillStyle = base; g.fillRect(0, 0, w, h);
  const r = rng(seed);
  for (let i = 0; i < 2500; i++) { g.fillStyle = `rgba(0,0,0,${r() * 0.05})`; g.fillRect(r() * w, r() * h, 1.5, 1.5); }
  for (let y = 0; y < h; y += 3) { g.fillStyle = 'rgba(255,255,255,0.025)'; g.fillRect(0, y, w, 1); }
}, [2, 2]);
const concreteTex = (base: string, seed: number) => tex(1024, 1024, (g, w, h) => {
  g.fillStyle = base; g.fillRect(0, 0, w, h);
  const r = rng(seed);
  g.filter = 'blur(22px)';
  for (let i = 0; i < 40; i++) { g.fillStyle = `rgba(${r() < 0.5 ? '90,84,76' : '245,240,232'},${0.015 + r() * 0.025})`; g.beginPath(); g.ellipse(r() * w, r() * h, 40 + r() * 120, 30 + r() * 90, r() * 3, 0, 7); g.fill(); }
  g.filter = 'none';
  for (let i = 0; i < 14000; i++) { g.fillStyle = `rgba(${r() < 0.5 ? '70,66,60' : '255,252,246'},${0.05 + r() * 0.08})`; g.fillRect(r() * w, r() * h, 1.2, 1.2); }
  for (let i = 0; i < 25; i++) { g.fillStyle = 'rgba(60,56,50,0.25)'; g.beginPath(); g.arc(r() * w, r() * h, 1 + r() * 2.5, 0, 7); g.fill(); } // 气孔
});
const grassTex = (seed: number) => tex(1024, 1024, (g, w, h) => {
  g.fillStyle = '#5b7442'; g.fillRect(0, 0, w, h);
  const r = rng(seed);
  for (let i = 0; i < 30000; i++) { const x = r() * w, y = r() * h, l = 4 + r() * 9; g.strokeStyle = `rgba(${70 + r() * 60},${95 + r() * 55},${40 + r() * 35},0.5)`; g.lineWidth = 1; g.beginPath(); g.moveTo(x, y); g.lineTo(x + (r() - 0.5) * 3, y - l); g.stroke(); }
  g.filter = 'blur(24px)';
  for (let i = 0; i < 40; i++) { g.fillStyle = `rgba(${r() < 0.5 ? '45,62,30' : '150,160,95'},0.16)`; g.beginPath(); g.ellipse(r() * w, r() * h, 80 + r() * 140, 60 + r() * 100, 0, 0, 7); g.fill(); }
  g.filter = 'none';
}, [8, 8]);
const asphaltTex = (seed: number) => tex(1024, 1024, (g, w, h) => {
  g.fillStyle = '#4a4c4f'; g.fillRect(0, 0, w, h);
  const r = rng(seed);
  for (let i = 0; i < 40000; i++) { const k = r(); g.fillStyle = `rgba(${k < 0.5 ? '25,25,27' : '150,150,148'},${0.15 + r() * 0.25})`; g.fillRect(r() * w, r() * h, 1.3, 1.3); }
}, [6, 4]);
const skyTex = (seed: number) => tex(1024, 768, (g, w, h) => {
  const gr = g.createLinearGradient(0, 0, 0, h);
  gr.addColorStop(0, '#cfe3f7'); gr.addColorStop(0.55, '#eef4f8'); gr.addColorStop(1, '#f6f1e8');
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
  const r = rng(seed);
  g.filter = 'blur(14px)';
  for (let i = 0; i < 26; i++) { g.fillStyle = `rgba(${110 + r() * 40},${140 + r() * 40},${105 + r() * 30},0.55)`; g.beginPath(); g.ellipse(r() * w, h * (0.72 + r() * 0.25), 60 + r() * 120, 50 + r() * 90, 0, 0, 7); g.fill(); }
  for (let i = 0; i < 5; i++) { g.fillStyle = 'rgba(214,214,210,0.7)'; const bx = r() * w; g.fillRect(bx, h * (0.35 + r() * 0.2), 80 + r() * 120, h); }
  g.filter = 'none';
});

// ---------------- 构件 ----------------
/** 不规则树冠：多层压扁的小球团 + 色差，避免卡通感 */
function crown(cx: number, cy: number, cz: number, rad: number, seed: number) {
  const g = new THREE.Group(); const r = rng(seed);
  const cols = ['#3f5a32', '#4a6638', '#56713f', '#36502c'];
  for (let i = 0; i < 26; i++) {
    const a = r() * Math.PI * 2, e = (r() - 0.3) * 1.2, d = rad * (0.35 + r() * 0.65);
    const geo = new THREE.SphereGeometry(rad * (0.28 + r() * 0.22), 18, 12); const pa = geo.attributes.position as THREE.BufferAttribute;
    for (let k = 0; k < pa.count; k++) { const f = 1 + (Math.sin(pa.getX(k) * 9 + i) * Math.cos(pa.getZ(k) * 11 - i) * 0.12); pa.setXYZ(k, pa.getX(k) * f, pa.getY(k) * f, pa.getZ(k) * f); }
    geo.computeVertexNormals();
    const m = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: cols[(r() * 4) | 0], roughness: 0.95 }));
    m.position.set(cx + Math.cos(a) * d, cy + Math.sin(e) * d * 0.6, cz + Math.sin(a) * d); m.scale.y = 0.75; m.castShadow = true; g.add(m);
  }
  return g;
}
const std = (o: THREE.MeshStandardMaterialParameters) => new THREE.MeshStandardMaterial(o);
function box(w: number, h: number, d: number, mat: THREE.Material, x: number, y: number, z: number, r = 0) {
  const g = r > 0 ? new RoundedBoxGeometry(w, h, d, 3, r) : new THREE.BoxGeometry(w, h, d);
  const m = new THREE.Mesh(g, mat); m.position.set(x, y, z); m.castShadow = true; m.receiveShadow = true; return m;
}
function plane(w: number, h: number, mat: THREE.Material, pos: [number, number, number], rot: [number, number, number]) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat); m.position.set(...pos); m.rotation.set(...rot); m.receiveShadow = true; return m;
}
function towelStack(colors: string[], x: number, y: number, z: number, w = 0.3, d = 0.22) {
  const g = new THREE.Group();
  let yy = y;
  colors.forEach((c, i) => {
    const t = 0.045 - i * 0.003;
    const m = box(w - i * 0.01, t, d - i * 0.008, std({ color: c, map: fabricTex(c, 11 + i), roughness: 0.97 }), x + (i % 2 ? 0.006 : -0.004), yy + t / 2, z, Math.min(0.018, t / 2.2));
    g.add(m); yy += t - 0.002;
  });
  return g;
}
function basket(x: number, y: number, z: number, r = 0.13, h = 0.2, withTowel = true) {
  const g = new THREE.Group();
  const wall = new THREE.Mesh(new THREE.CylinderGeometry(r, r * 0.9, h, 64, 1, true), std({ map: weaveTex(), roughness: 0.92, side: THREE.DoubleSide }));
  wall.position.set(x, y + h / 2, z); wall.castShadow = wall.receiveShadow = true;
  const bottom = new THREE.Mesh(new THREE.CircleGeometry(r * 0.9, 48), std({ color: '#8e7150', roughness: 0.95 }));
  bottom.rotation.x = -Math.PI / 2; bottom.position.set(x, y + 0.005, z);
  const rim = new THREE.Mesh(new THREE.TorusGeometry(r, 0.008, 10, 64), std({ color: '#9b7d58', roughness: 0.85 }));
  rim.rotation.x = Math.PI / 2; rim.position.set(x, y + h, z); rim.castShadow = true;
  g.add(wall, bottom, rim);
  if (withTowel) {
    const t = box(r * 1.4, 0.07, r * 1.1, std({ color: '#efece6', map: fabricTex('#efece6', 31), roughness: 0.97 }), x, y + h - 0.02, z, 0.03);
    t.rotation.z = 0.12; g.add(t);
  }
  return g;
}
function plant(x: number, y: number, z: number, scale = 1, potColor = '#d9d4cc') {
  const g = new THREE.Group();
  const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.09 * scale, 0.07 * scale, 0.16 * scale, 40), std({ color: potColor, roughness: 0.8 }));
  pot.position.set(x, y + 0.08 * scale, z); pot.castShadow = pot.receiveShadow = true; g.add(pot);
  const leafMat = std({ color: '#4f6b45', roughness: 0.65, side: THREE.DoubleSide });
  const r = rng(77);
  for (let i = 0; i < 18; i++) {
    const a = (i / 18) * Math.PI * 2 + r() * 0.3, tilt = 0.15 + r() * 0.5, len = (0.22 + r() * 0.2) * scale;
    const leaf = new THREE.Mesh(new THREE.SphereGeometry(1, 12, 8), leafMat);
    leaf.scale.set(0.022 * scale, len / 2, 0.006 * scale);
    leaf.position.set(x + Math.sin(a) * Math.sin(tilt) * len * 0.5, y + 0.16 * scale + Math.cos(tilt) * len * 0.5, z + Math.cos(a) * Math.sin(tilt) * len * 0.5);
    leaf.rotation.set(Math.cos(a) * tilt, a, -Math.sin(a) * tilt * 0.2);
    leaf.castShadow = true; g.add(leaf);
  }
  return g;
}
function bins(x0: number, y: number, z: number, colors: string[], bw = 0.2, step = 0.235) {
  const g = new THREE.Group();
  colors.forEach((c, i) => {
    const b = box(bw, 0.17, 0.24, std({ color: c, map: fabricTex(c, 51 + i), roughness: 0.96 }), x0 + i * step, y + 0.085, z, 0.012);
    const lip = box(bw + 0.004, 0.012, 0.244, std({ color: new THREE.Color(c).multiplyScalar(0.85).getStyle(), roughness: 0.9 }), x0 + i * step, y + 0.17, z, 0.005);
    g.add(b, lip);
  });
  return g;
}
function cabinet(x0: number, x1: number, z0: number, z1: number, top: number, floor: number, doorMat: THREE.Material, handleColor: string, doors: number) {
  const g = new THREE.Group();
  const w = x1 - x0, d = z1 - z0, h = top - floor - 0.1;
  g.add(box(w, h, d - 0.02, doorMat, (x0 + x1) / 2, floor + 0.1 + h / 2, (z0 + z1) / 2 - 0.01));
  g.add(box(w - 0.04, 0.1, d - 0.08, std({ color: '#2a2a2a', roughness: 0.8 }), (x0 + x1) / 2, floor + 0.05, (z0 + z1) / 2 - 0.04)); // 踢脚凹槽
  const hm = std({ color: handleColor, roughness: 0.35, metalness: 0.6 });
  for (let i = 0; i < doors; i++) {
    const cx = x0 + (w * (i + 0.5)) / doors;
    if (i > 0) g.add(box(0.004, h - 0.01, 0.004, std({ color: '#1d1d1d', roughness: 0.9 }), x0 + (w * i) / doors, floor + 0.1 + h / 2, z1 - 0.019));
    g.add(box(0.012, 0.16, 0.016, hm, cx + (i % 2 ? -1 : 1) * (w / doors / 2 - 0.05), top - 0.16, z1 - 0.006, 0.004));
  }
  return g;
}

// ---------------- 三套场景 ----------------
export function buildRoom(id: RoomId): Room {
  const group = new THREE.Group(); group.name = 'ROOM_' + id;
  const props: Room['props'] = { towels: [], basket: [], shelf: [], plant: [], bins: [], decor: [] };
  const floorY = -0.86;
  let light!: Room['light'];
  if (id === 'B2' || id === 'B3' || id === 'C2') {
    // 写实版 B/C 的编辑器预览：与 Blender 构建器（room_b_v1.py / room_c_v1.py）同一布局、尺寸、道具位置与配色；
    // 光照为实时近似（不是 Cycles 全局光照），只用于构图/时序预览，最终画面由 Cycles 渲染。B3 = B v2（含纱帘）。
    const BX = (x0: number, x1: number, y0: number, y1: number, z0: number, z1: number, mat: THREE.Material, r = 0) => box(x1 - x0, z1 - z0, y1 - y0, mat, (x0 + x1) / 2, (z0 + z1) / 2, -(y0 + y1) / 2, r);
    const fl = -0.86, ce = 1.64, isB = id !== 'C2';
    const LW = isB ? -1.5 : -1.4, RW = isB ? 1.7 : 1.1, BWy = isB ? 0.34 : 0.32, FWy = isB ? -2.6 : -2.8;
    const paint = std({ color: isB ? '#ebe7e0' : '#e2dbd0', roughness: 0.9 });
    const dark = std({ color: '#3a3c3f', roughness: 0.45, metalness: 0.6 }), white = std({ color: '#efefeb', roughness: 0.4 });
    const quartz = std({ map: stoneTex(isB ? '#e7e4de' : '#ece6dc', 3), roughness: 0.25 });
    const hm = std({ color: isB ? '#2b2a28' : '#9c7b4c', roughness: 0.32, metalness: 0.9 });
    // 墙 / 地 / 顶
    if (isB) {
      const PAR = 0.12, WT = 1.48;
      group.add(BX(LW, RW, BWy, BWy + 0.24, fl, PAR, paint), BX(LW, RW, BWy, BWy + 0.24, WT, ce, paint), BX(LW, LW + 0.05, BWy, BWy + 0.24, PAR, WT, paint), BX(RW - 0.05, RW, BWy, BWy + 0.24, PAR, WT, paint));
      // 窗框（4 扇）+ 透明玻璃 + 窗外实拍天光截图（来自同一 HDRI 同一旋转，近似）
      const u0 = LW + 0.05, u1 = RW - 0.05, wy0 = BWy + 0.08, wy1 = wy0 + 0.06;
      group.add(BX(u0, u1, wy0, wy1, WT - 0.055, WT, dark), BX(u0, u1, wy0, wy1, PAR + 0.015, PAR + 0.07, dark), BX(u0, u0 + 0.055, wy0, wy1, PAR, WT, dark), BX(u1 - 0.055, u1, wy0, wy1, PAR, WT, dark));
      const pw = (u1 - u0 - 0.11) / 4;
      for (let k = 1; k < 4; k++) group.add(BX(u0 + 0.055 + k * pw - 0.022, u0 + 0.055 + k * pw + 0.022, wy0, wy1, PAR, WT, dark));
      group.add(BX(LW, RW, BWy - 0.03, wy1 + 0.02, PAR - 0.005, PAR + 0.02, std({ color: '#dcd7cf', roughness: 0.3 })));
      const view = new THREE.MeshBasicMaterial({ color: 0xffffff }); new THREE.TextureLoader().load('/library/scenes/realistic/backdrops/b_window_view.jpg', (t) => { t.colorSpace = THREE.SRGBColorSpace; view.map = t; view.needsUpdate = true; });
      const bd = new THREE.Mesh(new THREE.PlaneGeometry(9, 5.06), view); bd.position.set(0.1, 0.55, -3.2); group.add(bd);
      if (id === 'B3') {   // 纱帘：半透明、竖向褶皱
        const vo = std({ color: '#f3f1ec', roughness: 0.95, transparent: true, opacity: 0.72, side: THREE.DoubleSide });
        for (const [x0, x1] of [[-1.45, -0.55], [-0.5, 0.42]]) {
          const g = new THREE.PlaneGeometry(x1 - x0, 1.6 - 0.14, Math.round((x1 - x0) / 0.01), 8), pa = g.attributes.position as THREE.BufferAttribute;
          for (let i = 0; i < pa.count; i++) { const x = pa.getX(i); pa.setZ(i, 0.03 * (0.5 + 0.5 * Math.sin((2 * Math.PI * (x + (x1 - x0) / 2)) / 0.12))); }
          g.computeVertexNormals(); const m = new THREE.Mesh(g, vo); m.position.set((x0 + x1) / 2, (0.14 + 1.6) / 2, -0.4); group.add(m);
        }
      }
      // 升降晾衣杆
      const rack = std({ color: '#c8c9cb', roughness: 0.3, metalness: 0.9 });
      for (const y of [0.05, -0.3]) { const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.013, 0.013, RW - LW - 0.5, 16), rack); rod.rotation.z = Math.PI / 2; rod.position.set((LW + RW) / 2, 1.32, -y); group.add(rod); }
    } else {
      group.add(BX(LW, RW, BWy, BWy + 0.2, fl, ce, paint));
      const wya = -0.85, wyb = 0.25, wz0 = 0.22, wz1 = 1.42;
      group.add(BX(RW, RW + 0.2, FWy, wya, fl, ce, paint), BX(RW, RW + 0.2, wyb, BWy + 0.2, fl, ce, paint), BX(RW, RW + 0.2, wya, wyb, fl, wz0, paint), BX(RW, RW + 0.2, wya, wyb, wz1, ce, paint));
      const pane = new THREE.Mesh(new THREE.PlaneGeometry(wyb - wya, wz1 - wz0), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.6, 1.5, 1.35) })); pane.rotation.y = -Math.PI / 2; pane.position.set(RW + 0.1, (wz0 + wz1) / 2, -(wya + wyb) / 2); group.add(pane);
      group.add(BX(RW + 0.07, RW + 0.13, wya, wyb, wz1 - 0.05, wz1, white), BX(RW + 0.07, RW + 0.13, wya, wyb, wz0, wz0 + 0.05, white), BX(RW + 0.07, RW + 0.13, (wya + wyb) / 2 - 0.022, (wya + wyb) / 2 + 0.022, wz0, wz1, white));
    }
    group.add(BX(LW, LW + 0.001, FWy, BWy, fl, ce, paint), BX(RW - 0.001, RW, FWy, BWy, fl, ce, paint), BX(LW, RW, FWy - 0.001, FWy, fl, ce, paint));
    const floorMat = isB ? std({ map: tileTex('#cbc7c0', '#a9a49c', 1, 1, 9), roughness: 0.4 }) : std({ map: woodTex('#b8946a', '#9a7752', 21, 6), roughness: 0.5 });
    if (floorMat.map) floorMat.map.repeat.set((RW - LW) / 0.6, (BWy - FWy) / 0.6);
    group.add(plane(RW - LW, BWy - FWy, floorMat, [(LW + RW) / 2, fl, -(BWy + FWy) / 2], [-Math.PI / 2, 0, 0]));
    group.add(plane(RW - LW, BWy - FWy, std({ color: '#efede8', roughness: 0.95 }), [(LW + RW) / 2, ce, -(BWy + FWy) / 2], [Math.PI / 2, 0, 0]));
    // 下柜 + 台面
    const cx0 = isB ? -0.85 : LW, cx1 = 0.85, fy = BWy - 0.58, doors = isB ? 3 : 4;
    const doorM = isB ? std({ color: '#efede8', roughness: 0.45 }) : std({ color: '#a8845e', roughness: 0.55 });   // 预览：均匀橡木色（程序化木纹在实时预览里呈条码状，Cycles 用真实木纹贴图）
    group.add(BX(cx0, cx1, fy + 0.018, BWy, fl + 0.1, -0.033, doorM), BX(cx0, cx1, fy + 0.06, BWy, fl, fl + 0.1, std({ color: isB ? '#d7d3cc' : '#6d5a46', roughness: 0.6 })));
    const dw = (cx1 - cx0 - (doors + 1) * 0.003) / doors;
    for (let k = 0; k < doors; k++) {
      const a = cx0 + 0.003 + k * (dw + 0.003); group.add(BX(a, a + dw, fy, fy + 0.018, fl + 0.103, -0.036, doorM, 0.0015));
      const hx = k % 2 === 0 ? a + dw - 0.035 : a + 0.035; group.add(BX(hx - 0.006, hx + 0.006, fy - 0.026, fy - 0.014, -0.236, -0.076, hm, 0.004));
    }
    group.add(BX(cx0 - (isB ? 0.01 : 0), cx1 + 0.01, fy - 0.02, BWy, -0.03, 0, quartz, 0.003));
    // 道具（与 Cycles 同位置、同尺寸近似）
    const tCols = isB ? ['#f1eee8', '#c7cfd4'] : ['#e9dfcf', '#c99a7e'];
    const t1 = towelStack(tCols, isB ? -0.55 : -0.52, 0.0, -(isB ? 0.12 : 0.1), isB ? 0.32 : 0.31, 0.205); group.add(t1); props.towels.push(t1);
    const disp = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.036, 0.2, 32), std({ color: isB ? '#e3ddd3' : '#d8c8b4', roughness: 0.42 })); disp.position.set(isB ? -0.77 : -0.8, 0.1, -0.22); group.add(disp); props.decor.push(disp);
    if (isB) {
      const b1 = basket(0.5, 0.0, -0.1, 0.108, 0.2, false); group.add(b1); props.basket.push(b1);
      const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.084, 0.07, 0.155, 40), std({ color: '#e9e6df', roughness: 0.6 })); pot.position.set(0.72, 0.078, -0.2); group.add(pot); props.plant.push(pot);
    } else {
      const oak = std({ map: woodTex('#c4a27a', '#a8865e', 13), roughness: 0.55 });
      const s1 = BX(-1.2, -0.5, 0.08, BWy, 0.52, 0.558, oak, 0.0015), s2 = BX(-1.2, -0.5, 0.08, BWy, 0.88, 0.918, oak, 0.0015); group.add(s1, s2); props.shelf.push(s1, s2);
      const b1 = basket(-0.62, 0.558, -0.2, 0.108, 0.2, false); group.add(b1); props.basket.push(b1);
      const vase = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.1, 0.31, 40), std({ color: '#e6e1d8', roughness: 0.5 })); vase.position.set(-0.95, 0.918 + 0.155, -0.2); group.add(vase); props.decor.push(vase);
      const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.084, 0.07, 0.155, 40), std({ color: '#e9e6df', roughness: 0.6 })); pot.position.set(0.6, 0.078, -0.18); group.add(pot); props.plant.push(pot);
    }
    light = isB ? { keyPos: new THREE.Vector3(-0.8, 2.4, -2.6), keyColor: 0xeef2f6, key: 1.6, hemiSky: 0xf2f4f6, hemiGround: 0xcfc9bf, hemi: 1.0, rim: 0.4, exposure: 0.95, shadowBox: 1.3 }
                : { keyPos: new THREE.Vector3(2.6, 1.3, -1.0), keyColor: 0xffead4, key: 2.4, hemiSky: 0xfaf4ec, hemiGround: 0xcbbca8, hemi: 1.05, rim: 0.3, exposure: 1.18, shadowBox: 1.3 };   // 与 Cycles C v2（白平衡 5200K 下的暖阳）对照校准，避免预览发橙
  } else if (id === 'A2' || id === 'A3') {
    const v2 = id === 'A3';   // A3 = realistic-v2 的轻量预览（v2 配色与道具位置）
    // A 写实版 realistic-v1 的轻量预览：与 Blender 场景（blender/realistic/room_a.py）同一布局与尺寸，只用于构图/时序预览；最终画面由 Cycles 渲染
    const fl = -0.86, ce = 1.64, LW = -1.2, RW = 1.45, BWz = -0.32, FWz = 4.2;
    const paint = std({ color: '#ebe8e2', roughness: 0.9 });
    const tb = tileTex('#ebe7e0', '#cbc5bb', 1, 1, 5); tb.repeat.set((RW - LW) / 0.3, (ce - fl) / 0.6); tb.offset.set(0, 1 - ((-fl / 0.6) % 1));
    group.add(plane(RW - LW, ce - fl, std({ map: tb, roughness: 0.25 }), [(LW + RW) / 2, (fl + ce) / 2, BWz], [0, 0, 0]));
    const tf = v2 ? tileTex('#aaa69f', '#8f8b85', 1, 1, 9) : tileTex('#cdc8c0', '#aea79d', 1, 1, 9); tf.repeat.set((RW - LW) / 0.6, (FWz - BWz) / 0.6);
    group.add(plane(RW - LW, FWz - BWz, std({ map: tf, roughness: 0.45 }), [(LW + RW) / 2, fl, (BWz + FWz) / 2], [-Math.PI / 2, 0, 0]));
    group.add(plane(RW - LW, FWz - BWz, std({ color: '#f2f1ee', roughness: 0.95 }), [(LW + RW) / 2, ce, (BWz + FWz) / 2], [Math.PI / 2, 0, 0]));
    group.add(plane(FWz - BWz, ce - fl, paint, [RW, (fl + ce) / 2, (BWz + FWz) / 2], [0, -Math.PI / 2, 0]));
    group.add(plane(RW - LW, ce - fl, paint, [(LW + RW) / 2, (fl + ce) / 2, FWz], [0, Math.PI, 0]));
    const wz0 = -0.15, wz1 = 0.65, wy0 = 0.22, wy1 = 1.42;   // 左墙窗洞
    const lw = (z0: number, z1: number, y0: number, y1: number) => plane(z1 - z0, y1 - y0, paint, [LW, (y0 + y1) / 2, (z0 + z1) / 2], [0, Math.PI / 2, 0]);
    group.add(lw(BWz, FWz, fl, wy0), lw(BWz, FWz, wy1, ce), lw(BWz, wz0, wy0, wy1), lw(wz1, FWz, wy0, wy1));
    group.add(box(0.2, 0.01, wz1 - wz0, paint, LW - 0.1, wy1 + 0.005, (wz0 + wz1) / 2), box(0.2, wy1 - wy0, 0.01, paint, LW - 0.1, (wy0 + wy1) / 2, wz0 - 0.005), box(0.2, wy1 - wy0, 0.01, paint, LW - 0.1, (wy0 + wy1) / 2, wz1 + 0.005));
    const frame = std({ color: '#eeeeeb', roughness: 0.4 });
    const pane = new THREE.Mesh(new THREE.PlaneGeometry(wz1 - wz0, wy1 - wy0), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.5, 1.52, 1.55) }));
    pane.position.set(-1.31, (wy0 + wy1) / 2, (wz0 + wz1) / 2); pane.rotation.y = Math.PI / 2; group.add(pane);
    for (const [h, d, y, z] of [[0.05, wz1 - wz0, wy1 - 0.025, (wz0 + wz1) / 2], [0.05, wz1 - wz0, wy0 + 0.025, (wz0 + wz1) / 2], [wy1 - wy0, 0.05, (wy0 + wy1) / 2, wz0 + 0.025], [wy1 - wy0, 0.05, (wy0 + wy1) / 2, wz1 - 0.025], [wy1 - wy0, 0.05, (wy0 + wy1) / 2, (wz0 + wz1) / 2]] as const)
      group.add(box(0.06, h, d, frame, -1.305, y, z));
    group.add(box(0.16, 0.02, wz1 - wz0 + 0.04, std({ color: '#dcd7ce', roughness: 0.4 }), -1.26, wy0 - 0.01, (wz0 + wz1) / 2));
    const lac = std({ color: v2 ? '#c4bcb0' : '#d9d5ce', roughness: 0.5 }), dark = std({ color: '#4a4845', roughness: 0.7 }), hm = std({ color: '#1a1a1a', roughness: 0.38, metalness: 0.6 });
    group.add(box(2.05, 0.03, 0.62, std({ map: stoneTex(v2 ? '#d6d0c6' : '#dcd7ce', 3), roughness: 0.3 }), -0.175, -0.015, -0.01, 0.003));
    group.add(box(2.05, 0.73, 0.58, lac, -0.175, -0.395, -0.03), box(2.05, 0.1, 0.52, dark, -0.175, -0.81, -0.06));
    const dy0 = -0.757, dy1 = -0.033, xs = -1.157, dw = (0.847 - xs - 0.009) / 4;
    group.add(box(0.04, dy1 - dy0, 0.018, lac, -1.18, (dy0 + dy1) / 2, 0.269));
    for (let k = 0; k < 4; k++) {
      const a = xs + k * (dw + 0.003); group.add(box(dw, dy1 - dy0, 0.018, lac, a + dw / 2, (dy0 + dy1) / 2, 0.269, 0.0015));
      group.add(box(0.012, 0.16, 0.012, hm, k % 2 === 0 ? a + dw - 0.035 : a + 0.035, dy1 - 0.12, 0.298, 0.004));
    }
    group.add(box(0.597, 2.4, 0.58, lac, 1.1515, 0.44, -0.03), box(0.597, 0.1, 0.52, dark, 1.1515, -0.81, -0.06));
    group.add(box(0.591, 0.70 - dy0, 0.018, lac, 1.1515, (dy0 + 0.70) / 2, 0.269, 0.0015), box(0.591, 1.634 - 0.703, 0.018, lac, 1.1515, (0.703 + 1.634) / 2, 0.269, 0.0015));
    group.add(box(0.012, 0.16, 0.012, hm, 0.893, 0.58, 0.298, 0.004), box(0.012, 0.16, 0.012, hm, 0.893, 0.82, 0.298, 0.004));
    const oak = std({ map: woodTex('#c9a57a', '#a47b52', 13), roughness: 0.55 });
    const s1 = box(0.6, 0.035, 0.22, oak, -0.72, 0.5175, -0.21, 0.0015), s2 = box(0.6, 0.035, 0.22, oak, -0.72, 0.8675, -0.21, 0.0015);
    group.add(s1, s2); props.shelf.push(s1, s2);
    const t1 = v2 ? towelStack(['#d9cfbf', '#f0ede7'], -0.5, 0.0, -0.10, 0.31, 0.205) : towelStack(['#ddd3c4', '#b9c2b0'], -0.64, 0.0, -0.10, 0.31, 0.2); group.add(t1); props.towels.push(t1);
    const t2 = v2 ? towelStack(['#c9c4bc', '#ece8e1'], -0.83, 0.538, -0.205, 0.34, 0.2) : towelStack(['#cfcac3', '#f1eee8'], -0.74, 0.535, -0.205, 0.33, 0.19); group.add(t2); props.towels.push(t2);
    const b1 = v2 ? basket(0.47, 0.0, -0.1, 0.108, 0.2, false) : basket(0.56, 0.0, -0.06, 0.125, 0.19, false); group.add(b1); props.basket.push(b1);
    const dec = new THREE.Group();
    const bo = v2 ? new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.036, 0.2, 32), std({ color: '#d9d3c9', roughness: 0.42 })) : new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.19, 32), std({ color: '#5a2c08', roughness: 0.1 })); if (v2) bo.position.set(-0.76, 0.1, -0.22); else bo.position.set(-0.97, 0.095, -0.2);
    const jar = v2 ? new THREE.Mesh(new THREE.CylinderGeometry(0.084, 0.07, 0.155, 40), std({ color: '#e9e6df', roughness: 0.6 })) : new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.118, 40), std({ color: '#ece9e3', roughness: 0.35 })); if (v2) jar.position.set(-0.92, 0.966, -0.2); else jar.position.set(-0.56, 0.944, -0.22);
    dec.add(bo, jar); dec.traverse((o) => { (o as THREE.Mesh).castShadow = true; }); group.add(dec); props.decor.push(dec);
    light = { keyPos: new THREE.Vector3(-2.6, 1.3, 0.3), keyColor: 0xf4f6ff, key: 2.0, hemiSky: 0xf4f4f2, hemiGround: 0xc8c2b8, hemi: 0.95, rim: 0.2, exposure: 0.95, shadowBox: 1.3 };
  } else if (id === 'A') {
    // 现代洗衣区 / 卫生间干区：哑光石材台面 + 浅灰柜体 + 暖白竖砖墙 + 侧窗柔光 + 侧边层板
    const stone = std({ map: stoneTex('#d6d1c8', 3), roughness: 0.62 });
    group.add(box(1.7, 0.04, 0.62, stone, 0, -0.02, -0.01));
    group.add(cabinet(-0.83, 0.83, -0.3, 0.28, -0.04, floorY, std({ color: '#e4e2de', roughness: 0.75 }), '#1f1f1f', 3));
    group.add(plane(3.6, 2.6, std({ map: tileTex('#efebe4', '#d8d3ca', 6, 9, 5), roughness: 0.45 }), [0, 0.44, -0.32], [0, 0, 0]));   // 背墙（竖砖）
    group.add(plane(2.4, 2.6, std({ color: '#e9e6e1', roughness: 0.9 }), [-1.2, 0.44, 0.88], [0, Math.PI / 2, 0]));                    // 左侧墙
    group.add(plane(3.6, 3.0, std({ map: tileTex('#cfcac2', '#b8b2a8', 4, 4, 9), roughness: 0.55 }), [0, floorY, 1.1], [-Math.PI / 2, 0, 0]));
    group.add(plane(3.6, 3.0, std({ color: '#f4f3f0', roughness: 0.95 }), [0, 1.74, 1.1], [Math.PI / 2, 0, 0]));                         // 顶棚
    const win = plane(0.5, 1.1, new THREE.MeshBasicMaterial({ color: new THREE.Color(1.6, 1.58, 1.52) }), [-1.19, 0.75, 0.55], [0, Math.PI / 2, 0]);
    win.receiveShadow = false; group.add(win);                                                                                             // 左侧磨砂窗（发光）
    const shelfMat = std({ map: stoneTex('#d6d1c8', 4), roughness: 0.62 });
    const sh1 = box(0.5, 0.03, 0.2, shelfMat, -0.6, 0.56, -0.22), sh2 = box(0.5, 0.03, 0.2, shelfMat, -0.6, 0.86, -0.22);
    group.add(sh1, sh2); props.shelf.push(sh1, sh2);
    const t1 = towelStack(['#f2efe9', '#c9d3c4'], -0.6, 0.575, -0.22, 0.3, 0.17); group.add(t1); props.towels.push(t1);
    const t2 = towelStack(['#f4f2ee', '#e7e3dc', '#d8d1c6'], -0.56, 0.0, -0.08, 0.28, 0.2); group.add(t2); props.towels.push(t2);
    const p1 = plant(-0.62, 0.875, -0.22, 0.7, '#e8e4dd'); group.add(p1); props.plant.push(p1);
    const b1 = basket(0.56, 0.0, -0.06, 0.12, 0.19); group.add(b1); props.basket.push(b1);
    light = { keyPos: new THREE.Vector3(-2.2, 1.6, 1.0), keyColor: 0xfff3e6, key: 2.6, hemiSky: 0xf4f6f8, hemiGround: 0xc8c2b8, hemi: 0.75, rim: 0.5, exposure: 1.0, shadowBox: 1.1 };
  } else if (id === 'B') {
    // 公寓生活阳台：白色收纳柜 + 石英台面 + 大窗（窗外柔和日光）+ 落地绿植 + 衣篮
    group.add(box(1.5, 0.035, 0.62, std({ map: stoneTex('#ebe8e3', 7), roughness: 0.5 }), 0, -0.0175, -0.02));
    group.add(cabinet(-0.73, 0.73, -0.32, 0.27, -0.035, floorY, std({ color: '#f1f0ed', roughness: 0.7 }), '#9a9a98', 2));
    const wallMat = std({ color: '#ece9e4', roughness: 0.92 });
    group.add(plane(3.8, 0.98, wallMat, [0, floorY + 0.49, -0.34], [0, 0, 0]));                 // 窗下墙
    group.add(plane(3.8, 0.35, wallMat, [0, 1.6, -0.34], [0, 0, 0]));                           // 窗上墙
    group.add(plane(0.5, 1.33, wallMat, [-1.65, 0.79, -0.34], [0, 0, 0]));
    group.add(plane(0.5, 1.33, wallMat, [1.65, 0.79, -0.34], [0, 0, 0]));
    const frame = std({ color: '#3b3d40', roughness: 0.45, metalness: 0.4 });
    for (const x of [-1.4, -0.47, 0.47, 1.4]) group.add(box(0.05, 1.33, 0.07, frame, x, 0.785, -0.34));
    group.add(box(2.85, 0.05, 0.07, frame, 0, 0.12, -0.34), box(2.85, 0.05, 0.07, frame, 0, 1.45, -0.34), box(2.85, 0.035, 0.06, frame, 0, 0.92, -0.34));
    const glass = new THREE.Mesh(new THREE.PlaneGeometry(2.8, 1.3), new THREE.MeshPhysicalMaterial({ color: '#dfe9ee', roughness: 0.05, transparent: true, opacity: 0.12, metalness: 0 }));
    glass.position.set(0, 0.785, -0.335); group.add(glass);
    const sky = new THREE.Mesh(new THREE.PlaneGeometry(6, 4), new THREE.MeshBasicMaterial({ map: skyTex(13), color: new THREE.Color(1.45, 1.45, 1.45) }));
    sky.position.set(0, 0.8, -1.6); group.add(sky);                                              // 窗外（发光，柔和日光）
    group.add(plane(4, 3.2, std({ map: tileTex('#d9d4cc', '#c4beb4', 5, 4, 15), roughness: 0.6 }), [0, floorY, 1.2], [-Math.PI / 2, 0, 0]));
    group.add(plane(4, 3.2, std({ color: '#f5f4f1', roughness: 0.95 }), [0, 1.78, 1.2], [Math.PI / 2, 0, 0]));
    group.add(plane(2.6, 2.7, std({ color: '#e6e2dc', roughness: 0.92 }), [-1.9, 0.45, 1.0], [0, Math.PI / 2, 0]));
    const t1 = towelStack(['#f2efe9', '#d9e1e6'], -0.48, 0.0, -0.06, 0.28, 0.2); group.add(t1); props.towels.push(t1);
    const p1 = plant(0.5, 0.0, -0.12, 0.85, '#cfc9bf'); group.add(p1); props.plant.push(p1);           // 台面右侧小盆栽
    const p2 = plant(-1.05, floorY, 0.35, 2.2, '#cfc9bf'); group.add(p2); props.plant.push(p2);        // 落地绿植（横屏/全景可见）
    const b1 = basket(0.62, floorY, 0.55, 0.17, 0.32); group.add(b1); props.basket.push(b1);            // 柜前右侧落地衣篮
    light = { keyPos: new THREE.Vector3(-1.2, 2.4, -2.6), keyColor: 0xfff0dc, key: 3.0, hemiSky: 0xe8f0f7, hemiGround: 0xd8d0c4, hemi: 1.05, rim: 0.3, exposure: 0.95, shadowBox: 1.3 };
  } else if (id === 'C') {
    // 温暖简约家居洗衣角：橡木柜体 + 暖白台面 + 米色墙 + 木层板与分类收纳筐 + 侧窗暖光
    const oak = std({ map: woodTex('#b98b5e', '90,60,32', 21, 3), roughness: 0.62 });
    group.add(box(1.6, 0.035, 0.62, std({ map: stoneTex('#efe9df', 23), roughness: 0.55 }), 0, -0.0175, -0.02));
    group.add(cabinet(-0.78, 0.78, -0.32, 0.27, -0.035, floorY, oak, '#2b241d', 3));
    group.add(plane(3.6, 2.7, std({ color: '#e9dfd1', roughness: 0.93 }), [0, 0.46, -0.33], [0, 0, 0]));
    group.add(plane(2.6, 2.7, std({ color: '#e4d9ca', roughness: 0.93 }), [1.25, 0.46, 0.95], [0, -Math.PI / 2, 0]));
    group.add(plane(3.6, 3.2, std({ map: woodTex('#a77b52', '80,52,28', 25, 6), roughness: 0.55 }), [0, floorY, 1.2], [-Math.PI / 2, 0, 0]));
    group.add(plane(3.6, 3.2, std({ color: '#f6f2ec', roughness: 0.95 }), [0, 1.8, 1.2], [Math.PI / 2, 0, 0]));
    const win = plane(0.7, 1.0, new THREE.MeshBasicMaterial({ color: new THREE.Color(1.7, 1.55, 1.35) }), [1.24, 0.8, 0.55], [0, -Math.PI / 2, 0]);
    win.receiveShadow = false; group.add(win);
    const shelfWood = std({ map: woodTex('#b98b5e', '90,60,32', 27, 1), roughness: 0.6 });
    // 层板避开产品开盖空间：收纳层板在产品左侧（x ≤ −0.32），上层板高 1.0m（开盖最高约 0.64m）
    const sh1 = box(0.62, 0.028, 0.26, shelfWood, -0.63, 0.66, -0.2); group.add(sh1); props.shelf.push(sh1);
    const sh2 = box(0.78, 0.028, 0.26, shelfWood, 0.0, 1.0, -0.2); group.add(sh2); props.shelf.push(sh2);
    const bn = bins(-0.83, 0.674, -0.2, ['#d8cbb8', '#a9a39a', '#efe9df'], 0.18, 0.2); group.add(bn); props.bins.push(bn);
    const t1 = towelStack(['#efe8dc', '#cdb89c'], -0.1, 1.014, -0.2, 0.28, 0.2); group.add(t1); props.towels.push(t1);
    const p1 = plant(0.3, 1.014, -0.2, 0.6, '#efe9df'); group.add(p1); props.plant.push(p1);
    const b1 = basket(0.95, floorY, 0.32, 0.16, 0.3); group.add(b1); props.basket.push(b1);
    light = { keyPos: new THREE.Vector3(2.2, 1.5, 1.1), keyColor: 0xffe6c8, key: 2.4, hemiSky: 0xfff2e2, hemiGround: 0xcbb69c, hemi: 0.8, rim: 0.35, exposure: 1.0, shadowBox: 1.1 };
  } else if (id === 'F') {
    // 暖灰水泥棚：弧形无缝水泥背景（地面—圆角—背墙）+ 水泥展台（台面 y=0）+ 水泥方块与干枝花器；左前上方暖色柔光
    const fY = -0.45, backZ = -2.0, R0 = 0.9;
    const cMat = std({ map: concreteTex('#bdb5aa', 41), roughness: 0.9 }); cMat.map!.repeat.set(4, 3);
    group.add(plane(9, 5.5, cMat, [0, fY, backZ + R0 + 2.75], [-Math.PI / 2, 0, 0]));
    group.add(plane(9, 4.5, cMat, [0, fY + R0 + 2.25, backZ], [0, 0, 0]));
    const cove = new THREE.Mesh(new THREE.CylinderGeometry(R0, R0, 9, 48, 1, true, Math.PI, Math.PI / 2), cMat);
    cove.rotation.z = Math.PI / 2; cove.position.set(0, fY + R0, backZ + R0); cove.receiveShadow = true; group.add(cove);
    group.add(box(0.9, 0.45, 0.52, std({ map: concreteTex('#c4bdb2', 43), roughness: 0.85 }), 0, -0.225, 0, 0.008));
    const d1 = box(0.32, 0.32, 0.32, std({ map: concreteTex('#b3aba0', 45), roughness: 0.9 }), 0.78, fY + 0.16, -0.2, 0.006);
    const d2 = box(0.2, 0.2, 0.2, std({ map: concreteTex('#c9c2b8', 47), roughness: 0.9 }), 0.74, fY + 0.42, -0.24, 0.005);
    const vase = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.06, 0.2, 32), std({ color: '#efeae2', roughness: 0.55 })); vase.position.set(-0.36, 0.1, -0.12); vase.castShadow = true;
    const dec = new THREE.Group(); dec.add(d1, d2, vase);
    const twig = std({ color: '#7a5f45', roughness: 0.9 }); const r = rng(5);
    for (let i = 0; i < 7; i++) { const t = new THREE.Mesh(new THREE.CylinderGeometry(0.0025, 0.004, 0.32 + r() * 0.2, 6), twig); t.position.set(-0.36 + (r() - 0.5) * 0.05, 0.36, -0.12 + (r() - 0.5) * 0.05); t.rotation.set((r() - 0.5) * 0.5, 0, (r() - 0.5) * 0.6); t.castShadow = true; dec.add(t); }
    group.add(dec); props.decor.push(dec);
    light = { keyPos: new THREE.Vector3(-1.7, 2.3, 1.7), keyColor: 0xffe8d2, key: 2.6, hemiSky: 0xf2ede6, hemiGround: 0x9a9289, hemi: 0.6, rim: 0.8, exposure: 1.0, shadowBox: 1.2, sky: 0xcfc8be };
  } else if (id === 'G') {
    // 木质家居台面：胡桃木桌面（y=0）+ 虚化客厅背景（沙发、落地灯、挂画、左侧大窗光）+ 桌面小物
    const fY = -0.75;
    const walnut = std({ map: woodTex('#6e4b33', '40,24,14', 61, 1), roughness: 0.45 });
    group.add(box(1.5, 0.035, 0.76, walnut, 0, -0.0175, 0, 0.004));
    for (const [x, z] of [[-0.68, -0.32], [0.68, -0.32], [-0.68, 0.32], [0.68, 0.32]]) group.add(box(0.045, 0.715, 0.045, walnut, x, fY + 0.3575, z));
    group.add(plane(8, 6, std({ map: woodTex('#a98a67', '80,56,32', 63, 8), roughness: 0.6 }), [0, fY, 0.5], [-Math.PI / 2, 0, 0]));
    group.add(plane(8, 3.2, std({ color: '#ece6dd', roughness: 0.93 }), [0, fY + 1.6, -2.4], [0, 0, 0]));
    const art = tex(512, 640, (g, w, h) => { g.fillStyle = '#f3efe8'; g.fillRect(0, 0, w, h); g.fillStyle = '#c9b49a'; g.fillRect(60, 80, 260, 300); g.fillStyle = '#8fa39a'; g.beginPath(); g.arc(330, 420, 120, 0, 7); g.fill(); g.fillStyle = '#d9cbb8'; g.fillRect(140, 380, 200, 180); });
    group.add(box(0.62, 0.78, 0.03, std({ color: '#3b2a1e', roughness: 0.6 }), 0.55, 0.95, -2.37), plane(0.56, 0.72, std({ map: art, roughness: 0.9 }), [0.55, 0.95, -2.35], [0, 0, 0]));
    const linen = std({ color: '#cfc6b8', map: fabricTex('#cfc6b8', 65), roughness: 0.97 });
    group.add(box(1.7, 0.42, 0.85, linen, -1.0, fY + 0.21, -1.85, 0.06), box(1.7, 0.45, 0.22, linen, -1.0, fY + 0.62, -2.18, 0.08));
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 1.5, 12), std({ color: '#2a2a2a', metalness: 0.6, roughness: 0.4 })); pole.position.set(1.15, fY + 0.75, -1.9);
    const shade = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.2, 0.26, 32, 1, true), new THREE.MeshStandardMaterial({ color: '#f4ead8', emissive: '#ffdcae', emissiveIntensity: 0.6, side: THREE.DoubleSide })); shade.position.set(1.15, fY + 1.55, -1.9);
    group.add(pole, shade);
    const win = plane(1.2, 2.0, new THREE.MeshBasicMaterial({ color: new THREE.Color(1.65, 1.6, 1.5) }), [-2.6, fY + 1.3, -0.6], [0, Math.PI / 2, 0]); win.receiveShadow = false; group.add(win);
    group.add(plane(6, 3.2, std({ color: '#e6dfd4', roughness: 0.93 }), [-2.62, fY + 1.6, 0.2], [0, Math.PI / 2, 0]));
    const cup = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.035, 0.09, 32), std({ color: '#e9e4dc', roughness: 0.35 })); cup.position.set(0.46, 0.045, 0.14); cup.castShadow = true;
    const books = new THREE.Group(); books.add(box(0.22, 0.03, 0.16, std({ color: '#5d6b74', roughness: 0.8 }), 0.5, 0.015, -0.14), box(0.2, 0.025, 0.15, std({ color: '#c9b79c', roughness: 0.8 }), 0.51, 0.0425, -0.135));
    const dec = new THREE.Group(); dec.add(cup, books); group.add(dec); props.decor.push(dec);
    const p1 = plant(-0.48, 0.0, -0.12, 0.65, '#d8d2c8'); group.add(p1); props.plant.push(p1);
    light = { keyPos: new THREE.Vector3(-2.4, 1.3, 0.2), keyColor: 0xfff1e0, key: 2.4, hemiSky: 0xfbf3e8, hemiGround: 0xb59c80, hemi: 0.65, rim: 0.4, exposure: 1.0, shadowBox: 1.2 };
  } else if (id === 'H') {
    // 小户型独立洗衣间：1.56m 宽窄间，两侧墙、灰绿小方砖、通长台面 + 右上吊柜 + 左侧晾衣杆与衣架 + 顶部面板灯
    const fY = -0.86, half = 0.78;
    const tiles = std({ map: tileTex('#dfe6df', '#c3ccc3', 10, 12, 71), roughness: 0.4 });
    group.add(plane(1.56, 2.5, tiles, [0, 0.39, -0.33], [0, 0, 0]));
    group.add(plane(3, 2.5, std({ color: '#e7ebe6', roughness: 0.9 }), [-half, 0.39, 1.15], [0, Math.PI / 2, 0]));
    group.add(plane(3, 2.5, std({ color: '#e7ebe6', roughness: 0.9 }), [half, 0.39, 1.15], [0, -Math.PI / 2, 0]));
    group.add(plane(1.56, 3, std({ map: tileTex('#b9bcbc', '#9da1a2', 6, 12, 73), roughness: 0.55 }), [0, fY, 1.15], [-Math.PI / 2, 0, 0]));
    group.add(plane(1.56, 3, std({ color: '#f6f7f5', roughness: 0.95 }), [0, 1.62, 1.15], [Math.PI / 2, 0, 0]));
    const led = plane(0.6, 0.6, new THREE.MeshBasicMaterial({ color: new THREE.Color(1.8, 1.8, 1.82) }), [0, 1.615, 0.35], [Math.PI / 2, 0, 0]); led.receiveShadow = false; group.add(led);
    group.add(box(1.54, 0.03, 0.62, std({ color: '#f3f2ee', roughness: 0.4 }), 0, -0.015, -0.02));
    group.add(cabinet(-0.76, 0.76, -0.32, 0.28, -0.03, fY, std({ color: '#cfd7d0', roughness: 0.7 }), '#c8c8c8', 2));
    const upper = box(0.42, 0.6, 0.32, std({ color: '#cfd7d0', roughness: 0.7 }), 0.55, 1.05, -0.17, 0.004); group.add(upper); props.shelf.push(upper);
    const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.01, 0.01, 0.62, 16), std({ color: '#d9d9d9', metalness: 0.9, roughness: 0.25 })); rod.rotation.z = Math.PI / 2; rod.position.set(-0.46, 1.28, -0.12);
    const hang = new THREE.Group(); hang.add(rod);
    for (const x of [-0.66, -0.52, -0.38]) { const hook = new THREE.Mesh(new THREE.TorusGeometry(0.018, 0.003, 6, 16, Math.PI * 1.4), std({ color: '#cfcfcf', metalness: 0.8, roughness: 0.3 })); hook.position.set(x, 1.27, -0.12); hook.rotation.y = Math.PI / 2; const bar = box(0.003, 0.003, 0.36, std({ color: '#e4e1db', roughness: 0.5 }), x, 1.17, -0.12); const s1 = box(0.003, 0.14, 0.003, std({ color: '#e4e1db', roughness: 0.5 }), x, 1.2, -0.21); s1.rotation.x = 0.9; const s2 = s1.clone(); s2.position.z = -0.03; s2.rotation.x = -0.9; hang.add(hook, bar, s1, s2); }
    group.add(hang); props.decor.push(hang);
    const t1 = towelStack(['#f4f2ee', '#dfe6df'], -0.5, 0.0, -0.08, 0.26, 0.2); group.add(t1); props.towels.push(t1);
    const b1 = basket(0.48, fY, 0.5, 0.15, 0.28); group.add(b1); props.basket.push(b1);
    light = { keyPos: new THREE.Vector3(0.15, 2.4, 0.9), keyColor: 0xf4f6ff, key: 2.1, hemiSky: 0xf2f5f3, hemiGround: 0xb8bdb8, hemi: 0.95, rim: 0.3, exposure: 1.0, shadowBox: 1.0 };
  } else if (id === 'I') {
    // 落地家电展示区：低展台（台面 y=0）+ 抛光浅灰地坪 + 木格栅背墙与竖向灯带 + 两侧大盆栽；前右上方冷白主光
    const fY = -0.06;
    group.add(box(1.4, 0.06, 1.1, std({ color: '#f1efeb', roughness: 0.35 }), 0, -0.03, 0.05, 0.01));
    const floorMat = new THREE.MeshPhysicalMaterial({ color: '#c9c8c5', roughness: 0.28, clearcoat: 0.4, clearcoatRoughness: 0.3 });
    group.add(plane(10, 7, floorMat, [0, fY, 1.0], [-Math.PI / 2, 0, 0]));
    group.add(plane(10, 4, std({ color: '#dedbd6', roughness: 0.9 }), [0, fY + 2.0, -1.6], [0, 0, 0]));
    const slat = std({ map: woodTex('#b08a63', '80,56,32', 81, 1), roughness: 0.6 });
    for (let i = 0; i < 26; i++) group.add(box(0.045, 2.6, 0.05, slat, -1.2 + i * 0.096, fY + 1.3, -1.56));
    for (const x of [-1.35, 1.35]) { const strip = box(0.03, 2.4, 0.02, new THREE.MeshBasicMaterial({ color: new THREE.Color(1.9, 1.85, 1.75) }), x, fY + 1.3, -1.54); strip.castShadow = false; group.add(strip); }
    const p1 = plant(-1.7, fY, -0.9, 2.6, '#3b3c3e'), p2 = plant(1.7, fY, -0.9, 2.3, '#3b3c3e'); group.add(p1, p2); props.plant.push(p1, p2);
    light = { keyPos: new THREE.Vector3(1.4, 2.8, 2.0), keyColor: 0xf6f8ff, key: 2.5, hemiSky: 0xf4f4f2, hemiGround: 0xa9a7a2, hemi: 0.6, rim: 0.9, exposure: 1.0, shadowBox: 1.5 };
  } else if (id === 'J') {
    // 户外庭院：石材铺地（地面 y=0）+ 后方与左侧矮石墙 + 种植池与灌木 + 一棵树；逆光暖色日光 + 天空
    const pav = std({ map: tileTex('#b3aa9c', '#857d71', 6, 6, 91), roughness: 0.85 }); pav.map!.repeat.set(3, 3);
    group.add(plane(14, 14, pav, [0, 0, 0], [-Math.PI / 2, 0, 0]));
    const stone = std({ map: concreteTex('#b8ad9c', 93), roughness: 0.9 });
    group.add(box(9, 0.6, 0.3, stone, 0, 0.3, -3.2), box(0.3, 0.6, 6, stone, -4.2, 0.3, 0));
    for (const x of [-1.6, 1.6]) { group.add(box(1.4, 0.45, 0.5, stone, x, 0.225, -2.7)); const sh = new THREE.Group(); const r = rng(Math.round(x * 10) + 7); for (let i = 0; i < 6; i++) { const b = new THREE.Mesh(new THREE.SphereGeometry(0.22 + r() * 0.12, 16, 12), std({ color: '#4d6b3c', roughness: 0.85 })); b.position.set(x + (r() - 0.5) * 1.0, 0.6 + r() * 0.15, -2.7 + (r() - 0.5) * 0.2); b.castShadow = true; sh.add(b); } group.add(sh); props.plant.push(sh); }
    const tree = new THREE.Group(); const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.12, 2.2, 12), std({ color: '#6b5440', roughness: 0.9 })); trunk.position.set(-3.0, 1.1, -2.4); trunk.castShadow = true; tree.add(trunk);
    tree.add(crown(-3.0, 2.6, -2.4, 1.0, 17));
    group.add(tree); props.plant.push(tree);
    light = { keyPos: new THREE.Vector3(-4, 6, -3), keyColor: 0xfff0d8, key: 3.2, hemiSky: 0xcfe2f5, hemiGround: 0xa89b88, hemi: 1.0, rim: 0.6, exposure: 0.95, shadowBox: 3.5, sky: 0xbfd6ec };
  } else if (id === 'K') {
    // 公园草地：草坪（地面 y=0）+ 砾石小径 + 远处树与灌木；前右侧阳光
    group.add(plane(40, 40, std({ map: grassTex(101), roughness: 0.95 }), [0, 0, 0], [-Math.PI / 2, 0, 0]));
    const path = plane(1.6, 40, std({ map: stoneTex('#c8bfae', 103), roughness: 0.9 }), [2.6, 0.002, 0], [-Math.PI / 2, 0, 0.12]); group.add(path);
    const r = rng(29); const trees = new THREE.Group();
    for (let i = 0; i < 9; i++) { const a = -0.3 - (i / 8) * 2.6, d = 9 + r() * 5; const x = Math.cos(a) * d, z = Math.sin(a) * d; const tr = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.18, 2.6, 10), std({ color: '#6b5440', roughness: 0.9 })); tr.position.set(x, 1.3, z); tr.castShadow = true; trees.add(tr); trees.add(crown(x, 3.2 + r() * 0.6, z, 1.6 + r() * 0.5, 200 + i)); }
    group.add(trees); props.plant.push(trees);
    light = { keyPos: new THREE.Vector3(5, 7, 4), keyColor: 0xfff3dd, key: 3.0, hemiSky: 0xcfe3f6, hemiGround: 0x7d8f5a, hemi: 1.0, rim: 0.5, exposure: 0.95, shadowBox: 3.5, sky: 0xbcd7ef };
  } else if (id === 'L') {
    // 封闭平整骑行展示场地：沥青场地（地面 y=0）+ 白色边线/黄色中线 + 锥桶 + 场地围栏 + 远处树；高位日光
    group.add(plane(18, 12, std({ map: asphaltTex(111), roughness: 0.85 }), [0, 0, -1], [-Math.PI / 2, 0, 0]));
    const white = std({ color: '#f2f2ee', roughness: 0.7 }), yellow = std({ color: '#e8c33a', roughness: 0.7 });
    for (const z of [-3.5, 2.5]) group.add(box(14, 0.004, 0.1, white, 0, 0.002, z));
    for (let i = 0; i < 9; i++) group.add(box(0.9, 0.004, 0.1, yellow, -6 + i * 1.5, 0.002, -0.5));
    const cones = new THREE.Group(); const cmat = std({ color: '#f07a1e', roughness: 0.6 }), band = std({ color: '#f5f5f0', roughness: 0.5 });
    for (const [x, z] of [[-2.2, -2.2], [2.2, -2.2], [-3.6, 1.6], [3.6, 1.6]]) { const c = new THREE.Mesh(new THREE.ConeGeometry(0.13, 0.42, 24), cmat); c.position.set(x, 0.21, z); c.castShadow = true; const b2 = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.09, 0.06, 24), band); b2.position.set(x, 0.2, z); const base = box(0.3, 0.03, 0.3, cmat, x, 0.015, z); cones.add(c, b2, base); }
    group.add(cones); props.decor.push(cones);
    const fence = new THREE.Group(); const post = std({ color: '#5c6166', metalness: 0.5, roughness: 0.5 });
    for (let i = 0; i <= 12; i++) fence.add(box(0.05, 1.0, 0.05, post, -7.2 + i * 1.2, 0.5, -5.2));
    fence.add(box(14.4, 0.04, 0.04, post, 0, 0.95, -5.2), box(14.4, 0.04, 0.04, post, 0, 0.5, -5.2));
    group.add(fence); props.decor.push(fence);
    const r = rng(37); const trees = new THREE.Group();
    for (let i = 0; i < 8; i++) { const x = -9 + i * 2.6 + r(), z = -8 - r() * 2; trees.add(crown(x, 2.4 + r() * 0.6, z, 1.3 + r() * 0.4, 300 + i)); }
    group.add(trees); props.plant.push(trees);
    light = { keyPos: new THREE.Vector3(2, 8, 3), keyColor: 0xfff6e6, key: 3.0, hemiSky: 0xd2e4f5, hemiGround: 0x6d6c68, hemi: 0.95, rim: 0.5, exposure: 0.95, shadowBox: 3.5, sky: 0xc4dbef };
  }
  group.traverse((o: any) => { if (o.isMesh && o.material?.isMeshBasicMaterial) o.castShadow = false; });

  // 写实版：加载 Cycles 同源道具几何，替换程序化占位道具
  const glbUrl = PROPS_GLB[id];
  if (glbUrl) {
    const placeholders = [...props.towels, ...props.basket, ...props.plant, ...props.decor];
    new GLTFLoader().load(glbUrl, (gltf) => {
      for (const o of placeholders) o.parent?.remove(o);
      for (const k of ['towels', 'basket', 'plant', 'decor'] as const) props[k] = props[k].filter((o) => !placeholders.includes(o));
      const root = gltf.scene; root.name = 'CYCLES_PROPS';
      root.traverse((o: any) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
      for (const c of [...root.children]) {
        const n = c.name.toLowerCase();
        const k: keyof RoomProps | null = n.startsWith('towel') ? 'towels' : n.startsWith('wicker_basket') ? 'basket' : n.startsWith('potted_plant') ? 'plant'
          : (n.startsWith('dispenser') || n.startsWith('pump_') || n.startsWith('ceramic_vase')) ? 'decor' : null;
        if (k) props[k].push(c);
      }
      group.add(root);
      group.userData.propsSource = glbUrl;
    }, undefined, (e) => console.warn('预览道具 glTF 加载失败', glbUrl, e));
  }

  // 环境反射代理：同一套几何（共享材质）+ 同样的灯光，从产品中心高度拍摄
  const envScene = new THREE.Scene();
  const clone = group.clone(true); clone.position.y -= 0.17; envScene.add(clone); // 以产品中部为采样点
  envScene.add(new THREE.HemisphereLight(light.hemiSky, light.hemiGround, light.hemi * 1.2));
  const sun = new THREE.DirectionalLight(light.keyColor, light.key); sun.position.copy(light.keyPos); envScene.add(sun);
  envScene.background = new THREE.Color(light.sky ?? 0xf2f2f0);
  return { id, group, props, envScene, light };
}
