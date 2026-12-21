import { Router } from "@decky/ui";
import { steamTitle } from "./steamTitle";
import { timing } from "./model";
import { sharedSource } from "./state/store";
const LIBRARY_APP = /^\/library\/app\/(\d+)\/?$/;

export type GameSource = "running" | "library" | "picked";

export type SelectedGame = { appid: string; name?: string; source: GameSource } | null;

// The game page open in Steam's library, read from the main window's router history.
function steamHistory() {
  const router = Router as unknown as {
    WindowStore?: {
      GamepadUIMainWindowInstance?: {
        m_history?: { location?: { pathname?: string }; listen?(fn: () => void): () => void };
      };
    };
  };
  return router.WindowStore?.GamepadUIMainWindowInstance?.m_history;
}

function libraryAppId(): string | null {
  const path = steamHistory()?.location?.pathname ?? "";
  const match = LIBRARY_APP.exec(path);
  return match ? match[1] : null;
}

// Isolate Steam's private history fallback; a missing router must not break manual selection.
export const detectedGame = sharedSource<SelectedGame>(null, (publish) => {
  const history = steamHistory();
  let prev: SelectedGame = null;
  const check = () => {
    const running = Router.MainRunningApp;
    const appid = running ? null : libraryAppId();
    const next: SelectedGame = running
      ? { appid: String(Number(running.appid) >>> 0), name: running.display_name, source: "running" }
      : appid
        ? { appid, name: steamTitle(appid), source: "library" }
        : null;
    if (prev?.appid === next?.appid && prev?.source === next?.source && prev?.name === next?.name) return;
    prev = next;
    publish(next);
  };
  check();
  const stop = history?.listen?.(check);
  let timer: ReturnType<typeof setTimeout> | undefined;
  const sub = SteamClient.GameSessions?.RegisterForAppLifetimeNotifications?.(() => {
    clearTimeout(timer);
    timer = setTimeout(check, timing.lifetime);
  });
  return () => {
    clearTimeout(timer);
    stop?.();
    sub?.unregister();
  };
});
