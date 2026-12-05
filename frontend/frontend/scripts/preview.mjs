// Local UI review still uses real sessions, in a separate preview database.
import { spawn } from "node:child_process";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
const require = createRequire(import.meta.url);
const args = process.argv.slice(2);
if (args.length && !(args.length === 2 && args[0] === "--port" && /^\d+$/.test(args[1]) && Number(args[1]) > 0 && Number(args[1]) <= 65535)) {
  console.error("Usage: npm run preview -- --port 3000");
  process.exit(1);
}
const child = spawn(process.execPath, [require.resolve("next/dist/bin/next"), "dev", "--webpack", "--hostname", "127.0.0.1", ...args], {
  cwd: fileURLToPath(new URL("..", import.meta.url)),
  env: { ...process.env, NODE_ENV: "development", ADEY_UI_PREVIEW: "true" },
  stdio: "inherit",
});
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => child.kill(signal));
child.on("error", () => { console.error("Could not start the local preview server."); process.exitCode = 1; });
child.on("exit", (code) => { process.exitCode = code ?? 0; });
