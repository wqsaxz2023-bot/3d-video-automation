// 产品层：只加载 tools/build_product.py 从原始 OBJ 导出的可见零件（几何不做任何修改），
// Three.js 物理材质 + 代码搭建的棚拍环境光 + 柔和投影/接地阴影，透明背景输出，供与背景/文字层合成。
import * as THREE from 'three';
import { makePanelTextures, PANEL } from './panel.js';

const FLOOR_Y = -0.28925; // 脚垫最低点（OBJ 实测 -289.25mm）

export const MATERIALS = {
  // 机身：石墨灰细腻金属漆（实拍 02_产品图片 灰色款）
  body: { color: '#6b6d71', metalness: 0.4, roughness: 0.38, clearcoat: 0.45, clearcoatRoughness: 0.18 },
  // 底座：黑色哑光塑料
  base: { color: '#08090a', metalness: 0.0, roughness: 0.5, clearcoat: 0.08, clearcoatRoughness: 0.4 },
  // 上盖侧沿：黑色亮面
  lid_edge: { color: '#0b0c0e', metalness: 0.0, roughness: 0.2, clearcoat: 0.8, clearcoatRoughness: 0.08 },
  // 口沿圈 + 出水嘴：浅灰哑光塑料（用户实拍 reference/口沿颜色实拍.webp，取色 #bebdb9–#d1d0c9 去暖色偏）
  trim: { color: '#d4d5d7', metalness: 0.0, roughness: 0.36, clearcoat: 0.3, clearcoatRoughness: 0.3 },
  // 其他可见小件（脚垫、铰链、后部接口）
  dark: { color: '#141517', metalness: 0.0, roughness: 0.5 },
};

function envScene(az, opt) {  // opt 可被调试参数临时改写
  // 棚拍环境：渐变穹顶 + 柔光箱（自发光面，HDR 强度 >1），方位相对相机 az 摆放
  const s = new THREE.Scene();
  const dome = new THREE.Mesh(new THREE.SphereGeometry(40, 64, 32), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false,
    uniforms: { top: { value: new THREE.Color(opt.domeTop) }, hor: { value: new THREE.Color(opt.domeHorizon) }, bot: { value: new THREE.Color(opt.domeBottom) } },
    vertexShader: 'varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
    fragmentShader: 'uniform vec3 top, hor, bot; varying vec3 vP; void main(){ float y = vP.y; vec3 c = y > 0.0 ? mix(hor, top, pow(y, 0.6)) : mix(hor, bot, pow(-y, 0.8)); gl_FragColor = vec4(c, 1.0); }',
  }));
  s.add(dome);
  const box = (azOff, el, dist, w, h, I, color = '#ffffff') => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(I), side: THREE.DoubleSide }));
    const a = THREE.MathUtils.degToRad(az + azOff), e = THREE.MathUtils.degToRad(el);
    m.position.set(dist * Math.cos(e) * Math.sin(a), dist * Math.sin(e), dist * Math.cos(e) * Math.cos(a));
    m.lookAt(0, 0, 0);
    s.add(m);
    return m;
  };
  const qs = new URLSearchParams(location.search);
  const off = (qs.get('envOff') || '').split(',').filter(Boolean).map(Number); // 调试：关闭指定序号的柔光箱
  if (qs.get('envAdd')) opt = { ...opt, boxes: [...opt.boxes, ...JSON.parse(qs.get('envAdd'))] };  // 调试：临时追加柔光箱
  for (const [bi, b] of opt.boxes.entries()) {
    if (off.includes(bi)) continue;
    if (b.panes) { // 带窗棂的窗光：玻璃盖上形成几道干净的长条反射
      const grp = new THREE.Group();
      const pw = (b.w - (b.panes - 1) * b.gap) / b.panes;
      for (let i = 0; i < b.panes; i++) {
        const m = new THREE.Mesh(new THREE.PlaneGeometry(pw, b.h), new THREE.MeshBasicMaterial({ color: new THREE.Color('#ffffff').multiplyScalar(b.I), side: THREE.DoubleSide }));
        m.position.x = -b.w / 2 + pw / 2 + i * (pw + b.gap);
        grp.add(m);
      }
      const a = THREE.MathUtils.degToRad(az + b.az), e = THREE.MathUtils.degToRad(b.el);
      grp.position.set(b.d * Math.cos(e) * Math.sin(a), b.d * Math.sin(e), b.d * Math.cos(e) * Math.cos(a));
      grp.lookAt(0, 0, 0);
      grp.rotateZ(THREE.MathUtils.degToRad(b.tilt || 0));
      s.add(grp);
    } else box(b.az, b.el, b.d, b.w, b.h, b.I, b.color);
  }
  return s;
}

export const LIGHTING = {
  exposure: 1.18,
  env: {
    domeTop: '#26282b', domeHorizon: '#8d9196', domeBottom: '#3c3f43',  // 下半球压暗：机身正面自上而下渐暗、底座更黑（参考图）
    boxes: [
      // 玻璃盖反光（按参考原图：左侧 1/3 大面积弧形亮带 + 深色窗棂线，面板中右部保持深色；
      // 俯角 47° 时玻璃平面只反射方位≈170–200°、仰角≈25–65° 的窄范围，左半部对应 190–200°，见 build/probe_grid.png）
      { az: 193, el: 45, d: 8, w: 2.0, h: 7.5, I: 4.0, panes: 4, gap: 0.2, tilt: -30 },
      { az: 196, el: 28, d: 8, w: 1.8, h: 3.0, I: 3.5, panes: 3, gap: 0.2, tilt: -30 },
      { az: -72, el: 6, d: 6, w: 5.0, h: 5, I: 13.0 },   // 相机左前大柔光箱 → 机身左侧大面积竖向高光（参考图左侧亮度≈200）
      { az: 112, el: 14, d: 6, w: 1.4, h: 6, I: 4.5 },   // 右后轮廓灯 → 右侧边缘亮线（参考图右缘亮度≈107；俯角 47° 时不会反到玻璃盖）
      { az: 0, el: 84, d: 7, w: 4, h: 4, I: 1.0 },       // 顶灯 → 肩部高光
      { az: -25, el: 22, d: 9, w: 6, h: 4, I: 0.1 },     // 正面左侧补光
      { az: 75, el: 12, d: 7, w: 4, h: 5, I: 1.1 },      // 正面右侧弱补光（右侧暗部，参考图亮度≈60）
    ],
  },
  key: { az: 200, el: 33, I: 1.6, color: '#ffffff' },   // 后左主光：投影落向右前方（参考图阴影方向）
  fill: { az: -50, el: 25, I: 0.5, color: '#f2f5fa' },
  shadow: { opacity: 0.56, color: '#26313c', radius: 14, samples: 24 },
  contact: { opacity: 1.0, blur: 2.0, darkness: 2.2, height: 0.05, size: 0.9 },
};

export async function createProduct(cfg, { dataUrl = '../build/web/', tile = 1920 } = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(1);
  renderer.setSize(tile, tile, false);
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = LIGHTING.exposure;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.VSMShadowMap;

  const meta = await (await fetch(dataUrl + 'product.json')).json();
  const buf = await (await fetch(dataUrl + 'product.bin')).arrayBuffer();
  const scene = new THREE.Scene();
  const product = new THREE.Group();
  scene.add(product);
  const panel = makePanelTextures(THREE, PANEL);
  const meshes = {};
  for (const [role, r] of Object.entries(meta.roles)) {
    const g = new THREE.BufferGeometry();
    const pos = new Float32Array(buf, r.pos_offset, r.nverts * 3);
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    g.setIndex(new THREE.BufferAttribute(new Uint32Array(buf, r.idx_offset, r.ntris * 3), 1));
    g.computeVertexNormals();
    let mat;
    if (role === 'lid_glass') {
      smoothTopNormals(g);
      // 黑色钢化玻璃：面板丝印作颜色贴图，数码/圆环作自发光；UV 由顶视平面投影（面板“上”= 铰链方向 -X，“右”= -Z）
      const cx = (r.min[0] + r.max[0]) / 2, cz = (r.min[2] + r.max[2]) / 2, L = PANEL.sizeMM / 1000;
      const uv = new Float32Array(r.nverts * 2);
      for (let i = 0; i < r.nverts; i++) {
        uv[i * 2] = 0.5 + (-(pos[i * 3 + 2] - cz)) / L;
        uv[i * 2 + 1] = 0.5 + (-(pos[i * 3] - cx)) / L;
      }
      g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
      mat = new THREE.MeshPhysicalMaterial({ color: '#ffffff', map: panel.print, emissive: '#ffffff', emissiveMap: panel.glow, emissiveIntensity: 1.25,
        metalness: 0, roughness: 0.02, clearcoat: 1, clearcoatRoughness: 0.01, ior: 1.52, specularIntensity: 1 });
    } else {
      mat = new THREE.MeshPhysicalMaterial(MATERIALS[role]);
    }
    const m = new THREE.Mesh(g, mat);
    m.castShadow = true;
    m.receiveShadow = role !== 'lid_glass';
    product.add(m);
    meshes[role] = m;
  }

  const az = cfg.az;
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envRT = pmrem.fromScene(envScene(az, LIGHTING.env), 0, 0.1, 100, { size: 1024 });
  scene.environment = envRT.texture;

  const dirFrom = (azOff, el, d) => { const a = THREE.MathUtils.degToRad(az + azOff), e = THREE.MathUtils.degToRad(el); return new THREE.Vector3(d * Math.cos(e) * Math.sin(a), d * Math.sin(e), d * Math.cos(e) * Math.cos(a)); };
  const key = new THREE.DirectionalLight(LIGHTING.key.color, LIGHTING.key.I);
  key.position.copy(dirFrom(LIGHTING.key.az, LIGHTING.key.el, 3));
  key.castShadow = true;
  key.shadow.mapSize.set(4096, 4096);
  Object.assign(key.shadow.camera, { left: -0.9, right: 0.9, top: 0.9, bottom: -0.9, near: 1, far: 6 });
  key.shadow.radius = LIGHTING.shadow.radius;
  key.shadow.blurSamples = LIGHTING.shadow.samples;
  key.shadow.bias = -0.0004;
  scene.add(key);
  const fill = new THREE.DirectionalLight(LIGHTING.fill.color, LIGHTING.fill.I);
  fill.position.copy(dirFrom(LIGHTING.fill.az, LIGHTING.fill.el, 3));
  scene.add(fill);

  // 投影接收面（只显示阴影，透明合成到代码背景上）
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(6, 6), new THREE.ShadowMaterial({ color: LIGHTING.shadow.color, opacity: LIGHTING.shadow.opacity }));
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = FLOOR_Y;
  floor.receiveShadow = true;
  scene.add(floor);

  // 接地阴影（底部朝上正交深度 → 两次高斯模糊）
  const contact = makeContactShadow(renderer, scene, product, LIGHTING.contact);
  scene.add(contact.plane);

  // 取景：按 layout.json 的目标外框自动求相机距离与镜头平移
  const cam = new THREE.PerspectiveCamera(cfg.fov, 1, 0.05, 20);
  const target = new THREE.Vector3(0, -0.12, 0);
  const sample = [];
  for (const role of ['body', 'base', 'lid_glass', 'trim', 'lid_edge']) {
    const p = meshes[role].geometry.attributes.position.array;
    for (let i = 0; i < p.length; i += 3 * 37) sample.push(new THREE.Vector3(p[i], p[i + 1], p[i + 2]));
  }
  const D = 1265;
  const project = () => {
    cam.updateMatrixWorld(); cam.updateProjectionMatrix();
    let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
    const v = new THREE.Vector3();
    for (const s of sample) { v.copy(s).project(cam); const px = (v.x + 1) / 2 * D, py = (1 - v.y) / 2 * D; x0 = Math.min(x0, px); x1 = Math.max(x1, px); y0 = Math.min(y0, py); y1 = Math.max(y1, py); }
    return { left: x0, right: x1, top: y0, bottom: y1 };
  };
  const place = (d) => {
    const a = THREE.MathUtils.degToRad(az), e = THREE.MathUtils.degToRad(cfg.el);
    cam.position.set(target.x + d * Math.cos(e) * Math.sin(a), target.y + d * Math.sin(e), target.z + d * Math.cos(e) * Math.cos(a));
    cam.lookAt(target);
  };
  let dist = 1.6, shift;
  cam.clearViewOffset();
  if (cfg.camera) {
    // 反算好的相机（tools/fit_camera.py）：直接使用距离与画面平移
    dist = cfg.camera.dist;
    place(dist);
    shift = { x: cfg.camera.shiftX, y: cfg.camera.shiftY };
  } else {
    for (let i = 0; i < 8; i++) {
      place(dist);
      const b = project();
      dist *= (b.right - b.left) / (cfg.target.right - cfg.target.left);
    }
    place(dist);
    const b0 = project();
    shift = { x: b0.left - cfg.target.left, y: b0.bottom - cfg.target.bottom };
  }

  function render(ctx2d, OUT, ss = 1) {
    // 超采样分块：虚拟画幅 OUT*ss，按 tile 分块渲染后缩小贴到 ctx2d
    const F = OUT * ss, n = Math.ceil(F / tile), S = OUT / D;
    ctx2d.imageSmoothingEnabled = true;
    ctx2d.imageSmoothingQuality = 'high';
    for (let ty = 0; ty < n; ty++) for (let tx = 0; tx < n; tx++) {
      cam.setViewOffset(F, F, shift.x * S * ss + tx * tile, shift.y * S * ss + ty * tile, tile, tile);
      renderer.render(scene, cam);
      ctx2d.drawImage(renderer.domElement, tx * tile / ss, ty * tile / ss, tile / ss, tile / ss);
    }
    cam.clearViewOffset();
  }
  const final = (() => { cam.setViewOffset(D, D, shift.x, shift.y, D, D); const b = project(); cam.clearViewOffset(); return b; })();
  return { render, renderer, scene, camera: cam, meshes, panel, info: { dist, shift, bbox: final, tris: Object.fromEntries(Object.entries(meta.roles).map(([k, v]) => [k, v.ntris])) } };
}

// 玻璃顶面着色法线：对顶面顶点做 4 次多项式曲面最小二乘拟合 y=f(x,z)，用解析法线替换三角面插值法线，
// 镜面反光不再出现 CAD 三角化带来的波纹。只改法线、不改顶点位置；侧沿（法线朝外）保持原法线，过渡区平滑混合。
function smoothTopNormals(g) {
  const p = g.attributes.position.array, n = g.attributes.normal.array, N = p.length / 3;
  const s = 0.12;
  const basis = (x, z) => [1, x, z, x * x, x * z, z * z, x * x * x, x * x * z, x * z * z, z * z * z, x ** 4, x ** 3 * z, x * x * z * z, x * z ** 3, z ** 4];
  const dbx = (x, z) => [0, 1, 0, 2 * x, z, 0, 3 * x * x, 2 * x * z, z * z, 0, 4 * x ** 3, 3 * x * x * z, 2 * x * z * z, z ** 3, 0];
  const dbz = (x, z) => [0, 0, 1, 0, x, 2 * z, 0, x * x, 2 * x * z, 3 * z * z, 0, x ** 3, 2 * x * x * z, 3 * x * z * z, 4 * z ** 3];
  const K = 15, A = Array.from({ length: K }, () => new Float64Array(K)), b = new Float64Array(K);
  for (let i = 0; i < N; i++) {
    if (n[i * 3 + 1] < 0.97) continue;
    const x = p[i * 3] / s, z = p[i * 3 + 2] / s, y = p[i * 3 + 1] / s, f = basis(x, z);
    for (let r = 0; r < K; r++) { b[r] += f[r] * y; for (let c = 0; c < K; c++) A[r][c] += f[r] * f[c]; }
  }
  for (let c = 0; c < K; c++) { // 高斯消元
    let m = c; for (let r = c + 1; r < K; r++) if (Math.abs(A[r][c]) > Math.abs(A[m][c])) m = r;
    [A[c], A[m]] = [A[m], A[c]]; [b[c], b[m]] = [b[m], b[c]];
    for (let r = 0; r < K; r++) if (r !== c) { const k = A[r][c] / A[c][c]; for (let q = c; q < K; q++) A[r][q] -= k * A[c][q]; b[r] -= k * b[c]; }
  }
  const coef = Array.from(b, (v, i) => v / A[i][i]);
  for (let i = 0; i < N; i++) {
    const ny = n[i * 3 + 1];
    if (ny < 0.85) continue;
    const x = p[i * 3] / s, z = p[i * 3 + 2] / s;
    const gx = dbx(x, z).reduce((a, v, k) => a + v * coef[k], 0), gz = dbz(x, z).reduce((a, v, k) => a + v * coef[k], 0);
    let fx = -gx, fy = 1, fz = -gz; const l = Math.hypot(fx, fy, fz); fx /= l; fy /= l; fz /= l;
    const w = Math.min(1, Math.max(0, (ny - 0.85) / 0.1));
    const ox = n[i * 3], oz = n[i * 3 + 2];
    let mx = ox + (fx - ox) * w, my = ny + (fy - ny) * w, mz = oz + (fz - oz) * w; const ml = Math.hypot(mx, my, mz);
    n[i * 3] = mx / ml; n[i * 3 + 1] = my / ml; n[i * 3 + 2] = mz / ml;
  }
  g.attributes.normal.needsUpdate = true;
}

function makeContactShadow(renderer, scene, product, o) {
  const RES = 1024;
  const rtA = new THREE.WebGLRenderTarget(RES, RES), rtB = new THREE.WebGLRenderTarget(RES, RES);
  rtA.texture.generateMipmaps = rtB.texture.generateMipmaps = false;
  const cam = new THREE.OrthographicCamera(-o.size / 2, o.size / 2, o.size / 2, -o.size / 2, 0, o.height);
  cam.position.set(0, FLOOR_Y, 0);
  cam.rotation.x = Math.PI / 2; // 从地面朝上看
  const depthMat = new THREE.MeshDepthMaterial();
  depthMat.userData.darkness = { value: o.darkness };
  depthMat.onBeforeCompile = (sh) => {
    sh.uniforms.darkness = depthMat.userData.darkness;
    sh.fragmentShader = 'uniform float darkness;\n' + sh.fragmentShader.replace('gl_FragColor = vec4( vec3( 1.0 - fragCoordZ ), opacity );', 'gl_FragColor = vec4( vec3( 0.0 ), ( 1.0 - fragCoordZ ) * darkness );');
  };
  depthMat.depthTest = depthMat.depthWrite = false;
  const blurMat = (dir) => new THREE.ShaderMaterial({
    uniforms: { tDiffuse: { value: null }, d: { value: new THREE.Vector2() } },
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: `uniform sampler2D tDiffuse; uniform vec2 d; varying vec2 vUv;
      void main(){ vec4 s = vec4(0.0); float w[9]; w[0]=0.051;w[1]=0.0918;w[2]=0.12245;w[3]=0.1531;w[4]=0.1633;w[5]=0.1531;w[6]=0.12245;w[7]=0.0918;w[8]=0.051;
        for(int i=0;i<9;i++){ s += texture2D(tDiffuse, vUv + d * float(i-4)) * w[i]; } gl_FragColor = s; }`,
    depthTest: false, depthWrite: false,
  });
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2));
  const qScene = new THREE.Scene(); qScene.add(quad);
  const qCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const hb = blurMat(), vb = blurMat();

  const prevBg = scene.background, prevEnv = scene.environment;
  const others = scene.children.filter(c => c !== product);
  others.forEach(c => c.visible = false);
  scene.overrideMaterial = depthMat;
  const prevClear = renderer.getClearAlpha();
  renderer.setClearColor(0x000000, 0);
  renderer.setRenderTarget(rtA); renderer.clear(); renderer.render(scene, cam);
  scene.overrideMaterial = null;
  others.forEach(c => c.visible = true);
  for (const amt of [o.blur, o.blur * 0.4]) {
    quad.material = hb; hb.uniforms.tDiffuse.value = rtA.texture; hb.uniforms.d.value.set(amt / 256, 0);
    renderer.setRenderTarget(rtB); renderer.render(qScene, qCam);
    quad.material = vb; vb.uniforms.tDiffuse.value = rtB.texture; vb.uniforms.d.value.set(0, amt / 256);
    renderer.setRenderTarget(rtA); renderer.render(qScene, qCam);
  }
  renderer.setRenderTarget(null);
  renderer.setClearColor(0x000000, prevClear);
  scene.background = prevBg; scene.environment = prevEnv;

  const plane = new THREE.Mesh(new THREE.PlaneGeometry(o.size, o.size), new THREE.MeshBasicMaterial({ map: rtA.texture, transparent: true, opacity: o.opacity, depthWrite: false, toneMapped: false, side: THREE.DoubleSide }));
  plane.rotation.x = -Math.PI / 2;
  plane.position.y = FLOOR_Y + 0.0005;
  plane.scale.y = -1; // 朝上看的深度图左右镜像，翻回来
  plane.renderOrder = 1;
  return { plane };
}
