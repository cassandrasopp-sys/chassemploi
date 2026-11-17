/// <reference types="vitest/config" />
import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// En développement, /api est relayé vers FastAPI : même origine pour le navigateur,
// donc cookies de session httpOnly sans configuration CORS particulière.
//
// Mode « demo » (`npm run dev:demo`) : l'interface écoute sur 5174 et parle à l'API de
// démonstration (port 8001, base isolée créée par backend/scripts/demo.py). Les deux
// environnements peuvent tourner côte à côte sans partager ni base ni session.
export default defineConfig(({ mode }) => {
  const demo = mode === "demo";
  return {
    plugins: [react(), tailwindcss()],
    resolve: { alias: { "@": path.resolve(__dirname, "src") }, dedupe: ["react", "react-dom"] },
    server: {
      port: demo ? 5174 : 5173,
      strictPort: true,
      proxy: { "/api": { target: process.env.VITE_API_TARGET ?? (demo ? "http://127.0.0.1:8001" : "http://127.0.0.1:8000"), changeOrigin: false } },
    },
    build: {
      rollupOptions: {
        output: {
          // Les graphiques (Recharts) sont lourds : chargés à part, uniquement sur les pages qui en ont besoin.
          manualChunks: (id: string) => (id.includes("recharts") || id.includes("d3-") ? "charts" : undefined),
        },
      },
    },
    test: { environment: "jsdom", setupFiles: ["./src/test/setup.ts"], globals: true, css: false },
  };
});
