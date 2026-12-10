import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Aucune ressource externe : tout est empaqueté localement.
export default defineConfig({
  plugins: [react()],
  build: {
    sourcemap: false,
    chunkSizeWarningLimit: 1500,
  },
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
} as never);
