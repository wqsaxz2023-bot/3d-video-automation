import path from 'node:path';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const LIB = path.join(ROOT, 'library');
export const DATA = path.join(ROOT, 'data');
export const OUTPUT = path.join(ROOT, 'output');
export const CACHE = path.join(ROOT, 'cache');
export const PORT = +(process.env.PORT || 5273);
export const HOST = '127.0.0.1';
export const BASE_URL = `http://${HOST}:${PORT}`;
export const ENGINE_VERSION = 'studio-engine-0.1.0';

for (const d of [DATA, path.join(DATA, 'projects'), path.join(DATA, 'versions'), path.join(DATA, 'jobs'), path.join(DATA, 'archive'), OUTPUT, path.join(CACHE, 'plates'), path.join(CACHE, 'frames'), path.join(CACHE, 'audio'), path.join(CACHE, 'remotion')]) {
  fs.mkdirSync(d, { recursive: true });
}

const require = createRequire(import.meta.url);
/** FFmpeg：优先使用工程内 Remotion 自带的 ffmpeg/ffprobe（位于 Documents，避免桌面目录的系统隐私限制） */
function compositorDir() {
  try { return path.dirname(require.resolve('@remotion/compositor-darwin-arm64/package.json')); } catch { return null; }
}
const cdir = compositorDir();
export const FFMPEG = process.env.FFMPEG || (cdir ? path.join(cdir, 'ffmpeg') : 'ffmpeg');
export const FFPROBE = process.env.FFPROBE || (cdir ? path.join(cdir, 'ffprobe') : 'ffprobe');
/** Remotion 自带 ffmpeg 按相对路径加载同目录 dylib：调用时带上库路径 */
export const FFENV: NodeJS.ProcessEnv = { ...process.env, DYLD_LIBRARY_PATH: path.dirname(FFMPEG) };

/** 无头浏览器：Playwright 已安装的 Chrome for Testing（逐帧三维）与 Chrome Headless Shell（Remotion） */
export function chromiumPaths() {
  const base = path.join(process.env.HOME || '', 'Library/Caches/ms-playwright');
  let full: string | null = null, shell: string | null = null;
  try {
    for (const d of fs.readdirSync(base).sort().reverse()) {
      if (!full && d.startsWith('chromium-')) {
        const p = path.join(base, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing');
        if (fs.existsSync(p)) full = p;
      }
      if (!shell && d.startsWith('chromium_headless_shell-')) {
        const p = path.join(base, d, 'chrome-headless-shell-mac-arm64/chrome-headless-shell');
        if (fs.existsSync(p)) shell = p;
      }
    }
  } catch { /* 未安装 */ }
  return { full, shell };
}
