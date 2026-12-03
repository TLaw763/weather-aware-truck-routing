import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // In dev, API calls go to Django; in prod Django serves this build itself.
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  // MapLibre ships ready-made ES modules. Pre-bundling it in dev duplicates the library and
  // separates it from its worker file, which breaks the map.
  optimizeDeps: { exclude: ['maplibre-gl'] },
  build: { outDir: 'dist', sourcemap: true },
  test: { environment: 'node' },
})
