import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

export default defineConfig({
  plugins: [react(), tailwindcss()],
  cacheDir: process.env.OCIMA_VITE_CACHE || path.resolve(import.meta.dirname, "../build/vite"),
  build: { outDir: path.resolve(import.meta.dirname, "../dist/frontend"), emptyOutDir: true },
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "./src") } },
  server: {
    proxy: {
      "/api": { target: `http://127.0.0.1:${process.env.OCIMA_BACKEND_PORT || "5000"}`, ws: true },
    },
  },
})
