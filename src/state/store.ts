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

// Decky and Quick Tab can report the same menu closing in different renders.
// Keep the session until both copies close. Ignore queued intersection events
// from a previous opening, even if the same DOM element is reused.
export function panelVisibility(onClose: () => void) {
  const viewed = store(false);
  let copies = 0;
  function watch(panel: HTMLElement) {
    copies++;
    let active = true;
    const Observer = panel.ownerDocument.defaultView?.IntersectionObserver;
    let observer: IntersectionObserver | undefined;
    if (!viewed.read() && Observer) {
      observer = new Observer((entries) => {
        if (!active || !entries.some((entry) => entry.isIntersecting)) return;
        observer?.disconnect();
        viewed.write(true);
      });
      observer.observe(panel);
    } else if (!Observer) {
      viewed.write(true);
    }
    return () => {
      if (!active) return;
      active = false;
      observer?.disconnect();
      if (--copies === 0 && viewed.read()) {
        viewed.write(false);
        onClose();
      }
    };
  }
  return { watch, read: viewed.read, subscribe: viewed.subscribe };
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
