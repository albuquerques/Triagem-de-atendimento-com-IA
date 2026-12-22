import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vitest/config"

import { resolverPortas } from "./src/config/portas.ts"

function lerEnvDoBackend(): string {
  try {
    return readFileSync(resolve(import.meta.dirname, "../.env"), "utf8")
  } catch {
    // Sem .env local: valem as variáveis do ambiente e os padrões.
    return ""
  }
}

const portas = resolverPortas(process.env, lerEnvDoBackend())

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": resolve(import.meta.dirname, "./src"),
    },
  },
  server: {
    port: portas.frontend,
    strictPort: true,
    proxy: {
      "/api": {
        target: `http://127.0.0.1:${portas.api}`,
        changeOrigin: false,
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/testes/preparar.ts"],
    css: false,
    include: ["src/**/*.test.{ts,tsx}"],
  },
})
