import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  server: { port: 1420, strictPort: true, host: "127.0.0.1" },
  build: { target: "es2022", outDir: "dist", sourcemap: false },
  // css: true so `?raw` CSS imports carry their real text in tests (V01 and the contrast check read them).
  test: { environment: "jsdom", include: ["src/**/*.test.ts", "src/**/*.test.tsx"], css: true },
});
