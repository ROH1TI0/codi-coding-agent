import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// `vite build --mode demo` produces a static, backend-free demo in dist-demo/ (see DEMO.md).
export default defineConfig(({ mode }) => {
  const demo = mode === "demo";
  return {
    plugins: [react()],
    base: demo ? "./" : "/",
    publicDir: demo ? "demo-public" : false,
    define: demo ? { "import.meta.env.VITE_DEMO": JSON.stringify("1") } : {},
    build: { outDir: demo ? "dist-demo" : "dist" },
    server: {
      proxy: { "/api": "http://127.0.0.1:8001", "/health": "http://127.0.0.1:8001" },
    },
  };
});
