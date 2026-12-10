// adweb 固定版本构建：把 index.html（正片/小样）与 hero.html（路径追踪关键帧）打包到 build/adweb/frozen/<标签>/，
// 渲染一律从固定版本运行（adweb/serve_frozen.mjs 提供），开发期间改源码不影响正在进行或已记录的渲染。
// 用法：ADWEB_TAG=<标签> node node_modules/vite/bin/vite.js build --config adweb/vite.build.config.ts
import { defineConfig } from 'vite';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const TAG = process.env.ADWEB_TAG;
if (!TAG) throw new Error('需要 ADWEB_TAG（固定版本标签）');

export default defineConfig({
  root: ROOT,
  publicDir: false,
  base: '/',
  resolve: { dedupe: ['three', 'three-mesh-bvh'] },
  worker: { format: 'es' },
  build: {
    outDir: `build/adweb/frozen/${TAG}`,
    emptyOutDir: false,
    sourcemap: true,
    chunkSizeWarningLimit: 8000,
    rollupOptions: { input: { index: `${ROOT}adweb/index.html`, hero: `${ROOT}adweb/hero.html`, tech: `${ROOT}adweb/tech.html`, drum09: `${ROOT}adweb/drum09.html` } },
  },
  logLevel: 'info',
});
