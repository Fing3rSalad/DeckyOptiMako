import { sharedSource } from "./store.ts";

// Only publish a confirmed empty list. A failed or outdated read says nothing.
export function orphanStatus<T>(load: () => Promise<T[]>) {
  let publish: ((empty: boolean) => void) | undefined;
  let revision = 0;
  async function refresh() {
    const request = ++revision;
    try {
      const items = await load();
      if (request === revision) publish?.(items.length === 0);
      return items;
    } catch (error) {
      if (request === revision) publish?.(false);
      throw error;
    }
  }
  const empty = sharedSource(false, (send) => {
    publish = send;
    void refresh().catch(() => {});
    return () => {
      revision++;
      publish = undefined;
    };
  });
  return { ...empty, refresh };
}
