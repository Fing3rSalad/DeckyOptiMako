import defaults from "../py_modules/multifg/defaults.json" with { type: "json" };
export type Channel = "stable" | "nightly";
export const optiKey = (channel?: Channel) => (channel === "nightly" ? "nightly" : "opti");
export type Part = "opti" | "nightly" | "mako" | "ref" | "patcher";
export type Game = {
  unavailable?: boolean;
  removalOnly?: boolean;
  patcher?: boolean;
  refMode?: string;
  id: string;
  name: string;
  native: boolean;
  shortcut: boolean;
};
// An empty result for a closed game means no installation and no saved Steam profile.
// A running app can still provide live diagnostics even if its manifest is unavailable.
export function panelGame(app: string, record: Game | undefined, running: boolean, shortcut: boolean): Game {
  return (
    record ?? {
      id: app,
      name: "Jeu Steam " + app,
      native: shortcut,
      shortcut,
      unavailable: !running,
    }
  );
}

export type Tuning = { cap: number; adaptive: boolean; target: number; reserve: number };
export type ExternalKind = "opti" | "mako";
export type Profile = {
  external?: Partial<Record<ExternalKind, boolean>>;
  replaced?: Record<string, string>;
  expected?: string;
  note: string;
  loaded?: string[];
  issues?: string[];
  repair: boolean;
  patcherVersion?: string;
  refVersion: string;
  unconfirmed: boolean;
  refMode: string;
  channel: Channel;
  hook: string;
  settings: Tuning;
  opti: boolean;
  mako: boolean;
  hdr: boolean;
  zink: boolean;
  factor: number;
  mode: string;
  version: string;
};
export const labels = {
  install: "Installer",
  checking: "Vérification…",
  unknown: "Version indisponible",
  current: "À jour",
  update: "Mettre à jour",
};
export type Status = {
  previous: Partial<Record<Part, string>>;
  expires: number;
  actions: Record<Part, keyof typeof labels>;
  checking: boolean;
  alerts: Partial<Record<Part, string>>;
  busy: boolean;
  message: string;
  installed: Record<Part, string>;
  latest: Partial<Record<Part, string>>;
};
export type Orphan = {
  shortcutCleanup?: boolean;
  id: string;
  name: string;
  removalOnly?: boolean;
  token: string;
  active: boolean;
  original: string;
  written: string;
};
export function displayVersion(version?: string) {
  return version?.replace(/^nightly-(\d{4})(\d{2})(\d{2})-[a-f0-9]{8}$/, "$3/$2/$1");
}

export const parts = {
  opti: "OptiScaler Stable",
  nightly: "OptiScaler Nightly",
  mako: "MAKO",
  ref: "REFramework",
  patcher: "OptiPatcher",
};
export const { modes, hooks, riseHook, fps, reserveStep } = defaults;

const labelsFor = (labels: string[]) => labels.map((label, notchIndex) => ({ label, notchIndex }));
export const factors = labelsFor(["1X", "2X", "3X", "4X"]);
export const reserves = labelsFor(
  Array.from({ length: defaults.reserveLevels }, (_, i) => (i ? i * reserveStep + "%" : "Off"))
);

export type LiveProfile = Profile & { id: string };
export function needsApply(saved: Profile, draft: Profile, version?: string) {
  return (
    saved.unconfirmed ||
    saved.mako !== draft.mako ||
    saved.opti !== draft.opti ||
    (draft.mako && (saved.hdr !== draft.hdr || saved.zink !== draft.zink)) ||
    (draft.opti &&
      (saved.channel !== draft.channel ||
        saved.hook !== draft.hook ||
        !!(version && saved.version && saved.version !== version)))
  );
}

export const modeOptions = Object.entries(modes).map(([data, label]) => ({ data, label }));

export const timing = {
  success: 4000,
  preflight: 250,
  live: 300,
  dialog: 600,
  focus: 180,
  steamConfirm: 300,
  retries: 5,
  orphanConfirm: 450,
  lifetime: 350,
};
export const connectionError = "Connexion à Decky impossible. Rouvre le panneau.";
export function profileChanged(
  running: boolean,
  baseline: LiveProfile | undefined,
  profile: LiveProfile | undefined,
  refMode: string,
  installed?: Status["installed"],
  patcher = false
) {
  return (
    !running &&
    !!profile &&
    baseline?.id === profile.id &&
    (baseline.repair ||
      needsApply(baseline, profile, installed?.[optiKey(profile.channel)]) ||
      (profile.opti &&
        (baseline.refMode !== refMode ||
          !!baseline.patcherVersion !== patcher ||
          !!(patcher && installed?.patcher && installed.patcher !== baseline.patcherVersion) ||
          !!(refMode && installed?.ref && baseline.refVersion !== installed.ref))))
  );
}
export function visibleParts(
  native: boolean,
  refMode: string,
  id?: string,
  installedRef?: string,
  patcher = false,
  installedPatcher?: string,
  channel?: Channel,
  installedNightly?: string
) {
  return (Object.keys(parts) as Part[]).filter((k) => {
    if (k === "mako") return true;
    if (native) return false;
    if (k === "opti" || k === "nightly")
      return id ? k === optiKey(channel) : k === "opti" || !!installedNightly;
    if (k === "ref") return !!refMode || (!id && !!installedRef);
    if (k === "patcher") return patcher || (!id && !!installedPatcher);
    return true;
  });
}
export const pages = ["Framegen", "Upscaling", "Composants"] as const;
export type Page = (typeof pages)[number];

export function adjacentPage(page: Page, direction: -1 | 1): Page {
  return pages[(pages.indexOf(page) + direction + pages.length) % pages.length];
}

export function sections(profile: Profile | undefined, running: boolean, native: boolean) {
  const showMako = !running || (profile?.mako && profile.loaded?.includes("MAKO"));
  const showOptiSection = !!profile && !running && !native;
  return { showMako, showOptiSection };
}
