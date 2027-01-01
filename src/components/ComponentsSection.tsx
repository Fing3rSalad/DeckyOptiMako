import { t, message } from "../i18n.ts";
import { useSyncExternalStore } from "react";
import { activeProfiles, orphans } from "../state/session";
import { PanelSection, PanelSectionRow as Row, Field, ButtonItem } from "@decky/ui";
import { displayVersion, labels, parts, type Status, type Part } from "../model";
import type { Panel } from "../state/panel";
import type { Maintenance } from "../maintenance";
function MaintenanceButton({
  status,
  label,
  hint,
  busy,
  separator,
  open,
}: {
  busy: boolean;
  separator: boolean;
  status: Pick<typeof orphans, "subscribe" | "read">;
  label: string;
  hint: string;
  open: Maintenance["cleanupProfiles"];
}) {
  const empty = useSyncExternalStore(status.subscribe, status.read);
  return (
    <Row>
      <ButtonItem
        layout="below"
        disabled={busy}
        bottomSeparator={separator ? "standard" : "none"}
        description={empty ? hint : undefined}
        onClick={() => void open()}
      >
        {label}
      </ButtonItem>
    </Row>
  );
}

export function ComponentsSection({
  panel,
  info,
  available,
  running,
  busy,
  selected,
  actions,
  askReset,
}: {
  panel: Panel;
  info?: Status;
  available: Part[];
  running: boolean;
  busy: boolean;
  selected: boolean;
  actions: Maintenance;
  askReset: () => void;
}) {
  const { profile, saving } = panel;
  const { recoverMako, componentAction, cleanupProfiles, cleanupBackups, disableAll } = actions;
  return (
    <PanelSection>
      {available.map((k, i) => {
        const last = i === available.length - 1 && running && !info?.message;
        const bottomSeparator = last ? "none" : "standard";
        const v = info?.installed[k],
          next = info?.latest[k];
        const action = info?.actions[k] ?? "checking";
        const repair = k === "ref" && info?.repairRef;
        const verified = info?.lastSuccess?.[k];
        const checkOnly = action === "current" || action === "unknown";
        if (k === "mako" && info?.recoverMako)
          return (
            <Row key={k}>
              <Field label={parts[k]} description={running ? t("Ferme le jeu pour récupérer MAKO.") : t("Mise à jour interrompue.")} />
            </Row>
          );
        if (running && !checkOnly)
          return (
            <Row key={k}>
              <Field
                bottomSeparator={bottomSeparator}
                label={parts[k]}
                description={
                  repair ? t("Cache endommagé · Répare jeu fermé.") :
                  action === "checking"
                    ? t(labels.checking)
                    : action === "update"
                      ? t("MAJ dispo · Ferme le jeu.")
                      : t("Ferme le jeu pour installer.")
                }
              />
            </Row>
          );
        return (
          <Row key={k}>
            <ButtonItem
              layout="below"
              bottomSeparator={bottomSeparator}
              disabled={busy || saving || info?.checking}
              label={parts[k] + " · " + (repair || displayVersion(v) || t("Non installé"))}
              description={
                repair ? t("Cache endommagé · MAJ avec sauvegarde de la DLL.") :
                action === "unknown"
                  ? verified
                    ? t("Vérifié le {0} · {1}. Réessaie.", verified.date.split("-").reverse().join("/"), displayVersion(verified.version))
                    : t("Réessaie.")
                  : undefined
              }
              onClick={() => componentAction(k, checkOnly)}
            >
              {repair ? t("Réparer REFramework") : t(labels[action])}
              {!repair && action === "update" && next && " · " + displayVersion(next)}
            </ButtonItem>
          </Row>
        );
      })}
      {!running && info?.recoverMako && available.includes("mako") && (
        <Row>
          <ButtonItem
            layout="below"
            disabled={busy || saving || info.checking}
            onClick={() => recoverMako(info.recoverMako)}
          >
            {t("Récupérer")} {parts.mako} {displayVersion(info.recoverMako)}
          </ButtonItem>
        </Row>
      )}
      {!running && (
        <Row>
          <ButtonItem
            layout="below"
            disabled={busy || saving}
            description={t("Vérifie les anciennes copies externes d’OptiScaler et estime l’espace récupérable.")}
            onClick={() => void cleanupBackups()}
          >{t("Nettoyer les sauvegardes…")}</ButtonItem>
        </Row>
      )}
      {!selected && !running && (
        <MaintenanceButton
          status={activeProfiles}
          label={t("Désactiver toutes les intégrations")}
          hint={t("Aucune intégration active")}
          busy={busy}
          separator
          open={disableAll}
        />
      )}
      {!selected && (
        <MaintenanceButton
          status={orphans}
          label={t("Profils orphelins…")}
          hint={t("Aucun profil orphelin")}
          busy={busy}
          separator={!!info?.message}
          open={cleanupProfiles}
        />
      )}
      {profile && !running && (
        <Row>
          <ButtonItem
            layout="below"
            disabled={busy || saving}
            bottomSeparator={info?.message ? "standard" : "none"}
            onClick={askReset}
          >{t("Réinitialiser ce profil…")}</ButtonItem>
        </Row>
      )}
      {info?.message && (
        <Row>
          <Field bottomSeparator="none" label={message(info.message)} />
        </Row>
      )}
    </PanelSection>
  );
}
