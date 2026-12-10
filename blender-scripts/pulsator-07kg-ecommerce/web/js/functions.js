// 功能动画：烘干（风机→PTC→进风口→45°吹向门内斜面→内桶→出风口）、加热洗（桶内 PTC 加热至约 65℃ 巴氏除菌）、
// 蓝光抑菌（盛水筒上方风机旁蓝光模块照射桶内）
// 全部为代码动画，不使用实拍图片。零件位置取自 CAD（见 review/模型审查报告.md 第 9 节），路径为机身坐标（随版本框架/转台变换）。
// 与 CAD 一致的部件以“X 光”半透明方式展示；与 CAD 不一致处（如竖版中侧置的加热管）不揭示，保持不透明。
import * as THREE from 'three';
import { sampleTrack } from './timeline.js';

function softDot() {
  const c = document.createElement('canvas'); c.width = c.height = 64;
  const g = c.getContext('2d'); const gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.55, 'rgba(255,255,255,0.95)'); gr.addColorStop(0.8, 'rgba(255,255,255,0.45)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 64, 64);
  const t = new THREE.CanvasTexture(c); return t;
}

const lerpC = (a, b, x) => a.clone().lerp(b, x);

export function createFunctions(P, board) {
  const F = board.functions || {};
  const yc = (name) => P.drums[name].spec.center[1];
  const V3 = (a, cy) => new THREE.Vector3(a[0], a[1] + cy, a[2]);
  const dot = softDot();
  const group = new THREE.Group(); group.name = 'FUNCTION_FX';
  P.root.add(group);

  // ---------- X 光：给指定零件换成半透明副本（每帧按轨道重设） ----------
  const ghostCache = new Map();
  const ghostOf = (m, a) => {
    let g = ghostCache.get(m);
    if (!g) { g = m.clone(); g.transparent = true; g.depthWrite = false; ghostCache.set(m, g); }
    g.opacity = a; return g;
  };
  const doorIds = new Set(Object.values(P.doors).flatMap((d) => d.spec.parts));
  function applyXray(spec, mix) {
    if (!spec || mix <= 0.001) return;
    const focus = new Set(spec.focus || []), semi = new Set(spec.semi || []), keep = new Set(spec.keep || []);
    // 上盖内的功能件（烘干风机/PTC）属于“门”组：X 光时恢复不透明（其余盖体由 doorGhost 透视）
    if (mix > 0.5) for (const id of focus) if (doorIds.has(id)) P.parts.get(id)?.traverse((m) => { if (m.isMesh && m.userData.baseMat) { m.material = m.userData.baseMat; m.castShadow = true; m.visible = true; } });
    for (const [id, o] of P.parts) {
      if (!o.visible || doorIds.has(id) || focus.has(id) || keep.has(id)) continue;
      const target = semi.has(id) ? (spec.alpha_semi ?? 0.28) : (spec.alpha_other ?? 0.07);
      const a = 1 + (target - 1) * mix;
      o.traverse((m) => { if (m.isMesh && m.material) { m.material = ghostOf(m.userData.baseMat || m.material, a); m.castShadow = false; } });
    }
  }
  for (const mesh of P.meshes) mesh.userData.baseMat = mesh.material;

  // ---------- 发热件发光（PTC） ----------
  const glowMats = new Map();
  function setGlow(ids, k, color) {
    if (k <= 0.001) return; // 不发光时保留当前材质（含 X 光透视副本）
    for (const id of ids || []) {
      const o = P.parts.get(id); if (!o) continue;
      o.traverse((m) => {
        if (!m.isMesh) return;
        let g = glowMats.get(m);
        if (!g) { g = (m.userData.baseMat || m.material).clone(); g.emissive = new THREE.Color(color); glowMats.set(m, g); }
        g.emissiveIntensity = k * 2.2; m.material = g;
      });
    }
  }

  // ---------- 粒子流 ----------
  function makeStream(spec) {
    const cy = yc(spec.drum);
    const curve = new THREE.CatmullRomCurve3(spec.path.map((p) => V3(p, cy)), false, 'centripetal', 0.5);
    const n = spec.count || 900;
    const geo = new THREE.BufferGeometry();
    const pos = new Float32Array(n * 3), col = new Float32Array(n * 3);
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
    // 浅色背景上加法混合会“消失”→ 用普通 alpha 混合
    const mat = new THREE.PointsMaterial({ size: spec.size || 0.0065, map: dot, vertexColors: true, transparent: true, depthWrite: false, depthTest: false, blending: THREE.NormalBlending, toneMapped: false, opacity: 0, alphaTest: 0.02 });
    const pts = new THREE.Points(geo, mat); pts.frustumCulled = false; pts.renderOrder = 8;
    group.add(pts);
    const rnd = (i, k) => { const x = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return x - Math.floor(x); };
    const phase = Float32Array.from({ length: n }, (_, i) => rnd(i, 1));
    const jit = Array.from({ length: n }, (_, i) => new THREE.Vector3(rnd(i, 2) - 0.5, rnd(i, 3) - 0.5, rnd(i, 4) - 0.5).multiplyScalar(2));
    const L = curve.getLengths(400), tot = L[L.length - 1];
    const uOf = (i) => L[Math.round((i / (spec.path.length - 1)) * 400)] / tot; // 控制点序号 → 弧长比例
    const cols = (spec.colors || []).map(([i, hex]) => [uOf(i), new THREE.Color(hex)]);
    const spr = (spec.spread || [[0, 0.004], [spec.path.length - 1, 0.004]]).map(([i, v]) => [uOf(i), v]);
    const spreadAt = (u) => sampleTrack(spr, u, 'linear');
    const colorAt = (u) => {
      if (!cols.length) return new THREE.Color('#ffffff');
      if (u <= cols[0][0]) return cols[0][1];
      for (let i = 0; i < cols.length - 1; i++) if (u <= cols[i + 1][0]) return lerpC(cols[i][1], cols[i + 1][1], (u - cols[i][0]) / (cols[i + 1][0] - cols[i][0]));
      return cols[cols.length - 1][1];
    };
    const tmp = new THREE.Vector3();
    return {
      update(t) {
        const a = fade(t, spec.t0, spec.t1, 0.5);
        mat.opacity = a; pts.visible = a > 0.001;
        if (!pts.visible) return;
        const speed = spec.speed || 0.35; // 每秒走完路径的比例
        for (let i = 0; i < n; i++) {
          const u = (phase[i] + (t - spec.t0) * speed) % 1;
          curve.getPointAt(u, tmp);
          tmp.addScaledVector(jit[i], spreadAt(u));
          pos.set([tmp.x, tmp.y, tmp.z], i * 3);
          const c = colorAt(u);
          col.set([c.r, c.g, c.b], i * 3);
        }
        geo.attributes.position.needsUpdate = true; geo.attributes.color.needsUpdate = true;
      },
    };
  }
  const fade = (t, t0, t1, f) => (t < t0 || t > t1 ? 0 : Math.min(1, (t - t0) / f, (t1 - t) / f));

  // ---------- 水体（圆弓形截面沿桶轴挤出，水平面垂直于世界“下”方向） ----------
  function makeWater(spec) {
    const cy = yc(spec.drum);
    const mat = new THREE.MeshPhysicalMaterial({ color: '#2f8fe8', transparent: true, opacity: 0.5, roughness: 0.05, metalness: 0, depthWrite: false, side: THREE.DoubleSide, clearcoat: 1, clearcoatRoughness: 0.05, emissive: '#0b3f7a', emissiveIntensity: 0.35 });
    const mesh = new THREE.Mesh(new THREE.BufferGeometry(), mat); mesh.renderOrder = 6; mesh.position.set(0, cy, spec.z0 ?? -0.035);
    group.add(mesh);
    let lastS = null;
    const down = new THREE.Vector2(...(spec.down_body || [0, -1])).normalize();
    const R = spec.radius || 0.118, depth = spec.depth || 0.19;
    return {
      mesh,
      update(t, level, warm) {
        const a = fade(t, spec.t0, spec.t1, 0.4);
        mesh.visible = a > 0.001 && level > 0.001;
        if (!mesh.visible) return;
        mat.opacity = 0.5 * a;
        mat.color.set('#2f8fe8').lerp(new THREE.Color('#ff9a6a'), warm * 0.28);
        const target = R - level * (R - (spec.level_below_center ?? 0.03)); // level 0→1：液面由桶底升至目标高度
        const key = target.toFixed(4);
        if (key === lastS) return; lastS = key;
        const th0 = Math.atan2(down.y, down.x), half = Math.acos(Math.min(1, Math.max(-1, target / R)));
        const sh = new THREE.Shape();
        const N = 48;
        for (let i = 0; i <= N; i++) { const th = th0 - half + (2 * half * i) / N; const x = Math.cos(th) * R, y = Math.sin(th) * R; i ? sh.lineTo(x, y) : sh.moveTo(x, y); }
        sh.closePath();
        mesh.geometry.dispose();
        mesh.geometry = new THREE.ExtrudeGeometry(sh, { depth, bevelEnabled: false, curveSegments: 4 });
      },
    };
  }

  // ---------- 水体（波轮内桶：竖直圆柱，水位由桶底上升） ----------
  function makeWaterVertical(spec) {
    const cy = yc(spec.drum);
    const mat = new THREE.MeshPhysicalMaterial({ color: '#2f8fe8', transparent: true, opacity: 0.45, roughness: 0.05, metalness: 0, depthWrite: false, side: THREE.DoubleSide, clearcoat: 1, clearcoatRoughness: 0.05, emissive: '#0b3f7a', emissiveIntensity: 0.35 });
    const R = spec.radius || 0.095, y0 = spec.y_bottom ?? -0.07, H = spec.height || 0.11;
    const mesh = new THREE.Mesh(new THREE.CylinderGeometry(R, R, 1, 64, 1, false), mat); mesh.renderOrder = 6;
    group.add(mesh);
    return {
      mesh,
      update(t, level, warm) {
        const a = fade(t, spec.t0, spec.t1, 0.4);
        mesh.visible = a > 0.001 && level > 0.001;
        if (!mesh.visible) return;
        mat.opacity = 0.45 * a;
        mat.color.set('#2f8fe8').lerp(new THREE.Color('#ffb08a'), warm * 0.22);
        const h = Math.max(0.002, level * H);
        mesh.scale.set(1, h, 1); mesh.position.set(0, cy + y0 + h / 2, 0);
      },
    };
  }

  // ---------- 加热气泡（自加热管向液面上升） ----------
  function makeBubbles(spec) {
    const cy = yc(spec.drum);
    const n = spec.count || 260;
    const geo = new THREE.BufferGeometry(); const pos = new Float32Array(n * 3), col = new Float32Array(n * 3);
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3)); geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
    const mat = new THREE.PointsMaterial({ size: 0.0055, map: dot, vertexColors: true, transparent: true, depthWrite: false, depthTest: false, blending: THREE.NormalBlending, toneMapped: false, alphaTest: 0.02 });
    const pts = new THREE.Points(geo, mat); pts.frustumCulled = false; pts.renderOrder = 9; group.add(pts);
    const src = V3(spec.source, cy), up = new THREE.Vector3(...(spec.up_body || [0, 1, 0])).normalize();
    const rnd = (i, k) => { const x = Math.sin(i * 91.7 + k * 173.3) * 24634.6345; return x - Math.floor(x); };
    const hot = new THREE.Color('#ffd27a'), cool = new THREE.Color('#ffffff');
    return {
      update(t, rise) {
        const a = fade(t, spec.t0, spec.t1, 0.5); mat.opacity = a; pts.visible = a > 0.001; if (!pts.visible) return;
        for (let i = 0; i < n; i++) {
          const u = (rnd(i, 1) + (t - spec.t0) * (0.35 + rnd(i, 2) * 0.3)) % 1;
          const p = src.clone()
            .add(new THREE.Vector3((rnd(i, 3) - 0.5) * (spec.spread?.[0] ?? 0.06), (rnd(i, 4) - 0.5) * (spec.spread?.[1] ?? 0.02), (rnd(i, 5) - 0.5) * (spec.spread?.[2] ?? 0.12)))
            .addScaledVector(up, u * rise);
          pos.set([p.x, p.y, p.z], i * 3);
          const c = hot.clone().lerp(cool, u);
          col.set([c.r, c.g, c.b], i * 3);
        }
        geo.attributes.position.needsUpdate = true; geo.attributes.color.needsUpdate = true;
      },
    };
  }

  // ---------- 蓝光抑菌：模块发光 + 体积感光锥 + 聚光灯照亮桶内（产品坐标绝对位置） ----------
  function makeBlueLight(spec) {
    const p0 = new THREE.Vector3(...spec.emit_point), dir = new THREE.Vector3(...spec.emit_dir).normalize();
    const L = spec.beam?.length ?? 0.15, R = spec.beam?.radius ?? 0.07;
    const color = new THREE.Color(spec.color || '#3a6dff');
    const geo = new THREE.ConeGeometry(R, L, 64, 1, true); geo.translate(0, -L / 2, 0); // 顶点在原点，沿 −Y 张开
    const mat = new THREE.ShaderMaterial({
      uniforms: { color: { value: color }, opacity: { value: 0 } },
      vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() { vUv = uv; vN = normalize(normalMatrix * normal); vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `uniform vec3 color; uniform float opacity; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() { float along = pow(clamp(vUv.y, 0.0, 1.0), 1.4); float edge = pow(abs(dot(normalize(vN), normalize(vV))), 1.3);
          gl_FragColor = vec4(color, along * edge * opacity); }`,
      transparent: true, depthWrite: false, side: THREE.DoubleSide, toneMapped: false,
    });
    const cone = new THREE.Mesh(geo, mat); cone.renderOrder = 7; cone.frustumCulled = false;
    cone.position.copy(p0); cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), dir);
    group.add(cone);
    const spot = new THREE.SpotLight(color, 0, spec.light?.distance ?? 0.4, THREE.MathUtils.degToRad(spec.light?.angle_deg ?? 38), 0.7, 1.2);
    spot.position.copy(p0); spot.target.position.copy(p0.clone().addScaledVector(dir, 0.15));
    group.add(spot, spot.target);
    return {
      update(t, k) {
        mat.uniforms.opacity.value = (spec.beam?.opacity ?? 0.55) * k; cone.visible = k > 0.002;
        spot.intensity = (spec.light?.intensity ?? 4) * k;
      },
    };
  }

  const streams = (F.drying?.streams || []).map(makeStream);
  const blue = F.bluelight ? makeBlueLight(F.bluelight) : null;
  const water = F.heatwash?.water ? (F.heatwash.water.vertical ? makeWaterVertical(F.heatwash.water) : makeWater(F.heatwash.water)) : null;
  const bubbles = [].concat(F.heatwash?.bubbles || []).map(makeBubbles); // 可多个时间窗（加热洗 / 除菌洗各一段）

  // 温度计叠加层（DOM）
  const thermo = document.getElementById('thermo');

  return {
    update(t, review) {
      const tr = board.tracks;
      if (review === 'normal') {
        // 先恢复真实材质（门体由 doorGhost 轨道单独处理），再叠加 X 光与发光
        for (const m of P.meshes) if (!doorIds.has(m.userData.partId) && m.userData.baseMat) { m.material = m.userData.baseMat; m.castShadow = true; }
        applyXray(F.heatwash?.xray, sampleTrack(tr.xrayHeat || [[0, 0]], t));
        applyXray(F.drying?.xray, sampleTrack(tr.xrayDry || [[0, 0]], t));
        setGlow(F.drying?.heater_ids, sampleTrack(tr.ptcDryGlow || [[0, 0]], t), '#ff5a14');
        setGlow(F.heatwash?.heater_ids, sampleTrack(tr.ptcWaterGlow || [[0, 0]], t), '#ff3d0a');
        applyXray(F.bluelight?.xray, sampleTrack(tr.xrayBlue || [[0, 0]], t));
        setGlow(F.bluelight?.module_ids, sampleTrack(tr.blueGlow || [[0, 0]], t), '#2f6bff');
      }
      if (blue) blue.update(t, sampleTrack(tr.blueBeam || [[0, 0]], t));
      for (const s of streams) s.update(t);
      const temp = sampleTrack(tr.waterTemp || [[0, 20]], t, 'linear');
      const warm = Math.max(0, Math.min(1, (temp - 20) / (F.heatwash?.warm_span ?? 45)));
      if (water) water.update(t, sampleTrack(tr.waterLevel || [[0, 0]], t), warm);
      for (const [i, bb] of bubbles.entries()) bb.update(t, ([].concat(F.heatwash.bubbles)[i].rise || 0.06) * Math.max(0.2, warm));
      if (thermo) {
        const w = (F.thermos || []).find((x) => t >= x.t0 && t <= x.t1);
        const a = w ? fade(t, w.t0, w.t1, 0.35) : 0;
        thermo.style.opacity = a;
        if (w && a > 0) {
          const v = sampleTrack(tr[w.track] || [[0, 20]], t, 'linear');
          thermo.querySelector('.k').textContent = w.label;
          thermo.querySelector('.v').textContent = `${Math.round(v)}℃`;
          thermo.querySelector(".bar i").style.height = `${Math.max(4, Math.min(100, (v - 10) / ((w.max ?? 70) - 10) * 100))}%`;
          thermo.classList.toggle('hot', v >= (w.hot ?? 60));
        }
      }
    },
  };
}
