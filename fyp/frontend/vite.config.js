import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Sharing through one tunnel: set VITE_API_URL=/api in frontend/.env.
// The browser then calls /api on this same server and Vite forwards it to the backend,
// so only port 5173 has to be shared. allowedHosts lets the tunnel's address through.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    allowedHosts: true,
    proxy: { "/api": { target: "http://127.0.0.1:8000", rewrite: (p) => p.replace(/^\/api/, "") } },
  },
});