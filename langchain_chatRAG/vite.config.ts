import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: {
      '/v1': 'http://127.0.0.1:7861',
      '/chat/chat/completions': 'http://127.0.0.1:7861',
      '/server': 'http://127.0.0.1:7861',
      '/tools': 'http://127.0.0.1:7861',
      '/knowledge_base': 'http://127.0.0.1:7861',
      '/api': 'http://127.0.0.1:7861',
      '/media': 'http://127.0.0.1:7861',
    },
  },
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
})
