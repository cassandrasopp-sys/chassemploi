/// <reference types="vitest/config" />
import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// En développement, /api est relayé vers FastAPI : même origine pour le navigateur,
// donc cookies de session httpOnly sans configuration CORS particulière.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(__dirname, "src") }, dedupe: ["react", "react-dom"] },
  server: {
    port: 5173,
    proxy: { "/api": { target: process.env.VITE_API_TARGET ?? "http://127.0.0.1:8000", changeOrigin: false } },
  },
  build: {
    rollupOptions: {
      output: {
        // Les graphiques (Recharts) sont lourds : chargés à part, uniquement sur les pages qui en ont besoin.
        manualChunks: (id) => (id.includes("recharts") || id.includes("d3-") ? "charts" : undefined),
      },
    },
  },
  test: { environment: "jsdom", setupFiles: ["./src/test/setup.ts"], globals: true, css: false },
});
