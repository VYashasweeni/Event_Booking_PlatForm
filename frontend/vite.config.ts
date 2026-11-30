import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"
import tailwindcss from "@tailwindcss/postcss"
import path from "path"

export default defineConfig({
  plugins: [react()],
  base: "/",
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000",
      "/ready": "http://127.0.0.1:8000",
    },
  },
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
      "@/lib": path.resolve(import.meta.dirname, "./src/lib"),
      "@/features": path.resolve(import.meta.dirname, "./src/features"),
      "@/components": path.resolve(import.meta.dirname, "./src/components"),
      "@/schemas": path.resolve(import.meta.dirname, "./src/schemas"),
      "@/types": path.resolve(import.meta.dirname, "./src/types"),
      "@/hooks": path.resolve(import.meta.dirname, "./src/hooks"),
    },
  },
  css: {
    postcss: {
      plugins: [tailwindcss()],
    },
  },
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: "react-vendor", test: /node_modules[\\/]react(?:-dom)?[\\/]/, priority: 20 },
            { name: "router-query", test: /node_modules[\\/](?:react-router|@tanstack)[\\/]/, priority: 15 },
            { name: "motion-icons", test: /node_modules[\\/](?:framer-motion|lucide-react)[\\/]/, priority: 10 },
            { name: "form-vendor", test: /node_modules[\\/](?:react-hook-form|zod|@hookform)[\\/]/, priority: 10 },
            { name: "vendor", test: /node_modules[\\/]/, priority: 1 },
          ],
        },
      },
    },
  },
})
