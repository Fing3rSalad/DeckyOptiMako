import { ButtonItem, PanelSection, PanelSectionRow as Row, Router, ToggleField } from "@decky/ui";
import { externalCleanup, game } from "../backend";
import { confirmation } from "../dialogs";
import { cleanExternalLaunch, readLaunchOptions } from "../launchOptions";
import { connectionError, parts, type ExternalKind } from "../model";
import type { Panel } from "../state/panel";
import { games } from "../state/session";

export function ExternalSection({ kind, panel, busy }: { kind: ExternalKind; panel: Panel; busy: boolean }) {
  const { profile, saving, say, success, wait, reset } = panel;
  const title = parts[kind];
  const id = profile?.id;
  const error = () => say(connectionError);
  async function preview() {
    if (!id || busy || saving || Router.MainRunningApp) return;
    wait(true);
    try {
      const current = await readLaunchOptions(Number(id));
      if (current === null) return say("Impossible de lire les options Steam.");
      const { token, files, launch, error: problem } = await externalCleanup(id, current, kind, "");
      if (!token || !files || launch === undefined) return say(problem || "Nettoyage indisponible.");
      const summary = files.length
        ? files.length === 1
          ? "Un fichier sera sauvegardé hors du jeu puis retiré. "
          : files.length + " fichiers seront sauvegardés hors du jeu puis retirés. "
        : "";
      const options =
        launch === current ? "Options Steam inchangées." : "Nouvelle ligne Steam · " + (launch || "(vide)");
      confirmation(error)(
        "Nettoyer " + title + " ?",
        summary + options + " Le gestionnaire d’origine peut réactiver cette installation.",
        "Nettoyer",
        async () => {
          if (Router.MainRunningApp) return say("Ferme le jeu avant de continuer.");
          wait(true);
          try {
            const failure = await cleanExternalLaunch(id, current, launch, async () => {
              if (Router.MainRunningApp) return "Jeu lancé. Nettoyage annulé.";
              const result = await externalCleanup(id, current, kind, token);
              return (
                result.error ||
                (result.launch === launch ? "" : "Nettoyage non confirmé. Vérifie les options Steam.")
              );
            });
            if (failure) return say(failure);
            games.clear();
            const updated = await game(id, false, launch);
            if ("error" in updated) return say(updated.error);
            reset({ ...updated, id });
            if (updated.external?.[kind])
              return say("Des éléments non identifiés subsistent. Vérifie le dossier du jeu.");
            success(title + " · Nettoyage terminé.");
          } catch {
            say("Nettoyage non confirmé. Vérifie le dossier et les options Steam avant de relancer le jeu.");
          } finally {
            wait(false);
          }
        }
      );
    } catch {
      error();
    } finally {
      wait(false);
    }
  }
  return (
    <PanelSection title={kind === "mako" ? "Mako FrameGen" : "OptiScaler"}>
      <Row>
        <ToggleField
          label={"Activer " + title}
          checked={false}
          disabled
          description="Installation externe détectée. Désactive-la depuis son gestionnaire d’origine ou utilise le bouton « Nettoyer »."
        />
      </Row>
      <Row>
        <ButtonItem
          layout="below"
          disabled={busy || saving || profile?.unconfirmed}
          onClick={() => void preview()}
        >
          Nettoyer
        </ButtonItem>
      </Row>
    </PanelSection>
  );
}
