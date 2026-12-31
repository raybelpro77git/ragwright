import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  server: {
    // Pendant le développement, la page et le serveur Python ont deux ports différents
    // Le serveur refuse les actions d'un autre site : on se présente comme sa page
    proxy: Object.fromEntries(
      ['/api', '/valider'].map((chemin) => [
        chemin,
        { target: 'http://127.0.0.1:8766', changeOrigin: true, headers: { Origin: 'http://127.0.0.1:8766' } },
      ]),
    ),
  },
  test: { environment: 'jsdom' },
})
