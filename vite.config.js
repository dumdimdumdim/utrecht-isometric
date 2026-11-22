import { defineConfig } from 'vite';

// publicDir 'public' is served at root in dev AND copied to dist root on build,
// so the app fetches 'data/...' under Vite (loader.js detects import.meta.env).
// The no-build mode (scripts/serve.py at repo root) uses 'public/data/...' instead.
export default defineConfig({
  base: './',
  publicDir: 'public',
  build: {
    outDir: 'dist',
    target: 'es2020',
    chunkSizeWarningLimit: 2500,
  },
  server: { port: 8771, strictPort: true },
  preview: { port: 8772, strictPort: true },
});
