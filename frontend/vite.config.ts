import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": { target: process.env.VITE_API_PROXY ?? "http://localhost:8000", changeOrigin: true } },
  },
  preview: {
    proxy: { "/api": { target: process.env.VITE_API_PROXY ?? "http://localhost:8000", changeOrigin: true } },
  },
  build: {
    rollupOptions: { output: { manualChunks: { maplibre: ["maplibre-gl"], charts: ["recharts"], react: ["react", "react-dom", "react-router-dom"] } } },
    chunkSizeWarningLimit: 1100,
  },
  test: { environment: "jsdom" },
} as never);
