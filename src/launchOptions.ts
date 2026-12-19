// Reading and changing a Steam game's launch options. Adapted from HelixSR Manager (Unlicense, PeroTuncay).

// Non-Steam games added to Steam have app ids with the top bit set; their launch options are the shortcut's
export const isShortcut = (appId: number) => appId >= 0x80000000;

type Details = { strLaunchOptions?: string; strShortcutLaunchOptions?: string };

export function readLaunchOptions(appId: number): Promise<string | null> {
  return new Promise((resolve) => {
    let done = false;
    let reg: { unregister(): void } | null = null;
    const finish = (value: string | null) => {
      if (done) return;
      done = true;
      setTimeout(() => reg?.unregister(), 0); // the callback can fire before RegisterForAppDetails returns
      resolve(value);
    };
    try {
      reg = SteamClient.Apps.RegisterForAppDetails(appId, (d: Details) =>
        finish(
          (isShortcut(appId) ? (d?.strShortcutLaunchOptions ?? d?.strLaunchOptions) : d?.strLaunchOptions) ??
            "",
        ),
      );
    } catch {
      finish(null);
    }
    setTimeout(() => finish(null), 3000);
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
