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

export type Tuning = typeof defaults.tuning;
export type ExternalKind = "opti" | "mako";
export type Profile = {
  outputLimit?: number | null;
  external?: Partial<Record<ExternalKind, boolean>>;
  replaced?: Record<string, string>;
  expected?: string;
  note: string;
  loaded?: string[];
  indicators?: Record<string, boolean>;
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
export const generationTypes = [
  { data: "fixed", label: "Fixe" },
  { data: "adaptive", label: "Adaptatif" },
  { data: "partitioned", label: "Partitionné" },
];
export const boostOptions = Object.entries(defaults.motionBoost).map(([data, label]) => ({ data, label }));
export const controlOptions = [
  { key: "camera", label: "Caméra", inputs: defaults.cameraInputs },
  { key: "movement", label: "Déplacement", inputs: defaults.movementInputs },
] as const;

export function canSmoothCadence({ adaptive, cap, realFps }: Tuning) {
  return realFps === 0 && (adaptive || cap === 0);
}

export function partitionRange({ refresh, realFps }: Tuning, limit?: number | null) {
  const output = limit && Number.isInteger(limit) && limit > 1 ? Math.min(refresh, limit) : refresh;
  const max = output - 1;
  const min = Math.min(max, Math.ceil(output / 5), realFps || output);
  const value = Math.max(min, Math.min(max, realFps || Math.round(output / 2)));
  return { min, max, value };
}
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

export function menuShortcuts(refMode?: string): [string, string][] {
  const rows: [string, string][] = [["OptiScaler", "Inser"]];
  if (refMode) rows.push(["REFramework", "F10"]);
  return rows;
}

export function appliedConfig(saved: Profile | undefined, running: boolean, page: Page): [string, string][] {
  if (!running || page !== "Upscaling" || !saved?.opti) return [];
  const channel = saved.channel === "nightly" ? "Nightly" : "Stable";
  const rows: [string, string][] = [
    ["OptiScaler", [channel, displayVersion(saved.version)].filter(Boolean).join(" · ")],
    ["Hook", saved.hook],
  ];
  if (saved.refVersion) rows.push(["REFramework", saved.refVersion]);
  if (saved.patcherVersion) rows.push(["OptiPatcher", saved.patcherVersion]);
  return rows;
}

export function runtimeStatus(profile: Profile | undefined, running: boolean, page: Page) {
  const indicators = running && page === "Upscaling" ? Object.entries(profile?.indicators ?? {}) : [];
  const framegen = running && page === "Framegen";
  const makoIssue = framegen ? profile?.issues?.find(issue => issue.startsWith("MAKO ")) : undefined;
  return { indicators, makoIssue };
}

export function adjacentPage(page: Page, direction: -1 | 1): Page {
  return pages[(pages.indexOf(page) + direction + pages.length) % pages.length];
}

export function sections(profile: Profile | undefined, running: boolean, native: boolean) {
  const showMako = !running || (profile?.mako && profile.loaded?.includes("MAKO"));
  const showOptiSection = !!profile && !running && !native;
  return { showMako, showOptiSection };
}
