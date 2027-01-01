import { t } from "../i18n.ts";
import { ProfileChoice } from "./ProfileChoice";
import { DropdownItem, Field, PanelSection, PanelSectionRow as Row, ToggleField, SliderField } from "@decky/ui";
import type { ReactNode } from "react";
import {
  hasFramegen,
  factors,
  generationTypes,
  boostOptions,
  shortChoice,
  controlOptions,
  partitionRange,
  partitionHint,
  canSmoothCadence,
  reserves,
  modeOptions,
  fps,
  type LiveProfile,
  type Profile,
  type Tuning,
} from "../model";
import type { Panel } from "../state/panel";
import { Fold } from "./Layout";
import { MakoLaunchOptions } from "./MakoLaunchOptions";

function buttonValue(data: string) {
  const short = shortChoice(data);
  return short ? () => t(short) : undefined;
}

// Inline Decky controls reserve the right column for the button, even below it.
function DescribedRow({ children, description }: { children: ReactNode; description: string }) {
  return (
    <Row>
      <div style={{ width: "100%", minWidth: 0 }}>
        {children}
        <Field
          description={description}
          focusable={false}
          padding="standard"
          bottomSeparator="standard"
        />
      </div>
    </Row>
  );
}

export function MakoSection({
  profile,
  running,
  busy,
  edit,
  onMenuWillOpen,
  onMenuOpened,
  advanced,
  setAdvanced,
}: {
  profile: LiveProfile;
  running: boolean;
  busy: boolean;
  edit: Panel["edit"];
  onMenuWillOpen: () => void;
  onMenuOpened: () => void;
  advanced: boolean;
  setAdvanced: (value: boolean) => void;
}) {
  const { settings } = profile;
  const partitioned = settings.realFps > 0;
  const range = partitionRange(settings, profile.outputLimit);
  function changeMako(changes: Partial<Pick<Profile, "factor" | "mode">>, settings: Partial<Tuning> = {}) {
    if (!profile.id || !profile.mako || busy) return;
    edit(changes, settings, true);
  }

  return (
    <PanelSection>
      {!running && (
        <Row>
          <ToggleField
            label={t("Génération MAKO")}
            checked={hasFramegen(profile)}
            disabled={busy}
            onChange={(fg) => edit({ mako: fg || settings.scaler || settings.shaders }, { scalerOnly: !fg && (settings.scaler || settings.shaders) })}
          />
        </Row>
      )}
      {running && settings.scalerOnly && (
        <Row><Field label={t("Ferme le jeu pour activer la génération.")} /></Row>
      )}
      {hasFramegen(profile) && (
        <>
          <Row>
            <ProfileChoice
              label={t("Type de génération")}
              selectedOption={partitioned ? "partitioned" : settings.adaptive ? "adaptive" : "fixed"}
              disabled={busy}
              rgOptions={generationTypes}
              onChange={({ data }) => changeMako({}, {
                adaptive: data === "adaptive",
                realFps: data === "partitioned" ? range.value : 0,
              })}
            />
          </Row>
          {partitioned && (
            <Row>
              <ToggleField
                label={t("Suspendre la génération")}
                checked={!profile.factor}
                disabled={busy}
                onChange={(paused) => changeMako({ factor: paused ? 0 : 2 })}
              />
            </Row>
          )}
          {partitioned && profile.refreshEstimated && (
            <Row>
              <SliderField
                label={t("Fréquence estimée · {0} Hz", settings.refresh)}
                description={t("Hz pour le calcul des FPS uniquement.")}
                min={fps.targetMin}
                max={fps.targetMax}
                step={1}
                minimumDpadGranularity={1}
                showValue={false}
                disabled={busy}
                value={settings.refresh}
                onChange={(refresh) => {
                  if (refresh !== settings.refresh) changeMako({}, { refresh });
                }}
              />
            </Row>
          )}
          {partitioned ? (
            <Row>
              <SliderField
                label={profile.factor ? t("Cible réelle · ") + range.value + " FPS" : t("Génération en pause")}
                description={[
                  settings.realFps !== range.value && t("Mémorisé · {0} FPS.", settings.realFps),
                  profile.factor ? partitionHint(range, range.max + 1 < settings.refresh) : t("Reprise · {0} FPS.", range.value),
                ].filter(Boolean).join(" ")}
                min={range.min}
                max={range.max}
                step={1}
                minimumDpadGranularity={1}
                showValue={false}
                disabled={busy || !profile.factor || range.min === range.max}
                value={range.value}
                onChange={(n) => {
                  if (profile.factor && n !== range.value) changeMako({}, { realFps: n });
                }}
              />
            </Row>
          ) : (
            <Row>
              <SliderField
                label={profile.settings.adaptive ? t("Multiplicateur max.") : t("Multiplicateur")}
                description={profile.factor === 0 ? t("Génération en pause") : undefined}
                min={1}
                max={factors.length}
                step={1}
                notchCount={factors.length}
                notchLabels={factors}
                notchTicksVisible={false}
                disabled={busy}
                value={profile.factor || 1}
                showValue={false}
                onChange={(n) => changeMako({ factor: n === 1 ? 0 : n })}
              />
            </Row>
          )}
          {profile.settings.adaptive && (
            <Row>
              <SliderField
                label={t("Cible FPS · ") + profile.settings.target}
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
          {!partitioned && !settings.adaptive && (
            <Row>
              <SliderField
                label={t("FPS réels max. · ") + (profile.settings.cap ? profile.settings.cap + " FPS" : t("Off"))}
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
          )}
          <Row>
            <DropdownItem
              onMenuWillOpen={onMenuWillOpen}
              onMenuOpened={onMenuOpened}
              label={t("Mode MAKO")}
              selectedOption={profile.mode}
              renderButtonValue={buttonValue(profile.mode)}
              disabled={busy}
              rgOptions={modeOptions.map(({ data, label }) => ({ data, label: t(label) }))}
              onChange={({ data }) => {
                if (data !== profile.mode) changeMako({ mode: data });
              }}
            />
          </Row>
          <Fold afterField label={t("Réglages avancés")} open={advanced} toggle={() => setAdvanced(!advanced)} />
          {advanced && (
            <>
              {!running && (
                <Row>
                  <ToggleField
                    label={t("Compatibilité HDR")}
                    checked={profile.hdr}
                    disabled={busy}
                    onChange={(hdr) => edit({ hdr })}
                  />
                </Row>
              )}
              {!running && (
                <DescribedRow description={t("OpenGL via Vulkan. Blocages possibles.")}>
                  <ToggleField
                    label={t("Compatibilité OpenGL (Zink)")}
                    bottomSeparator="none"
                    checked={profile.zink}
                    disabled={busy}
                    onChange={(zink) => edit({ zink })}
                  />
                </DescribedRow>
              )}
              {!running && <MakoLaunchOptions checked={settings.fp16} busy={busy} edit={edit} />}
              {canSmoothCadence(settings) && (
                <DescribedRow description={t("Plus fluide, latence possible.")}>
                  <ToggleField
                    label={t("Cadence lissée")}
                    bottomSeparator="none"
                    checked={settings.smooth}
                    disabled={busy}
                    onChange={(smooth) => changeMako({}, { smooth })}
                  />
                </DescribedRow>
              )}
              <Row>
                <DropdownItem
                  onMenuWillOpen={onMenuWillOpen}
                  onMenuOpened={onMenuOpened}
                  label={t("Lissage des mouvements")}
                  description={t("Utile sous 45 FPS réels. Flou possible.")}
                  selectedOption={settings.boost}
                  renderButtonValue={buttonValue(settings.boost)}
                  disabled={busy}
                  rgOptions={boostOptions.map(({ data, label }) => ({ data, label: t(label) }))}
                  onChange={({ data }) => changeMako({}, { boost: data })}
                />
              </Row>
              {controlOptions.map(({ key, label, inputs }) => (
                <Row key={key}>
                  <DropdownItem
                    onMenuWillOpen={onMenuWillOpen}
                    onMenuOpened={onMenuOpened}
                    label={t(label)}
                    description={t("Traînées ↓ · Charge GPU ↑")}
                    selectedOption={settings[key]}
                    renderButtonValue={buttonValue(settings[key])}
                    disabled={busy}
                    rgOptions={Object.entries(inputs).map(([data, label]) => ({ data, label: t(label) }))}
                    onChange={({ data }) => changeMako({}, { [key]: data })}
                  />
                </Row>
              ))}
              <Row>
                <DropdownItem
                  onMenuWillOpen={onMenuWillOpen}
                  onMenuOpened={onMenuOpened}
                  label={t("Réserve GPU")}
                  description={t("Baisse les FPS réels pour libérer du GPU.")}
                  bottomSeparator="none"
                  selectedOption={settings.reserve}
                  disabled={busy}
                  rgOptions={reserves.map(({ data, label }) => ({ data, label: t(label) }))}
                  onChange={({ data }) => changeMako({}, { reserve: data })}
                />
              </Row>
            </>
          )}
        </>
      )}
    </PanelSection>
  );
}
