import { PanelSection, PanelSectionRow as Row, Field, ButtonItem, ToggleField } from "@decky/ui";
import type { SelectedGame } from "../steam";
import type { Panel } from "../state/panel";
import { pick } from "../state/session";
export function ProfileHeader({
  panel,
  selected,
  gameName,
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
  showMako,
  shortcuts,
}: {
  panel: Panel;
  selected: SelectedGame;
  gameName?: string;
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
  const loaded = running ? profile?.loaded?.join(" · ") : "";
  const issues = running ? profile?.issues?.join(" · ") : "";

  return (
    <PanelSection>
      {selected ? (
        <Row>
          <Field
            label={
              <span style={{ display: "block", whiteSpace: "normal", overflowWrap: "anywhere" }}>
                Profil actif
                <strong
                  style={{
                    display: "block",
                    marginTop: 3,
                    fontSize: "0.85em",
                    fontWeight: 700,
                    lineHeight: 1.3,
                  }}
                >
                  {gameName || "Jeu Steam " + selected.appid}
                </strong>
                {loaded && (
                  <span
                    style={{
                      display: "block",
                      fontSize: 12,
                      lineHeight: 1.4,
                      color: "#b8c6d1",
                      marginTop: 3,
                    }}
                  >
                    ✓ {loaded}
                  </span>
                )}
              </span>
            }
          />
        </Row>
      ) : (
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
                ? "Installe les composants manquants ci-dessous."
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
      {native && !running && !removalOnly && baseline?.opti && profile && (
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
      {running && profile && !profile.mako && !profile.opti && (
        <Row>
          <Field
            label={
              native ? "Ferme le jeu pour activer MAKO." : "Ferme le jeu pour activer MAKO et OptiScaler."
            }
          />
        </Row>
      )}
      {running && profile?.opti && !showMako && (
        <Row>
          <Field label={shortcuts} />
        </Row>
      )}
    </PanelSection>
  );
}
