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
  build: {
    outDir: 'dist',
    sourcemap: true,
    // The lazy MapView chunk is MapLibre itself (~1.1 MB, ~310 kB gzipped) and can't shrink
    // further; the first-load chunk is ~280 kB. Warn only above that.
    chunkSizeWarningLimit: 1200,
  },
  test: { environment: 'node' },
})
