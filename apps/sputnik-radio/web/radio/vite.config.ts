import { existsSync, readFileSync } from "node:fs";
import { defineConfig, type Plugin } from "vitest/config";
import react from "@vitejs/plugin-react";

// The local preview (the dev container's `vite build --watch`) gets its own station name from
// settings.local.json. A one-shot production build emits no settings, so each transmitter
// shows the name mounted at /config/settings.json, or Moscow.
function localSettings(): Plugin {
  return {
    name: "local-settings",
    generateBundle() {
      if (!this.meta.watchMode || !existsSync("settings.local.json")) return;
      this.emitFile({
        type: "asset",
        fileName: "config/settings.json",
        source: readFileSync("settings.local.json", "utf8"),
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), localSettings()],
  test: { environment: "jsdom", setupFiles: ["test/setup.ts"] },
});
