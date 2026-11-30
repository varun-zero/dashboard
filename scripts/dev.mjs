/**
 * Unified local dev launcher for yt-command-center.
 * Starts the FastAPI SQLite backend (port 8000, or 8001 if 8000 is occupied)
 * alongside the Next.js frontend on port 3000 with same-origin /api + /media proxying.
 */
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const FRONTEND_DIR = path.join(ROOT, "frontend");
const IS_WIN = process.platform === "win32";

function isPortFree(port, host = "0.0.0.0") {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.once("error", () => resolve(false));
    server.once("listening", () => {
      server.close(() => resolve(true));
    });
    server.listen(port, host);
  });
}

function buildPythonEnv() {
  const env = { ...process.env };
  const parts = [path.join(ROOT, "backend")];
  if (!IS_WIN && fs.existsSync("/tmp/ytcc_pylibs")) {
    parts.unshift("/tmp/ytcc_pylibs");
  }
  if (env.PYTHONPATH) parts.push(env.PYTHONPATH);
  env.PYTHONPATH = parts.join(path.delimiter);
  return env;
}

function findPython(env) {
  const candidates = IS_WIN ? ["python", "py"] : ["python3", "python"];
  for (const bin of candidates) {
    const check = spawnSync(bin, ["-c", "import uvicorn, fastapi, sqlalchemy"], {
      cwd: ROOT,
      env,
      stdio: "ignore",
    });
    if (check.status === 0) return bin;
  }
  return null;
}

async function main() {
  const pyEnv = buildPythonEnv();
  const pyBin = findPython(pyEnv);

  // Never shadow port 8000 when a wildcard listener (e.g. cloud control plane) already owns *:8000.
  const preferredPorts = process.env.BACKEND_PORT
    ? [Number(process.env.BACKEND_PORT), 8001, 8010]
    : IS_WIN
      ? [8000, 8001, 8010]
      : [8001, 8010];

  let backendPort = 8001;
  for (const candidate of preferredPorts) {
    if ((await isPortFree(candidate, "0.0.0.0")) && (await isPortFree(candidate, "127.0.0.1"))) {
      backendPort = candidate;
      break;
    }
  }

  const children = [];

  if (pyBin) {
    // Idempotently ensure schema/migrations exist (and seed starter channels only if empty)
    spawnSync(
      pyBin,
      [
        "-c",
        "from app.database import SessionLocal, run_migrations; from app.models import Channel; " +
          "run_migrations(); db = SessionLocal(); count = db.query(Channel).count(); db.close(); " +
          "exit(10 if count == 0 else 0)",
      ],
      { cwd: ROOT, env: pyEnv, stdio: "ignore" }
    ).status === 10 &&
      spawnSync(pyBin, [path.join(ROOT, "scripts", "seed_channels.py")], {
        cwd: ROOT,
        env: pyEnv,
        stdio: "inherit",
      });

    console.log(`[dev] Starting FastAPI backend on http://127.0.0.1:${backendPort}`);
    const backend = spawn(
      pyBin,
      [
        "-m",
        "uvicorn",
        "app.main:app",
        "--app-dir",
        "backend",
        "--host",
        "127.0.0.1",
        "--port",
        String(backendPort),
      ],
      { cwd: ROOT, env: pyEnv, stdio: "inherit" }
    );
    children.push(backend);
  } else {
    console.warn(
      "[dev] Python backend dependencies not found on PATH; starting Next.js frontend only."
    );
  }

  const backendInternalUrl =
    process.env.BACKEND_INTERNAL_URL || `http://127.0.0.1:${backendPort}`;
  const frontendPort = String(process.env.PORT || 3000);

  const nextBin = path.join(
    FRONTEND_DIR,
    "node_modules",
    ".bin",
    IS_WIN ? "next.cmd" : "next"
  );
  const cmd = fs.existsSync(nextBin) ? nextBin : IS_WIN ? "npx.cmd" : "npx";
  const args = fs.existsSync(nextBin)
    ? ["dev", "-H", "0.0.0.0", "-p", frontendPort]
    : ["next", "dev", "-H", "0.0.0.0", "-p", frontendPort];

  const frontendEnv = {
    ...process.env,
    NODE_ENV: "development",
    BACKEND_INTERNAL_URL: backendInternalUrl,
  };
  delete frontendEnv.TURBOPACK;

  console.log(
    `[dev] Starting Next.js frontend on http://0.0.0.0:${frontendPort} (proxy -> ${backendInternalUrl})`
  );
  const frontend = spawn(cmd, args, {
    cwd: FRONTEND_DIR,
    env: frontendEnv,
    stdio: "inherit",
    shell: IS_WIN,
  });
  children.push(frontend);

  const shutdown = (code = 0) => {
    for (const child of children) {
      if (child && !child.killed) {
        try {
          child.kill("SIGTERM");
        } catch {
          // ignore
        }
      }
    }
    process.exit(code);
  };

  process.on("SIGINT", () => shutdown(0));
  process.on("SIGTERM", () => shutdown(0));
  frontend.on("exit", (code) => shutdown(code ?? 0));
}

main().catch((err) => {
  console.error("[dev] Fatal startup error:", err);
  process.exit(1);
});
