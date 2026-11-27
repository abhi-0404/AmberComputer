import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The dev server forwards every /api request to FastAPI, so the frontend can
// call "/api/..." without worrying about CORS.
//   npm run dev       -> app on 5173, API on 8000 (normal use)
//   npm run dev:test  -> app on 5174, API on 8001 (a separate test copy)
export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss()],
  server: {
    port: mode === "test" ? 5174 : 5173,
    proxy: {
      "/api": mode === "test" ? "http://127.0.0.1:8001" : "http://127.0.0.1:8000",
    },
  },
}));
