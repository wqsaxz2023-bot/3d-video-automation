// 合成入口：背景层（代码重绘）→ 产品层（OBJ 三维渲染，透明）→ 文字层（矢量重排），输出一张方图。
// URL 参数：out=输出边长（默认 1600 预览；导出用 3840）  ss=超采样倍数（1/2）  layer=bg|product|text|all  cmp=1 与参考图半透明叠加
import { paintBackground, dither } from './background.js';
import { loadFonts, drawTexts, drawPills, drawUnderline, drawBar } from './overlay.js';
import { createProduct } from './product.js';

const q = new URLSearchParams(location.search);
const OUT = +q.get('out') || 1600;
const SS = +q.get('ss') || 1;
const LAYER = q.get('layer') || 'all';

const out = document.getElementById('out');
out.width = out.height = OUT;
const ctx = out.getContext('2d');

const L = await (await fetch('config/layout.json')).json();
const S = OUT / L.design;
await loadFonts(L.fonts);

const t0 = performance.now();
const has = (k) => LAYER === 'all' || LAYER.split(',').includes(k);

// 1 背景
if (has('bg')) {
  paintBackground(ctx, L.background, S, OUT, L.bar.y0);
  dither(ctx, OUT, OUT);
}

// 2 产品（含投影）
let info = null;
if (has('product')) {
  const prod = await createProduct(L.product, { tile: Math.min(1920, OUT * SS) });
  const pc = document.createElement('canvas');
  pc.width = pc.height = OUT;
  prod.render(pc.getContext('2d'), OUT, SS);
  ctx.drawImage(pc, 0, 0);
  info = prod.info;
  window.PRODUCT = prod;
}

// 3 文字与版式元素
let textReport = null;
if (has('text')) {
  drawPills(ctx, L, S);
  if (!L.underline.hidden) drawUnderline(ctx, L.underline, S);
  drawBar(ctx, L.bar, S, OUT);
  textReport = drawTexts(ctx, L, S);
}

// 对位检查：参考图半透明叠加
if (q.get('cmp')) {
  const img = new Image();
  img.src = '../reference/主图参考_1265.png';
  await img.decode();
  ctx.globalAlpha = +q.get('cmp');
  ctx.drawImage(img, 0, 0, OUT, OUT);
  ctx.globalAlpha = 1;
}

window.MAIN = {
  info, textReport, ms: Math.round(performance.now() - t0), out: OUT, ss: SS,
  png: () => out.toDataURL('image/png'),
};
window.MAIN_READY = true;
document.title = `主图渲染 ${OUT}px 完成`;
