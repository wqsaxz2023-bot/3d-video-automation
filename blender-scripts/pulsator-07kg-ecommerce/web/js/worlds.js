// 代码生成的实景背景（不使用照片/生成式模型）：
//   lake — 天空穹顶（渐变 + 远山剪影 + 薄云）+ 程序化湖面（波纹法线，反射同一天空函数）+ 石质圆台。
import * as THREE from 'three';

const SKY_GLSL = /* glsl */`
  uniform vec3 zenith; uniform vec3 horizon; uniform vec3 glowC; uniform vec3 sunDir; uniform vec3 mountA; uniform vec3 mountB; uniform float mountH; uniform float seed;
  float hash(float n){ return fract(sin(n)*43758.5453123); }
  float noise1(float x){ float i = floor(x), f = fract(x); return mix(hash(i+seed), hash(i+1.0+seed), f*f*(3.0-2.0*f)); }
  float ridge(float az, float k){ float h = 0.0, a = 1.0, f = k; for (int i = 0; i < 5; i++){ h += a * noise1(az * f); a *= 0.5; f *= 2.1; } return h; }
  float hash2(vec2 p){ return fract(sin(dot(p, vec2(127.1,311.7)))*43758.5453); }
  float n2(vec2 p){ vec2 i = floor(p), f = fract(p); vec2 u = f*f*(3.0-2.0*f);
    return mix(mix(hash2(i), hash2(i+vec2(1,0)), u.x), mix(hash2(i+vec2(0,1)), hash2(i+vec2(1,1)), u.x), u.y); }
  float fbm(vec2 p){ float s = 0.0, a = 0.5; for (int i = 0; i < 5; i++){ s += a*n2(p); p *= 2.03; a *= 0.5; } return s; }
  vec3 skyCol(vec3 d){
    float h = d.y;
    vec3 c = mix(horizon, zenith, pow(clamp(h, 0.0, 1.0), 0.5));
    vec2 dxz = normalize(d.xz + 1e-5);
    float g = pow(max(dot(dxz, normalize(sunDir.xz)), 0.0), 6.0) * exp(-max(h, 0.0) * 6.0);
    c += glowC * g;
    // 薄云
    float cl = fbm(vec2(atan(d.x, d.z) * 3.0, h * 14.0)) ;
    c = mix(c, c + vec3(0.10), smoothstep(0.55, 0.85, cl) * smoothstep(0.35, 0.05, h) * 0.6);
    // 远山：随方位角变化的剪影高度（两层，近层更深）
    float az = atan(d.x, d.z);
    float m1 = mountH * (0.25 + 0.75 * ridge(az + 1.3, 2.2)) * smoothstep(0.0, 0.25, abs(sin(az * 0.5 + 0.4)) + 0.05);
    float m2 = mountH * 0.6 * (0.2 + 0.8 * ridge(az + 4.1, 3.4));
    float hz = max(h, 0.0);
    if (hz < m2) c = mix(mountB, horizon, 0.35 + 0.65 * (hz / max(m2, 1e-4)) * 0.6);
    else if (hz < m1) c = mix(mountA, horizon, 0.25 + 0.5 * (hz / max(m1, 1e-4)));
    // 近地平线薄雾
    c = mix(c, horizon * 1.04, exp(-hz * 60.0) * 0.55);
    return c;
  }
`;

export function createWorlds(scene, renderer) {
  const root = new THREE.Group(); root.name = 'WORLD'; scene.add(root);
  const uniforms = {
    zenith: { value: new THREE.Color('#2a5b93') }, horizon: { value: new THREE.Color('#c9dbea') }, glowC: { value: new THREE.Color('#ffffff').multiplyScalar(0.25) },
    sunDir: { value: new THREE.Vector3(-0.4, 0.3, -1).normalize() }, mountA: { value: new THREE.Color('#4f6178') }, mountB: { value: new THREE.Color('#36475c') },
    mountH: { value: 0.07 }, seed: { value: 3.0 },
    deep: { value: new THREE.Color('#1d4c7c') }, waveScale: { value: 1.0 }, waveAmp: { value: 0.18 }, sparkle: { value: 1.0 }, wy: { value: -0.04 },
  };
  const sky = new THREE.Mesh(new THREE.SphereGeometry(80, 64, 32), new THREE.ShaderMaterial({
    uniforms, side: THREE.BackSide, depthWrite: false,
    vertexShader: 'varying vec3 vD; void main(){ vD = normalize(position); vec4 p = projectionMatrix * modelViewMatrix * vec4(position, 1.0); gl_Position = p.xyww; }',
    fragmentShader: SKY_GLSL + 'varying vec3 vD;\nvoid main(){ gl_FragColor = vec4(skyCol(normalize(vD)), 1.0);\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n}',
  }));
  sky.renderOrder = -10; sky.frustumCulled = false;
  const water = new THREE.Mesh(new THREE.PlaneGeometry(160, 160, 1, 1), new THREE.ShaderMaterial({
    uniforms,
    vertexShader: 'varying vec3 vW; void main(){ vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }',
    fragmentShader: SKY_GLSL + `
      uniform vec3 deep; uniform float waveScale; uniform float waveAmp; uniform float sparkle;
      varying vec3 vW;
      vec2 grad(vec2 p){ float e = 0.02; return vec2(fbm(p + vec2(e, 0.0)) - fbm(p - vec2(e, 0.0)), fbm(p + vec2(0.0, e)) - fbm(p - vec2(0.0, e))) / (2.0 * e); }
      void main(){
        vec3 V = normalize(cameraPosition - vW);
        float dist = length(vW.xz - cameraPosition.xz);
        vec2 p = vW.xz * 3.0 * waveScale;
        vec2 gr = grad(p * vec2(1.0, 2.2)) * 0.6 + grad(p * 0.35 + 7.3) * 0.4;
        float amp = waveAmp / (1.0 + dist * 0.12);
        vec3 N = normalize(vec3(-gr.x * amp, 1.0, -gr.y * amp));
        vec3 R = reflect(-V, N); R.y = abs(R.y);
        vec3 refl = skyCol(normalize(R));
        float fr = 0.03 + 0.97 * pow(1.0 - max(dot(N, V), 0.0), 5.0);
        vec3 c = mix(deep, refl, clamp(fr * 1.6 + 0.25, 0.0, 1.0));
        float sp = pow(max(dot(normalize(R), normalize(sunDir)), 0.0), 600.0) * sparkle * 3.0;
        c += vec3(sp);
        // 远处融入地平线
        c = mix(c, horizon, smoothstep(10.0, 70.0, dist) * 0.85);
        gl_FragColor = vec4(c, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  }));
  water.rotation.x = -Math.PI / 2;
  // 石质圆台（程序化纹理）
  const stoneTex = (() => {
    const c = document.createElement('canvas'); c.width = c.height = 1024; const g = c.getContext('2d');
    g.fillStyle = '#8d9197'; g.fillRect(0, 0, 1024, 1024);
    const img = g.getImageData(0, 0, 1024, 1024);
    for (let i = 0; i < img.data.length; i += 4) { const n = (Math.random() - 0.5) * 18; img.data[i] += n; img.data[i + 1] += n; img.data[i + 2] += n + 1; }
    g.putImageData(img, 0, 0);
    for (let k = 0; k < 900; k++) { g.fillStyle = `rgba(${Math.random() < 0.5 ? '255,255,255' : '40,42,46'},${0.04 + Math.random() * 0.06})`; const r = 1 + Math.random() * 3; g.beginPath(); g.arc(Math.random() * 1024, Math.random() * 1024, r, 0, 7); g.fill(); }
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; return t;
  })();
  const stone = new THREE.MeshStandardMaterial({ color: '#c3c7cd', map: stoneTex, roughness: 0.62, metalness: 0.0 });
  const platform = new THREE.Group();
  const rimMat = new THREE.MeshBasicMaterial({ color: '#ffffff', toneMapped: false, transparent: true, opacity: 0.85 });

  let current = null;
  return {
    root,
    set(w) {
      root.clear();
      current = w;
      if (!w) return;
      if (w.type === 'lake') {
        const u = uniforms;
        if (w.zenith) u.zenith.value.set(w.zenith); if (w.horizon) u.horizon.value.set(w.horizon); if (w.deep) u.deep.value.set(w.deep);
        if (w.mountA) u.mountA.value.set(w.mountA); if (w.mountB) u.mountB.value.set(w.mountB);
        u.mountH.value = w.mountH ?? 0.07; u.seed.value = w.seed ?? 3.0; u.waveAmp.value = w.waveAmp ?? 0.18; u.waveScale.value = w.waveScale ?? 1.0;
        u.glowC.value.set(w.glow || '#ffffff').multiplyScalar(w.glowK ?? 0.25); u.sparkle.value = w.sparkle ?? 1.0;
        if (w.sunDir) u.sunDir.value.set(...w.sunDir).normalize();
        water.position.y = w.waterY ?? -0.04;
        root.add(sky, water);
        platform.clear();
        for (const [i, d] of (w.platform || [{ r: 0.42, h: 0.06, y: 0 }]).entries()) {
          const m = new THREE.Mesh(new THREE.CylinderGeometry(d.r, d.r * (d.taper ?? 1.0), d.h, 160, 1, false), d.color ? stone.clone() : stone);
          if (d.color) m.material.color.set(d.color);
          m.position.y = d.y - d.h / 2; m.receiveShadow = true; m.castShadow = i > 0; platform.add(m);
          if (d.rim) { const ring = new THREE.Mesh(new THREE.TorusGeometry(d.r - 0.002, d.rim, 8, 240), rimMat); ring.rotation.x = Math.PI / 2; ring.position.y = d.y - 0.0005; platform.add(ring); }
        }
        root.add(platform);
      }
    },
  };
}
