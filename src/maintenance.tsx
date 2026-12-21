import type { RefObject } from "react";
import { showModal } from "@decky/ui";
import { PickerModal } from "./components/PickerModal";
import { confirmation } from "./dialogs";
import { previousVersion, forgetProfile, orphanProfiles } from "./backend";
import { steamTitle } from "./steamTitle";
import { games, loadComponents, onDialog, pick, viewed, runComponentAction } from "./state/session";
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
      const eligible = await orphanProfiles();
      if (!eligible.some((p) => p.id === item.id && p.token === item.token))
        return say("La liste a changé. Réessaie.");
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
      const items = (await orphanProfiles()).map((item) => ({
        ...item,
        name: steamTitle(item.id) || item.name,
      }));
      if (!ref.current?.isConnected || !viewed.read()) return;
      if (!items.length) return success("Aucun profil orphelin.");
      onDialog(true);
      showModal(
        <PickerModal
          title="Profils de jeux absents"
          onDialog={onDialog}
          options={items.map((item) => ({
            label: item.name + (item.removalOnly ? " · À nettoyer" : ""),
            data: item.id,
          }))}
          onPick={(o) => {
            const item = items.find((p) => p.id === o.data);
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

  return { componentAction, restoreVersion, cleanupProfiles };
}
export type Maintenance = ReturnType<typeof maintenanceActions>;
