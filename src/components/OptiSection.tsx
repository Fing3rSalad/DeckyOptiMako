import { t } from "../i18n.ts";
import {
  PanelSection,
  PanelSectionRow as Row,
  ToggleField,
  DropdownItem,
  Field,
} from "@decky/ui";
import { hooks, riseHook, type LiveProfile } from "../model";
import type { Panel } from "../state/panel";
import { EldenRing } from "./EldenRing";
import { Fold } from "./Layout";
import { OptiCompatibility } from "./OptiCompatibility";
export function OptiSection({
  gameName,
  profile,
  busy,
  edit,
  onMenuWillOpen,
  onMenuOpened,
  config,
  setConfig,
  refMode,
  shortcuts,
  installed,
}: {
  gameName?: string;
  profile: LiveProfile;
  busy: boolean;
  edit: Panel["edit"];
  onMenuWillOpen: () => void;
  onMenuOpened: () => void;
  config: boolean;
  setConfig: (value: boolean) => void;
  refMode: string;
  shortcuts: string;
  installed?: string;
}) {
  const ring = profile.id === "1245620";
  const rise = refMode === "rise";
  const outdated = profile.opti && profile.version && installed && profile.version !== installed;
  return (
    <PanelSection>
      <Row>
        <ToggleField
          label={ring ? t("Activer le profil Elden Ring") : t("Activer OptiScaler")}
          description={
            ring ? "ERSS-FG + OptiScaler · FSR 4.1.2 Lite" :
            outdated
              ? t("Réapplique pour utiliser ") +
                (profile.channel === "nightly" ? "Nightly" : "Stable") +
                "."
              : "FSR 4.1.2 Lite"
          }
          checked={profile.opti}
          disabled={busy}
          onChange={(opti) => edit({ opti })}
        />
      </Row>
      {ring && <Row><Field focusable={false} label={t("Notes du jeu")}
        description={t("OptiScaler (Inser) · ERSS-FG (F1)")} /></Row>}
      {profile.opti && (
        <>
          {ring && <EldenRing profile={profile} busy={busy} edit={edit} />}
          <Fold afterField label={t("Configuration")} open={config} toggle={() => setConfig(!config)} />
          {config && (
            <>
              <Row>
                <ToggleField
                  label={t("Utiliser Optiscaler Nightly")}
                  disabled={busy}
                  checked={profile.channel === "nightly"}
                  onChange={(enabled) => edit({ channel: enabled ? "nightly" : "stable" })}
                />
              </Row>
              {!rise && !ring && (
                <Row>
                  <DropdownItem
                    onMenuWillOpen={onMenuWillOpen}
                    onMenuOpened={onMenuOpened}
                    label="Hook"
                    selectedOption={profile.hook}
                    disabled={busy}
                    rgOptions={hooks.map(data => ({ data, label: data }))}
                    onChange={({ data }) => {
                      if (data !== profile.hook) edit({ hook: data });
                    }}
                  />
                </Row>
              )}
              {!ring && <Row>
                <Field
                  label={t("Raccourcis clavier")}
                  bottomSeparator={refMode ? "standard" : "none"}
                  focusable={false}
                  description={shortcuts}
                />
              </Row>}
              {refMode && (
                <Row>
                  <Field
                    label="REFramework"
                    bottomSeparator="none"
                    focusable={false}
                    description={
                      rise
                        ? "Hook " + riseHook + t(" auto · 16/10 · DLSS en jeu")
                        : t("Installé avec OptiScaler.")
                    }
                  />
                </Row>
              )}
            </>
          )}
        </>
      )}
      {gameName && <OptiCompatibility key={gameName} title={gameName} afterField={!profile.opti || config} />}
    </PanelSection>
  );
}
