import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Proxy /api to the FastAPI backend during dev so the frontend uses relative
// URLs and avoids CORS. In production on the Pi, the backend serves the built
// assets (or a reverse proxy fronts both).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // Bind all interfaces, not just localhost, so phones/tablets on the same
    // LAN can open it too (e.g. http://<mac-lan-ip>:5173). The backend stays
    // on 127.0.0.1 — the proxy below runs on the Mac itself, so it can still
    // reach it even though the phone can't hit it directly.
    host: true,
    proxy: {
      "/api": { target: "http://localhost:8000", changeOrigin: true },
    },
  },
});
