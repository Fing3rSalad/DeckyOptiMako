import { t } from "../i18n.ts";
import { useSyncExternalStore } from "react";
import { Router } from "@decky/ui";
import { shaderKeys, scalerChanged, timing, partitionNeedsUpdate, type LiveProfile, type Profile, type Tuning } from "../model";
import { store } from "./store";
import { liveQueue } from "./liveQueue";
import { scaleQueue } from "./scaleQueue";
import { liveScale } from "../backend";
import { steamLimit } from "./steamLimit";
import { cleanupStep, game, confirmLaunch, liveMako, syncPartition } from "../backend";
import { readLaunchOptions, recoverExternalLaunch } from "../launchOptions";
type PanelState = {
  scalePending?: boolean;
  scaleStatus?: string;
  profile?: LiveProfile;
  baseline?: LiveProfile;
  saving: boolean;
  saveFailure?: "retry" | "failed";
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
      if (!pending && !saving && !state.read().scalePending && !state.used() && panels.get(key)?.read === state.read) {
        clearTimeout(successTimer);
        panels.delete(key);
      }
    }, 0);
  }
  const queueScale = scaleQueue(id, liveScale, (value, result, done) => {
    const { baseline, profile } = state.read();
    if (!baseline || !profile) return;
    const saved = result.error ? baseline : { ...baseline, urpScale: value };
    patch({ baseline: saved });
    if (!done) return;
    patch({
      profile: { ...profile, urpScale: saved.urpScale },
      scalePending: false,
      scaleStatus: result.error || (result.confirmed
        ? t("Réglage reçu.")
        : t("Enregistré, non confirmé en jeu.")),
    });
    release();
  });
  function reset(saved: LiveProfile) {
    enqueue = liveQueue(liveMako, saved, running, (msg, restore, retry) => {
      const profile = state.read().profile;
      if (profile && restore)
        patch({
          profile: {
            ...profile, factor: restore.factor, mode: restore.mode,
            settings: running ? restore.settings : {
              ...restore.settings,
              ...Object.fromEntries(shaderKeys.map(k => [k, profile.settings[k]])),
              presentDiagnostics: profile.settings.presentDiagnostics, fp16: profile.settings.fp16, scaler: profile.settings.scaler, scalerOnly: profile.settings.scalerOnly,
              autoScale: profile.settings.autoScale, scaleTenths: profile.settings.scaleTenths, sharpness: profile.settings.sharpness,
              smaa: profile.settings.smaa, supersampling: profile.settings.supersampling,
            },
          },
        });
      patch({ saving: false, msg, saveFailure: restore ? (retry ? "retry" : "failed") : undefined });
      release();
    }, (outputLimit, refresh, appliedReal, appliedMultiplier) => {
      const profile = state.read().profile;
      if (profile) patch({ profile: {
        ...profile, outputLimit, appliedReal, appliedMultiplier,
        ...(refresh ? { refreshEstimated: false, settings: { ...profile.settings, refresh } } : {}),
      } });
    }, spatial => {
      const { profile } = state.read();
      if (profile) patch({ profile: { ...profile, spatial } });
    });
    // Retire beta15 logging on the next explicit Apply. Keep the saved launch
    // options intact until Steam confirms the change.
    const profile = !running && saved.settings.presentDiagnostics
      ? { ...saved, settings: { ...saved.settings, presentDiagnostics: false } } : saved;
    patch({ profile, baseline: saved });
  }
  function syncLimit(limit: number) {
    const { profile, saving, pending } = state.read();
    if (!running || !profile?.mako || profile.settings.scalerOnly || !profile.settings.realFps || profile.unconfirmed || pending || saving) return;
    const next = { ...profile, outputLimit: limit };
    patch({ profile: next });
    if (profile.factor && enqueue && partitionNeedsUpdate(next)) {
      patch({ saving: true });
      enqueue(next);
    }
  }
  return {
    syncLimit,
    changeScale(value: number) {
      const { profile, pending } = state.read();
      if (!profile?.opti || profile.urpScale === undefined || pending ||
          (running && !profile.urpLive)) return;
      patch({ profile: { ...profile, urpScale: value }, scalePending: running, scaleStatus: "" });
      if (running) queueScale(value);
    },
    read: state.read,
    subscribe(fn: () => void) {
      const detach = state.subscribe(fn);
      if (id && !loaded) {
        loaded = true;
        (running ? Promise.resolve(null) : readLaunchOptions(Number(id)))
          .then(async (line) => {
            let p = await game(id, running, running ? null : (line ?? ""));
            if (!running && !("error" in p) && p.cleanupOperation) {
              const msg = await recoverExternalLaunch(id, p.cleanupOperation, cleanupStep, () => !!Router.MainRunningApp);
              patch({ msg: msg || t("Nettoyage terminé et vérifié.") });
              line = await readLaunchOptions(Number(id));
              p = await game(id, false, line);
              if (!("error" in p) && p.cleanupOperation) {
                loaded = false;
                return;
              }
            }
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
                  msg: t("Options Steam non confirmées. Vérifie les propriétés puis réapplique le profil, jeu fermé."),
                });
            } else if (p.expected && !p.note && !running) {
              const current = line;
              if (current !== null && current !== p.expected) {
                p.note = t("Options Steam modifiées. Vérifie-les avant de réappliquer le profil.");
                p.repair = true;
              }
            }
            reset({ ...p, id });
            const limit = running && p.mako ? steamLimit() : null;
            if (limit !== null) syncLimit(limit);
          })
          .catch(() => {
            loaded = false;
            patch({ msg: t("Impossible de charger le profil.") });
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
      // Ignore late control events as well as clicks while Steam confirmation is pending.
      if (!profile || pending || (running && baseline?.unconfirmed)) return;
      const next = { ...profile, ...changes, settings: { ...(changes.settings ?? profile.settings), ...settings } };
      if (next.settings.presentDiagnostics !== profile.settings.presentDiagnostics ||
          (running && (["fp16", "scaler", "scalerOnly", "autoScale", "scaleTenths", "supersampling"] as const)
            .some(key => next.settings[key] !== profile.settings[key]))) return;
      if (auto && baseline?.mako && !baseline.unconfirmed && (running || !baseline.needsToml) && enqueue &&
          (running || !scalerChanged(baseline.settings, next.settings))) {
        patch({ profile: { ...next, deferredFramegen: false }, msg: "", saving: true });
        enqueue(next);
      } else {
        // A pending scaler switch must not leak into live_mako. Keep the FG edit
        // applicable even if the user reverts the scaler switch before applying.
        if (auto && !running) next.deferredFramegen = true;
        patch({ profile: next, msg: "" });
      }
    },
  };
}
const panels = new Map<string, ReturnType<typeof createPanel>>();
export async function syncRunningLimit(app: string, limit: number): ReturnType<typeof syncPartition> {
  for (const native of [false, true]) {
    const panel = panels.get(JSON.stringify([app, native, true]));
    if (!panel?.read().profile) continue;
    const busy = () => panel.read().saving || panel.read().pending;
    const deferred = busy();
    if (!deferred) panel.syncLimit(limit);
    const waiting = busy();
    if (waiting) await new Promise<void>(resolve => {
      const detach = panel.subscribe(() => {
        if (busy()) return;
        detach();
        resolve();
      });
    });
    const failure = panel.read().saveFailure;
    if (waiting && failure) return failure;
    // Let the watcher re-read the current game and Steam value after a draft save.
    if (deferred) return "retry";
    const p = panel.read().profile;
    if (!p?.mako || p.settings.scalerOnly || !p.factor || !p.settings.realFps || p.unconfirmed) return "skip";
    return p.outputLimit === limit && !partitionNeedsUpdate(p) ? "ok" : "failed";
  }
  return syncPartition(app, limit);
}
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
