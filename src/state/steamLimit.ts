type SteamSettings = {
  gamescope_disable_framelimit?: boolean;
  gamescope_enable_app_target_framerate?: boolean;
  gamescope_app_target_framerate?: number;
};

type Subscription = { unregister(): void };
type SettingsEvents = {
  RegisterForSettingsChanges?(callback: () => void): Subscription;
  RegisterForSettingsArrayChanges?(callback: () => void): Subscription;
};

// Steam publishes several settings notifications for one slider gesture.
// Read the store once after the burst, after Steam's own handlers have run.
export function watchSteamLimit(
  events: SettingsEvents | undefined,
  activeApp: () => string | undefined,
  apply: (app: string, limit: number) => Promise<"retry" | "ok" | "written" | "skip" | "failed">
) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  let lastApp = activeApp();
  let lastLimit = steamLimit();
  let stopped = false;
  let sending = false;
  let queued: string | undefined;
  // Only a busy response can extend an event. Never run a background watcher loop.
  const delays = [400, 1200, 3000];
  async function flush(app: string, attempt = 0) {
    if (stopped || app !== activeApp()) return;
    if (sending) {
      queued = app;
      return;
    }
    const limit = steamLimit();
    if (limit === null || (app === lastApp && limit === lastLimit)) return;
    sending = true;
    lastApp = undefined;
    try {
      const result = await apply(app, limit);
      if (stopped || app !== activeApp()) return;
      if (result === "ok" || result === "written" || result === "skip") {
        lastApp = app;
        lastLimit = limit;
      } else if (result === "retry" && !queued && timer === undefined && attempt < delays.length) {
        schedule(app, delays[attempt], attempt + 1);
      }
    } catch { /* Leave unacknowledged for the next Steam event. */ }
    finally {
      sending = false;
      const next = queued;
      queued = undefined;
      if (next) void flush(next);
    }
  }
  function schedule(app: string, delay: number, attempt: number) {
    timer = setTimeout(() => {
      timer = undefined;
      void flush(app, attempt);
    }, delay);
  }
  const changed = () => {
    clearTimeout(timer);
    timer = undefined;
    queued = undefined;
    const app = activeApp();
    if (!app) {
      lastApp = undefined;
      return;
    }
    schedule(app, 350, 0);
  };
  const subscriptions: Subscription[] = [];
  for (const method of ["RegisterForSettingsChanges", "RegisterForSettingsArrayChanges"] as const) {
    try {
      const sub = events?.[method]?.(changed);
      if (sub) subscriptions.push(sub);
    } catch { /* Older clients may only support one of the notifications. */ }
  }
  return () => {
    stopped = true;
    clearTimeout(timer);
    subscriptions.forEach(sub => sub.unregister?.());
  };
}

// Steam's unified frame slider. Unknown and explicitly disabled are distinct.
export function steamLimit(): number | null {
  try {
    const host = globalThis as { settingsStore?: { clientSettings?: SteamSettings } };
    const settings = host.settingsStore?.clientSettings;
    if (!settings) return null;
    if (settings.gamescope_disable_framelimit === true) return 0;
    const fps = settings.gamescope_app_target_framerate;
    if (settings.gamescope_enable_app_target_framerate !== true ||
        typeof fps !== "number" || !Number.isInteger(fps) || fps < 2 || fps > 240) return null;
    return fps;
  } catch {
    return null;
  }
}
