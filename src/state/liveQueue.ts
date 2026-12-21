import { timing, connectionError, type LiveProfile } from "../model.ts";
import type { liveMako as writeMako } from "../backend";
// Queue only the latest draft while MAKO rebuilds its resources.
export function liveQueue(
  liveMako: typeof writeMako,
  saved: LiveProfile,
  running: boolean,
  report: (text: string, restore?: LiveProfile) => void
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
      const result = await liveMako(next.id, next.factor, next.mode, next.settings, running);
      if (!result.error) saved = next;
      if (!pending) report(result.error || result.message || "", result.error ? saved : undefined);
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
