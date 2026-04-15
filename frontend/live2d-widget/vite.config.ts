import { resolve } from 'node:path'

import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'


export default defineConfig(({ command }) => ({
  plugins: [react()],
  define: command === 'build'
    ? {
        'process.env.NODE_ENV': JSON.stringify('production'),
        'process.env': JSON.stringify({ NODE_ENV: 'production' }),
      }
    : {
        'process.env.NODE_ENV': JSON.stringify('test'),
        'process.env': JSON.stringify({ NODE_ENV: 'test' }),
      },
  build: {
    emptyOutDir: true,
    lib: {
      entry: resolve(__dirname, 'src/index.tsx'),
      name: 'Live2DAvatarWidget',
      fileName: () => 'live2d-avatar-widget.iife.js',
      formats: ['iife'],
    },
    outDir: resolve(__dirname, '../static/dist/live2d-avatar'),
    rollupOptions: {
      output: {
        inlineDynamicImports: true,
      },
    },
  },
  test: {
    environment: 'jsdom',
  },
}))
