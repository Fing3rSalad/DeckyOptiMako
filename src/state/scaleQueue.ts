import { timing, connectionError } from "../model.ts";
import type { liveScale } from "../backend";

// Keep one in-flight request. Only the most recent slider position is sent next.
export function scaleQueue(id: string, write: typeof liveScale,
  report: (value: number, result: { error?: string; confirmed?: boolean }, done: boolean) => void) {
  let pending: number | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let sending = false;
  async function send() {
    timer = undefined;
    if (sending || pending === undefined) return;
    sending = true;
    const value = pending;
    pending = undefined;
    const result = await write(id, value).catch(() => ({ error: connectionError }));
    sending = false;
    report(value, result, pending === undefined);
    if (!timer && pending !== undefined) void send();
  }
  return (value: number) => {
    pending = value;
    clearTimeout(timer);
    timer = setTimeout(send, timing.live);
  };
}
