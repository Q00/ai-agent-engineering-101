import react, { reactCompilerPreset } from '@vitejs/plugin-react'
import babel from '@rolldown/plugin-babel'
import { readFileSync } from 'node:fs'
import { defineConfig, type PreviewServer, type ViteDevServer } from 'vite'

// Only Vite needs a stand-in. The running shop serves its own /miniapp.js.
function servePreviewSdk(server: ViteDevServer | PreviewServer) {
  server.middlewares.use('/miniapp.js', (_req, res) => {
    res.setHeader('Content-Type', 'text/javascript; charset=utf-8')
    res.setHeader('Cache-Control', 'no-store')
    res.end(readFileSync(new URL('./preview/miniapp.js', import.meta.url)))
  })
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    {
      name: 'miniapp-preview',
      configureServer: servePreviewSdk,
      configurePreviewServer: servePreviewSdk,
    },
    react(),
    babel({ presets: [reactCompilerPreset()] })
  ],
  build: {
    outDir: '../../app',
    emptyOutDir: true,
  },
})
