import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  server: {
    // Pendant le développement, la page et le serveur Python ont deux ports différents
    proxy: { '/api': 'http://127.0.0.1:8766' },
  },
  test: { environment: 'jsdom' },
})
