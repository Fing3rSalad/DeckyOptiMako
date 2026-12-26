import { ProfileDropdown } from "./ProfileDropdown";
import { PanelSection, PanelSectionRow as Row, ToggleField, SliderField } from "@decky/ui";
import {
  factors,
  reserves,
  modeOptions,
  fps,
  reserveStep,
  type LiveProfile,
  type Profile,
  type Tuning,
} from "../model";
import type { Panel } from "../state/panel";
import { Fold } from "./Layout";
export function MakoSection({
  profile,
  running,
  busy,
  edit,
  advanced,
  setAdvanced,
}: {
  profile: LiveProfile;
  running: boolean;
  busy: boolean;
  edit: Panel["edit"];
  advanced: boolean;
  setAdvanced: (value: boolean) => void;
}) {
  function changeMako(changes: Partial<Pick<Profile, "factor" | "mode">>, settings: Partial<Tuning> = {}) {
    if (!profile.id || !profile.mako || busy) return;
    edit(changes, settings, true);
  }

  return (
    <PanelSection>
      {!running && (
        <Row>
          <ToggleField
            label="Activer MAKO"
            checked={profile.mako}
            disabled={busy}
            onChange={(mako) => edit({ mako })}
          />
        </Row>
      )}
      {profile.mako && (
        <>
          <Row>
            <ToggleField
              label="Mode adaptatif"
              checked={profile.settings.adaptive}
              disabled={busy}
              onChange={(adaptive) => changeMako({}, { adaptive })}
            />
          </Row>
          <Row>
            <SliderField
              label={profile.settings.adaptive ? "Multiplicateur max." : "Multiplicateur"}
              description={profile.factor === 0 ? "Génération en pause" : undefined}
              min={1}
              max={factors.length}
              step={1}
              notchCount={factors.length}
              notchLabels={factors}
              notchTicksVisible
              disabled={busy}
              value={profile.factor || 1}
              showValue={false}
              onChange={(n) => changeMako({ factor: n === 1 ? 0 : n })}
            />
          </Row>
          {profile.settings.adaptive && (
            <Row>
              <SliderField
                label={"Cible FPS · " + profile.settings.target}
                min={fps.targetMin}
                max={fps.targetMax}
                step={1}
                minimumDpadGranularity={1}
                showValue={false}
                disabled={busy}
                value={profile.settings.target}
                onChange={(target) => changeMako({}, { target })}
              />
            </Row>
          )}
          <Row>
            <ProfileDropdown
              app={profile.id}
              label="Mode MAKO"
              menuLabel="Mode MAKO"
              renderButtonValue={(value) => (value === "Performance maximale" ? "Perf. maximale" : value)}
              selectedOption={profile.mode}
              disabled={busy}
              rgOptions={modeOptions}
              onChange={(o) => changeMako({ mode: String(o.data) })}
            />
          </Row>
          <Fold afterField label="Réglages avancés" open={advanced} toggle={() => setAdvanced(!advanced)} />
          {advanced && (
            <>
              <Row>
                <SliderField
                  label={"FPS réels max. · " + (profile.settings.cap ? profile.settings.cap + " FPS" : "Off")}
                  min={fps.off}
                  max={fps.capMax}
                  step={1}
                  minimumDpadGranularity={1}
                  showValue={false}
                  disabled={busy}
                  value={Math.max(fps.off, profile.settings.cap)}
                  onChange={(n) => changeMako({}, { cap: n === fps.off ? 0 : n })}
                />
              </Row>
              <Row>
                <SliderField
                  label="Réserve GPU"
                  bottomSeparator={running ? "none" : "standard"}
                  min={0}
                  max={reserves.length - 1}
                  step={1}
                  notchCount={reserves.length}
                  notchLabels={reserves}
                  notchTicksVisible
                  showValue={false}
                  disabled={busy}
                  value={profile.settings.reserve / reserveStep}
                  onChange={(n) => changeMako({}, { reserve: n * reserveStep })}
                />
              </Row>
              {!running && (
                <Row>
                  <ToggleField
                    label="Compatibilité OpenGL (Zink)"
                    description="Utilise Vulkan pour les jeux OpenGL comme Minecraft Java. Peut provoquer des blocages."
                    checked={profile.zink}
                    disabled={busy}
                    onChange={(zink) => edit({ zink })}
                  />
                </Row>
              )}
              {!running && (
                <Row>
                  <ToggleField
                    label="Compatibilité HDR"
                    bottomSeparator="none"
                    checked={profile.hdr}
                    disabled={busy}
                    onChange={(hdr) => edit({ hdr })}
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
