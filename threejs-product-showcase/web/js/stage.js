// 摄影棚：背景渐变、PMREM 柔光箱环境（实时 WebGL 反射，不是光线追踪）、主光/轮廓光与阴影、地台/墙面。
// A = 深石墨棚；B = 暖白棚；C = 中性灰墙 + 台面（壁挂外观，不画任何支架）。
import * as THREE from 'three';

const hdr = (hex, k) => new THREE.Color(hex).multiplyScalar(k);

export const LOOKS = {
  // N = 资产对照用中性灯光（只用于审核静帧，不进成片）
  N: {
    bg: ['#c9cbcd', '#bdbfc1', '#a9abae'], fade: '#bdbfc1', exposure: 0.92,
    floor: { color: '#c3c5c7', rough: 0.7, metal: 0.0, radius: 5.0, env: 0.3, pool: 0.6 },
    env: { room: '#8a8c8f', roomK: 1, panels: [
      { p: [0, 2.9, 0.6], s: [3.4, 2.4], c: '#ffffff', k: 4.6 }, { p: [-2.7, 1.3, 1.4], s: [1.3, 2.8], c: '#ffffff', k: 3.0 },
      { p: [2.7, 1.3, 1.2], s: [1.3, 2.8], c: '#ffffff', k: 3.0 }, { p: [0, 1.0, 3.4], s: [1.6, 2.2], c: '#ffffff', k: 2.0 }, { p: [0, 1.2, -3.2], s: [2.4, 2.2], c: '#ffffff', k: 2.0 }] },
    key: { pos: [-1.2, 2.5, 2.1], color: '#ffffff', k: 1.9 }, rim: { pos: [1.6, 1.6, -1.8], color: '#ffffff', k: 0.8 },
    fill: { sky: '#ffffff', ground: '#8a8c8f', k: 0.5 }, envK: 0.85, ghost: { color: '#2a6f80', base: 0.03, rim: 0.42, pow: 2.0 },
  },
  A: {
    bg: ['#1f2227', '#131519', '#0a0b0d'], fade: '#0b0c0e', exposure: 1.0,
    floor: { color: '#2a2d33', rough: 0.62, metal: 0.0, radius: 5.0, env: 0.12, pool: 0.2 },
    env: {
      room: '#050608', roomK: 1,
      panels: [
        { p: [0, 2.6, 0.5], s: [2.6, 1.8], c: '#ffffff', k: 9 },          // 顶部大柔光
        { p: [-2.4, 1.1, 1.4], s: [0.9, 2.4], c: '#f3f6ff', k: 5.5 },     // 左前条形柔光
        { p: [2.6, 1.0, 0.6], s: [0.7, 2.2], c: '#ffffff', k: 3.2 },      // 右侧条形
        { p: [-1.6, 1.2, -2.6], s: [0.3, 2.2], c: '#b9e6f1', k: 3.4 },    // 后左冷青轮廓（克制）
        { p: [1.9, 1.3, -2.4], s: [0.26, 2.0], c: '#b9e6f1', k: 3.0 },    // 后右冷青轮廓
        { p: [0, 0.6, 3.2], s: [3.0, 1.2], c: '#cfd6e0', k: 0.9 },        // 正面低强度补光板
      ],
    },
    key: { pos: [-1.3, 2.4, 1.9], color: '#ffffff', k: 2.4 },
    rim: { pos: [1.6, 1.5, -2.0], color: '#c9e9f1', k: 1.0 },
    fill: { sky: '#aab4c4', ground: '#0c0d10', k: 0.34 },
    envK: 1.0, ghost: { color: '#9fe2f2', base: 0.035, rim: 0.5, pow: 2.2 },
  },
  B: {
    bg: ['#f6f3ee', '#ebe7e0', '#d6d1c8'], fade: '#efebe5', exposure: 0.9,
    floor: { color: '#ebe7e0', rough: 0.6, metal: 0.0, radius: 5.0, env: 0.3, pool: 0.55 },
    env: {
      room: '#9d9890', roomK: 1,
      panels: [
        { p: [0, 2.7, 0.4], s: [3.2, 2.2], c: '#fffcf7', k: 5.2 },
        { p: [-2.6, 1.2, 1.2], s: [1.2, 2.6], c: '#fffdf9', k: 3.6 },
        { p: [2.7, 1.1, 0.8], s: [0.9, 2.4], c: '#ffffff', k: 2.6 },
        { p: [0, 0.9, 3.4], s: [1.4, 1.9], c: '#fffdf8', k: 2.4 },        // 正面柔光箱（黑玻璃门上的反光）
        { p: [-1.8, 1.3, -2.6], s: [0.4, 2.2], c: '#bfeaf2', k: 2.6 },
        { p: [0, -0.4, 0], s: [8, 8], c: '#5d5952', k: 1, up: true },      // 暗地面：给白机身底部留层次
      ],
    },
    key: { pos: [-1.5, 2.5, 2.0], color: '#fffbf5', k: 2.0 },
    rim: { pos: [1.7, 1.4, -1.9], color: '#d5f1f6', k: 0.9 },
    fill: { sky: '#fffdf9', ground: '#928e88', k: 0.42 },
    envK: 0.82, ghost: { color: '#2a6f80', base: 0.03, rim: 0.42, pow: 2.0 },
  },
  C: {
    bg: ['#c2c4c6', '#b3b5b7', '#9c9ea1'], fade: '#b3b5b7', exposure: 0.9,
    floor: { color: '#c6c8ca', rough: 0.68, metal: 0.0, radius: 5.0, env: 0.3, pool: 0.62 },   // 仅横版外观展示用（中性摄影棚）
    env: {
      room: '#77797c', roomK: 1,
      panels: [
        { p: [0, 2.9, 1.2], s: [3.2, 2.0], c: '#ffffff', k: 5.0 },
        { p: [-2.6, 1.4, 1.6], s: [1.2, 2.8], c: '#ffffff', k: 3.4 },
        { p: [2.7, 1.3, 1.2], s: [0.8, 2.6], c: '#ffffff', k: 2.4 },
        { p: [0.2, 1.0, 3.4], s: [1.2, 2.2], c: '#ffffff', k: 2.2 },
        { p: [0, -0.6, 1.0], s: [8, 8], c: '#56585b', k: 1, up: true },
      ],
    },
    key: { pos: [-1.2, 2.3, 2.2], color: '#ffffff', k: 2.1 },
    rim: { pos: [1.9, 1.2, 1.0], color: '#dff3f7', k: 0.7 },
    fill: { sky: '#ffffff', ground: '#86888b', k: 0.42 },
    envK: 0.85, ghost: { color: '#2a6f80', base: 0.03, rim: 0.42, pow: 2.0 },
    wall: { color: '#b7b9bb', rough: 0.92 }, counter: { color: '#e6e3de', rough: 0.4 },
  },
};

function gradientTexture(stops, w = 16, h = 1024) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  const g = c.getContext('2d'); const gr = g.createLinearGradient(0, 0, 0, h);
  stops.forEach((s, i) => gr.addColorStop(i / (stops.length - 1), s));
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

function radialAlpha(inner = 0.25, size = 512) {
  const c = document.createElement('canvas'); c.width = c.height = size;
  const g = c.getContext('2d'); const gr = g.createRadialGradient(size / 2, size / 2, size * 0.5 * inner, size / 2, size / 2, size * 0.5);
  gr.addColorStop(0, '#ffffff'); gr.addColorStop(0.3, '#b0b0b0'); gr.addColorStop(0.62, '#3a3a3a'); gr.addColorStop(1, '#000000');
  g.fillStyle = gr; g.fillRect(0, 0, size, size);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.NoColorSpace; return t;
}

function poolMap(edge = 0.3, size = 512) {
  const c = document.createElement('canvas'); c.width = c.height = size;
  const g = c.getContext('2d'); const gr = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  const v = (k) => { const x = Math.round(255 * k); return `rgb(${x},${x},${x})`; };
  gr.addColorStop(0, v(1)); gr.addColorStop(0.1, v(0.92)); gr.addColorStop(0.3, v(edge + (1 - edge) * 0.42)); gr.addColorStop(0.6, v(edge)); gr.addColorStop(1, v(edge));
  g.fillStyle = gr; g.fillRect(0, 0, size, size);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

function softBlob(size = 256) {
  const c = document.createElement('canvas'); c.width = c.height = size;
  const g = c.getContext('2d'); const gr = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  gr.addColorStop(0, 'rgba(0,0,0,1)'); gr.addColorStop(0.45, 'rgba(0,0,0,0.55)'); gr.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = gr; g.fillRect(0, 0, size, size);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

function buildEnv(renderer, spec) {
  const s = new THREE.Scene();
  const room = new THREE.Mesh(new THREE.BoxGeometry(14, 10, 14), new THREE.MeshBasicMaterial({ color: hdr(spec.room, spec.roomK), side: THREE.BackSide }));
  room.position.y = 2; s.add(room);
  for (const p of spec.panels) {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(p.s[0], p.s[1]), new THREE.MeshBasicMaterial({ color: hdr(p.c, p.k), side: THREE.DoubleSide }));
    m.position.set(...p.p);
    if (p.up) m.rotation.x = -Math.PI / 2; else m.lookAt(0, 0.35, 0);
    s.add(m);
  }
  const pm = new THREE.PMREMGenerator(renderer);
  const rt = pm.fromScene(s, 0.03, 0.1, 40);
  pm.dispose();
  s.traverse((o) => { if (o.isMesh) { o.geometry.dispose(); o.material.dispose(); } });
  return rt.texture;
}

export function createStage(renderer, key, { w, h }) {
  const L = LOOKS[key];
  const scene = new THREE.Scene();
  scene.background = gradientTexture(L.bg);
  scene.environment = buildEnv(renderer, L.env);
  scene.environmentIntensity = L.envK;
  const camera = new THREE.PerspectiveCamera(30, w / h, 0.03, 40);

  const keyLight = new THREE.DirectionalLight(L.key.color, L.key.k);
  keyLight.position.set(...L.key.pos);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(4096, 4096);
  keyLight.shadow.bias = -0.00012; keyLight.shadow.normalBias = 0.0018;
  const sc = keyLight.shadow.camera; sc.near = 0.5; sc.far = 8; sc.left = -0.75; sc.right = 0.75; sc.top = 1.1; sc.bottom = -0.5; sc.updateProjectionMatrix();
  keyLight.target.position.set(0, 0.25, 0);
  const rimLight = new THREE.DirectionalLight(L.rim.color, L.rim.k);
  rimLight.position.set(...L.rim.pos); rimLight.target.position.set(0, 0.2, 0);
  const fill = new THREE.HemisphereLight(L.fill.sky, L.fill.ground, L.fill.k);
  scene.add(keyLight, keyLight.target, rimLight, rimLight.target, fill);

  const set = new THREE.Group(); set.name = 'SET'; scene.add(set);
  const extras = {};
  if (L.floor) {
    // 地台：产品周围一片“光池”，向外同时变暗并淡出到背景渐变（任何机位下都没有地平线硬边）
    const R = L.floor.radius;
    const floor = new THREE.Mesh(new THREE.CircleGeometry(R, 128), new THREE.MeshStandardMaterial({
      color: L.floor.color, roughness: L.floor.rough, metalness: L.floor.metal, transparent: true, map: poolMap(L.floor.pool), alphaMap: radialAlpha(0.06), envMapIntensity: L.floor.env,
    }));
    floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; floor.renderOrder = -2; set.add(floor);
    extras.floor = floor;
  }
  if (L.wall) {
    // 墙面在产品背面（z = wallZ，由适配器在量取真实包围盒后设置）；台面在机身下方留出真实空间
    const wall = new THREE.Mesh(new THREE.PlaneGeometry(9, 7), new THREE.MeshStandardMaterial({ color: L.wall.color, roughness: L.wall.rough, envMapIntensity: 0.35 }));
    wall.receiveShadow = true; wall.position.set(0, 1.2, 0); set.add(wall); extras.wall = wall;
    const counter = new THREE.Mesh(new THREE.BoxGeometry(9, 0.04, 0.62), new THREE.MeshPhysicalMaterial({ color: L.counter.color, roughness: L.counter.rough, clearcoat: 0.25, clearcoatRoughness: 0.35, envMapIntensity: 0.6 }));
    counter.receiveShadow = true; counter.castShadow = true; set.add(counter); extras.counter = counter;
    const splash = new THREE.Mesh(new THREE.BoxGeometry(9, 0.9, 0.6), new THREE.MeshStandardMaterial({ color: '#d9d6d1', roughness: 0.7, envMapIntensity: 0.4 }));
    splash.receiveShadow = true; set.add(splash); extras.cabinet = splash;
  }
  // 接触阴影（柔和、近处最深）；位置/大小由适配器按真实包围盒设置
  const blob = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: softBlob(), transparent: true, depthWrite: false, opacity: 0.5, toneMapped: false }));
  blob.rotation.x = -Math.PI / 2; blob.position.y = 0.0015; blob.renderOrder = -1; set.add(blob); extras.blob = blob;

  renderer.toneMappingExposure = L.exposure;
  const base = { exposure: L.exposure, key: L.key.k, rim: L.rim.k, fill: L.fill.k, env: L.envK, blob: 0.5 };

  // 每帧从基线完整设置（look = 本帧的倍率，全部来自时间轴通道）
  function applyLook(k) {
    renderer.toneMappingExposure = base.exposure * (k.exposure ?? 1);
    keyLight.intensity = base.key * (k.key ?? 1);
    rimLight.intensity = base.rim * (k.rim ?? 1);
    fill.intensity = base.fill * (k.fill ?? 1);
    scene.environmentIntensity = base.env * (k.env ?? 1);
    scene.environmentRotation.set(0, THREE.MathUtils.degToRad(k.envRot ?? 0), 0);
    extras.blob.material.opacity = base.blob * (k.blob ?? 1);
  }
  return { scene, camera, look: L, keyLight, rimLight, fill, set, extras, applyLook };
}
