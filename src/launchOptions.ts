import { t } from "./i18n.ts";
import { timing } from "./model.ts";
import type { cleanupStep } from "./backend";
import type { Profile } from "./model.ts";
// Reading and changing a Steam game's launch options. Adapted from HelixSR Manager (Unlicense, PeroTuncay).

// Non-Steam games added to Steam have app ids with the top bit set; their launch options are the shortcut's
export const isShortcut = (appId: number) => appId >= 0x80000000;

type Details = { strLaunchOptions?: string; strShortcutLaunchOptions?: string };

export function readLaunchOptions(appId: number): Promise<string | null> {
  return new Promise((resolve) => {
    let done = false;
    let reg: { unregister(): void } | null = null;
    const timer = setTimeout(() => finish(null), 3000);
    const finish = (value: string | null) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      // Registration may complete after a synchronous callback or during Steam shutdown.
      setTimeout(() => {
        try {
          reg?.unregister();
        } catch {
          // Steam has already disposed of the subscription.
        }
      }, 0);
      resolve(value);
    };
    try {
      reg = SteamClient.Apps.RegisterForAppDetails(appId, (d: Details | null) => {
        const value = isShortcut(appId)
          ? (d?.strShortcutLaunchOptions ?? d?.strLaunchOptions)
          : d?.strLaunchOptions;
        finish(typeof value === "string" ? value : null);
      });
    } catch {
      finish(null);
    }
  });
}

export function writeLaunchOptions(appId: number, value: string): boolean {
  try {
    const apps = SteamClient.Apps as typeof SteamClient.Apps & {
      SetShortcutLaunchOptions?: (appId: number, options: string) => void;
    };
    if (isShortcut(appId) && apps.SetShortcutLaunchOptions) apps.SetShortcutLaunchOptions(appId, value);
    else apps.SetAppLaunchOptions(appId, value);
    return true;
  } catch {
    return false;
  }
}

export async function finishLaunch(
  id: string,
  current: string,
  launch: string,
  confirmLaunch?: (id: string, line: string) => Promise<boolean>,
  running?: () => boolean
) {
  if (current !== launch) {
    const latest = await readLaunchOptions(Number(id));
    if (latest !== launch && running?.())
      return t("Jeu lancé. Options Steam inchangées. Ferme le jeu puis rouvre le profil pour terminer.");
    if (latest !== current && latest !== launch)
      return t("Les options Steam ont changé. Vérifie-les avant de réappliquer le profil.");
    if (latest !== launch && !writeLaunchOptions(Number(id), launch))
      return t("Écriture Steam impossible. Réessaie avant de lancer le jeu.");
  }
  let confirmed = false;
  for (let attempt = 0; attempt < timing.retries; attempt++) {
    await new Promise((resolve) => setTimeout(resolve, timing.steamConfirm));
    if ((await readLaunchOptions(Number(id))) === launch) {
      confirmed = true;
      break;
    }
  }
  if (!confirmed || (confirmLaunch && !(await confirmLaunch(id, launch))))
    return t("Steam n’a pas confirmé les options. Vérifie les propriétés du jeu avant de le lancer.");
  return "";
}

export async function finishProfile(
  id: string, current: string, launch: string,
  confirm: (id: string, line: string) => Promise<boolean>,
  refresh: () => Promise<Profile | { error: string }>,
  running?: () => boolean
) {
  let problem: string;
  try {
    problem = await finishLaunch(id, current, launch, confirm, running);
  } catch {
    problem = t("Profil enregistré. Confirmation Steam interrompue. Rouvre le panneau avant de lancer le jeu.");
  }
  try {
    if (running?.()) return { problem: problem || t("Profil enregistré. Vérifie-le après la fermeture du jeu.") };
    const updated = await refresh();
    if (!("error" in updated)) return { saved: { ...updated, id, unconfirmed: !!problem }, problem };
  } catch {
    // Steam is already finalized. A failed diagnostic must never trigger a second write.
  }
  return { problem: problem || t("Profil appliqué et options Steam confirmées. Rouvre le panneau pour actualiser le diagnostic.") };
}

const interrupted = "Nettoyage en attente. Rouvre le panneau, jeu fermé, avant de relancer le jeu.";

export async function recoverExternalLaunch(
  id: string, operation: string, step: typeof cleanupStep, running: () => boolean, reason = ""
) {
  try {
    if (running()) return t(interrupted);
    const { phase, current, launch, error, detail } = await step(id, operation, "resolve");
    if (error) return t(interrupted);
    const line = await readLaunchOptions(Number(id));
    if (line === null || running()) return t(interrupted);
    let message = "";
    if (phase === "conflict") {
      message = (detail || reason || t("Dossier ou profil modifié.")) + t(" Vérifie les fichiers et les options Steam avant de lancer le jeu.");
    } else if (current === undefined || launch === undefined) return t(interrupted);
    else if (phase === "cancelled") {
      message = t("Nettoyage annulé. Options Steam d’origine conservées.");
      if (line === launch && current !== launch) {
        const failure = await finishLaunch(id, launch, current, undefined, running);
        if (failure) return failure;
      } else if (line !== current) message = t("Nettoyage annulé. Modification manuelle Steam conservée.");
      if (reason) message = reason + " " + message;
    } else if (phase === "done") {
      if (line !== launch) message = t("Nettoyage effectué. Options Steam modifiées entre-temps et conservées.");
    } else return t(interrupted);
    if ((await step(id, operation, "ack")).error) return t(interrupted);
    return message;
  } catch {
    return t(interrupted);
  }
}

export async function cleanExternalLaunch(
  id: string, current: string, launch: string, operation: string, step: typeof cleanupStep, running: () => boolean
) {
  let problem = "";
  try {
    const latest = await readLaunchOptions(Number(id));
    if (latest !== current || running()) {
      // We haven't written anything. Even an edit identical to the preview belongs to the user.
      try {
        if ((await step(id, operation, "discard")).error) return t(interrupted);
      } catch {
        return t(interrupted);
      }
      return running() ? t("Jeu lancé. Nettoyage annulé.") : t("Options Steam modifiées ou indisponibles. Nettoyage annulé.");
    }
    if (current !== launch) problem = await finishLaunch(id, current, launch, undefined, running);
    if (!problem && !running() && (await readLaunchOptions(Number(id))) === launch && !running()) {
      problem = (await step(id, operation, "commit")).error || "";
    }
  } catch {
    // A lost reply can also mean the server already removed the files.
  }
  return recoverExternalLaunch(id, operation, step, running, problem);
}
