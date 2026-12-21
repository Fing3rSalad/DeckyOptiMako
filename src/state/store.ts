// Quick Tab and Decky render separate copies of Content in the same Steam context.
export function store<T>(initial: T) {
  let value = initial;
  const listeners = new Set<() => void>();
  return {
    read: () => value,
    write(next: T) {
      if (Object.is(value, next)) return;
      value = next;
      listeners.forEach((fn) => fn());
    },
    subscribe(fn: () => void) {
      listeners.add(fn);
      return () => {
        listeners.delete(fn);
      };
    },
    used: () => listeners.size > 0,
  };
}

// Start a single subscription on first use and detach it after the last view closes.
export function sharedSource<T>(initial: T, start: (publish: (value: T) => void) => () => void) {
  const current = store(initial);
  let stop: (() => void) | undefined;
  return {
    read: current.read,
    subscribe(listener: () => void) {
      const first = !current.used();
      const detach = current.subscribe(listener);
      if (first) stop = start(current.write);
      return () => {
        detach();
        if (!current.used()) {
          stop?.();
          stop = undefined;
          current.write(initial);
        }
      };
    },
  };
}

export function requestCache<T>(load: (id: string) => Promise<T>) {
  const entries = new Map<string, Promise<T>>();
  return {
    clear: () => entries.clear(),
    get(id: string) {
      let result = entries.get(id);
      if (!result) {
        result = load(id);
        entries.set(id, result);
        result.catch(() => {
          if (entries.get(id) === result) entries.delete(id);
        });
      }
      return result;
    },
  };
}
