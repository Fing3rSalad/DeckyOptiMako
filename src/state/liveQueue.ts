import { timing, connectionError, type LiveProfile } from "../model.ts";
import type { liveMako as writeMako } from "../backend";
import { steamLimit } from "./steamLimit.ts";
// Queue only the latest draft while MAKO rebuilds its resources.
export function liveQueue(
  liveMako: typeof writeMako,
  saved: LiveProfile,
  running: boolean,
  report: (text: string, restore?: LiveProfile, retry?: boolean) => void,
  display?: (limit: number | null, refresh?: number, real?: number | null, multiplier?: number | null) => void,
  spatialStatus?: (value: LiveProfile["spatial"]) => void
) {
  let pending: LiveProfile | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let sending = false;
  async function send() {
    timer = undefined;
    if (sending || !pending) return;
    const next = pending;
    pending = undefined;
    sending = true;
    try {
      const limit = running && !next.settings.scalerOnly && next.settings.realFps ? steamLimit() : null;
      const result = await liveMako(next.id, next.factor, next.mode, next.settings, running, limit);
      if (!result.error) {
        saved = next;
        if (result.spatial) spatialStatus?.(result.spatial);
        if (result.outputLimit !== undefined) {
          if (result.refresh) saved = { ...next, settings: { ...next.settings, refresh: result.refresh } };
          display?.(result.outputLimit, result.refresh, result.appliedReal, result.appliedMultiplier);
        }
      }
      if (!pending) {
        if (result.retry) report(result.error || "", saved, true);
        else report(result.error || result.message || "", result.error ? saved : undefined);
      }
    } catch {
      if (!pending) report(connectionError, saved);
    } finally {
      sending = false;
      if (pending && !timer) void send();
    }
  }
  return (value: LiveProfile) => {
    pending = value;
    clearTimeout(timer);
    timer = setTimeout(send, timing.live);
  };
}
