import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/ws': {
        target: 'ws://localhost:8000',
        ws: true,
      },
    },
  },
  // Strip console.* / debugger statements from production bundles so internal
  // logs and stack traces never ship to end users. Dev keeps them for debugging.
  // Vite 8 minifies with oxc (not esbuild), so the drop flags live in the
  // oxc CompressOptions passed through rolldown's output options.
  build: {
    chunkSizeWarningLimit: 1000,
    sourcemap: false,
    rollupOptions: {
      output: {
        minify: {
          compress: { dropConsole: true, dropDebugger: true },
        },
        manualChunks: (id) => {
          if (id.includes('node_modules/react/') || id.includes('node_modules/react-dom/')) return 'vendor-react'
          if (id.includes('node_modules/react-router-dom')) return 'vendor-router'
          if (id.includes('node_modules/recharts')) return 'vendor-charts'
          if (id.includes('node_modules/leaflet') || id.includes('node_modules/react-leaflet')) return 'vendor-maps'
          if (id.includes('node_modules/lucide-react') || id.includes('node_modules/axios')) return 'vendor-ui'
          return undefined
        },
      },
    },
  },
})
