// 功能动画：烘干（风机→PTC→进风口→45°吹向门内斜面→内桶→出风口）与加热洗（桶内 PTC 加热至约 65℃ 巴氏除菌）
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

  // ---------- 气流带（style: 'ribbon'）：沿同一路径的柔边半透明管，亮带沿流向移动 ----------
  // 商业版使用（用户 2026-10-16：避免密集小点）；未设 style 的旧分镜仍用粒子流。
  function makeRibbon(spec) {
    const cy = yc(spec.drum);
    const curve = new THREE.CatmullRomCurve3(spec.path.map((p) => V3(p, cy)), false, 'centripetal', 0.5);
    const SEG = 320, RAD = 16;
    const geo = new THREE.TubeGeometry(curve, SEG, 1, RAD, false);
    const L = curve.getLengths(400), tot = L[L.length - 1];
    const uOf = (i) => L[Math.round((i / (spec.path.length - 1)) * 400)] / tot;
    const cols = (spec.colors || []).map(([i, hex]) => [uOf(i), new THREE.Color(hex)]);
    const rad = (spec.ribbon_radius || [[0, 0.007], [spec.path.length - 1, 0.007]]).map(([i, v]) => [uOf(i), v]);
    const colorAt = (u) => {
      if (u <= cols[0][0]) return cols[0][1];
      for (let i = 0; i < cols.length - 1; i++) if (u <= cols[i + 1][0]) return lerpC(cols[i][1], cols[i + 1][1], (u - cols[i][0]) / (cols[i + 1][0] - cols[i][0]));
      return cols[cols.length - 1][1];
    };
    const pos = geo.attributes.position, col = new Float32Array(pos.count * 3), c0 = new THREE.Vector3(), p = new THREE.Vector3();
    for (let i = 0; i <= SEG; i++) {
      const u = i / SEG; curve.getPointAt(u, c0);
      const r = sampleTrack(rad, u, 'linear'), c = colorAt(u);
      for (let j = 0; j <= RAD; j++) {
        const k = i * (RAD + 1) + j;
        p.fromBufferAttribute(pos, k).sub(c0).multiplyScalar(r).add(c0); pos.setXYZ(k, p.x, p.y, p.z);
        col.set([c.r, c.g, c.b], k * 3);
      }
    }
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3)); geo.computeVertexNormals();
    const mat = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, depthTest: false, side: THREE.DoubleSide,
      uniforms: { uOpacity: { value: 0 }, uTime: { value: 0 }, uReveal: { value: 0 }, uRepeat: { value: spec.flow_repeat || 5 } },
      vertexShader: `attribute vec3 color; varying vec3 vC; varying vec3 vN; varying vec3 vV; varying vec2 vUv;
        void main(){ vC = color; vUv = uv; vec4 mv = modelViewMatrix * vec4(position, 1.0); vN = normalMatrix * normal; vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `uniform float uOpacity, uTime, uReveal, uRepeat; varying vec3 vC; varying vec3 vN; varying vec3 vV; varying vec2 vUv;
        void main(){
          float rim = abs(dot(normalize(vN), normalize(vV)));
          float core = smoothstep(0.05, 0.9, rim);
          float flow = 0.55 + 0.45 * (0.5 + 0.5 * sin((vUv.x * uRepeat - uTime) * 6.2831853));
          float ends = smoothstep(0.0, 0.03, vUv.x) * (1.0 - smoothstep(0.96, 1.0, vUv.x));
          float grow = 1.0 - smoothstep(uReveal - 0.06, uReveal, vUv.x);
          gl_FragColor = vec4(vC * (0.9 + 0.25 * flow), uOpacity * core * flow * ends * grow);
          #include <colorspace_fragment>
        }`,
    });
    const mesh = new THREE.Mesh(geo, mat); mesh.frustumCulled = false; mesh.renderOrder = 8;
    group.add(mesh);
    return {
      update(t) {
        const a = fade(t, spec.t0, spec.t1, 0.5);
        mesh.visible = a > 0.001; if (!mesh.visible) return;
        mat.uniforms.uOpacity.value = a * (spec.opacity ?? 0.85);
        mat.uniforms.uTime.value = (t - spec.t0) * (spec.flow_speed ?? 1.2);
        mat.uniforms.uReveal.value = Math.min(1.08, ((t - spec.t0) / (spec.reveal_s ?? 1.2)) * 1.08);
      },
    };
  }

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

  const streams = (F.drying?.streams || []).map((s) => (s.style === 'ribbon' ? makeRibbon(s) : makeStream(s)));
  const water = F.heatwash?.water ? makeWater(F.heatwash.water) : null;
  const bubbles = F.heatwash?.bubbles ? makeBubbles(F.heatwash.bubbles) : null;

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
      }
      for (const s of streams) s.update(t);
      const temp = sampleTrack(tr.waterTemp || [[0, 20]], t, 'linear');
      const warm = Math.max(0, Math.min(1, (temp - 20) / 45));
      if (water) water.update(t, sampleTrack(tr.waterLevel || [[0, 0]], t), warm);
      if (bubbles) bubbles.update(t, (F.heatwash.bubbles.rise || 0.06) * Math.max(0.2, warm));
      if (thermo) {
        const w = (F.thermos || []).find((x) => t >= x.t0 && t <= x.t1);
        const a = w ? fade(t, w.t0, w.t1, 0.35) : 0;
        thermo.style.opacity = a;
        if (w && a > 0) {
          const v = sampleTrack(tr[w.track] || [[0, 20]], t, 'linear');
          thermo.querySelector('.k').textContent = w.label;
          thermo.querySelector('.v').textContent = `${Math.round(v)}℃`;
          thermo.querySelector('.bar i').style.height = `${Math.max(4, Math.min(100, (v - 10) / 60 * 100))}%`;
          thermo.classList.toggle('hot', v >= (w.hot ?? 60));
        }
      }
    },
  };
}
