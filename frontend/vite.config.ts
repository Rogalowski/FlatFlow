import { fileURLToPath, URL } from 'node:url'

import tailwindcss from '@tailwindcss/vite'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

// Django renders the page (config/templates/index.html, django-vite): with DEBUG it loads the
// scripts from this dev server, otherwise from dist/.vite/manifest.json. The port is
// VITE_DEV_SERVER_PORT in backend/config/settings.py, the base its STATIC_URL.
const PORT = 40089

export default defineConfig({
  base: '/static/',
  plugins: [vue(), tailwindcss()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    port: PORT,
    strictPort: true,
    // Asset URLs point here, not to Django (the page itself comes from localhost:40088)
    origin: `http://localhost:${PORT}`,
  },
  build: {
    manifest: true,
    outDir: 'dist',
    // Does not empty dist in this repo: Node 24.1 fs.rmSync silently keeps a folder whose path
    // has a non-ASCII character (the em dash), so `pnpm build` removes dist first (fs.promises.rm)
    emptyOutDir: true,
    // The app, and the stylesheet and the visit counter of the public pages rendered by Django
    rolldownOptions: { input: ['src/main.ts', 'src/styles/public.css', 'src/public.ts'] },
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.spec.ts'],
    setupFiles: ['src/test/setup.ts'],
    // An imported style sheet is empty by default; theme.spec.ts reads the colours of this one
    css: { include: /main\.css/ },
  },
})
