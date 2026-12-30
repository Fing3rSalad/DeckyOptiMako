import { t } from "../i18n.ts";
import {
  PanelSection,
  PanelSectionRow as Row,
  ToggleField,
  SliderField,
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
              ? t("Réapplique le profil pour utiliser ") +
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
        description={t("Inser pour OptiScaler · F1 pour ERSS-FG")} /></Row>}
      {profile.opti && (
        <>
          {ring && <EldenRing profile={profile} busy={busy} edit={edit} />}
          <Fold afterField label={t("Configuration")} open={config} toggle={() => setConfig(!config)} />
          {config && (
            <>
              <Row>
                <ToggleField
                  label={t("Utiliser Nightly")}
                  description={t("Désactive cette option pour utiliser Stable.")}
                  disabled={busy}
                  checked={profile.channel === "nightly"}
                  onChange={(enabled) => edit({ channel: enabled ? "nightly" : "stable" })}
                />
              </Row>
              {!rise && !ring && (
                <Row>
                  <SliderField
                    label={"Hook · " + profile.hook}
                    disabled={busy}
                    min={0}
                    max={hooks.length - 1}
                    step={1}
                    notchCount={hooks.length}
                    notchTicksVisible
                    showValue={false}
                    value={hooks.indexOf(profile.hook)}
                    onChange={(n) => edit({ hook: hooks[n] })}
                  />
                </Row>
              )}
              {!ring && <Row>
                <Field
                  label={t("DirectX 12 · DirectX 11 expérimental")}
                  bottomSeparator={refMode ? "standard" : "none"}
                  focusable={false}
                  description={t("Par défaut, ") + shortcuts + "."}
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
                        ? "Hook " + riseHook + t(" automatique · Correctif 16/10. Sélectionne DLSS en jeu.")
                        : t("Installation automatique avec OptiScaler.")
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
