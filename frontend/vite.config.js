import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, /api is proxied to booking-service exactly like nginx does in the container,
// so the app never needs CORS or an absolute API URL.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.API_URL || "http://localhost:8001",
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
