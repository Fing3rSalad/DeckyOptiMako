import { ProfileDropdown } from "./ProfileDropdown";
import {
  PanelSection,
  PanelSectionRow as Row,
  ToggleField,
  SliderField,
  Field,
} from "@decky/ui";
import { hooks, riseHook, type LiveProfile } from "../model";
import type { Panel } from "../state/panel";
import { Fold } from "./Layout";
export function OptiSection({
  profile,
  busy,
  edit,
  config,
  setConfig,
  refMode,
  shortcuts,
  installed,
}: {
  profile: LiveProfile;
  busy: boolean;
  edit: Panel["edit"];
  config: boolean;
  setConfig: (value: boolean) => void;
  refMode: string;
  shortcuts: string;
  installed?: string;
}) {
  const rise = refMode === "rise";
  const outdated = profile.opti && profile.version && installed && profile.version !== installed;
  return (
    <PanelSection>
      <Row>
        <ToggleField
          label="Activer OptiScaler"
          description={
            outdated
              ? "Réapplique le profil pour utiliser " +
                (profile.channel === "nightly" ? "Nightly" : "Stable") +
                "."
              : "FSR 4.1.2 Lite"
          }
          checked={profile.opti}
          disabled={busy}
          onChange={(opti) => edit({ opti })}
        />
      </Row>
      {profile.opti && (
        <>
          <Fold afterField label="Configuration" open={config} toggle={() => setConfig(!config)} />
          {config && (
            <>
              <Row>
                <ProfileDropdown
                  app={profile.id}
                  label="Canal"
                  menuLabel="Canal OptiScaler"
                  disabled={busy}
                  selectedOption={profile.channel}
                  rgOptions={[
                    { label: "Stable", data: "stable" },
                    { label: "Nightly", data: "nightly" },
                  ]}
                  onChange={(option) => edit({ channel: option.data === "nightly" ? "nightly" : "stable" })}
                />
              </Row>
              {!rise && (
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
              <Row>
                <Field
                  label="DirectX 12 · DirectX 11 expérimental"
                  bottomSeparator={refMode ? "standard" : "none"}
                  focusable={false}
                  description={"Par défaut, " + shortcuts + "."}
                />
              </Row>
              {refMode && (
                <Row>
                  <Field
                    label="REFramework"
                    bottomSeparator="none"
                    focusable={false}
                    description={
                      rise
                        ? "Hook " + riseHook + " automatique · Correctif 16/10. Sélectionne DLSS en jeu."
                        : "Installation automatique avec OptiScaler."
                    }
                  />
                </Row>
              )}
            </>
          )}
        </>
      )}
    </PanelSection>
  );
}
