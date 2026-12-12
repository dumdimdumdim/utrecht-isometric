import { defineConfig } from 'vite';
import { resolve, dirname } from 'path';
import { fileURLToPath } from 'url';

const root = dirname(fileURLToPath(import.meta.url));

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
    rollupOptions: {
      input: {
        index: resolve(root, 'index.html'),
        export: resolve(root, 'export.html'),
        viewer: resolve(root, 'viewer.html'),
        painted: resolve(root, 'painted.html'),
        painted_ring: resolve(root, 'painted_ring.html'),
      },
    },
  },
  server: { port: 8771, strictPort: true },
  preview: { port: 8772, strictPort: true },
});
