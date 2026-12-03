import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      includeAssets: ["icon.svg"],
      manifest: {
        name: "TERRASCOPE — captura en campo",
        short_name: "TERRASCOPE",
        description: "Registro de evidencias verificables del territorio, con o sin señal.",
        lang: "es",
        start_url: "/captura",
        scope: "/",
        display: "standalone",
        background_color: "#102a38",
        theme_color: "#102a38",
        icons: [{ src: "icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any maskable" }],
      },
      workbox: {
        globPatterns: ["**/*.{js,css,html,svg,png,woff2}"],
        navigateFallback: "/index.html",
        navigateFallbackDenylist: [/^\/api\//, /verificador\.html$/],
        maximumFileSizeToCacheInBytes: 4 * 1024 * 1024,
      },
    }),
  ],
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
