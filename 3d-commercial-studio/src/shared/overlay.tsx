// 二维叠加层：字幕 / 标注 / 水温。编辑器预览与 Remotion 成片共用（纯 React + 内联样式，输出像素坐标系）。
import React from 'react';
import type { CaptionState } from './timeline';

export interface OverlayLabel { id: string; text: string; x: number; y: number; opacity: number; side: 'left' | 'right'; behind?: boolean }
export interface OverlayProps {
  W: number; H: number;
  safe: { top: number; bottom: number; left: number; right: number };
  scale?: number;
  dark?: boolean;
  captions: CaptionState[];
  temp: { value: number; target: number; visible: number; label: string } | null;
  labels: OverlayLabel[];
}

export const FONT = '"LTH-Demi", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';
export const FONT_HEAVY = '"LTH-Heavy", "LTH-Demi", "PingFang SC", "Hiragino Sans GB", sans-serif';

/** 估算文本宽度（em）：中日韩字符 1em，其余 0.56em */
export function textEm(s: string) {
  let w = 0;
  for (const ch of s) w += /[⺀-￿]/.test(ch) ? 1 : ch === ' ' ? 0.3 : 0.56;
  return w;
}
/** 让文本落在最大宽度内：返回缩放后的字号 */
export function fitFont(s: string, size: number, maxW: number, letterSpacingEm = 0.04) {
  const em = textEm(s) + letterSpacingEm * [...s].length;
  return em * size > maxW ? Math.max(size * 0.55, maxW / em) : size;
}

export function captionBounds(text: string, sub: string | undefined, kind: string, W: number, H: number, safe: OverlayProps['safe'], scale = 1) {
  const short = Math.min(W, H);
  const maxW = W * (1 - safe.left - safe.right) - short * 0.06;
  const base = kind === 'hook' ? 0.078 : kind === 'end' ? 0.088 : kind === 'badge' ? 0.034 : 0.058;
  const t = fitFont(text, short * base * scale, maxW);
  const s = sub ? fitFont(sub, short * (kind === 'hook' || kind === 'end' ? 0.038 : 0.034) * scale, maxW) : 0;
  return { title: t, sub: s, maxW, overflow: t < short * base * scale * 0.999 || (sub ? s < short * 0.034 * scale * 0.999 : false) };
}

/** 标注排版：引线 + 文字框；文字框互相重叠时按纵向依次错开（确定性，预览与成片一致） */
export function layoutLabels(labels: OverlayLabel[], W: number, H: number, safe: OverlayProps['safe'], scale = 1) {
  const short = Math.min(W, H), fs = short * 0.03 * scale, bh = fs * 1.75, gap = fs * 0.35;
  const L = W * safe.left, R = W * (1 - safe.right);
  const out: { l: OverlayLabel; x: number; y: number; tx: number; ty: number; fs: number; x0: number; x1: number }[] = [];
  const vis = labels.filter((l) => !l.behind && l.opacity > 0.01).sort((a, b) => a.y - b.y || a.id.localeCompare(b.id));
  for (const l of vis) {
    const x = l.x * W, y = l.y * H;
    const dx = (l.side === 'left' ? -1 : 1) * short * 0.07;
    let tx = x + dx, ty = y - short * 0.045;
    const est = textEm(l.text) * fs + fs * 1.4;
    if (l.side === 'right') tx = Math.min(tx, R - est); else tx = Math.max(tx, L + est);
    const x0 = l.side === 'right' ? tx : tx - est, x1 = l.side === 'right' ? tx + est : tx;
    ty = Math.max(H * safe.top + fs, Math.min(ty, H * (1 - safe.bottom) - fs));
    for (let k = 0; k < 8; k++) {
      const hit = out.find((o) => o.x0 < x1 && x0 < o.x1 && Math.abs(o.ty - ty) < bh + gap);
      if (!hit) break;
      ty = hit.ty + bh + gap;
    }
    out.push({ l, x, y, tx, ty, fs, x0, x1 });
  }
  return out;
}

export function Overlay(p: OverlayProps) {
  const { W, H, safe, captions, temp, labels } = p;
  const scale = p.scale ?? 1;
  const short = Math.min(W, H);
  const ink = p.dark ? '#f4f5f7' : '#121417';
  const inkSub = p.dark ? 'rgba(236,238,242,0.82)' : '#3e434a';
  const panel = p.dark ? 'rgba(14,16,20,0.58)' : 'rgba(255,255,255,0.8)';
  const accent = '#ff6a1a';
  const L = W * safe.left, R = W * (1 - safe.right), cx = (L + R) / 2;
  return (
    <div style={{ position: 'absolute', left: 0, top: 0, width: W, height: H, pointerEvents: 'none', overflow: 'hidden', fontFamily: FONT }}>
      {layoutLabels(labels, W, H, safe, scale).map(({ l, x, y, tx, ty, fs }) => (
          <div key={l.id} style={{ position: 'absolute', left: 0, top: 0, opacity: l.opacity }}>
            <svg width={W} height={H} style={{ position: 'absolute', left: 0, top: 0 }}>
              <line x1={x} y1={y} x2={tx} y2={ty} stroke={p.dark ? 'rgba(255,255,255,0.75)' : 'rgba(20,24,30,0.7)'} strokeWidth={short * 0.0022} />
              <circle cx={x} cy={y} r={short * 0.0075} fill={accent} stroke="#fff" strokeWidth={short * 0.0025} />
            </svg>
            <div style={{
              position: 'absolute', top: ty, left: tx, transform: `translate(${l.side === 'left' ? '-100%' : '0'}, -50%)`,
              fontSize: fs, fontWeight: 600, color: '#fff', background: 'rgba(18,22,28,0.84)', padding: `${fs * 0.32}px ${fs * 0.7}px`, borderRadius: fs * 0.4, whiteSpace: 'nowrap', letterSpacing: '0.03em',
            }}>{l.text}</div>
          </div>
      ))}
      {temp && temp.visible > 0.01 && (() => {
        const w = short * 0.17, fs = short * 0.026, hot = temp.value >= 60;
        const pct = Math.max(4, Math.min(100, ((temp.value - 10) / (100 - 10)) * 100));
        return (
          <div style={{ position: 'absolute', left: L + short * 0.03, top: H * safe.top + short * 0.18, width: w, opacity: temp.visible, background: p.dark ? 'rgba(20,22,26,0.7)' : 'rgba(255,255,255,0.86)', borderRadius: short * 0.018, padding: `${short * 0.02}px ${short * 0.012}px`, textAlign: 'center', boxShadow: '0 8px 24px rgba(0,0,0,0.15)' }}>
            <div style={{ fontSize: fs, color: p.dark ? '#cfd3da' : '#444' }}>{temp.label}</div>
            <div style={{ fontSize: fs * 2.1, fontFamily: FONT_HEAVY, color: hot ? '#e4572e' : '#1f6fd1', fontVariantNumeric: 'tabular-nums', margin: `${fs * 0.2}px 0 ${fs * 0.4}px` }}>{Math.round(temp.value)}℃</div>
            <div style={{ margin: '0 auto', width: '26%', height: short * 0.17, borderRadius: 99, background: p.dark ? '#2b2f36' : '#e8ecf1', position: 'relative', overflow: 'hidden' }}>
              <i style={{ position: 'absolute', left: 0, right: 0, bottom: 0, height: `${pct}%`, background: 'linear-gradient(#ff8a3d, #ffb36b 40%, #6fb6ff)', borderRadius: 99 }} />
            </div>
          </div>
        );
      })()}
      {captions.map(({ clip, opacity, local }) => {
        const kind = clip.kind, text = String(clip.params.text || ''), sub = clip.params.sub ? String(clip.params.sub) : '';
        const b = captionBounds(text, sub, kind, W, H, safe, scale);
        const rise = (1 - Math.min(1, local / 0.4)) * short * 0.012;
        if (kind === 'hook') {
          return (
            <div key={clip.id} style={{ position: 'absolute', left: L, width: R - L, top: H * safe.top + short * 0.05 + rise, textAlign: 'center', opacity }}>
              <div style={{ fontFamily: FONT_HEAVY, fontSize: b.title, color: ink, letterSpacing: '0.04em', lineHeight: 1.15, textShadow: p.dark ? '0 2px 20px rgba(0,0,0,0.8)' : '0 0 14px rgba(255,255,255,0.95), 0 0 28px rgba(255,255,255,0.7)' }}>{text}</div>
              <div style={{ width: short * 0.06, height: short * 0.006, background: accent, margin: `${short * 0.022}px auto`, borderRadius: 9 }} />
              {sub && <div style={{ fontSize: b.sub, color: inkSub, letterSpacing: '0.06em', textShadow: p.dark ? 'none' : '0 0 10px rgba(255,255,255,0.95)' }}>{sub}</div>}
            </div>
          );
        }
        if (kind === 'end') {
          // 收尾：与 60 秒母版一致——超大标题在上方，副标题一行，产品在下方圆台上
          return (
            <div key={clip.id} style={{ position: 'absolute', left: L, width: R - L, top: H * safe.top + short * 0.06 + rise, textAlign: 'center', opacity, textShadow: p.dark ? '0 2px 22px rgba(0,0,0,0.8)' : 'none' }}>
              <div style={{ fontFamily: FONT_HEAVY, fontSize: b.title * 1.25, color: ink, letterSpacing: '0.02em', lineHeight: 1.1, whiteSpace: 'nowrap' }}>{text}</div>
              {sub && <div style={{ fontSize: b.sub * 1.05, color: inkSub, marginTop: short * 0.045, letterSpacing: '0.06em', whiteSpace: 'nowrap' }}>{sub}</div>}
            </div>
          );
        }
        if (kind === 'badge') {
          return (
            <div key={clip.id} style={{ position: 'absolute', left: L + short * 0.03, top: H * safe.top + short * 0.03, opacity, fontSize: b.title, color: '#fff', background: accent, padding: `${b.title * 0.3}px ${b.title * 0.8}px`, borderRadius: b.title * 0.4, fontWeight: 600 }}>{text}</div>
          );
        }
        if (p.dark) {
          // 暗场：与 60 秒母版一致的白色粗体字、不加底框；底部柔和压暗渐变保证字幕压在亮部（白色口沿/面板）时仍清晰
          return (
            <React.Fragment key={clip.id}>
              <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, height: H * safe.bottom + short * 0.36, opacity, background: 'linear-gradient(to top, rgba(0,0,0,0.72) 0%, rgba(0,0,0,0.55) 45%, rgba(0,0,0,0) 100%)' }} />
              <div style={{ position: 'absolute', left: L, width: R - L, bottom: H * safe.bottom + short * 0.035 - rise, textAlign: 'center', opacity, textShadow: '0 2px 18px rgba(0,0,0,0.85), 0 0 2px rgba(0,0,0,0.6)' }}>
                <div style={{ fontFamily: FONT_HEAVY, fontSize: b.title, color: '#ffffff', letterSpacing: '0.04em', lineHeight: 1.2, whiteSpace: 'nowrap' }}>{text}</div>
                {sub && <div style={{ fontSize: b.sub, color: 'rgba(236,238,242,0.92)', marginTop: short * 0.014, letterSpacing: '0.05em', whiteSpace: 'nowrap' }}>{sub}</div>}
              </div>
            </React.Fragment>
          );
        }
        return (
          <div key={clip.id} style={{ position: 'absolute', left: L, width: R - L, bottom: H * safe.bottom + short * 0.03 - rise, textAlign: 'center', opacity }}>
            <div style={{ display: 'inline-block', maxWidth: b.maxW + short * 0.06, background: panel, borderRadius: short * 0.022, padding: `${short * 0.022}px ${short * 0.04}px`, backdropFilter: 'blur(6px)', boxShadow: p.dark ? 'none' : '0 6px 22px rgba(0,0,0,0.08)' }}>
              <div style={{ fontFamily: FONT_HEAVY, fontSize: b.title, color: ink, letterSpacing: '0.04em', lineHeight: 1.2, whiteSpace: 'nowrap' }}>{text}</div>
              {sub && <div style={{ fontSize: b.sub, color: inkSub, marginTop: short * 0.012, letterSpacing: '0.04em', whiteSpace: 'nowrap' }}>{sub}</div>}
            </div>
          </div>
        );
      })}
    </div>
  );
}
