import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  server: { port: 1420, strictPort: true, host: "127.0.0.1" },
  build: { target: "es2022", outDir: "dist", sourcemap: false },
  // css: true so `?raw` CSS imports carry their real text in tests (V01 and the contrast check read them).
  // D144: sized for the owner's 14-core host and run serially with pytest (host heavy lane): at most 6 forks, so
  // 85 jsdom files cannot starve each other or a parallel job; per-test and hook budgets have headroom under load.
  test: {
    environment: "jsdom", include: ["src/**/*.test.ts", "src/**/*.test.tsx"], css: true,
    setupFiles: ["src/test/setup.ts"], pool: "forks", maxWorkers: 6, testTimeout: 15000, hookTimeout: 30000,
  },
});
