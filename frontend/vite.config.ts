/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { readFileSync } from "node:fs";

const API = process.env.DEEPRESEARCH_API || "http://127.0.0.1:8020";
// versão do app (rodapé da barra lateral): atualizar o package.json a cada mudança de código
const VERSION = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf-8")).version as string;

export default defineConfig({
  plugins: [react(), tailwindcss()],
  define: { __APP_VERSION__: JSON.stringify(VERSION) },
  build: {
    rollupOptions: {
      output: {
        // bibliotecas em pacotes próprios: mudam pouco, ficam no cache do navegador entre versões do app
        manualChunks(id) {
          if (!id.includes("node_modules")) return undefined;
          if (/[\\/](react|react-dom|scheduler)[\\/]/.test(id)) return "react";
          if (/[\\/](motion|framer-motion|motion-dom|motion-utils)[\\/]/.test(id)) return "motion";
          if (/[\\/](react-markdown|remark-|rehype-|micromark|mdast-|hast-|unified|unist-|vfile|property-information|decode-named-character-reference|character-entities)/.test(id)) return "markdown";
          if (/[\\/]lucide-react[\\/]/.test(id)) return "icons";
          return undefined;
        },
      },
    },
  },
  test: {
    include: ["src/**/*.test.{ts,tsx}"],
  },
  server: {
    port: 5190,
    strictPort: true,
    proxy: { "/api": { target: API, changeOrigin: true } },
  },
});
