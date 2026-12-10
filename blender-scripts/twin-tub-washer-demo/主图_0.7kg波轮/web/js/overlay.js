// 文字层：内容、位置、颜色全部沿用参考主图（layout.json 实测墨迹框），只是用矢量字重新排，4K 下边缘清晰。
// 定位方法：按字形墨迹高度求字号，按墨迹宽度求字距，墨迹左上角对齐实测框。

const FAM = { heavy: 'LTH-Heavy', demi: 'LTH-Demi' };

export async function loadFonts(fonts) {
  const faces = [new FontFace(FAM.heavy, `url(${fonts.heavy})`), new FontFace(FAM.demi, `url(${fonts.demi})`)];
  for (const f of faces) { await f.load(); document.fonts.add(f); }
}

function inkOf(ctx, text) {
  const m = ctx.measureText(text);
  return { asc: m.actualBoundingBoxAscent, desc: m.actualBoundingBoxDescent, left: m.actualBoundingBoxLeft, right: m.actualBoundingBoxRight };
}

// 逐字排版，返回每个字的绘制 x（字距均匀），使整体墨迹宽度 = 目标宽度
function layoutChars(ctx, chars, targetW, skewDx = 0) {
  const adv = chars.map(c => ctx.measureText(c).width);
  const first = inkOf(ctx, chars[0]), last = inkOf(ctx, chars[chars.length - 1]);
  const base = adv.slice(0, -1).reduce((a, b) => a + b, 0) + last.right + first.left + skewDx;
  const ls = chars.length > 1 ? (targetW - base) / (chars.length - 1) : 0;
  const xs = [];
  let x = first.left;
  for (let i = 0; i < chars.length; i++) { xs.push(x); x += adv[i] + ls; }
  return { xs, ls };
}

function fillFor(ctx, color, y0, y1) {
  if (!Array.isArray(color)) return color;
  const g = ctx.createLinearGradient(0, y0, 0, y1);
  color.forEach((c, i) => g.addColorStop(i / (color.length - 1), c));
  return g;
}

export function drawTexts(ctx, L, S) {
  const byId = Object.fromEntries(L.texts.map(t => [t.id, t]));
  const report = [];
  for (const T of L.texts) {
    if (T.hidden) continue;
    if (T.rect) {
      const [x0, y0, x1, y1] = T.rect;
      ctx.fillStyle = T.color;
      ctx.fillRect(x0 * S, y0 * S, (x1 - x0) * S, (y1 - y0) * S);
      continue;
    }
    const fam = FAM[T.font];
    const [x0, y0, x1, y1] = T.box;
    // 字号：以墨迹高度为准（heightFrom 时借用同一行另一段的字号，保证数字与汉字同字号）
    const src = T.heightFrom ? byId[T.heightFrom] : T;
    ctx.font = `100px ${fam}`;
    const ink0 = inkOf(ctx, src.t);
    const size = 100 * (src.box[3] - src.box[1]) / (ink0.asc + ink0.desc);
    ctx.font = `${size * S}px ${fam}`;
    const chars = [...T.t];
    const ink = inkOf(ctx, T.t);
    const tan = T.italic ? Math.tan(T.italic * Math.PI / 180) : 0;
    const skewDx = tan * (ink.asc + ink.desc);
    // 宽度适配：默认按字形横向缩放（保持字体自然字距，避免挤字）；fit:"spacing" 的项（参考图里明显拉开字距的）改字距
    const targetW = (x1 - x0) * S;
    let sx = 1, xs, ls = 0;
    if (T.fit === 'spacing' || chars.length === 1) {
      ({ xs, ls } = layoutChars(ctx, chars, targetW, skewDx));
    } else {
      const nat = layoutChars(ctx, chars, 0, skewDx);
      const base = -nat.ls * (chars.length - 1);          // 自然字距下的墨迹宽度（含斜体错切量）
      sx = (targetW - skewDx) / (base - skewDx);
      let x = inkOf(ctx, chars[0]).left;
      xs = chars.map(c => { const v = x * sx; x += ctx.measureText(c).width; return v; });
    }
    // 基线：墨迹顶对齐 y0（heightFrom 时与来源段共用基线）
    const baseline = T.heightFrom ? (src.box[1] * S + ink0.asc * size / 100 * S) : (y0 * S + ink.asc);
    ctx.save();
    ctx.fillStyle = fillFor(ctx, T.color, y0 * S, y1 * S);
    // 斜体：以基线为轴错切，墨迹左下角保持在 x0；横向缩放以 x0 为轴
    ctx.setTransform(sx, 0, -tan, 1, x0 * S * (1 - sx) + tan * baseline, 0);
    chars.forEach((c, i) => ctx.fillText(c, x0 * S + xs[i] / sx, baseline));
    ctx.restore();
    report.push({ id: T.id, size: +size.toFixed(2), scaleX: +sx.toFixed(3), letterSpacing: +(ls / S).toFixed(2) });
  }
  return report;
}

// 胶囊底：左暖灰褐 → 右渐隐，带轻微上下明暗
export function drawPills(ctx, L, S) {
  for (const p of L.pills) {
    const [x0, y0, x1, y1] = p.box.map(v => v * S);
    const r = (y1 - y0) / 2;
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(x0 + r, y0); ctx.lineTo(x1 - r, y0); ctx.arc(x1 - r, y0 + r, r, -Math.PI / 2, Math.PI / 2);
    ctx.lineTo(x0 + r, y1); ctx.arc(x0 + r, y0 + r, r, Math.PI / 2, Math.PI * 1.5); ctx.closePath();
    const g = ctx.createLinearGradient(x0, 0, x1, 0);
    for (const [o, c] of p.stops) g.addColorStop(o, c);
    ctx.fillStyle = g;
    ctx.fill();
    ctx.clip();
    const v = ctx.createLinearGradient(0, y0, 0, y1);
    v.addColorStop(0, 'rgba(255,255,255,0.10)');
    v.addColorStop(0.45, 'rgba(255,255,255,0)');
    v.addColorStop(0.75, 'rgba(60,40,30,0.035)');
    v.addColorStop(1, 'rgba(255,255,255,0.06)');
    ctx.fillStyle = v;
    ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    ctx.restore();
  }
}

// 荧光笔下划线：左粗右尖，边缘轻微羽化
export function drawUnderline(ctx, U, S) {
  const pts = U.pts, w = U.widths;
  const top = [], bot = [];
  for (let i = 0; i < pts.length; i++) {
    const p = pts[Math.min(i + 1, pts.length - 1)], q = pts[Math.max(i - 1, 0)];
    const dx = p[0] - q[0], dy = p[1] - q[1], l = Math.hypot(dx, dy);
    const nx = -dy / l, ny = dx / l;
    top.push([pts[i][0] + nx * w[i] / 2, pts[i][1] + ny * w[i] / 2]);
    bot.push([pts[i][0] - nx * w[i] / 2, pts[i][1] - ny * w[i] / 2]);
  }
  ctx.save();
  ctx.filter = `blur(${U.feather * S}px)`;
  ctx.fillStyle = U.color;
  ctx.beginPath();
  ctx.moveTo(top[0][0] * S, top[0][1] * S);
  for (let i = 1; i < top.length; i++) {
    const mx = (top[i - 1][0] + top[i][0]) / 2, my = (top[i - 1][1] + top[i][1]) / 2;
    ctx.quadraticCurveTo(top[i - 1][0] * S, top[i - 1][1] * S, mx * S, my * S);
  }
  const e = pts[pts.length - 1];
  ctx.lineTo((e[0] + 2) * S, e[1] * S);
  for (let i = bot.length - 1; i > 0; i--) {
    const mx = (bot[i - 1][0] + bot[i][0]) / 2, my = (bot[i - 1][1] + bot[i][1]) / 2;
    ctx.quadraticCurveTo(bot[i][0] * S, bot[i][1] * S, mx * S, my * S);
  }
  // 左端圆头
  const s0 = pts[0];
  ctx.lineTo(bot[0][0] * S, bot[0][1] * S);
  ctx.arc(s0[0] * S, s0[1] * S, w[0] / 2 * S, Math.PI / 2, Math.PI * 1.5);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

export function drawBar(ctx, bar, S, W) {
  ctx.fillStyle = bar.color;
  ctx.fillRect(0, Math.round(bar.y0 * S), W, W - Math.round(bar.y0 * S));
}
