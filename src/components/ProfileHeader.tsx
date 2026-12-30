import { t, message } from "../i18n.ts";
import { Children, type ReactNode } from "react";
import { PanelSection, PanelSectionRow as Row, Field, ButtonItem, ToggleField, SliderField } from "@decky/ui";
import type { SelectedGame } from "../steam";
import { appliedConfig, menuShortcuts, runtimeStatus, type Page } from "../model";
import type { Panel } from "../state/panel";
import { pick } from "../state/session";

// Decky reserves space even when a section contains no visible rows.
function ProfileRows({ children }: { children: ReactNode }) {
  return Children.toArray(children).some(Boolean) ? <PanelSection>{children}</PanelSection> : null;
}

function SummaryRows({ title, rows }: { title: string; rows: [string, ReactNode][] }) {
  return (
    <Row>
      <div style={{ padding: "8px 0", color: "var(--gpColor-White, #fff)" }}>
        <div style={{ fontWeight: 600, marginBottom: 6 }}>{title}</div>
        {rows.map(([name, value]) => (
          <div key={name} style={{ display: "flex", justifyContent: "space-between", gap: 8, fontSize: 14, lineHeight: "24px" }}>
            <span>{t(name)}</span>
            <span style={{ textAlign: "right", overflowWrap: "anywhere" }}>{value}</span>
          </div>
        ))}
      </div>
    </Row>
  );
}

export function ProfileHeader({
  bridgeHint,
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
}: {
  panel: Panel;
  bridgeHint: string;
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
}) {
  const { profile, baseline, pending, saving, msg } = panel;
  const active = baseline?.opti || baseline?.mako;
  const notice =
    msg ||
    (removalOnly
      ? active
        ? t("Jeu absent. Désactive les composants puis applique, ou réinitialise ce profil.")
        : profile?.unconfirmed
          ? t("Réapplique pour confirmer les options Steam.")
          : t("Jeu absent. Aucun composant actif.")
      : warning || profile?.note);
  const { indicators, makoIssue } = runtimeStatus(profile, running, page);
  const config = appliedConfig(baseline, running && !native && !removalOnly, page);
  const showOptiHint = native ? running || !baseline?.opti : running && !baseline?.opti;

  return (
    <ProfileRows>
      {indicators.length > 0 && (
        <SummaryRows title={t("Indicateurs de fonctionnement")} rows={indicators.map(([name, seen]) => [
          name,
          seen ? (
            <><span style={{ color: "#8de4ae" }}>✓</span> {name === "Rendu FSR" ? t("Détecté") : t("Chargé")}</>
          ) : t("Non détecté"),
        ])} />
      )}
      {config.length > 0 && <SummaryRows title={t("Configuration appliquée")} rows={config} />}
      {bridgeHint && (
        <Row>
          <Field label="UnityUpscalerBridge" description={bridgeHint} focusable={false} />
        </Row>
      )}
      {bridgeHint && profile?.urpScale !== undefined && (
        <Row>
          <SliderField
            label={t("Échelle de rendu · {0} %", profile.urpScale)}
            description={running && !profile.urpLive ? t("Ferme le jeu et réapplique le profil OptiScaler.")
              : panel.scalePending ? t("Envoi au bridge…")
              : panel.scaleStatus ? message(panel.scaleStatus)
              : profile.urpScale === 100 ? t("À 100 %, le jeu contrôle la résolution.")
              : t("Estimation sur cet écran · {0} × {1} → {2} × {3}",
                  Math.round(screen.width * profile.urpScale / 100), Math.round(screen.height * profile.urpScale / 100),
                  screen.width, screen.height)}
            disabled={busy || (running && !profile.urpLive)}
            min={50} max={100} step={5} minimumDpadGranularity={5}
            notchCount={11} notchTicksVisible showValue={false}
            value={profile.urpScale}
            onChange={(v) => panel.changeScale(Math.round(v / 5) * 5)}
          />
        </Row>
      )}
      {config.length > 0 && <SummaryRows title={t("Raccourcis clavier")} rows={menuShortcuts(baseline?.refMode)} />}
      {!selected && (
        <Row>
          <ButtonItem layout="below" disabled={pending || listing} onClick={chooseGame}>
            {listing ? t("Chargement…") : t("Choisir un jeu")}
          </ButtonItem>
        </Row>
      )}
      {selected?.source === "picked" && (
        <Row>
          <ButtonItem layout="below" disabled={pending} onClick={() => pick(null)}>{t("Fermer le profil")}</ButtonItem>
        </Row>
      )}
      {dirty && (
        <Row>
          <ButtonItem
            layout="below"
            disabled={busy || saving || !!missing}
            description={
              missing
                ? t("Installe les éléments manquants dans le panneau Composants.")
                : profile?.opti
                  ? t("Jeux solo compatibles uniquement. Évite les jeux avec anti-triche.")
                  : undefined
            }
            onClick={applyProfile}
          >
            {pending
              ? t("Patiente…")
              : baseline?.repair && (profile?.opti || profile?.mako)
                ? t("Réparer le profil")
                : t("Appliquer au jeu")}
          </ButtonItem>
        </Row>
      )}
      {notice && (
        <Row>
          <Field label={message(notice)} />
        </Row>
      )}
      {removalOnly && profile && baseline && active && (
        <Row>
          <ToggleField
            label={
              baseline.opti && baseline.mako
                ? t("Activer OptiScaler et MAKO")
                : baseline.opti
                  ? t("Activer OptiScaler")
                  : t("Activer MAKO")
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
            label={t("Activer OptiScaler")}
            description={t("Version Linux détectée. Désactive OptiScaler pour retirer les fichiers Windows.")}
            checked={profile.opti}
            disabled={busy}
            onChange={(opti) => panel.edit({ opti })}
          />
        </Row>
      )}
      {profile && !removalOnly && page === "Framegen" && running && !showMako && (
        <Row>
          <Field bottomSeparator="none" label={(makoIssue && message(makoIssue)) || (profile.mako ? t("MAKO n’est pas chargé pour ce jeu.") : t("Ferme le jeu pour activer MAKO."))} />
        </Row>
      )}
      {profile && !removalOnly && page === "Upscaling" && showOptiHint && (
        <Row>
          <Field bottomSeparator="none" label={
            native ? t("OptiScaler nécessite la version Windows du jeu sous Proton.")
              : t("Ferme le jeu pour activer OptiScaler.")
          } />
        </Row>
      )}
    </ProfileRows>
  );
}
