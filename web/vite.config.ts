import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    proxy: {
      // 工作台 API（Django）
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      // AI 服务（FastAPI），前端不直连，仅调试用
      '/ai': { target: 'http://127.0.0.1:8001', changeOrigin: true },
    },
  },
})
