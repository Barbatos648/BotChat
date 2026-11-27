import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// Tauri 开发约定：固定端口 1420，且不覆盖 Tauri CLI 的终端输出
export default defineConfig({
  plugins: [react(), tailwindcss()],
  clearScreen: false,
  server: {
    port: 1420,
    strictPort: true,
    host: '127.0.0.1',
    watch: { ignored: ['**/src-tauri/**'] },
  },
  build: {
    // Windows WebView2 对应 Chromium 105+；Tauri 2 实际运行环境远新于此。
    // Vite 8 默认使用 Oxc/Rolldown 压缩与转译（不再内置 esbuild，勿显式指定 esbuild）。
    sourcemap: false,
  },
});
