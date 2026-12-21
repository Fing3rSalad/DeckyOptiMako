import defaults from "../py_modules/multifg/defaults.json" with { type: "json" };
export type Part = "opti" | "mako" | "ref";
export type Game = { refMode?: string; id: string; name: string; native: boolean; shortcut: boolean };
export type Tuning = { cap: number; adaptive: boolean; target: number; reserve: number };
export type Profile = {
  replaced?: Record<string, string>;
  expected?: string;
  note: string;
  loaded?: string[];
  issues?: string[];
  repair: boolean;
  refVersion: string;
  unconfirmed: boolean;
  refMode: string;
  hook: string;
  settings: Tuning;
  opti: boolean;
  mako: boolean;
  hdr: boolean;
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
  id: string;
  name: string;
  token: string;
  active: boolean;
  original: string;
  written: string;
};
export const parts = { opti: "OptiScaler", mako: "MAKO", ref: "REFramework" };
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
    (draft.mako && saved.hdr !== draft.hdr) ||
    (draft.opti && (saved.hook !== draft.hook || !!(version && saved.version && saved.version !== version)))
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
  installed?: Status["installed"]
) {
  return (
    !running &&
    !!profile &&
    baseline?.id === profile.id &&
    (baseline.repair ||
      needsApply(baseline, profile, installed?.opti) ||
      (profile.opti &&
        (baseline.refMode !== refMode ||
          !!(refMode && installed?.ref && baseline.refVersion !== installed.ref))))
  );
}
export function visibleParts(native: boolean, refMode: string, id?: string, installedRef?: string) {
  return (Object.keys(parts) as Part[]).filter(
    (k) => k === "mako" || (!native && (k === "opti" || refMode || (!id && installedRef)))
  );
}
export function sections(
  profile: Profile | undefined,
  running: boolean,
  native: boolean,
  config: boolean,
  advanced: boolean
) {
  const showMako = !running || (profile?.mako && profile.loaded?.includes("MAKO"));
  const showOptiSection = !!profile && !running && !native;
  const endsWithFold = showOptiSection
    ? !!profile?.opti && !config
    : !!(showMako && profile?.mako && !advanced);

  return { showMako, showOptiSection, endsWithFold };
}
