import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // relative paths -- build FastAPI se serve hota hai
  base: './',
  build: { outDir: 'dist', emptyOutDir: true },
  server: {
    port: 5173,
    // dev mode: UI Vite par, API FastAPI par
    proxy: { '/api': 'http://127.0.0.1:8417' },
  },
})
