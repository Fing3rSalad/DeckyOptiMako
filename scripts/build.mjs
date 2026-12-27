import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { rollup } from "rollup";
import config from "../rollup.config.js";

const bundle = await rollup(config);
let output;
try {
  ({ output } = await bundle.generate(config.output));
} finally {
  await bundle.close();
}
if (output.length !== 1 || output[0].type !== "chunk" || output[0].fileName !== "index.js")
  throw new Error("Sortie Rollup inattendue. Vérifie la liste des fichiers du ZIP.");
const code = output[0].code;
if (process.argv.includes("--package")) {
  const result = spawnSync(process.platform === "win32" ? "py" : "python3", ["build.py", "--stdin"], {
    input: code, stdio: ["pipe", "inherit", "inherit"],
  });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exitCode = 1;
} else {
  mkdirSync("dist", { recursive: true });
  const stage = mkdtempSync("dist/.build-");
  try {
    writeFileSync(stage + "/index.js", code);
    renameSync(stage + "/index.js", "dist/index.js");
  } finally {
    rmSync(stage, { recursive: true, force: true });
  }
}
