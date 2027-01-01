import { t } from "./i18n.ts";
import { callable, toaster } from "@decky/api";
type WikiEntry = {
  name: string;
  status: "yes" | "partial" | "no";
  section: "main" | "mod" | "luma" | "unity";
  inputs: string;
  notes: string;
  patcher: boolean;
};
export type WikiResult = { error: true } | { rows: WikiEntry[]; stale: boolean };
export const optiCompatibility = callable<[string], WikiResult>("opti_compatibility");
type PluginRelease =
  | { status: "current"; version: string }
  | { status: "available"; version: string; path: string; token: string; notes: string }
  | { status: "saved" | "conflict"; version: string; path: string; notes: string }
  | { status: "error"; message: string };
export const pluginRelease = callable<[string], PluginRelease>("plugin_release");
import { parts, type Part, type Orphan, type Status, type Profile, type Game, type Tuning } from "./model";
type BackupReport = { error: "changed" | "busy" | "failed" } |
  { token: string; bytes: number; count: number; apps: string[] };
export const backupCleanup = callable<[string], BackupReport>("cleanup_backups");
export const recoverMakoUpdate = callable<[string], string>("recover_mako");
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
          (names.length === 1 ? t("Mise à jour disponible pour ") : t("Mises à jour disponibles pour ")) +
          names.join(t(" et ")),
      });
  }
  return state;
}
export const update = callable<[string], boolean>("update");
export const cleanupShortcut = callable<[string, string], string>("cleanup_shortcut");
export const externalCleanup = callable<
  [string, string, string, string, string, string],
  { token?: string; launch?: string; files?: string[]; error?: string; operation?: string; phase?: string; current?: string; detail?: string }
>("external_cleanup");
export const cleanupStep = (id: string, operation: string, step: "commit" | "resolve" | "ack" | "discard") =>
  externalCleanup(id, "", "", "", step, operation);
export const game = callable<[string, boolean, string | null], Profile | { error: string }>("game");
export const syncPartition = callable<[string, number], "skip" | "retry" | "ok" | "written" | "failed">("sync_partition");
export const preflight = callable<[string, string, boolean, boolean, string], string>("preflight");
export const liveMako = callable<
  [string, number, string, Tuning, boolean, number | null],
  { error?: string; message?: string; refresh?: number; retry?: boolean } & Pick<Profile, "outputLimit" | "appliedReal" | "appliedMultiplier" | "spatial">
>("live_mako");
export const confirmLaunch = callable<[string, string], boolean>("confirm_launch");
export const liveScale = callable<[string, number], { error?: string; confirmed?: boolean }>("live_scale");
export const erssPatreon = callable<[string], boolean>("erss_patreon");
export const erssArchives = callable<[string], string[]>("erss_archives");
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
    number | null,
    string | null,
    boolean | null,
  ],
  { launch?: string; error?: string }
>("configure");
