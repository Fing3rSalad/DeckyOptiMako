import { t } from "../i18n.ts";
import { useEffect, useState } from "react";
import { Router } from "@decky/ui";
import { preflight, game, confirmLaunch, configure } from "../backend";
import { readLaunchOptions, finishProfile } from "../launchOptions";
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
  const hook = id === "1245620" ? "dxgi.dll" : rise ? riseHook : profile?.hook || hooks[0];
  async function apply(defaults = false, confirmedFiles?: Record<string, string>) {
    if (!id || !profile || running || busy || saving) return;
    wait(true);
    say(
      defaults
        ? t("Réinitialisation…")
        : profile.opti && patcher
          ? t("Installation d’OptiScaler et OptiPatcher…")
          : profile.opti && refMode
            ? t("Installation d’OptiScaler et REFramework…")
            : t("Application en cours…")
    );
    try {
      const current = await readLaunchOptions(Number(id));
      if (Router.MainRunningApp) return say(t("Jeu lancé. Ferme le jeu avant de modifier le profil."));
      if (current === null) return say(t("Impossible de lire les options de lancement Steam."));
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
        profile.zink,
        profile.urpScale ?? null,
        defaults ? null : profile.erssImport ?? null,
        profile.wide ?? null
      );
      if (r.launch === undefined) return say(r.error || t("Échec de la configuration."));
      const { launch } = r;
      const { saved, problem } = await finishProfile(id, current, launch, confirmLaunch,
        () => game(id, false, launch), () => !!Router.MainRunningApp);
      if (saved) reset(saved);
      if (problem || !saved) return say(problem);
      success(
        removalOnly
          ? t("Nettoyage terminé.")
          : defaults
            ? t("Profil réinitialisé.")
            : t("Profil appliqué. Relance le jeu pour l’utiliser.")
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
          return warn(t("Options Steam indisponibles. Rouvre le panneau avant d’appliquer."));
        const problem = await preflight(id, current, profile.opti, profile.mako, hook);
        if (active) warn(problem);
      } catch {
        if (active) warn(t("Vérification préalable indisponible."));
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
        t("Réparer OptiScaler ?"),
        t("Fichiers remplacés · ") +
          Object.keys(profile.replaced).join(", ") +
          t(". Une copie sera conservée dans les données OptiMako (preserved). Annule si ces fichiers appartiennent à un mod."),
        t("Conserver et réparer"),
        () => apply(false, profile.replaced)
      );
    } else void apply();
  }

  function askReset() {
    confirm(
      t("Réinitialiser le profil ?"),
      gameName + (id === "1245620" ? t(" · Supprime les réglages, caches et journaux ERSS et OptiScaler, retire le profil MAKO et restaure les options Steam.") :
        t(" · Désactive les composants, rétablit les options Steam et repart des réglages par défaut à la prochaine activation. Les autres jeux restent inchangés.")),
      t("Réinitialiser"),
      () => apply(true)
    );
  }
  return { applyProfile, askReset, dirty, warning };
}
