/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  // The map (MapLibre) and live room (LiveKit) chunks are lazy SDKs; scripts/check-bundle.mjs enforces the real budgets.
  build: { chunkSizeWarningLimit: 1100 },
  plugins: [react()],
  server: { port: 5173, strictPort: true },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    testTimeout: 15_000, // flow tests click through several screens
    css: { modules: { classNameStrategy: "non-scoped" } },
  },
});
