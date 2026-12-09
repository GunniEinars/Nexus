import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  server: { port: 1420, strictPort: true, host: "127.0.0.1" },
  build: { target: "es2022", outDir: "dist", sourcemap: false },
  // D138: a Low worker's node_modules is a read-only link, so Vite/Vitest caches go to its own folder when given.
  cacheDir: (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env
    .NEXUS_VITE_CACHE_DIR || "node_modules/.vite",
  // css: true so `?raw` CSS imports carry their real text in tests (V01 and the contrast check read them).
  // D144: sized for the owner's 14-core host and run serially with pytest (host heavy lane): at most 6 forks, so
  // 85 jsdom files cannot starve each other or a parallel job; per-test and hook budgets have headroom under load.
  test: {
    environment: "jsdom", include: ["src/**/*.test.ts", "src/**/*.test.tsx"], css: true,
    setupFiles: ["src/test/setup.ts"], pool: "forks", maxWorkers: 6, testTimeout: 15000, hookTimeout: 30000,
  },
});
