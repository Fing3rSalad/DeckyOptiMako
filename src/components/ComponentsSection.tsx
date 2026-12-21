import { useSyncExternalStore } from "react";
import { activeProfiles, orphans } from "../state/session";
import { PanelSection, PanelSectionRow as Row, Field, DropdownItem, ButtonItem } from "@decky/ui";
import { labels, parts, type Status, type Part } from "../model";
import type { Panel } from "../state/panel";
import { Fold } from "./Layout";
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
        description={empty ? <span style={{ fontSize: "12px" }}>{hint}</span> : undefined}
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
  showParts,
  expand,
  running,
  busy,
  selected,
  actions,
  askReset,
}: {
  panel: Panel;
  info?: Status;
  available: Part[];
  showParts: boolean;
  expand: (value: boolean) => void;
  running: boolean;
  busy: boolean;
  selected: boolean;
  actions: Maintenance;
  askReset: () => void;
}) {
  const { profile, saving } = panel;
  const { restoreVersion, componentAction, cleanupProfiles, disableAll } = actions;
  const channel = info?.installed.opti?.startsWith("nightly-") ? "nightly" : "stable";
  const hasUpdate = available.some((k) => info?.actions[k] === "update");
  return (
    <PanelSection>
      <Fold label="Composants" open={showParts} update={hasUpdate} toggle={() => expand(!showParts)} />
      {showParts && (
        <>
          {!running && info && available.includes("opti") && (
            <Row>
              <DropdownItem
                label="Canal OptiScaler"
                menuLabel="Canal OptiScaler"
                disabled={busy || saving || info.busy || info.checking}
                selectedOption={channel}
                rgOptions={[
                  { label: "Stable", data: "stable" },
                  { label: "Nightly", data: "nightly" },
                ]}
                onChange={(option) => {
                  if (option.data !== channel) actions.changeChannel(String(option.data));
                }}
              />
            </Row>
          )}
          {available.map((k, i) => {
            const last = i === available.length - 1 && (running || (selected && !profile)) && !info?.message;
            const bottomSeparator = last ? "none" : "standard";
            const v = info?.installed[k],
              next = info?.latest[k];
            const action = info?.actions[k] ?? "checking";
            const checkOnly = action === "current" || action === "unknown";
            if (running && !checkOnly)
              return (
                <Row key={k}>
                  <Field
                    bottomSeparator={bottomSeparator}
                    label={parts[k]}
                    description={
                      action === "checking"
                        ? labels.checking
                        : action === "update"
                          ? "Mise à jour disponible. Ferme le jeu pour l’installer."
                          : "Ferme le jeu pour installer ce composant."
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
                  label={parts[k] + " · " + (v || "Non installé")}
                  description={
                    action === "unknown"
                      ? "Clique pour réessayer."
                      : (action === "update" ? "Version disponible : " + next + ". " : "") +
                        (k === "opti"
                          ? "FSR 4.1.2 Lite · Réapplique les profils à migrer."
                          : k === "patcher"
                            ? "Automatique avec OptiScaler. Après mise à jour, réapplique les profils concernés."
                            : k === "ref"
                              ? "Version universelle non-VR · Réapplique ensuite les profils concernés."
                              : "Moteur partagé avec MAKO. Les profils existants sont conservés.")
                  }
                  onClick={() => componentAction(k, checkOnly)}
                >
                  {labels[action]}
                </ButtonItem>
              </Row>
            );
          })}
        </>
      )}
      {showParts &&
        !running &&
        available.map((kind) => {
          const prior = info?.previous?.[kind];
          if (kind === "opti" && prior?.startsWith("nightly-") !== (channel === "nightly")) return null;
          if (!prior || prior === info?.installed[kind]) return null;
          return (
            <Row key={"previous-" + kind}>
              <ButtonItem
                layout="below"
                disabled={busy || saving || info?.checking}
                onClick={() => restoreVersion(kind, prior)}
              >
                Revenir à {parts[kind]} {prior}
              </ButtonItem>
            </Row>
          );
        })}
      {showParts && !selected && !running && (
        <MaintenanceButton
          status={activeProfiles}
          label="Désactiver toutes les intégrations"
          hint="Aucune intégration active"
          busy={busy}
          separator
          open={disableAll}
        />
      )}
      {showParts && !selected && (
        <MaintenanceButton
          status={orphans}
          label="Profils orphelins…"
          hint="Aucun profil orphelin"
          busy={busy}
          separator={!!info?.message}
          open={cleanupProfiles}
        />
      )}
      {showParts && profile && !running && (
        <Row>
          <ButtonItem
            layout="below"
            disabled={busy || saving}
            bottomSeparator={info?.message ? "standard" : "none"}
            onClick={askReset}
          >
            Réinitialiser ce profil…
          </ButtonItem>
        </Row>
      )}
      {info?.message && (
        <Row>
          <Field bottomSeparator="none" label={info.message} />
        </Row>
      )}
    </PanelSection>
  );
}
