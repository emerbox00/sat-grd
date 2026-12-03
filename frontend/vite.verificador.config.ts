import { defineConfig } from "vite";
import { viteSingleFile } from "vite-plugin-singlefile";

// Verificador público: una sola página HTML autocontenida, sin servidor.
// Se genera en public/ para que la aplicación la sirva en /verificador.html,
// y se puede alojar tal cual en GitHub Pages o abrir desde el disco.
export default defineConfig({
  root: "verificador",
  base: "./",
  plugins: [viteSingleFile()],
  build: { outDir: "../public", emptyOutDir: false, rollupOptions: { input: "verificador/verificador.html" } },
});
