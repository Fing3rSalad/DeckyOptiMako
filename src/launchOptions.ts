import { timing } from "./model.ts";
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
  confirmLaunch?: (id: string, line: string) => Promise<boolean>
) {
  if (current !== launch) {
    const latest = await readLaunchOptions(Number(id));
    if (latest !== current && latest !== launch)
      return "Les options Steam ont changé. Vérifie-les avant de réappliquer le profil.";
    if (latest !== launch && !writeLaunchOptions(Number(id), launch))
      return "Écriture Steam impossible. Réessaie avant de lancer le jeu.";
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
    return "Steam n’a pas confirmé les options. Vérifie les propriétés du jeu avant de le lancer.";
  return "";
}

export async function cleanExternalLaunch(
  id: string,
  current: string,
  launch: string,
  commit: () => Promise<string>
) {
  if ((await readLaunchOptions(Number(id))) !== current) return "Options Steam modifiées. Réessaie.";
  if (current === launch) return commit();
  const failure = await finishLaunch(id, current, launch);
  if (failure) return failure;
  const problem = await commit();
  if (problem && (await readLaunchOptions(Number(id))) === launch) {
    const rollback = await finishLaunch(id, launch, current);
    if (rollback) return rollback;
  }
  return problem;
}
