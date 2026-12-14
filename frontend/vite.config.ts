import { fileURLToPath, URL } from 'node:url';

import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

// https://vite.dev/config/ and https://vitest.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    // Matches "paths" in tsconfig.app.json: "@/features/..." means "src/features/...".
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  build: {
    // MapLibre alone is about 1,080 kB minified (300 kB gzipped) and cannot be split
    // further. The limit sits just above it, so any other large chunk still warns.
    chunkSizeWarningLimit: 1100,
    rolldownOptions: {
      output: {
        // MapLibre is most of the bundle and changes far less often than our code. In its
        // own file, the browser keeps it cached when only our code changes.
        codeSplitting: { groups: [{ name: 'maplibre', test: /node_modules[\\/]maplibre-gl/ }] },
      },
    },
  },
  test: {
    // Tests cover plain TypeScript (no DOM yet), so the fast Node environment is enough.
    environment: 'node',
  },
});
