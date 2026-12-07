import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'
import { storyLiveTracePlugin } from './vite-story-trace-plugin.js'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const backendUrl = process.env.VITE_BACKEND_URL || env.VITE_BACKEND_URL || 'http://127.0.0.1:8080'
  const backendWsUrl = backendUrl.replace(/^http/, 'ws')

  return {
    plugins: [vue(), storyLiveTracePlugin()],
    resolve: {
      alias: {
        '@': resolve(__dirname, './src')
      }
    },
    server: {
      host: '127.0.0.1',
      proxy: {
        '/api': {
          target: backendUrl,
          changeOrigin: true
        },
        '/media': {
          target: backendUrl,
          changeOrigin: true
        },
        '/images': {
          target: backendUrl,
          changeOrigin: true
        },
        '/uploads': {
          target: backendUrl,
          changeOrigin: true
        },
        '/ws': {
          target: backendWsUrl,
          ws: true,
          changeOrigin: true
        }
      }
    }
  }
})
