import { callable, toaster } from "@decky/api";
type PluginRelease =
  | { status: "current"; version: string }
  | { status: "available"; version: string; path: string; token: string }
  | { status: "saved"; version: string; path: string }
  | { status: "error"; message: string };
export const pluginRelease = callable<[string], PluginRelease>("plugin_release");
import { parts, type Part, type Orphan, type Status, type Profile, type Game, type Tuning } from "./model";
export const previousVersion = callable<[Part, string], string>("previous_version");
export const integrations = callable<[], { id: string; name: string; token: string }[]>("integrations");
export const disableProfile = callable<[string, string, string], { launch?: string; error?: string }>(
  "disable_profile"
);
export const orphanProfiles = callable<[], Orphan[]>("orphan_profiles");
export const forgetProfile = callable<[string, string], string>("forget_profile");
export const library = callable<[string], Game[]>("library");
const readStatus = callable<[boolean], Status>("status");
export const checkComponent = callable<[Part], boolean>("check_component");
const claimUpdates = callable<[], Status["alerts"]>("claim_updates");

export async function status(wait = false) {
  const state = await readStatus(wait);
  if (Object.keys(state.alerts ?? {}).length) {
    const alerts = await claimUpdates();
    const names = (Object.keys(alerts) as Part[]).map((k) => parts[k] + " " + alerts[k]);
    if (names.length)
      toaster.toast({
        title: "OptiMako",
        body:
          (names.length === 1 ? "Mise à jour disponible pour " : "Mises à jour disponibles pour ") +
          names.join(" et "),
      });
  }
  return state;
}
export const update = callable<[string], boolean>("update");
export const cleanupShortcut = callable<[string, string], string>("cleanup_shortcut");
export const externalCleanup = callable<
  [string, string, string, string],
  { token?: string; launch?: string; files?: string[]; error?: string }
>("external_cleanup");
export const game = callable<[string, boolean, string | null], Profile | { error: string }>("game");
export const preflight = callable<[string, string, boolean, boolean, string], string>("preflight");
export const liveMako = callable<
  [string, number, string, Tuning, boolean],
  { error?: string; message?: string }
>("live_mako");
export const confirmLaunch = callable<[string, string], boolean>("confirm_launch");
export const configure = callable<
  [
    string,
    string,
    boolean,
    boolean,
    number,
    string,
    boolean,
    Tuning,
    string,
    boolean,
    Record<string, string> | null,
    Profile["channel"],
    boolean,
  ],
  { launch?: string; error?: string }
>("configure");
