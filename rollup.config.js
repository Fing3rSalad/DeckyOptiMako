import deckyPlugin from "@decky/rollup";

const config = deckyPlugin();
// Keep the last working bundle until its replacement has been validated.
config.plugins = config.plugins.filter(plugin => plugin.name !== "delete");
config.output.sourcemap = false;
export default config;
