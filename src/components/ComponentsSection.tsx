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
  const { restoreVersion, componentAction, cleanupProfiles, disableAll } = actions;
  return (
    <PanelSection>
      {available.map((k, i) => {
        const last = i === available.length - 1 && (running || (selected && !profile)) && !info?.message;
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
                  repair ? t("Cache endommagé. Ferme le jeu pour réparer REFramework.") :
                  action === "checking"
                    ? t(labels.checking)
                    : action === "update"
                      ? t("Mise à jour disponible. Ferme le jeu pour l’installer.")
                      : t("Ferme le jeu pour installer ce composant.")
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
                repair ? t("Cache endommagé. La dernière version sera téléchargée et la DLL divergente conservée.") :
                action === "unknown"
                  ? verified
                    ? t("Dernière vérification réussie le {0} · {1}. Clique pour réessayer.", verified.date.split("-").reverse().join("/"), displayVersion(verified.version))
                    : t("Clique pour réessayer.")
                  : (action === "update" ? t("Version disponible : ") + displayVersion(next) + ". " : "") +
                    (k === "opti" || k === "nightly"
                      ? t("FSR 4.1.2 Lite · Réapplique les profils concernés après mise à jour.")
                      : k === "patcher"
                        ? t("Automatique avec OptiScaler. Après mise à jour, réapplique les profils concernés.")
                        : k === "ref"
                          ? t("Version universelle non-VR · Réapplique ensuite les profils concernés.")
                          : t("Moteur partagé avec MAKO. Les profils existants sont conservés."))
              }
              onClick={() => componentAction(k, checkOnly)}
            >
              {repair ? t("Réparer REFramework") : t(labels[action])}
            </ButtonItem>
          </Row>
        );
      })}
      {!running &&
        available.map((kind) => {
          const prior = info?.previous?.[kind];
          const recover = kind === "mako" && !!info?.recoverMako;
          if (!prior || (!recover && prior === info?.installed[kind])) return null;
          return (
            <Row key={"previous-" + kind}>
              <ButtonItem
                layout="below"
                disabled={busy || saving || info?.checking}
                onClick={() => restoreVersion(kind, prior, recover)}
              >
                {recover ? t("Récupérer") : t("Revenir à")} {parts[kind]} {displayVersion(prior)}
              </ButtonItem>
            </Row>
          );
        })}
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
