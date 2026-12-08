import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react()],
  // Caminhos relativos: o build é servido pelo pywebview a partir de frontend/dist.
  base: './',
  server: { port: 5173 },
});
