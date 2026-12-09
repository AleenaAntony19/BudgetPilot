import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { viteSingleFile } from "vite-plugin-singlefile";

// The build is one self-contained HTML file inside the Python package, so the
// server needs no asset routes and installing BudgetPilot needs no Node.
export default defineConfig({
  plugins: [react(), viteSingleFile()],
  build: { outDir: "../budgetpilot/dashboard/static", emptyOutDir: true },
  server: { proxy: { "/api": { target: "http://127.0.0.1:8765", changeOrigin: true } } },
});
