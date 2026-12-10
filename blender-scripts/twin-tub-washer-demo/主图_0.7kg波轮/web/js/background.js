// 背景层：按参考主图实测色值用 Canvas 2D 重绘（天空渐变、柔光、斜向光带、白色圆台面、右侧暗区），
// 全部是矢量渐变，任意分辨率都不糊；最后叠 ±1 级抖动噪声防止 4K 大面积渐变出现色带。

function hexA(hex, a) {
  const h = hex.replace('#', '');
  const n = parseInt(h.length === 3 ? h.split('').map(c => c + c).join('') : h, 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}

function smoothPath(ctx, pts, S) {
  ctx.moveTo(pts[0][0] * S, pts[0][1] * S);
  for (let i = 1; i < pts.length - 1; i++) {
    const mx = (pts[i][0] + pts[i + 1][0]) / 2, my = (pts[i][1] + pts[i + 1][1]) / 2;
    ctx.quadraticCurveTo(pts[i][0] * S, pts[i][1] * S, mx * S, my * S);
  }
  const l = pts[pts.length - 1];
  ctx.lineTo(l[0] * S, l[1] * S);
}

export function paintBackground(ctx, B, S, W, barY) {
  ctx.save();
  // 1 天空：竖向渐变
  const g = ctx.createLinearGradient(0, 0, 0, 1265 * S);
  for (const [o, c] of B.sky) g.addColorStop(o, c);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, W);

  // 2 柔光：旋转椭圆径向渐变
  for (const gl of B.glows) {
    ctx.save();
    ctx.translate(gl.x * S, gl.y * S);
    ctx.rotate(gl.rot * Math.PI / 180);
    ctx.scale(gl.rx * S, gl.ry * S);
    const rg = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
    rg.addColorStop(0, hexA(gl.color, gl.alpha));
    rg.addColorStop(0.55, hexA(gl.color, gl.alpha * 0.55));
    rg.addColorStop(1, hexA(gl.color, 0));
    ctx.fillStyle = rg;
    ctx.beginPath(); ctx.arc(0, 0, 1, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
  }

  // 3 左下偏蓝区域（圆台面外侧）
  if (B.lowerLeft) {
    const L = B.lowerLeft;
    ctx.save();
    ctx.filter = `blur(${L.blur * S}px)`;
    ctx.fillStyle = hexA(L.color, L.alpha);
    ctx.beginPath(); smoothPath(ctx, L.pts, S); ctx.closePath(); ctx.fill();
    ctx.restore();
  }

  // 4 白色圆台面亮面（左缘逐行实测的平滑曲线），内侧一圈淡蓝过渡让边缘有厚度
  const P = B.platform;
  if (P) {
    const pg = ctx.createLinearGradient(P.gradX[0] * S, 0, P.gradX[1] * S, 0);
    for (const [o, c] of P.stops) pg.addColorStop(o, c);
    ctx.save();
    ctx.filter = `blur(${P.edgeBlur * S}px)`;
    ctx.fillStyle = pg;
    ctx.beginPath(); smoothPath(ctx, P.pts, S); ctx.closePath(); ctx.fill();
    ctx.restore();
    if (P.edgeShade) {
      ctx.save();
      ctx.beginPath(); smoothPath(ctx, P.pts, S); ctx.closePath(); ctx.clip();
      ctx.filter = `blur(${P.edgeShade.width * 0.6 * S}px)`;
      ctx.strokeStyle = hexA(P.edgeShade.color, P.edgeShade.alpha);
      ctx.lineWidth = P.edgeShade.width * S;
      ctx.beginPath(); smoothPath(ctx, P.pts.slice(0, -2), S); ctx.stroke();
      ctx.restore();
    }
  }

  // 5 斜向细光带
  for (const s of B.streaks) {
    ctx.save();
    ctx.filter = `blur(${s.blur * S}px)`;
    ctx.strokeStyle = hexA(s.color, s.alpha);
    ctx.lineWidth = s.width * S;
    ctx.lineCap = 'round';
    ctx.beginPath(); smoothPath(ctx, s.pts, S); ctx.stroke();
    ctx.restore();
  }

  // 6 右侧暗区（参考图产品右后方的灰色区域）
  const R = B.rightShade;
  if (R && R.alpha > 0) {
    ctx.save();
    ctx.filter = `blur(${(R.blur || 30) * S}px)`;
    ctx.fillStyle = hexA(R.color, R.alpha);
    ctx.beginPath(); smoothPath(ctx, R.pts, S); ctx.closePath(); ctx.fill();
    ctx.restore();
  }
  ctx.restore();
}

// ±1 级抖动，消除 8bit 渐变色带（只作用于背景层）
export function dither(ctx, W, H, amp = 1.2) {
  const img = ctx.getImageData(0, 0, W, H);
  const d = img.data;
  let s = 1234567;
  for (let i = 0; i < d.length; i += 4) {
    s = (s * 1103515245 + 12345) & 0x7fffffff;
    const n = ((s >> 8) / 8388608 - 0.5) * 2 * amp;
    d[i] += n; d[i + 1] += n; d[i + 2] += n;
  }
  ctx.putImageData(img, 0, 0);
}
