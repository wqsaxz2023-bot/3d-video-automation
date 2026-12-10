import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  build: { rollupOptions: { input: { main: 'index.html', render: 'render.html' } }, chunkSizeWarningLimit: 4000 },
  worker: { format: 'es' },
  server: { watch: { ignored: ['**/data/**', '**/output/**', '**/cache/**', '**/library/**'] } },
});
