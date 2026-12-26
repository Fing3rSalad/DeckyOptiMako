import { useEffect, useState } from "react";
import { preflight, game, confirmLaunch, configure } from "../backend";
import { readLaunchOptions, finishLaunch } from "../launchOptions";
import { confirmation } from "../dialogs";
import { loadComponents } from "../state/session";
import type { Panel } from "../state/panel";
import { hooks, riseHook, profileChanged, timing, type Status } from "../model";

export function useApplyProfile(
  panel: Panel,
  info: Status | undefined,
  refMode: string,
  patcher: boolean,
  running: boolean,
  busy: boolean,
  gameName: string | undefined,
  removalOnly: boolean,
  native: boolean,
  error: () => void
) {
  const { profile, baseline, pending, saving, say, success, wait, reset } = panel;
  const id = profile?.id;
  const confirm = confirmation(error);
  const rise = refMode === "rise";
  const hook = rise ? riseHook : profile?.hook || hooks[0];
  async function apply(defaults = false, confirmedFiles?: Record<string, string>) {
    if (!id || !profile || running || busy || saving) return;
    wait(true);
    say(
      defaults
        ? "Réinitialisation…"
        : profile.opti && patcher
          ? "Installation d’OptiScaler et OptiPatcher…"
          : profile.opti && refMode
            ? "Installation d’OptiScaler et REFramework…"
            : "Application en cours…"
    );
    try {
      const current = await readLaunchOptions(Number(id));
      if (current === null) return say("Impossible de lire les options de lancement Steam.");
      const r = await configure(
        id,
        current,
        profile.opti,
        profile.mako,
        profile.factor,
        profile.mode,
        profile.hdr,
        profile.settings,
        hook,
        defaults,
        confirmedFiles ?? null,
        profile.channel,
        profile.zink
      );
      if (r.launch === undefined) return say(r.error || "Échec de la configuration.");
      const updated = await game(id, false, r.launch);
      if ("error" in updated) return say(updated.error);
      const saved = { ...updated, id, unconfirmed: true };
      reset(saved);
      const problem = await finishLaunch(id, current, r.launch, confirmLaunch);
      if (problem) return say(problem);
      reset({ ...saved, unconfirmed: false });
      success(
        removalOnly
          ? "Nettoyage terminé."
          : defaults
            ? "Profil réinitialisé."
            : "Profil appliqué. Relance le jeu pour l’utiliser."
      );
      if ((saved.refMode && !info?.installed.ref) || (saved.patcherVersion && !info?.installed.patcher))
        void loadComponents().catch(error);
    } catch {
      error();
    } finally {
      wait(false);
    }
  }

  const dirty = removalOnly
    ? !!profile &&
      !profile.opti &&
      !profile.mako &&
      !!(baseline?.opti || baseline?.mako || profile.unconfirmed)
    : !(native && profile?.opti) &&
      profileChanged(running, baseline, profile, refMode, info?.installed, patcher);
  const [warning, warn] = useState("");
  useEffect(() => {
    warn("");
    if (!id || !dirty || pending || !profile || !(profile.opti || profile.mako)) return;
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const current = await readLaunchOptions(Number(id));
        if (!active) return;
        if (current === null)
          return warn("Options Steam indisponibles. Rouvre le panneau avant d’appliquer.");
        const problem = await preflight(id, current, profile.opti, profile.mako, hook);
        if (active) warn(problem);
      } catch {
        if (active) warn("Vérification préalable indisponible.");
      }
    }, timing.preflight);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [id, dirty, pending, profile?.opti, profile?.mako, hook]);
  function applyProfile() {
    if (profile?.opti && profile.replaced) {
      confirm(
        "Réparer OptiScaler ?",
        "Fichiers remplacés · " +
          Object.keys(profile.replaced).join(", ") +
          ". Une copie sera conservée dans les données OptiMako (preserved). Annule si ces fichiers appartiennent à un mod.",
        "Conserver et réparer",
        () => apply(false, profile.replaced)
      );
    } else void apply();
  }

  function askReset() {
    confirm(
      "Réinitialiser le profil ?",
      gameName +
        " · Désactive les composants, rétablit les options Steam et repart des réglages par défaut à la prochaine activation. Les autres jeux restent inchangés.",
      "Réinitialiser",
      () => apply(true)
    );
  }
  return { applyProfile, askReset, dirty, warning };
}
