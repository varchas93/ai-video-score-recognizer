import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const args = process.argv.slice(2);
const wasmDir = path.resolve(process.cwd(), "node_modules", "@next", "swc-wasm-nodejs");
const nextBin = path.resolve(process.cwd(), "node_modules", "next", "dist", "bin", "next");

const env = { ...process.env };
if (!env.NEXT_TEST_WASM_DIR && fs.existsSync(path.join(wasmDir, "wasm.js"))) {
  env.NEXT_TEST_WASM_DIR = wasmDir;
}

const result = spawnSync(process.execPath, [nextBin, ...args], {
  stdio: "inherit",
  env,
});

process.exit(result.status ?? 1);
