// adweb 独立预览服务：根目录 = 工程根（直接复用 src/engine 与 library），端口 5291，只监听本机。
// 与 Studio 主服务（5273）互不影响；不启动渲染队列。不设 publicDir：/fonts/兰亭黑 不提供（商用授权未核实），字体改用 library/fonts/noto_sans_sc（OFL）。
import { defineConfig } from 'vite';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('..', import.meta.url));

export default defineConfig({
  root: ROOT,
  publicDir: false,
  server: {
    host: '127.0.0.1', port: 5291, strictPort: true, hmr: false,
    watch: { ignored: ['**/data/**', '**/output/**', '**/cache/**', '**/library/**', '**/build/**', '**/review/**'] },
  },
  // three-gpu-pathtracer 装在 adweb/node_modules，three 与 three-mesh-bvh 必须与产品引擎共用同一份
  resolve: { dedupe: ['three', 'three-mesh-bvh'] },
  worker: { format: 'es' },
  logLevel: 'warn',
});
