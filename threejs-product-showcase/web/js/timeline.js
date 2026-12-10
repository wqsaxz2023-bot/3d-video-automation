// 确定性时间轴：所有量都是“绝对帧号”的纯函数。不读取系统时钟、不累计 deltaTime、不依赖上一帧。
// 时间轴 JSON（config/timeline_*.json）按镜头书写，镜内关键帧为相对 start 的帧号；
// 这里把各镜的动作拼成整片的全局轨道（转速轨道可跨镜精确积分，保证跳帧 = 顺序播放）。

export const clamp01 = (x) => Math.min(1, Math.max(0, x));
export const EASE = {
  linear: (x) => x,
  step: () => 0,                                        // 保持上一关键帧的值，到达下一关键帧瞬间跳变
  smoothstep: (x) => x * x * (3 - 2 * x),
  smootherstep: (x) => x * x * x * (x * (x * 6 - 15) + 10),
  easeOut: (x) => 1 - (1 - x) ** 3,
  easeOutSoft: (x) => 0.55 * x + 0.45 * (1 - (1 - x) ** 3),   // 先快后慢，但到剪辑点仍保持约一半的平均速度（不出现近似冻结的尾段）
  easeIn: (x) => x ** 3,
};

// keys: [{f, v, ease}]（ease = 走向该关键帧所用的缓动）
export function sampleKeys(keys, f) {
  if (!keys || !keys.length) return 0;
  if (f <= keys[0].f) return keys[0].v;
  for (let i = 0; i < keys.length - 1; i++) {
    const a = keys[i], b = keys[i + 1];
    if (f <= b.f) {
      if (f === b.f) return b.v;
      const x = (f - a.f) / Math.max(1e-9, b.f - a.f);
      return a.v + (b.v - a.v) * (EASE[b.ease] || EASE.linear)(x);
    }
  }
  return keys[keys.length - 1].v;
}

// 转速轨道（rpm，段内线性）→ 从第 0 帧起的精确积分角度（弧度）
export function integrateRpm(keys, f, fps) {
  if (!keys || keys.length < 2) return 0;
  let ang = 0;
  for (let i = 0; i < keys.length - 1; i++) {
    const a = keys[i], b = keys[i + 1];
    if (f <= a.f) break;
    const dt = (Math.min(f, b.f) - a.f) / fps, span = Math.max(1e-9, (b.f - a.f) / fps);
    const slope = (b.v - a.v) / span;
    ang += (a.v * dt + 0.5 * slope * dt * dt) / 60 * Math.PI * 2;
    if (f <= b.f) return ang;
  }
  return ang;
}

export function validateTimeline(T) {
  const errs = [];
  const N = T.timelineDurationFrames;
  let cursor = 0;
  const ids = new Set();
  for (const s of T.shots) {
    if (ids.has(s.id)) errs.push(`镜头编号重复 ${s.id}`);
    ids.add(s.id);
    if (s.start !== cursor) errs.push(`${s.id} 起点 ${s.start} 与上一镜终点 ${cursor} 不连续`);
    if (s.end - s.start !== s.durationFrames) errs.push(`${s.id} end-start ≠ durationFrames`);
    if (!(s.start >= 0 && s.start < s.end && s.end <= N)) errs.push(`${s.id} 区间越界`);
    for (const v of s.views || []) if (!(v.frame >= 0 && v.frame < s.durationFrames)) errs.push(`${s.id} 视图切换帧越界`);
    const kf = s.camera?.keyframes || [];
    if (!kf.length) errs.push(`${s.id} 缺少机位关键帧`);
    for (const a of s.actions || []) {
      let last = -1;
      for (const k of a.keyframes) {
        if (k.frame < 0 || k.frame > s.durationFrames - 1) errs.push(`${s.id} 动作 ${a.channel} 关键帧 ${k.frame} 越出本镜`);
        if (k.frame <= last) errs.push(`${s.id} 动作 ${a.channel} 关键帧未递增`);
        last = k.frame;
      }
    }
    for (const t of s.text || []) {
      if (!(t.startFrame >= 0 && t.endFrame <= s.durationFrames && t.startFrame < t.endFrame)) errs.push(`${s.id} 字幕区间越界：${t.value}`);
    }
    cursor = s.end;
  }
  if (cursor !== N) errs.push(`镜头总长 ${cursor} ≠ ${N}`);
  if (errs.length) throw new Error('时间轴校验失败：\n' + errs.join('\n'));
  return true;
}

// 把各镜动作拼成全局轨道。未写某通道的镜头在其整个区间取默认值。
export function buildTracks(T, defaults) {
  const tracks = {};
  for (const ch of Object.keys(defaults)) {
    const keys = [];
    for (const s of T.shots) {
      const a = (s.actions || []).find((x) => x.channel === ch);
      if (a) {
        const isRpm = ch.endsWith('Rpm'); // 转速轨道只允许段内线性（才能精确积分成角度）
        const ks = a.keyframes.map((k, i) => ({ f: s.start + k.frame, v: k.value, ease: (i === 0 || isRpm) ? 'linear' : (k.easing || a.easing || 'linear') }));
        if (ks[0].f > s.start) keys.push({ f: s.start, v: ks[0].v, ease: 'linear' });
        keys.push(...ks);
        const lastK = ks[ks.length - 1];
        if (lastK.f < s.end - 1) keys.push({ f: s.end - 1, v: lastK.v, ease: 'linear' });
      } else {
        keys.push({ f: s.start, v: defaults[ch], ease: 'linear' }, { f: s.end - 1, v: defaults[ch], ease: 'linear' });
      }
    }
    tracks[ch] = keys;
  }
  for (const s of T.shots) for (const a of s.actions || []) if (!(a.channel in defaults)) throw new Error(`${s.id} 使用了未定义的通道 ${a.channel}`);
  return tracks;
}

export function shotAt(T, f) {
  for (const s of T.shots) if (f >= s.start && f < s.end) return s;
  return T.shots[T.shots.length - 1];
}

// 镜内机位：关键帧 {frame, az, el, dist, target[3]}，环绕参数逐项插值（方位角/俯仰角/距离/目标点）
export function evalCamera(shot, f, variant) {
  const cam = (variant && shot.camera[variant]) ? { ...shot.camera, ...shot.camera[variant] } : shot.camera;
  const kf = cam.keyframes, lf = f - shot.start;
  let a = kf[0], b = kf[0], x = 0;
  if (lf >= kf[kf.length - 1].frame) { a = b = kf[kf.length - 1]; }
  else for (let i = 0; i < kf.length - 1; i++) {
    if (lf >= kf[i].frame && lf <= kf[i + 1].frame) { a = kf[i]; b = kf[i + 1]; x = (lf - a.frame) / Math.max(1e-9, b.frame - a.frame); break; }
  }
  const e = (EASE[b.easing || cam.easing || 'linear'])(x);
  const L = (p, q) => p + (q - p) * e;
  const focal = L(a.focal ?? cam.focalLengthMm, b.focal ?? cam.focalLengthMm);
  return {
    az: L(a.az, b.az), el: L(a.el, b.el), dist: L(a.dist, b.dist), focal,
    target: [L(a.target[0], b.target[0]), L(a.target[1], b.target[1]), L(a.target[2], b.target[2])],
  };
}

// 字幕不透明度：只做线性淡入淡出（opacity-only）
export function textAlpha(t, lf) {
  if (lf < t.startFrame || lf >= t.endFrame) return 0;
  const fd = t.fadeFrames ?? 6;
  if (fd <= 0) return 1;
  return clamp01(Math.min((lf - t.startFrame + 1) / fd, (t.endFrame - lf) / fd));
}

// 固定种子伪随机（mulberry32）：程序纹理、流线偏移等只在构建时取值
export function rng(seed) {
  let a = seed >>> 0;
  return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

// 镜内视图：默认 shot.view；若有 shot.views=[{frame, view}]，取镜内帧号不超过当前帧的最后一项（硬切，不叠化）
export function viewAt(shot, lf) {
  let v = shot.view || 'real';
  for (const x of shot.views || []) if (lf >= x.frame) v = x.view;
  return v;
}
