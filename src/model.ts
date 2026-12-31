import { language, t } from "./i18n.ts";
import defaults from "../py_modules/multifg/defaults.json" with { type: "json" };
import unityProfiles from "../py_modules/multifg/unity_bridge.json" with { type: "json" };

export function unityHint(game?: Game): string {
  if (!game || game.shortcut || game.native || game.removalOnly || game.unavailable) return "";
  const profiles: Record<string, { hint: string }> = unityProfiles;
  const hint = profiles[game.id]?.hint;
  return hint ? t(hint) : "";
}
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
      name: t("Jeu Steam ") + app,
      native: shortcut,
      shortcut,
      unavailable: !running,
    }
  );
}

export type Tuning = typeof defaults.tuning;
export type ExternalKind = "opti" | "mako";
export type Profile = {
  erssVersion?: string;
  erssImport?: string;
  wide?: boolean;
  urpScale?: number;
  urpLive?: boolean;
  cleanupOperation?: string;
  refreshEstimated?: boolean;
  outputLimit?: number | null;
  appliedReal?: number | null;
  appliedMultiplier?: number | null;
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
  recoverMako: string;
  repairRef?: string;
  lastSuccess?: Partial<Record<Part, { version: string; date: string }>>;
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
export function displayVersion(version = "") {
  return version
    .replace(/^(\d{4})-(\d{2})-(\d{2}) \d{2}:\d{2}:\d{2}$/, "$3/$2/$1")
    .replace(/^nightly-(\d{4})(\d{2})(\d{2})-[a-f0-9]{8}$/, "$3/$2/$1");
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
export type Choice = { data: string; label: string };
// Keep full option names in menus and compact values on buttons and ticks.
const shortLabels = new Map([
  ["partitioned", "Cible"],
  ["extreme", "Max"],
  ["off", "Off"],
  ["left-stick", "Stick G"],
  ["right-stick", "Stick D"],
  ["wasd", "WASD"],
  ["arrows", "←↑↓→"],
  ["performance", "Perf."],
  ["extra-performance", "Perf. max"],
]);
export function shortChoice(data: string) {
  return shortLabels.get(data);
}
export function choiceLabels(options: Choice[]) {
  return labelsFor(options.map(({ data, label }) => shortChoice(data) ?? label));
}

export function selectChoice(options: Choice[], current: string, index: number) {
  const next = Number.isInteger(index) ? options[index] : undefined;
  return next?.data === current ? undefined : next;
}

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
export function partitionHint({ min, max, value }: ReturnType<typeof partitionRange>, limited: boolean) {
  const output = max + 1;
  const ratio = (output / value).toFixed(2).replace(/\.?0+$/, "").replace(".", language() === "en" ? "." : ",");
  const label = t("{0} · {1} FPS ×{2}.", t(limited ? "Limite" : "Sortie visée"), output, ratio);
  if (output % value === 0) return label;
  const multiple = [2, 3, 4, 5]
    .filter(n => output % n === 0 && output / n >= min)
    .sort((a, b) => Math.abs(output / a - value) - Math.abs(output / b - value))[0];
  const suggestion = multiple ? t("Teste {0} FPS réels (×{1})", output / multiple, multiple) : "";
  const steam = limited ? t("désactive la limite Steam") : "";
  const advice = [suggestion, steam].filter(Boolean).join(t(" ou "));
  return advice ? t("{0} Latence ? {1}.", label, advice) : label;
}

export function partitionNeedsUpdate(profile: Pick<Profile, "settings" | "outputLimit" | "appliedReal" | "appliedMultiplier">) {
  const { settings, outputLimit, appliedReal, appliedMultiplier } = profile;
  const { max, value } = partitionRange(settings, outputLimit);
  const multiplier = Math.min(5, Math.max(2, Math.ceil((max + 1) / value)));
  return (appliedReal != null && appliedReal !== value) ||
    (appliedMultiplier != null && appliedMultiplier !== multiplier);
}
export const factors = labelsFor(["1X", "2X", "3X", "4X"]);
export const reserves = Array.from({ length: defaults.reserveLevels }, (_, i) => {
  const data = i * reserveStep;
  return { data, label: data ? data + "%" : "Off" };
});

export type LiveProfile = Profile & { id: string };
export function needsApply(saved: Profile, draft: Profile, version?: string) {
  return (
    saved.unconfirmed ||
    saved.mako !== draft.mako ||
    saved.opti !== draft.opti ||
    (draft.mako && (saved.hdr !== draft.hdr || saved.zink !== draft.zink)) ||
    (draft.opti &&
      (saved.channel !== draft.channel ||
        saved.urpScale !== draft.urpScale ||
        saved.wide !== draft.wide ||
        !!draft.erssImport ||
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
  const rows: [string, string][] = [["OptiScaler", t("Inser")]];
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
  if (saved.patcherVersion) rows.push(["OptiPatcher", displayVersion(saved.patcherVersion)]);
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
