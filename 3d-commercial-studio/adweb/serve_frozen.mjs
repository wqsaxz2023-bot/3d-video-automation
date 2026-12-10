// 固定版本的独立静态服务（只读）：/library/* → 工程 library/；其余 → build/adweb/frozen/<标签>/。
// 没有热更新，也没有把未知路径回退成 HTML 的逻辑（缺文件一律 404）。启动时写出构建清单（文件 SHA256），供渲染记录引用。
// 用法：node adweb/serve_frozen.mjs <标签> [端口=5292]
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const [TAG, PORT = '5292'] = process.argv.slice(2);
if (!TAG) { console.error('用法：node adweb/serve_frozen.mjs <标签> [端口]'); process.exit(1); }
const DIST = path.join(ROOT, 'build/adweb/frozen', TAG);
const LIB = path.join(ROOT, 'library');
if (!fs.existsSync(path.join(DIST, 'adweb/index.html'))) { console.error('没有这个固定版本：', DIST); process.exit(1); }

const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.map': 'application/json',
  '.bin': 'application/octet-stream', '.glb': 'model/gltf-binary', '.gltf': 'model/gltf+json', '.png': 'image/png', '.jpg': 'image/jpeg', '.hdr': 'application/octet-stream',
  '.ttf': 'font/ttf', '.obj': 'text/plain', '.mtl': 'text/plain', '.svg': 'image/svg+xml' };

// 构建清单
const manifest = {};
const walk = (d) => { for (const f of fs.readdirSync(d)) { const p = path.join(d, f); if (fs.statSync(p).isDirectory()) walk(p); else if (!f.startsWith('_manifest')) manifest[path.relative(DIST, p)] = crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex'); } };
walk(DIST);
const mf = path.join(DIST, '_manifest.json');
if (!fs.existsSync(mf)) fs.writeFileSync(mf, JSON.stringify({ tag: TAG, builtAt: fs.statSync(path.join(DIST, 'adweb/index.html')).mtime, files: manifest }, null, 1));

http.createServer((req, res) => {
  const url = decodeURIComponent((req.url || '/').split('?')[0]);
  const base = url.startsWith('/library/') ? LIB : DIST;
  const rel = url.startsWith('/library/') ? url.slice('/library/'.length) : url.slice(1);
  const file = path.normalize(path.join(base, rel));
  if (!file.startsWith(base) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.writeHead(404); res.end('not found'); return; }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(file).toLowerCase()] || 'application/octet-stream', 'Cache-Control': 'no-store' });
  fs.createReadStream(file).pipe(res);
}).listen(+PORT, '127.0.0.1', () => console.log(`固定版本 ${TAG} → http://127.0.0.1:${PORT}/adweb/index.html （hero: /adweb/hero.html）`));
