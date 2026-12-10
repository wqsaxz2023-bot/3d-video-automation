// 线性图标（SVG，viewBox 64×64，描边 currentColor）。全部为代码绘制的通用示意图形。
const P = {
  thermo: '<path d="M27 38V12a5 5 0 0 1 10 0v26a10 10 0 1 1-10 0z"/><circle cx="32" cy="46" r="4.5" fill="currentColor" stroke="none"/><path d="M32 41V22M42 16h6M42 23h6M42 30h6"/>',
  wind: '<path d="M8 24h30a7 7 0 1 0-7-7"/><path d="M8 34h42a7 7 0 1 1-7 7"/><path d="M8 44h22a6 6 0 1 1-6 6"/>',
  fan: '<circle cx="32" cy="32" r="4"/><path d="M32 28c-2-8 0-16 8-18 6 3 4 12-8 18zM36 32c8-2 16 0 18 8-3 6-12 4-18-8zM32 36c2 8 0 16-8 18-6-3-4-12 8-18zM28 32c-8 2-16 0-18-8 3-6 12-4 18 8z"/>',
  drop: '<path d="M32 8C24 20 16 29 16 39a16 16 0 0 0 32 0c0-10-8-19-16-31z"/><path d="M24 40a8 8 0 0 0 8 8"/>',
  spin: '<path d="M32 10a22 22 0 1 1-20 13"/><path d="M8 14l4 9 9-4"/><circle cx="32" cy="32" r="8"/><path d="M32 24v16M24 32h16" opacity=".0"/>',
  steel: '<rect x="14" y="12" width="36" height="42" rx="6"/><path d="M14 22h36M22 30l4 4-4 4-4-4zM32 30l4 4-4 4-4-4zM42 30l4 4-4 4-4-4zM27 40l4 4-4 4-4-4zM37 40l4 4-4 4-4-4z"/>',
  touch: '<rect x="10" y="10" width="44" height="44" rx="10"/><circle cx="32" cy="30" r="10"/><path d="M22 46h20"/>',
  spring: '<path d="M22 8h20M22 56h20"/><path d="M22 14l20 6-20 6 20 6-20 6 20 6-20 6"/>',
  ruler: '<path d="M8 44L44 8l12 12-36 36z"/><path d="M18 34l4 4M24 28l6 6M30 22l4 4M36 16l6 6"/>',
  clock: '<circle cx="32" cy="32" r="22"/><path d="M32 18v15l10 6"/>',
  inlet: '<path d="M10 22h22v-8h10v8h12"/><path d="M42 22v14a10 10 0 0 1-10 10"/><path d="M32 52v4M26 50l-2 4M38 50l2 4"/>',
  drain: '<path d="M10 14h14v20a12 12 0 0 0 12 12h18"/><path d="M48 40l6 6-6 6"/>',
  plug: '<path d="M24 8v12M40 8v12"/><rect x="18" y="20" width="28" height="16" rx="4"/><path d="M32 36v8a8 8 0 0 1-8 8h-8"/>',
  lid: '<rect x="12" y="34" width="40" height="20" rx="6"/><path d="M14 30L22 10h28"/><path d="M22 10l-8 20"/>',
  shirt: '<path d="M24 10c2 4 14 4 16 0l14 6 4 14-8 3v21H14V33l-8-3 4-14z"/>',
  brief: '<path d="M10 18h44v8c-8 2-14 10-16 22h-12C24 36 18 28 10 26z"/><path d="M10 22h44"/>',
  socks: '<path d="M18 8h14v24l10 8a7 7 0 0 1-8 11L20 42a8 8 0 0 1-2-6z"/><path d="M18 16h14"/><path d="M36 14h12v20l6 5a6 6 0 0 1-7 9"/>',
  bra: '<path d="M8 22c6 2 10 14 12 22 6 0 10-4 12-10 2 6 6 10 12 10 2-8 6-20 12-22"/><path d="M14 22l4-12M50 22l-4-12"/><path d="M20 44h24"/>',
  baby: '<path d="M22 12c2 4 18 4 20 0l12 8-6 8-4-2v26H20V26l-4 2-6-8z"/><circle cx="32" cy="34" r="3"/>',
  check: '<circle cx="32" cy="32" r="22"/><path d="M21 33l7 7 15-15"/>',
  bubbles: '<circle cx="24" cy="38" r="12"/><circle cx="42" cy="20" r="8"/><circle cx="46" cy="44" r="5"/>',
  heat: '<path d="M20 52c-6-8 4-14 0-24M32 52c-6-8 4-14 0-24M44 52c-6-8 4-14 0-24"/><path d="M14 14h36"/>',
  wave: '<path d="M8 24c6-6 10 6 16 0s10 6 16 0 10 6 16 0"/><path d="M8 36c6-6 10 6 16 0s10 6 16 0 10 6 16 0"/><path d="M8 48c6-6 10 6 16 0s10 6 16 0 10 6 16 0"/>',
  basket: '<path d="M14 14h36l-4 40H18z"/><path d="M14 14c0 4 36 4 36 0"/><circle cx="26" cy="28" r="1.6" fill="currentColor"/><circle cx="34" cy="28" r="1.6" fill="currentColor"/><circle cx="42" cy="28" r="1.6" fill="currentColor"/><circle cx="30" cy="38" r="1.6" fill="currentColor"/><circle cx="38" cy="38" r="1.6" fill="currentColor"/><circle cx="34" cy="47" r="1.6" fill="currentColor"/><circle cx="26" cy="47" r="1.6" fill="currentColor"/>',
};

export function icon(name, { size = 64, color = 'currentColor', stroke = 2.6, style = '' } = {}) {
  return `<svg viewBox="0 0 64 64" width="${size}" height="${size}" fill="none" stroke="${color}" stroke-width="${stroke}" stroke-linecap="round" stroke-linejoin="round" style="color:${color};${style}">${P[name] || ''}</svg>`;
}
