import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // Put the finished page inside the Python package, which serves it.
  build: { outDir: '../src/dayloom/web', emptyOutDir: true },
})
