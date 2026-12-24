import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  server: { proxy: { "/v2": "http://127.0.0.1:8000" } },
  plugins: [react()],
})
