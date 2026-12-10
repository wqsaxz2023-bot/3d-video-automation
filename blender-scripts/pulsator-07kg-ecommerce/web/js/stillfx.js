// 电商图特效：X 光透明机身、发热件发光、材质覆盖、桶内水体、气泡、蒸汽、热风流线、洗涤水流。
// 全部为代码生成；零件位置取自 CAD（parts_map / STILL.partBoxes），不改动产品几何。
import * as THREE from 'three';

const rnd = (i, k) => { const x = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return x - Math.floor(x); };

// 透明“玻璃/亚克力”X 光材质：物理材质的镜面反射与菲涅尔边缘保持可见（不随整体透明度变淡）
export function xrayGlass(o = {}, envMap = null) {
  const m = new THREE.MeshPhysicalMaterial({
    color: o.color || '#ffffff', roughness: o.roughness ?? 0.08, metalness: 0, transparent: true, opacity: o.opacity ?? 0.05,
    depthWrite: false, side: THREE.DoubleSide, envMapIntensity: o.env ?? 1.0, specularIntensity: 1, ior: 1.5,
  });
  if (envMap) m.envMap = envMap;
  const u = { uRim: { value: o.rim ?? 0.35 }, uRimPow: { value: o.rimPow ?? 2.6 }, uRimColor: { value: new THREE.Color(o.rimColor || '#ffffff') }, uSpecAlpha: { value: o.specAlpha ?? 0.9 } };
  m.userData.xrayUniforms = u;
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, u);
    sh.fragmentShader = sh.fragmentShader
      .replace('void main() {', 'uniform float uRim; uniform float uRimPow; uniform vec3 uRimColor; uniform float uSpecAlpha;\nvoid main() {')
      .replace('#include <opaque_fragment>', `
        float frX = pow(1.0 - abs(dot(normalize(normal), normalize(vViewPosition))), uRimPow);
        float sLX = clamp(max(max(totalSpecular.r, totalSpecular.g), totalSpecular.b), 0.0, 1.0);
        float aRX = uRim * frX;
        float a0X = diffuseColor.a;
        float aX = clamp(a0X + sLX * uSpecAlpha + aRX, 0.0, 1.0);
        vec3 cX = (totalDiffuse * a0X + totalSpecular + uRimColor * aRX + totalEmissiveRadiance) / max(aX, 1e-4);
        gl_FragColor = vec4(cX, aX);`);
  };
  m.customProgramCacheKey = () => 'xrayGlass';
  return m;
}

function canvasTex(w, h, draw, srgb = true) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); if (srgb) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t;
}
const softDot = () => canvasTex(128, 128, (g) => {
  const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.35, 'rgba(255,255,255,0.55)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
});
// 水面涟漪法线贴图（同心波 + 噪声）
function rippleNormal(size = 512) {
  return canvasTex(size, size, (g, w, h) => {
    const img = g.createImageData(w, h);
    const hgt = (x, y) => { const dx = x / w - 0.5, dy = y / h - 0.5, r = Math.hypot(dx, dy); return 0.6 * Math.sin(r * 90) * Math.exp(-r * 2.5) + 0.25 * Math.sin(x * 0.11 + y * 0.07) * Math.sin(y * 0.13 - x * 0.05); };
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const nx = hgt(x - 1, y) - hgt(x + 1, y), ny = hgt(x, y - 1) - hgt(x, y + 1), l = Math.hypot(nx, ny, 0.25);
      const i = (y * w + x) * 4; img.data[i] = (nx / l * 0.5 + 0.5) * 255; img.data[i + 1] = (ny / l * 0.5 + 0.5) * 255; img.data[i + 2] = (0.25 / l * 0.5 + 0.5) * 255; img.data[i + 3] = 255;
    }
    g.putImageData(img, 0, 0);
  }, false);
}

// 宽条带：沿曲线、宽度方向取“径向 × 切线”（贴着内桶圆柱面卷动的气流薄片），uv.y 跨宽度用于边缘渐隐
function ribbonGeometry(curve, width, n, axis) {
  const pos = [], uv = [], idx = [], ax = new THREE.Vector3(...axis);
  for (let i = 0; i <= n; i++) {
    const u = i / n, p = curve.getPointAt(u), tg = curve.getTangentAt(u);
    const radial = p.clone().sub(ax.clone().multiplyScalar(p.dot(ax))); if (radial.lengthSq() < 1e-8) radial.set(1, 0, 0);
    const side = new THREE.Vector3().crossVectors(tg, radial.normalize()).normalize().multiplyScalar(width / 2);
    pos.push(p.x - side.x, p.y - side.y, p.z - side.z, p.x + side.x, p.y + side.y, p.z + side.z);
    uv.push(u, 0, u, 1);
    if (i < n) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals(); return g;
}
// 流线条带：沿曲线的细管，alpha 两端渐隐、颜色沿程渐变
function streakMaterial(o) {
  return new THREE.ShaderMaterial({
    uniforms: { c0: { value: new THREE.Color(o.color0 || '#ffffff') }, c1: { value: new THREE.Color(o.color1 || '#ffb070') }, op: { value: o.opacity ?? 0.6 }, head: { value: o.head ?? 0.7 }, fadeIn: { value: o.fadeIn ?? 0.12 } },
    vertexShader: 'varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main(){ vUv = uv; vN = normalize(normalMatrix*normal); vec4 mv = modelViewMatrix*vec4(position,1.0); vV = normalize(-mv.xyz); gl_Position = projectionMatrix*mv; }',
    fragmentShader: `uniform vec3 c0; uniform vec3 c1; uniform float op; uniform float head; uniform float fadeIn; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
      void main(){ float u = vUv.x; float a = smoothstep(0.0, fadeIn, u) * (1.0 - smoothstep(head, 1.0, u));
        float edge = RIBBON ? pow(sin(3.14159 * vUv.y), 1.6) : pow(abs(dot(normalize(vN), normalize(vV))), 0.8);
        gl_FragColor = vec4(mix(c0, c1, u), a * edge * op); }`,
    defines: { RIBBON: o.ribbon ? 'true' : 'false' },
    transparent: true, depthWrite: false, side: THREE.DoubleSide, toneMapped: false, blending: o.additive ? THREE.AdditiveBlending : THREE.NormalBlending,
  });
}

export function createStillFX(P, scene, environment) {
  const group = new THREE.Group(); group.name = 'STILL_FX'; P.root.add(group);
  const dot = softDot();
  const glassCache = new Map();
  const glowCache = new Map();
  const overrideCache = new Map();

  const meshesOf = (ids) => { const out = []; for (const id of ids) P.parts.get(id)?.traverse((m) => m.isMesh && out.push(m)); return out; };
  const allIds = [...P.parts.keys()];

  function glass(style, env) {
    const k = JSON.stringify(style);
    if (!glassCache.has(k)) glassCache.set(k, xrayGlass(style, env));
    const m = glassCache.get(k); m.envMap = env; return m;
  }

  function makeWater(o) {
    const g = new THREE.Group();
    const R = o.radius ?? 0.094, y0 = o.y0 ?? 0.122, y1 = o.level ?? 0.2;
    const mat = new THREE.MeshPhysicalMaterial({ color: o.color || '#4aa3ff', transparent: true, opacity: o.opacity ?? 0.35, roughness: 0.04, metalness: 0,
      clearcoat: 1, clearcoatRoughness: 0.03, emissive: o.emissive || '#0b3f7a', emissiveIntensity: o.emissiveIntensity ?? 0.25, depthWrite: false, side: THREE.DoubleSide });
    const body = new THREE.Mesh(new THREE.CylinderGeometry(R, R, y1 - y0, 96, 1, true), mat);
    body.position.y = (y0 + y1) / 2; body.renderOrder = 5; g.add(body);
    const top = new THREE.Mesh(new THREE.CircleGeometry(R, 128), new THREE.MeshPhysicalMaterial({ color: o.color || '#4aa3ff', transparent: true, opacity: (o.opacity ?? 0.35) * 1.2,
      roughness: 0.02, metalness: 0, clearcoat: 1, normalMap: rippleNormal(), normalScale: new THREE.Vector2(0.6, 0.6), emissive: o.emissive || '#0b3f7a', emissiveIntensity: (o.emissiveIntensity ?? 0.25), depthWrite: false, side: THREE.DoubleSide }));
    top.rotation.x = -Math.PI / 2; top.position.y = y1; top.renderOrder = 6; g.add(top);
    return g;
  }

  function makeBubbles(o) {
    const n = o.count ?? 220, R = o.radius ?? 0.085, y0 = o.y0 ?? 0.13, y1 = o.y1 ?? 0.2;
    const mat = xrayGlass({ color: o.color || '#ffffff', opacity: o.opacity ?? 0.12, rim: o.rim ?? 0.85, rimPow: 1.6, rimColor: o.rimColor || '#ffffff', specAlpha: 1 }, scene.environment);
    const im = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 16, 12), mat, n);
    const M = new THREE.Matrix4(), q = new THREE.Quaternion();
    for (let i = 0; i < n; i++) {
      const a = rnd(i, 1) * Math.PI * 2, r = Math.sqrt(rnd(i, 2)) * R, y = y0 + Math.pow(rnd(i, 3), o.bias ?? 0.8) * (y1 - y0);
      const s = (o.size?.[0] ?? 0.0008) + rnd(i, 4) * ((o.size?.[1] ?? 0.0028) - (o.size?.[0] ?? 0.0008));
      M.compose(new THREE.Vector3(Math.cos(a) * r + (o.cx ?? 0), y, Math.sin(a) * r + (o.cz ?? 0)), q, new THREE.Vector3(s, s, s)); im.setMatrixAt(i, M);
    }
    im.renderOrder = 7; return im;
  }

  function makeSteam(o) {
    const n = o.count ?? 60, R = o.radius ?? 0.08, y0 = o.y0 ?? 0.28, y1 = o.y1 ?? 0.42;
    const g = new THREE.Group();
    for (let i = 0; i < n; i++) {
      const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: dot, color: o.color || '#ffffff', transparent: true, opacity: (o.opacity ?? 0.08) * (0.5 + rnd(i, 5)), depthWrite: false, toneMapped: false }));
      const a = rnd(i, 1) * Math.PI * 2, r = Math.sqrt(rnd(i, 2)) * R, y = y0 + rnd(i, 3) * (y1 - y0);
      sp.position.set(Math.cos(a) * r * (1 + (y - y0) * 3), y, Math.sin(a) * r * (1 + (y - y0) * 3));
      const s = (o.size ?? 0.06) * (0.6 + rnd(i, 4) * 0.8) * (1 + (y - y0) * 4); sp.scale.set(s, s, s); sp.renderOrder = 9; g.add(sp);
    }
    return g;
  }

  // 热风流线：从出风口向下进入内桶、沿桶壁螺旋（curves 由版式配置给出，或用 spiral 参数自动生成）
  function makeAirflow(o) {
    const g = new THREE.Group();
    const curves = [];
    if (o.spiral) {
      const S = o.spiral; const n = S.count ?? 24;
      for (let i = 0; i < n; i++) {
        const pts = [];
        const a0 = (i / n) * Math.PI * 2 * (S.turnsStart ?? 1) + rnd(i, 7) * 0.4;
        const r0 = S.r0 ?? 0.02, r1 = (S.r1 ?? 0.085) * (0.85 + rnd(i, 8) * 0.15);
        const steps = 40;
        for (let k = 0; k <= steps; k++) {
          const t = k / steps;
          const y = S.yTop + (S.yBottom - S.yTop) * Math.pow(t, S.ease ?? 0.9);
          const r = r0 + (r1 - r0) * Math.min(1, t * 1.6);
          const a = a0 + t * Math.PI * 2 * (S.turns ?? 0.9) * (S.dir ?? 1);
          pts.push(new THREE.Vector3((S.cx ?? 0) + Math.cos(a) * r, y, (S.cz ?? 0) + Math.sin(a) * r));
        }
        if (S.start) pts.unshift(new THREE.Vector3(...S.start).add(new THREE.Vector3((rnd(i, 9) - 0.5) * (S.startSpread ?? 0.03), 0, (rnd(i, 10) - 0.5) * (S.startSpread ?? 0.03))));
        curves.push(new THREE.CatmullRomCurve3(pts, false, 'centripetal'));
      }
    }
    for (const c of o.curves || []) curves.push(new THREE.CatmullRomCurve3(c.map((p) => new THREE.Vector3(...p)), false, 'centripetal'));
    curves.forEach((c, i) => {
      const r = (o.width ?? 0.0018) * (0.6 + rnd(i, 11) * 0.8);
      const mat = streakMaterial({ ...o, opacity: (o.opacity ?? 0.6) * (0.55 + rnd(i, 12) * 0.45), head: (o.head ?? 0.8) + rnd(i, 13) * 0.15, ribbon: !!o.ribbon });
      const geo = o.ribbon ? ribbonGeometry(c, r * 2, 200, o.axis || [0, 1, 0]) : new THREE.TubeGeometry(c, 160, r, 8, false);
      const m = new THREE.Mesh(geo, mat); m.renderOrder = 10; g.add(m);
    });
    return g;
  }

  // 洗涤水流：内桶里旋转下凹的水面 + 沿桶壁卷起的水幕 + 飞溅水珠
  function makeVortex(o) {
    const g = new THREE.Group();
    const R = o.radius ?? 0.092, yb = o.y ?? 0.2, depth = o.depth ?? 0.03;
    const geo = new THREE.BufferGeometry();
    const NR = 64, NA = 256, pos = [], idx = [];
    for (let i = 0; i <= NR; i++) for (let j = 0; j <= NA; j++) {
      const r = (i / NR) * R, a = (j / NA) * Math.PI * 2;
      const swirl = Math.sin(a * 5 + r * 120) * 0.0025 * (r / R) + Math.sin(a * 11 - r * 260) * 0.0012 * (r / R);
      const y = yb - depth * Math.pow(1 - r / R, 2) + swirl + Math.pow(r / R, 6) * (o.rimLift ?? 0.012);
      pos.push(Math.cos(a) * r, y, Math.sin(a) * r);
    }
    for (let i = 0; i < NR; i++) for (let j = 0; j < NA; j++) { const a = i * (NA + 1) + j, b = a + NA + 1; idx.push(a, b, a + 1, b, b + 1, a + 1); }
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); geo.setIndex(idx); geo.computeVertexNormals();
    const water = new THREE.MeshPhysicalMaterial({ color: o.color || '#8fd0ff', transparent: true, opacity: o.opacity ?? 0.55, roughness: 0.02, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.02,
      emissive: o.emissive || '#0a4c8c', emissiveIntensity: o.emissiveIntensity ?? 0.2, envMapIntensity: 1.6, depthWrite: false, side: THREE.DoubleSide });
    const surf = new THREE.Mesh(geo, water); surf.renderOrder = 6; g.add(surf);
    // 卷起的水幕（螺旋条带）
    const sheets = o.sheets ?? 7;
    for (let s = 0; s < sheets; s++) {
      const pts = []; const a0 = (s / sheets) * Math.PI * 2;
      for (let k = 0; k <= 30; k++) { const t = k / 30; const a = a0 + t * 1.6; const r = R * (0.72 + 0.26 * t); pts.push(new THREE.Vector3(Math.cos(a) * r, yb + 0.004 + Math.sin(t * Math.PI) * (o.sheetH ?? 0.03), Math.sin(a) * r)); }
      const c = new THREE.CatmullRomCurve3(pts);
      const m = new THREE.Mesh(new THREE.TubeGeometry(c, 90, 0.0045 + rnd(s, 3) * 0.003, 10, false), xrayGlass({ color: '#cfeaff', opacity: 0.18, rim: 0.7, rimPow: 1.4, rimColor: '#ffffff' }, scene.environment));
      m.scale.y = 1; m.renderOrder = 7; g.add(m);
    }
    // 水珠
    const n = o.drops ?? 160;
    const im = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 14, 10), xrayGlass({ color: '#d8f0ff', opacity: 0.22, rim: 0.9, rimPow: 1.3, rimColor: '#ffffff', specAlpha: 1 }, scene.environment), n);
    const M = new THREE.Matrix4(), q = new THREE.Quaternion();
    for (let i = 0; i < n; i++) {
      const a = rnd(i, 21) * Math.PI * 2, r = R * (0.6 + rnd(i, 22) * 0.55), y = yb + 0.004 + rnd(i, 23) * (o.dropH ?? 0.07);
      const sc = 0.0007 + rnd(i, 24) * 0.0022;
      M.compose(new THREE.Vector3(Math.cos(a) * r, y, Math.sin(a) * r), q, new THREE.Vector3(sc, sc * (1 + rnd(i, 25)), sc)); im.setMatrixAt(i, M);
    }
    im.renderOrder = 8; g.add(im);
    return g;
  }

  return {
    group,
    apply(s) {
      group.clear();
      const env = scene.environment;
      const X = s.xray;
      if (X) {
        const solid = new Set(X.solid || []);
        const semiIds = new Set(X.semi?.ids || []);
        const hideIds = new Set(X.hide || []);
        const glassIds = X.glass?.ids ? new Set(X.glass.ids) : null; // 指定后：未列出的内部件隐藏（X 光画面更干净）
        for (const id of allIds) {
          if (solid.has(id)) continue;
          for (const m of meshesOf([id])) {
            if (hideIds.has(id) || (glassIds && !glassIds.has(id) && !semiIds.has(id))) { m.visible = false; continue; }
            m.material = glass(semiIds.has(id) ? X.semi : X.glass, env); m.castShadow = false;
          }
        }
        for (const id of X.solid || []) for (const m of meshesOf([id])) { m.visible = true; m.castShadow = true; }
      }
      // 材质覆盖（如 95℃ 时不锈钢内桶映出暖光）
      for (const o of s.overrides || []) {
        for (const m of meshesOf(o.ids)) {
          if (o.role && m.userData.role !== o.role) continue;
          const base = m.userData.baseMat;
          const k = base.uuid + JSON.stringify(o.props);
          let mm = overrideCache.get(k);
          if (!mm) {
            mm = base.clone();
            for (const [p, v] of Object.entries(o.props)) {
              if (mm[p] && mm[p].isColor) mm[p].set(v); else mm[p] = v;
            }
            overrideCache.set(k, mm);
          }
          if (mm.envMap !== undefined && base.envMap) mm.envMap = env;
          m.material = mm;
        }
      }
      // 发光
      for (const gl of s.glow || []) {
        for (const m of meshesOf(gl.ids)) {
          const base = m.material;
          const k = base.uuid + gl.color + gl.intensity;
          let gm = glowCache.get(k);
          if (!gm) { gm = base.clone(); gm.emissive = new THREE.Color(gl.color); gm.emissiveIntensity = gl.intensity ?? 2; if (gl.opaque) { gm.transparent = false; gm.opacity = 1; gm.depthWrite = true; } glowCache.set(k, gm); }
          m.material = gm; m.visible = true;
        }
      }
      for (const f of s.fx || []) {
        if (f.type === 'water') group.add(makeWater(f));
        if (f.type === 'bubbles') group.add(makeBubbles(f));
        if (f.type === 'steam') group.add(makeSteam(f));
        if (f.type === 'airflow') group.add(makeAirflow(f));
        if (f.type === 'vortex') group.add(makeVortex(f));
      }
    },
  };
}
