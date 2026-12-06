// Pre-start check for the frontend - run automatically by start-frontend.cmd.
// Exit 0 = start Vite, 1 = stop (the message says why).
import { existsSync } from "node:fs";
import net from "node:net";

const say = (icon, text) => console.log(`[Amber] ${icon} ${text}`);
const PORT = 5173;

// Vite listens on "localhost", which modern Node resolves to IPv6 (::1), not
// 127.0.0.1 - so check BOTH addresses. Only "address in use" means busy
// (a computer without IPv6 gives a different error, which we ignore).
const freeOn = (port, host) =>
  new Promise((resolve) => {
    const srv = net.createServer().once("error", (e) => resolve(e.code !== "EADDRINUSE"));
    srv.listen(port, host, () => srv.close(() => resolve(true)));
  });
const portFree = async (port) => (await freeOn(port, "127.0.0.1")) && (await freeOn(port, "::1"));

async function get(url) {
  try {
    const r = await fetch(url, { signal: AbortSignal.timeout(2000) });
    return { ok: r.ok, text: await r.text() };
  } catch {
    return null;
  }
}

const [major] = process.versions.node.split(".").map(Number);
if (major < 20) {
  say("x", `Node.js ${process.versions.node} is too old. Install Node.js 20 or newer from nodejs.org.`);
  process.exit(1);
}
if (!existsSync("node_modules/vite")) {
  say("x", "Frontend packages are missing. (start-frontend.cmd installs them automatically.)");
  process.exit(1);
}

if (!(await portFree(PORT))) {
  const page = await get(`http://localhost:${PORT}/`);
  if (page?.text.includes("<title>Amber Computer</title>")) {
    say("+", `Amber's frontend is ALREADY running - open http://localhost:${PORT}  (nothing to do).`);
  } else {
    say("x", `Port ${PORT} is used by another program. Stop it (Ctrl+C in its terminal) and try again.`);
  }
  process.exit(1);
}

const health = await get("http://127.0.0.1:8000/api/health");
if (health?.ok && health.text.includes("Amber Computer")) {
  say("+", "Backend is running on port 8000.");
} else {
  say("!", "Backend is NOT running yet. Start it in another terminal:  .\\start-backend.cmd");
  say(" ", "  (The website will connect by itself as soon as the backend is up.)");
}
