import { useSyncExternalStore } from "react";
import { timing, type LiveProfile, type Profile, type Tuning } from "../model";
import { store } from "./store";
import { liveQueue } from "./liveQueue";
import { game, confirmLaunch, liveMako } from "../backend";
import { readLaunchOptions } from "../launchOptions";
type PanelState = {
  profile?: LiveProfile;
  baseline?: LiveProfile;
  saving: boolean;
  pending: boolean;
  msg: string;
};
function createPanel(key: string, id: string, running: boolean) {
  const state = store<PanelState>({ saving: false, pending: false, msg: "" });
  const patch = (changes: Partial<PanelState>) => state.write({ ...state.read(), ...changes });
  let enqueue: ReturnType<typeof liveQueue> | undefined;
  let successTimer: ReturnType<typeof setTimeout> | undefined;
  let loaded = false;
  function release() {
    // Allow a handoff between tabs and finish any queued writes before discarding the draft.
    setTimeout(() => {
      const { pending, saving } = state.read();
      if (!pending && !saving && !state.used() && panels.get(key)?.read === state.read) {
        clearTimeout(successTimer);
        panels.delete(key);
      }
    }, 0);
  }
  function reset(saved: LiveProfile) {
    enqueue = liveQueue(liveMako, saved, running, (msg, restore) => {
      const profile = state.read().profile;
      if (profile && restore)
        patch({
          profile: { ...profile, factor: restore.factor, mode: restore.mode, settings: restore.settings },
        });
      patch({ saving: false, msg });
      release();
    });
    patch({ profile: saved, baseline: saved });
  }
  return {
    read: state.read,
    subscribe(fn: () => void) {
      const detach = state.subscribe(fn);
      if (id && !loaded) {
        loaded = true;
        (running ? Promise.resolve(null) : readLaunchOptions(Number(id)))
          .then(async (line) => {
            const p = await game(id, running, running ? null : (line ?? ""));
            if ("error" in p) {
              loaded = false;
              patch({ msg: p.error });
              return;
            }
            if (p.unconfirmed) {
              const current = running ? await readLaunchOptions(Number(id)) : line;
              if (current !== null && (await confirmLaunch(id, current))) p.unconfirmed = false;
              else
                patch({
                  msg: "Options Steam non confirmées. Vérifie les propriétés puis réapplique le profil, jeu fermé.",
                });
            } else if (p.expected && !p.note && !running) {
              const current = line;
              if (current !== null && current !== p.expected) {
                p.note = "Options Steam modifiées. Vérifie-les avant de réappliquer le profil.";
                p.repair = true;
              }
            }
            reset({ ...p, id });
          })
          .catch(() => {
            loaded = false;
            patch({ msg: "Impossible de charger le profil." });
          });
      }
      return () => {
        detach();
        release();
      };
    },
    reset,
    say: (msg: string) => patch({ msg }),
    success(msg: string) {
      patch({ msg });
      clearTimeout(successTimer);
      successTimer = setTimeout(() => {
        if (state.read().msg === msg) patch({ msg: "" });
      }, timing.success);
    },
    wait: (pending: boolean) => {
      patch({ pending });
      if (!pending) release();
    },
    edit(changes: Partial<Profile>, settings: Partial<Tuning> = {}, auto = false) {
      const { profile, baseline, pending } = state.read();
      if (!profile || pending) return;
      const next = { ...profile, ...changes, settings: { ...profile.settings, ...settings } };
      if (auto && baseline?.mako && !baseline.unconfirmed && enqueue) {
        patch({ profile: next, msg: "", saving: true });
        enqueue(next);
      } else patch({ profile: next, msg: "" });
    },
  };
}
const panels = new Map<string, ReturnType<typeof createPanel>>();
export function usePanel(id: string, native: boolean, running: boolean) {
  const key = JSON.stringify([id, native, running]);
  let panel = panels.get(key);
  if (!panel) {
    panel = createPanel(key, id, running);
    panels.set(key, panel);
  }
  const state = useSyncExternalStore(panel.subscribe, panel.read);
  return { ...panel, ...state };
}

export type Panel = ReturnType<typeof usePanel>;
export function clearPanels() {
  panels.clear();
}
