import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { createLogger, defineConfig, type ProxyOptions } from "vite";

// Vite prints its own stack trace for EVERY request while the backend is down.
// Drop just that one known message; our proxy handler below prints a single
// friendly line instead. All other errors are still shown.
const logger = createLogger();
const logError = logger.error;
logger.error = (msg, options) => {
  if (msg.includes("http proxy error") && msg.includes("ECONNREFUSED")) return;
  logError(msg, options);
};

// The dev server forwards every /api request to FastAPI, so the frontend can
// call "/api/..." without worrying about CORS.
//   npm run dev       -> app on 5173, API on 8000 (normal use)
//   npm run dev:test  -> app on 5174, API on 8001 (a separate test copy)

let lastWarning = 0;

/** When the backend is down, show ONE friendly line (at most every 15 s) instead of
 *  a stack trace per request, and answer the page with a clear 503 message. */
function apiProxy(target: string): ProxyOptions {
  return {
    target,
    configure: (proxy) => {
      proxy.on("error", (_err, _req, res) => {
        if (Date.now() - lastWarning > 15_000) {
          lastWarning = Date.now();
          console.log(`[Amber] ! Backend not reachable at ${target} - start it with .\\start-backend.cmd`);
        }
        const out = res as import("node:http").ServerResponse;
        if (out && !out.headersSent && typeof out.writeHead === "function") {
          out.writeHead(503, { "Content-Type": "application/json" });
          out.end(JSON.stringify({ detail: "Amber's server is not running. Start it with start-backend.cmd." }));
        }
      });
    },
  };
}

export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss()],
  customLogger: logger,
  server: {
    port: mode === "test" ? 5174 : 5173,
    strictPort: true, // never silently move to another port - the URL stays the same
    proxy: {
      "/api": apiProxy(mode === "test" ? "http://127.0.0.1:8001" : "http://127.0.0.1:8000"),
    },
  },
}));
