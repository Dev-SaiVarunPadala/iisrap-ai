import { defineConfig } from 'vite'

const local = {
  host: '127.0.0.1',
  strictPort: true,
  proxy: { '/api': 'http://127.0.0.1:8001' },
}

export default defineConfig({ server: local, preview: local })
