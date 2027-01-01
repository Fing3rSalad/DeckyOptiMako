import { t } from "./i18n.ts";
import type { RefObject } from "react";
import { toaster } from "@decky/api";
import { disableBatch } from "./disableAll";
import { Router, showModal } from "@decky/ui";
import { PickerModal } from "./components/PickerModal";
import { confirmation } from "./dialogs";
import { backupCleanup, cleanupShortcut, disableProfile, confirmLaunch, recoverMakoUpdate, forgetProfile } from "./backend";
import { steamTitle } from "./steamTitle";
import {
  activeProfiles,
  orphans,
  disabling,
  games,
  loadComponents,
  onDialog,
  pick,
  viewed,
  runComponentAction,
} from "./state/session";
import { isShortcut, readLaunchOptions, writeLaunchOptions } from "./launchOptions";
import { backupSize, parts, timing, type Part, type Orphan } from "./model";
import type { Panel } from "./state/panel";

export function maintenanceActions(panel: Panel, ref: RefObject<HTMLDivElement>, error: () => void) {
  const { wait, say, success } = panel;
  const confirm = confirmation(error);
  function componentAction(kind: Part, checkOnly: boolean) {
    if (kind === "nightly" && !checkOnly)
      return confirm(
        t("Installer OptiScaler Nightly ?"),
        t("Version expérimentale. Deux DLL AMD sont téléchargées si nécessaire depuis des miroirs tiers et vérifiées par empreinte. Seul le cache Nightly sera modifié."),
        t("Installer"),
        () => runAction(kind, false)
      );
    return runAction(kind, checkOnly);
  }
  async function runAction(kind: Part, checkOnly: boolean) {
    wait(true);
    say("");
    try {
      const started = await runComponentAction(kind, checkOnly);
      if (!started) say(t("Action indisponible. Vérifie l’état des composants et réessaie."));
    } catch {
      error();
    } finally {
      wait(false);
    }
  }
  function recoverMako(version: string) {
    confirm(
      t("Récupérer ") + parts.mako + " " + version + " ?",
      t("Mise à jour interrompue. Les fichiers MAKO connus seront rétablis. Les fichiers différents seront conservés dans mako-recovery-* dans les données OptiMako."),
      t("Restaurer"),
      async () => {
        wait(true);
        try {
          if (Router.MainRunningApp) return say(t("Ferme le jeu avant de restaurer un composant."));
          const problem = await recoverMakoUpdate(version);
          await loadComponents();
          if (problem) say(problem);
          else success(t("Version restaurée."));
        } catch {
          error();
        } finally {
          wait(false);
        }
      }
    );
  }
  async function removeOrphan(item: Orphan) {
    wait(true);
    try {
      const eligible = await orphans.refresh();
      if (Router.MainRunningApp) return say(t("Ferme le jeu avant de nettoyer les profils."));
      if (!eligible.some((p) => p.id === item.id && p.token === item.token))
        return say(t("La liste a changé. Réessaie."));
      if (item.shortcutCleanup) {
        const problem = await cleanupShortcut(item.id, item.token);
        if (problem) return say(problem);
        games.clear();
        void activeProfiles.refresh().catch(() => {});
        void orphans.refresh().catch(() => {});
        return success(t("Intégrations retirées. Profil conservé."));
      }
      if (item.active && !isShortcut(Number(item.id))) {
        const current = await readLaunchOptions(Number(item.id));
        if (Router.MainRunningApp) return say(t("Jeu lancé. Profil conservé."));
        if (current === item.written && current !== item.original) {
          if (!writeLaunchOptions(Number(item.id), item.original))
            return say(t("Écriture Steam impossible. Profil conservé."));
          await new Promise((resolve) => setTimeout(resolve, timing.orphanConfirm));
          if ((await readLaunchOptions(Number(item.id))) !== item.original)
            return say(t("Options Steam non confirmées. Profil conservé."));
        } else if (current !== item.original) return say(t("Options Steam à vérifier. Profil conservé."));
      }
      if (Router.MainRunningApp) return say(t("Jeu lancé. Profil conservé."));
      const problem = await forgetProfile(item.id, item.token);
      if (problem) say(problem);
      else {
        games.clear();
        success(t("Profil supprimé."));
        void activeProfiles.refresh().catch(() => {});
        void orphans.refresh().catch(() => {});
      }
    } catch {
      error();
    } finally {
      wait(false);
    }
  }
  async function cleanupBackups(token = ""): Promise<void> {
    if (Router.MainRunningApp) return say(t("Ferme le jeu avant de continuer."));
    wait(true);
    say(token ? "" : t("Recherche des sauvegardes…"));
    try {
      const result = await backupCleanup(token);
      say("");
      if ("error" in result) {
        if (result.error === "changed") return say(t("La liste a changé. Réessaie."));
        return say(result.error === "busy" ? t("Nettoyage indisponible.") :
          t("Nettoyage interrompu. Vérifie les fichiers et les sauvegardes."));
      }
      if (token) return success(t("Nettoyage terminé · environ {0} libérés.", backupSize(result.bytes)));
      if (!ref.current?.isConnected || !viewed.read() || Router.MainRunningApp) return;
      if (!result.count) return success(t("Aucune sauvegarde à nettoyer."));
      confirm(
        t("Libérer environ {0} ?", backupSize(result.bytes)),
        <>
          <div>{t("Copies externes d’OptiScaler · {0}", result.count)}</div>
          <p>{result.apps.map(id => steamTitle(id) || id).join(", ")}</p>
          {t("Les anciennes DLL et les journaux seront supprimés définitivement. La restauration complète de ces copies deviendra impossible. Les préférences INI, les jeux et les caches seront conservés.")}
        </>,
        t("Nettoyer"),
        () => cleanupBackups(result.token)
      );
    } catch {
      error();
    } finally {
      wait(false);
    }
  }

  async function cleanupProfiles() {
    wait(true);
    try {
      const items = (await orphans.refresh()).map((item) => ({
        ...item,
        name: steamTitle(item.id) || item.name,
      }));
      if (!ref.current?.isConnected || !viewed.read()) return;
      if (!items.length) return;
      onDialog(true);
      showModal(
        <PickerModal
          title={t("Profils de jeux absents")}
          onDialog={onDialog}
          options={items.map((item) => ({
            label: item.name + (item.removalOnly || item.shortcutCleanup ? t(" · À nettoyer") : ""),
            data: item.id,
          }))}
          onPick={(o) => {
            const item = items.find((p) => p.id === o.data);
            if (item?.shortcutCleanup) {
              requestAnimationFrame(() =>
                confirm(
                  t("Nettoyer ce raccourci supprimé ?"),
                  item.name +
                    t(" · Retire uniquement les fichiers gérés par OptiMako. Le profil sera conservé. Aucune option Steam ne sera écrite."),
                  t("Nettoyer"),
                  () => removeOrphan(item)
                )
              );
              return;
            }
            if (item?.removalOnly) return pick(item.id);
            if (item)
              requestAnimationFrame(() =>
                confirm(
                  t("Supprimer ce profil ?"),
                  item.name +
                    t(" · Vérifie que le jeu est désinstallé et que toutes les bibliothèques sont connectées. Les réglages OptiMako et MAKO de ce jeu seront supprimés. Les options Steam gérées seront rétablies si nécessaire. Les jeux et sauvegardes ne seront pas touchés."),
                  t("Supprimer"),
                  () => removeOrphan(item)
                )
              );
          }}
        />
      );
    } catch {
      onDialog(false);
      say(t("Impossible de vérifier les jeux et raccourcis Steam. Réessaie après la synchronisation de Steam."));
    } finally {
      wait(false);
    }
  }

  async function disableAll() {
    if (disabling.read() || Router.MainRunningApp) return;
    wait(true);
    say("");
    try {
      const items = (await activeProfiles.refresh()).map((item) => ({
        ...item,
        name: steamTitle(item.id) || item.name,
      }));
      if (!ref.current?.isConnected || !viewed.read()) return;
      if (!items.length) return;
      const names = items.map((item) => item.name).join(", ");
      const preview = names.length > 155 ? names.slice(0, 152) + "…" : names;
      confirm(
        t("Désactiver toutes les intégrations ?"),
        items.length +
          (items.length === 1 ? t(" jeu") : t(" jeux")) +
          " · " +
          preview +
          t(". Retire OptiScaler et ses extensions, désactive MAKO et restaure les options Steam. Les profils et réglages sont conservés. Les jeux en conflit seront ignorés."),
        t("Tout désactiver"),
        async () => {
          if (disabling.read()) return;
          disabling.write(true);
          wait(true);
          try {
            const { done, failures } = await disableBatch(
              items,
              disableProfile,
              confirmLaunch,
              () => !!Router.MainRunningApp,
              say
            );
            games.clear();
            const summary = done + "/" + items.length + t(" profils désactivés et confirmés par Steam.");
            if (failures.length) say([summary, ...failures].join(" · "));
            else success(summary);
            toaster.toast({ title: "OptiMako", body: summary + (failures.length ? " " + failures[0] : "") });
          } catch {
            error();
          } finally {
            wait(false);
            disabling.write(false);
            void activeProfiles.refresh().catch(() => {});
          }
        }
      );
    } catch {
      error();
    } finally {
      wait(false);
    }
  }
  return { componentAction, recoverMako, cleanupProfiles, cleanupBackups, disableAll };
}
export type Maintenance = ReturnType<typeof maintenanceActions>;
