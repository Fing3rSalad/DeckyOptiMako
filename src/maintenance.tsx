import type { RefObject } from "react";
import { toaster } from "@decky/api";
import { disableBatch } from "./disableAll";
import { Router, showModal } from "@decky/ui";
import { PickerModal } from "./components/PickerModal";
import { confirmation } from "./dialogs";
import {
  switchChannel,
  cleanupShortcut,
  disableProfile,
  confirmLaunch,
  previousVersion,
  forgetProfile,
} from "./backend";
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
import { parts, timing, type Part, type Orphan } from "./model";
import type { Panel } from "./state/panel";

export function maintenanceActions(panel: Panel, ref: RefObject<HTMLDivElement>, error: () => void) {
  const { wait, say, success } = panel;
  const confirm = confirmation(error);
  async function componentAction(kind: Part, checkOnly: boolean) {
    wait(true);
    say("");
    try {
      const started = await runComponentAction(kind, checkOnly);
      if (!started) say("Action indisponible. Vérifie l’état des composants et réessaie.");
    } catch {
      error();
    } finally {
      wait(false);
    }
  }
  function changeChannel(channel: string) {
    const nightly = channel === "nightly";
    confirm(
      "Passer à OptiScaler " + (nightly ? "Nightly" : "Stable") + " ?",
      (nightly
        ? "Version expérimentale. Deux DLL AMD sont téléchargées depuis des miroirs tiers et vérifiées par empreinte. "
        : "") +
        "Seul le cache change. Pour migrer un jeu, ferme-le puis sélectionne « Appliquer au jeu » dans son profil.",
      "Changer de canal",
      async () => {
        if (Router.MainRunningApp) return say("Ferme le jeu avant de changer de canal.");
        wait(true);
        say("");
        try {
          const started = await switchChannel(channel);
          await loadComponents();
          if (!started) say("Canal indisponible. Vérifie les composants.");
        } catch {
          error();
        } finally {
          wait(false);
        }
      }
    );
  }
  function restoreVersion(kind: Part, version: string) {
    confirm(
      "Revenir à " + parts[kind] + " " + version + " ?",
      kind === "opti"
        ? "Le cache sera restauré. Réapplique ensuite les profils concernés, jeu fermé."
        : "Le moteur MAKO partagé sera restauré. Les profils resteront inchangés.",
      "Restaurer",
      async () => {
        wait(true);
        try {
          const problem = await previousVersion(kind, version);
          await loadComponents();
          if (problem) say(problem);
          else success("Version restaurée.");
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
      if (!eligible.some((p) => p.id === item.id && p.token === item.token))
        return say("La liste a changé. Réessaie.");
      if (item.shortcutCleanup) {
        const problem = await cleanupShortcut(item.id, item.token);
        if (problem) return say(problem);
        games.clear();
        void activeProfiles.refresh().catch(() => {});
        void orphans.refresh().catch(() => {});
        return success("Intégrations retirées. Profil conservé.");
      }
      if (item.active && !isShortcut(Number(item.id))) {
        const current = await readLaunchOptions(Number(item.id));
        if (current === item.written && current !== item.original) {
          if (!writeLaunchOptions(Number(item.id), item.original))
            return say("Écriture Steam impossible. Profil conservé.");
          await new Promise((resolve) => setTimeout(resolve, timing.orphanConfirm));
          if ((await readLaunchOptions(Number(item.id))) !== item.original)
            return say("Options Steam non confirmées. Profil conservé.");
        } else if (current !== item.original) return say("Options Steam à vérifier. Profil conservé.");
      }
      const problem = await forgetProfile(item.id, item.token);
      if (problem) say(problem);
      else {
        games.clear();
        success("Profil supprimé.");
        void activeProfiles.refresh().catch(() => {});
        void orphans.refresh().catch(() => {});
      }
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
          title="Profils de jeux absents"
          onDialog={onDialog}
          options={items.map((item) => ({
            label: item.name + (item.removalOnly || item.shortcutCleanup ? " · À nettoyer" : ""),
            data: item.id,
          }))}
          onPick={(o) => {
            const item = items.find((p) => p.id === o.data);
            if (item?.shortcutCleanup) {
              requestAnimationFrame(() =>
                confirm(
                  "Nettoyer ce raccourci supprimé ?",
                  item.name +
                    " · Retire uniquement les fichiers gérés par OptiMako. Le profil sera conservé. Aucune option Steam ne sera écrite.",
                  "Nettoyer",
                  () => removeOrphan(item)
                )
              );
              return;
            }
            if (item?.removalOnly) return pick(item.id);
            if (item)
              requestAnimationFrame(() =>
                confirm(
                  "Supprimer ce profil ?",
                  item.name +
                    " · Vérifie que le jeu est désinstallé et que toutes les bibliothèques sont connectées. Les réglages OptiMako et MAKO de ce jeu seront supprimés. Les options Steam gérées seront rétablies si nécessaire. Les jeux et sauvegardes ne seront pas touchés.",
                  "Supprimer",
                  () => removeOrphan(item)
                )
              );
          }}
        />
      );
    } catch {
      onDialog(false);
      error();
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
        "Désactiver toutes les intégrations ?",
        items.length +
          (items.length === 1 ? " jeu" : " jeux") +
          " · " +
          preview +
          ". Retire OptiScaler et ses extensions, désactive MAKO et restaure les options Steam. Les profils et réglages sont conservés. Les jeux en conflit seront ignorés.",
        "Tout désactiver",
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
            const summary = done + "/" + items.length + " profils désactivés et confirmés par Steam.";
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
  return { changeChannel, componentAction, restoreVersion, cleanupProfiles, disableAll };
}
export type Maintenance = ReturnType<typeof maintenanceActions>;
