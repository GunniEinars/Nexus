import { existsSync, renameSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

const root = fileURLToPath(new URL(".", import.meta.url));

/**
 * The gateway serves the app's entry as `<static>/index.html` (see `gateway._static`: an unknown path falls back to
 * `index.html`, and `/app/` itself requests the empty relative path, which also means `index.html`). The source entry
 * stays `mobile.html`, so rename the emitted document to the name the server contract requires.
 */
function gatewayIndexEntry(): Plugin {
  return {
    name: "nexus-mobile-gateway-entry",
    enforce: "post",
    // Mutating the Rollup/Rolldown bundle directly is unsupported by Vite 8's bundler, so rename the written entry.
    writeBundle(options) {
      const outDir = options.dir ? resolve(options.dir) : resolve(root, "dist-mobile");
      const source = resolve(outDir, "mobile.html");
      if (existsSync(source)) renameSync(source, resolve(outDir, "index.html"));
    },
  };
}

// Second, independent build (R2-C). `vite.config.ts` stays the desktop/vitest configuration and is not imported here.
export default defineConfig({
  root,
  base: "/app/",
  plugins: [react(), gatewayIndexEntry()],
  build: {
    target: "es2022",
    outDir: resolve(root, "dist-mobile"),
    emptyOutDir: true,
    sourcemap: false,
    rollupOptions: { input: resolve(root, "mobile.html") },
  },
});
