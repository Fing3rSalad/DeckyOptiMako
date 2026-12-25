import { readFileSync, writeFileSync } from "node:fs";
import { rollup } from "rollup";

const original = readFileSync("package.json", "utf8");
const { version } = JSON.parse(original);
const match = /^(\d+\.\d+)\.(\d+)$/.exec(version);
if (!match) throw new Error("Version de paquet invalide.");
const next = `${match[1]}.${Number(match[2]) + 1}`;

// Load the Decky config only after updating the version embedded in the panel.
writeFileSync("package.json", original.replace(`"${version}"`, `"${next}"`));
try {
  const { default: config } = await import("../rollup.config.js");
  const bundle = await rollup(config);
  try {
    await bundle.write(config.output);
  } finally {
    await bundle.close();
  }
} catch (error) {
  writeFileSync("package.json", original);
  throw error;
}
console.log(`OptiMako ${next}`);
