// 代码合成背景音乐 + 动作音效（无旁白，用户 2026-10-16）。确定性（固定随机种子），同一工程每次结果一致。
// 输出 48kHz 立体声 WAV，再用 FFmpeg loudnorm 统一响度（-14 LUFS，峰值 -1.5 dBTP），结尾淡出。
import fs from 'node:fs';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import type { Project } from '../src/shared/types';
import { clipsOf } from '../src/shared/timeline';
import { FFENV, FFMPEG } from './paths';

const run = promisify(execFile);
const SR = 48000;

function rng(seed: number) {
  return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const midi = (n: number) => 440 * Math.pow(2, (n - 69) / 12);

class SVF { // Chamberlin 状态变量滤波器
  low = 0; band = 0;
  constructor(public f: number, public q = 0.7) {}
  step(x: number) {
    const F = 2 * Math.sin((Math.PI * Math.min(this.f, SR / 6)) / SR);
    this.low += F * this.band;
    const high = x - this.low - this.band / this.q;
    this.band += F * high;
    return { low: this.low, band: this.band, high };
  }
}

export function synthesize(p: Project): { L: Float32Array; R: Float32Array } {
  const N = Math.ceil(p.duration * SR);
  const L = new Float32Array(N), R = new Float32Array(N);
  const add = (i: number, v: number, pan = 0) => { if (i >= 0 && i < N) { L[i] += v * (1 - Math.max(0, pan)); R[i] += v * (1 + Math.min(0, pan)); } };

  // ---------------- 背景音乐 ----------------
  for (const c of clipsOf(p, 'music')) {
    const bright = c.params.preset === 'bright';
    const bpm = bright ? 112 : 96, beat = 60 / bpm, bar = beat * 4;
    const prog = bright ? [[60, 64, 67, 72], [55, 59, 62, 67], [57, 60, 64, 69], [53, 57, 60, 65]] : [[60, 64, 67, 71, 74], [57, 60, 64, 67], [53, 57, 60, 64], [55, 59, 62, 64]];
    const gain = c.params.gain ?? 0.55, fi = c.params.fadeIn ?? 0.6, fo = c.params.fadeOut ?? 1.4;
    const s0 = Math.floor(c.start * SR), s1 = Math.min(N, Math.floor(c.end * SR));
    const env = (i: number) => { const t = (i - s0) / SR, tl = (s1 - i) / SR; return Math.min(1, t / Math.max(0.01, fi), tl / Math.max(0.01, fo)); };
    const r = rng(7);
    const pad = [new SVF(1400, 0.6), new SVF(1400, 0.6)];
    const phases = new Float64Array(16);
    // Pad：每两小节一个和弦，锯齿+三角混合经低通，慢起慢收
    for (let i = s0; i < s1; i++) {
      const t = (i - s0) / SR;
      const ci = Math.floor(t / (bar * 2)) % prog.length, ct = t % (bar * 2);
      const chord = prog[ci];
      const a = Math.min(1, ct / 0.8) * Math.min(1, (bar * 2 - ct) / 0.6 + 0.35);
      let sl = 0, sr = 0;
      chord.forEach((n, k) => {
        for (const [d, side] of [[-0.06, 0], [0.06, 1]] as const) {
          const f = midi(n - 12) * Math.pow(2, d / 12);
          const pi = k * 2 + side;
          phases[pi] = (phases[pi] + f / SR) % 1;
          const ph = phases[pi];
          const v = 0.55 * (2 * ph - 1) + 0.45 * (1 - 4 * Math.abs(ph - 0.5));
          if (side) sr += v; else sl += v;
        }
      });
      pad[0].f = pad[1].f = 900 + 500 * Math.sin(t * 0.21);
      const e = env(i) * gain * a * 0.05;
      add(i, pad[0].step(sl).low * e, -0.3); add(i, pad[1].step(sr).low * e, 0.3);
    }
    // 拨弦琶音（八分音符）+ 回声
    const step = beat / 2;
    for (let t = 0, k = 0; c.start + t < c.end; t += step, k++) {
      const ci = Math.floor(t / (bar * 2)) % prog.length;
      const chord = prog[ci];
      const n = chord[[0, 2, 1, 3, 2, 1, 3, 2][k % 8] % chord.length] + 12;
      const f = midi(n), st = Math.floor((c.start + t) * SR), len = Math.floor(0.45 * SR);
      for (const [dly, g] of [[0, 1], [0.375, 0.32], [0.75, 0.12]]) {
        const so = st + Math.floor(dly * SR);
        for (let j = 0; j < len; j++) {
          const i = so + j; if (i >= s1) break;
          const tt = j / SR, v = Math.sin(2 * Math.PI * f * tt) * Math.exp(-tt * 9) + 0.25 * Math.sin(4 * Math.PI * f * tt) * Math.exp(-tt * 16);
          add(i, v * env(Math.max(s0, i)) * gain * 0.07 * g * (0.8 + 0.2 * r()), dly ? (k % 2 ? 0.5 : -0.5) : 0.1);
        }
      }
    }
    // 低音 + 轻打击
    for (let t = 0, b = 0; c.start + t < c.end; t += beat, b++) {
      const st = Math.floor((c.start + t) * SR);
      if (b % 4 === 0 || b % 4 === 2) {
        const root = prog[Math.floor(t / (bar * 2)) % prog.length][0] - 24;
        for (let j = 0; j < 0.9 * SR; j++) { const tt = j / SR; add(st + j, Math.sin(2 * Math.PI * midi(root) * tt) * Math.exp(-tt * 2.2) * env(Math.min(s1 - 1, st + j)) * gain * 0.11); }
        for (let j = 0; j < 0.22 * SR; j++) { const tt = j / SR, f = 48 + 60 * Math.exp(-tt * 30); add(st + j, Math.sin(2 * Math.PI * f * tt) * Math.exp(-tt * 14) * env(Math.min(s1 - 1, st + j)) * gain * (bright ? 0.22 : 0.15)); }
      }
      const hs = st + Math.floor((beat / 2) * SR), hp = new SVF(7000, 0.8);
      for (let j = 0; j < 0.05 * SR; j++) { const tt = j / SR; add(hs + j, hp.step(r() * 2 - 1).high * Math.exp(-tt * 70) * env(Math.min(s1 - 1, hs + j)) * gain * (bright ? 0.05 : 0.03), 0.4); }
    }
  }

  // ---------------- 音效 ----------------
  const R2 = rng(11);
  for (const c of clipsOf(p, 'sfx')) {
    const g = c.params.gain ?? 0.6;
    const st = Math.floor(c.start * SR), len = Math.max(1, Math.floor((c.end - c.start) * SR));
    const fadeEnv = (j: number, fin = 0.25, fout = 0.4) => Math.min(1, j / SR / fin, (len - j) / SR / fout);
    switch (c.kind) {
      case 'tap': for (let j = 0; j < 0.12 * SR; j++) { const t = j / SR; add(st + j, (Math.sin(2 * Math.PI * 1850 * t) + 0.6 * Math.sin(2 * Math.PI * 2780 * t)) * Math.exp(-t * 45) * g * 0.22); } break;
      case 'lid': {
        const lp = new SVF(600, 0.7);
        for (let j = 0; j < 0.45 * SR; j++) { const t = j / SR, f = 70 + 50 * Math.exp(-t * 12); add(st + j, (Math.sin(2 * Math.PI * f * t) * Math.exp(-t * 11) * 0.5 + lp.step(R2() * 2 - 1).low * Math.exp(-t * 40) * 0.8) * g * 0.5); }
        break;
      }
      case 'water': case 'wash': {
        const bp = new SVF(c.kind === 'water' ? 1500 : 700, 0.9), bp2 = new SVF(2600, 1.2);
        for (let j = 0; j < len; j++) {
          const t = j / SR;
          const sw = c.kind === 'wash' ? 0.55 + 0.45 * Math.abs(Math.sin((Math.PI * t) / 3)) : 0.75 + 0.25 * Math.sin(t * 7.3) * Math.sin(t * 2.1);
          const n = R2() * 2 - 1;
          add(st + j, (bp.step(n).band * 0.9 + bp2.step(n).band * 0.25) * sw * fadeEnv(j) * g * 0.35, Math.sin(t * 0.7) * 0.3);
        }
        break;
      }
      case 'spin': {
        const bp = new SVF(900, 1.5); let ph = 0;
        for (let j = 0; j < len; j++) {
          const t = j / SR, ramp = Math.min(1, t / 1.2) * Math.min(1, (len / SR - t) / 1.0);
          const f = 40 + 75 * ramp; ph += f / SR;
          const hum = Math.sin(2 * Math.PI * ph) + 0.45 * Math.sin(4 * Math.PI * ph) + 0.2 * Math.sin(6 * Math.PI * ph);
          add(st + j, (hum * 0.25 + bp.step(R2() * 2 - 1).band * 0.5 * ramp) * Math.max(0.05, ramp) * fadeEnv(j, 0.1, 0.2) * g * 0.45);
        }
        break;
      }
      case 'fan': {
        const bp = new SVF(1100, 0.6), lp = new SVF(300, 0.7);
        for (let j = 0; j < len; j++) { const t = j / SR, n = R2() * 2 - 1; add(st + j, (bp.step(n).band * 0.6 + lp.step(n).low * 0.5 + Math.sin(2 * Math.PI * 118 * t) * 0.04) * fadeEnv(j, 0.4, 0.5) * g * 0.4, 0.15); }
        break;
      }
      case 'heat': for (let j = 0; j < len; j++) { const t = j / SR; add(st + j, (Math.sin(2 * Math.PI * 60 * t) * 0.6 + Math.sin(2 * Math.PI * 120 * t) * 0.3) * (0.85 + 0.15 * Math.sin(t * 1.7)) * fadeEnv(j, 0.6, 0.6) * g * 0.12); } break;
      case 'whoosh': {
        const bp = new SVF(300, 1.2); const D = Math.min(len, 0.8 * SR);
        for (let j = 0; j < D; j++) { const u = j / D; bp.f = 250 + 3200 * u * u; add(st + j, bp.step(R2() * 2 - 1).band * Math.sin(Math.PI * u) ** 1.5 * g * 0.6, -0.6 + 1.2 * u); }
        break;
      }
      case 'chime': for (let j = 0; j < 2.2 * SR; j++) { const t = j / SR; add(st + j, ([1046.5, 1568, 2093, 2637] as const).reduce((a, f, k) => a + Math.sin(2 * Math.PI * f * t) * Math.exp(-t * (1.6 + k * 0.9)) * [0.5, 0.32, 0.2, 0.1][k], 0) * g * 0.35); } break;
    }
  }
  // 结尾 0.6s 淡出，峰值归一到 -3 dBFS
  const fo = Math.floor(0.6 * SR);
  let peak = 1e-9;
  for (let i = 0; i < N; i++) { if (i > N - fo) { const k = (N - i) / fo; L[i] *= k; R[i] *= k; } peak = Math.max(peak, Math.abs(L[i]), Math.abs(R[i])); }
  const k = 0.707 / peak;
  for (let i = 0; i < N; i++) { L[i] *= k; R[i] *= k; }
  return { L, R };
}

export function writeWav(file: string, L: Float32Array, R: Float32Array) {
  const n = L.length, buf = Buffer.alloc(44 + n * 4);
  buf.write('RIFF', 0); buf.writeUInt32LE(36 + n * 4, 4); buf.write('WAVE', 8); buf.write('fmt ', 12);
  buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20); buf.writeUInt16LE(2, 22); buf.writeUInt32LE(SR, 24); buf.writeUInt32LE(SR * 4, 28); buf.writeUInt16LE(4, 32); buf.writeUInt16LE(16, 34);
  buf.write('data', 36); buf.writeUInt32LE(n * 4, 40);
  for (let i = 0; i < n; i++) {
    buf.writeInt16LE(Math.max(-32768, Math.min(32767, Math.round(L[i] * 32767))), 44 + i * 4);
    buf.writeInt16LE(Math.max(-32768, Math.min(32767, Math.round(R[i] * 32767))), 46 + i * 4);
  }
  fs.writeFileSync(file, buf);
}

/** 合成 → 响度标准化，返回最终 WAV 路径；没有任何音乐/音效片段时返回 null */
export async function buildAudio(p: Project, outBase: string): Promise<string | null> {
  if (!clipsOf(p, 'music').length && !clipsOf(p, 'sfx').length) return null;
  const { L, R } = synthesize(p);
  const raw = outBase + '_raw.wav', out = outBase + '.wav';
  writeWav(raw, L, R);
  await run(FFMPEG, ['-y', '-hide_banner', '-loglevel', 'error', '-i', raw, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-ar', String(SR), '-ac', '2', '-t', String(p.duration), out], { env: FFENV });
  fs.unlinkSync(raw);
  return out;
}
