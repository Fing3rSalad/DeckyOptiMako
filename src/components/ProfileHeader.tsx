import { Children, type ReactNode } from "react";
import { PanelSection, PanelSectionRow as Row, Field, ButtonItem, ToggleField } from "@decky/ui";
import type { SelectedGame } from "../steam";
import type { Page } from "../model";
import type { Panel } from "../state/panel";
import { pick } from "../state/session";

// Decky reserves space even when a section contains no visible rows.
function ProfileRows({ children }: { children: ReactNode }) {
  return Children.toArray(children).some(Boolean) ? <PanelSection>{children}</PanelSection> : null;
}

export function ProfileHeader({
  panel,
  selected,
  listing,
  chooseGame,
  removalOnly,
  dirty,
  busy,
  missing,
  applyProfile,
  warning,
  running,
  native,
  page,
  showMako,
  shortcuts,
}: {
  panel: Panel;
  selected: SelectedGame;
  listing: boolean;
  chooseGame: () => Promise<void>;
  removalOnly: boolean;
  dirty: boolean;
  busy: boolean;
  missing: boolean;
  applyProfile: () => void;
  warning: string;
  running: boolean;
  native: boolean;
  page: Page;
  showMako?: boolean;
  shortcuts: string;
}) {
  const { profile, baseline, pending, saving, msg } = panel;
  const active = baseline?.opti || baseline?.mako;
  const notice =
    msg ||
    (removalOnly
      ? active
        ? "Jeu absent. Désactive les composants puis applique, ou réinitialise ce profil."
        : profile?.unconfirmed
          ? "Réapplique pour confirmer les options Steam."
          : "Jeu absent. Aucun composant actif."
      : warning || profile?.note);
  const loaded = running
    ? profile?.loaded?.flatMap((label) => {
        if (label === "MAKO") return page === "Framegen" ? ["MAKO Chargé"] : [];
        if (label.startsWith("FSR 4 Lite") && page !== "Upscaling") return [];
        return [label];
      }).join(" · ")
    : "";
  const issues = running ? profile?.issues?.join(" · ") : "";

  return (
    <ProfileRows>
      {loaded && (
        <Row>
          <Field label={"✓ " + loaded} />
        </Row>
      )}
      {!selected && (
        <Row>
          <ButtonItem layout="below" disabled={pending || listing} onClick={chooseGame}>
            {listing ? "Chargement…" : "Choisir un jeu"}
          </ButtonItem>
        </Row>
      )}
      {selected?.source === "picked" && (
        <Row>
          <ButtonItem layout="below" disabled={pending} onClick={() => pick(null)}>
            Fermer le profil
          </ButtonItem>
        </Row>
      )}
      {dirty && (
        <Row>
          <ButtonItem
            layout="below"
            disabled={busy || saving || !!missing}
            description={
              missing
                ? "Installe les éléments manquants dans le panneau Composants."
                : profile?.opti
                  ? "Jeux solo compatibles uniquement. Évite les jeux avec anti-triche."
                  : undefined
            }
            onClick={applyProfile}
          >
            {pending
              ? "Patiente…"
              : baseline?.repair && (profile?.opti || profile?.mako)
                ? "Réparer le profil"
                : "Appliquer au jeu"}
          </ButtonItem>
        </Row>
      )}
      {notice && (
        <Row>
          <Field label={notice} />
        </Row>
      )}
      {removalOnly && profile && baseline && active && (
        <Row>
          <ToggleField
            label={
              baseline.opti && baseline.mako
                ? "Activer OptiScaler et MAKO"
                : baseline.opti
                  ? "Activer OptiScaler"
                  : "Activer MAKO"
            }
            checked={profile.opti || profile.mako}
            disabled={busy}
            onChange={(on) => panel.edit({ opti: on && baseline.opti, mako: on && baseline.mako })}
          />
        </Row>
      )}
      {page === "Upscaling" && native && !running && !removalOnly && baseline?.opti && profile && (
        <Row>
          <ToggleField
            label="Activer OptiScaler"
            description="Version Linux détectée. Désactive OptiScaler pour retirer les fichiers Windows."
            checked={profile.opti}
            disabled={busy}
            onChange={(opti) => panel.edit({ opti })}
          />
        </Row>
      )}
      {issues && (
        <Row>
          <Field label={issues} />
        </Row>
      )}
      {profile && !removalOnly && page === "Framegen" && running && !showMako && (
        <Row>
          <Field label={profile.mako ? "MAKO n’est pas chargé pour ce jeu." : "Ferme le jeu pour activer MAKO."} />
        </Row>
      )}
      {profile && !removalOnly && page === "Upscaling" && (running || (native && !baseline?.opti)) && (
        <Row>
          <Field label={
            native ? "OptiScaler nécessite la version Windows du jeu sous Proton."
              : profile.opti ? shortcuts : "Ferme le jeu pour activer OptiScaler."
          } />
        </Row>
      )}
    </ProfileRows>
  );
}
