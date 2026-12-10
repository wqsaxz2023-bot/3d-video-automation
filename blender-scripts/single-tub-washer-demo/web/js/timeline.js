// 确定性时间轴：任意时间 t 都能直接求值（便于逐帧导出，与实时播放结果一致）
import * as THREE from 'three';

const clamp01 = (x) => Math.min(1, Math.max(0, x));
export const ease = {
  linear: (x) => x,
  inOut: (x) => x * x * (3 - 2 * x),
  inOutCubic: (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2),
  out: (x) => 1 - (1 - x) * (1 - x),
};

// 关键帧轨道 [[t, v], ...]，段间 smoothstep
export function sampleTrack(keys, t, mode = 'inOut') {
  if (!keys || !keys.length) return 0;
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 0; i < keys.length - 1; i++) {
    const [t0, v0] = keys[i], [t1, v1] = keys[i + 1];
    if (t <= t1) return v0 + (v1 - v0) * ease[mode](clamp01((t - t0) / Math.max(1e-6, t1 - t0)));
  }
  return keys[keys.length - 1][1];
}

// 转速轨道 [[t, rpm], ...]（段内线性）→ 精确积分得到角度（弧度）
export function integrateRpm(keys, t) {
  if (!keys || keys.length < 2) return 0;
  let ang = 0;
  for (let i = 0; i < keys.length - 1; i++) {
    const [t0, r0] = keys[i], [t1, r1] = keys[i + 1];
    if (t <= t0) break;
    const dt = Math.min(t, t1) - t0;
    const slope = (r1 - r0) / Math.max(1e-6, t1 - t0);
    ang += (r0 * dt + 0.5 * slope * dt * dt) / 60 * Math.PI * 2;
    if (t <= t1) return ang;
  }
  if (t > keys[keys.length - 1][0]) ang += keys[keys.length - 1][1] / 60 * Math.PI * 2 * (t - keys[keys.length - 1][0]);
  return ang;
}

export function rpmAt(keys, t) { return sampleTrack(keys, t, 'linear'); }

const _a = new THREE.Vector3(), _b = new THREE.Vector3();

// 镜头：orbit（绕目标匀速/缓动环绕）或 keys（位置/目标关键帧）
export function evalCamera(shot, t) {
  const c = shot.camera;
  const u = clamp01((t - shot.start) / (shot.end - shot.start));
  if (c.mode === 'orbit') {
    const k = ease[c.ease || 'linear'](u);
    const az = THREE.MathUtils.degToRad(c.azFrom + (c.azTo - c.azFrom) * k);
    const r = c.radius + (c.radiusTo !== undefined ? (c.radiusTo - c.radius) * k : 0);
    const h = c.height + (c.heightTo !== undefined ? (c.heightTo - c.height) * k : 0);
    const tg = new THREE.Vector3(...c.target);
    return { pos: new THREE.Vector3(tg.x + Math.sin(az) * r, h, tg.z + Math.cos(az) * r), target: tg, fov: c.fov };
  }
  const keys = c.keys;
  if (t <= keys[0].t) return { pos: new THREE.Vector3(...keys[0].pos), target: new THREE.Vector3(...keys[0].target), fov: keys[0].fov };
  for (let i = 0; i < keys.length - 1; i++) {
    const k0 = keys[i], k1 = keys[i + 1];
    if (t <= k1.t) {
      const x = ease[k1.ease || c.ease || 'inOut'](clamp01((t - k0.t) / (k1.t - k0.t)));
      return {
        pos: _a.set(...k0.pos).lerp(_b.set(...k1.pos), x).clone(),
        target: _a.set(...k0.target).lerp(_b.set(...k1.target), x).clone(),
        fov: k0.fov + (k1.fov - k0.fov) * x,
      };
    }
  }
  const k = keys[keys.length - 1];
  return { pos: new THREE.Vector3(...k.pos), target: new THREE.Vector3(...k.target), fov: k.fov };
}

export function shotAt(board, t) {
  return board.shots.find((s) => t >= s.start && t < s.end) || board.shots[board.shots.length - 1];
}

export function fadeWindow(t, t0, t1, f = 0.35) {
  if (t < t0 || t > t1) return 0;
  return Math.min(1, (t - t0) / f, (t1 - t) / f);
}
