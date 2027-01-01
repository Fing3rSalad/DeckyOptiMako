import { t } from "../i18n.ts";
import { ButtonItem, Focusable, PanelSection, PanelSectionRow as Row, Router, ToggleField } from "@decky/ui";
import { cleanupStep, externalCleanup, game } from "../backend";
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
      if (current === null) return say(t("Impossible de lire les options Steam."));
      const { token, files, launch, error: problem } = await externalCleanup(id, current, kind, "", "preview", "");
      if (!token || !files || launch === undefined) return say(problem || t("Nettoyage indisponible."));
      const summary = files.length
        ? files.length === 1
          ? t("Un fichier sera sauvegardé hors du jeu puis retiré. ")
          : files.length + t(" fichiers seront sauvegardés hors du jeu puis retirés. ")
        : "";
      const options =
        launch === current ? t("Options Steam inchangées.") : t("Nouvelle ligne Steam · ") + (launch || t("(vide)"));
      confirmation(error)(
        t("Nettoyer {0} ?", title),
        <>
          {summary}{options}{t(" Le gestionnaire d’origine peut réactiver cette installation.")}
          {kind === "opti" && files.length > 0 && (
            <p>{t("Après vérification du remplacement par OptiMako et confirmation Steam, les DLL et journaux sauvegardés seront supprimés. Les préférences INI seront conservées.")}</p>
          )}
          {files.length > 0 && (
            <Focusable flow-children="column" style={{ marginTop: 10, maxHeight: "29vh", overflowY: "auto", overflowWrap: "anywhere" }}>
              {files.map((name) => <Focusable tabIndex={0} key={name}>{name}</Focusable>)}
            </Focusable>
          )}
        </>,
        t("Nettoyer"),
        async () => {
          if (Router.MainRunningApp) return say(t("Ferme le jeu avant de continuer."));
          wait(true);
          try {
            const prepared = await externalCleanup(id, current, kind, token, "prepare", "");
            if (!prepared.operation || prepared.launch !== launch)
              return say(prepared.error || t("Préparation interrompue. Rouvre le panneau."));
            const failure = await cleanExternalLaunch(id, current, launch, prepared.operation, cleanupStep,
              () => !!Router.MainRunningApp);
            if (failure) return say(failure);
            games.clear();
            const updated = await game(id, false, launch);
            if ("error" in updated) return say(updated.error);
            reset({ ...updated, id });
            if (updated.external?.[kind])
              return say(t("Des éléments non identifiés subsistent. Vérifie le dossier du jeu."));
            success(title + t(" · Nettoyage terminé."));
          } catch {
            say(t("Nettoyage non confirmé. Rouvre le panneau avant de relancer le jeu."));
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
    <PanelSection>
      <Row>
        <ToggleField
          label={t("Activer {0}", title)}
          checked={false}
          disabled
          description={t("Mods externes · Gestionnaire d’origine ou « Nettoyer ».")}
        />
      </Row>
      <Row>
        <ButtonItem
          layout="below"
          disabled={busy || saving || profile?.unconfirmed}
          onClick={() => void preview()}
        >{t("Nettoyer")}</ButtonItem>
      </Row>
    </PanelSection>
  );
}
