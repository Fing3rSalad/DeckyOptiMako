import { t } from "../i18n.ts";
import { ProfileChoice } from "./ProfileChoice";
import { Field, PanelSection, PanelSectionRow as Row, ToggleField, SliderField } from "@decky/ui";
import type { ReactNode } from "react";
import {
  factors,
  generationTypes,
  boostOptions,
  controlOptions,
  partitionRange,
  partitionHint,
  canSmoothCadence,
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
            label={t("Activer MAKO")}
            checked={profile.mako}
            disabled={busy}
            onChange={(mako) => edit({ mako })}
          />
        </Row>
      )}
      {profile.mako && (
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
                description={t("Indique la fréquence de l’écran pour le calcul des FPS. Ce réglage ne modifie pas l’affichage.")}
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
                  settings.realFps !== range.value && t("Préférence conservée · {0} FPS.", settings.realFps),
                  profile.factor ? partitionHint(range, range.max + 1 < settings.refresh) : t("Cible à la reprise · {0} FPS.", range.value),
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
                notchTicksVisible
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
            <ProfileChoice
              label={t("Mode MAKO")}
              selectedOption={profile.mode}
              disabled={busy}
              rgOptions={modeOptions}
              onChange={(o) => changeMako({ mode: String(o.data) })}
            />
          </Row>
          <Fold afterField label={t("Réglages avancés")} open={advanced} toggle={() => setAdvanced(!advanced)} />
          {advanced && (
            <>
              {canSmoothCadence(settings) && (
                <DescribedRow description={t("Régularise l’affichage des images, au risque de réduire la réactivité.")}>
                  <ToggleField
                    label={t("Cadence lissée")}
                    bottomSeparator="none"
                    checked={settings.smooth}
                    disabled={busy}
                    onChange={(smooth) => changeMako({}, { smooth })}
                  />
                </DescribedRow>
              )}
              <DescribedRow description={t("Fluidifie les mouvements, surtout sous 45 FPS réels. Les niveaux élevés peuvent réduire la netteté en mouvement.")}>
                <ProfileChoice
                  label={t("Lissage des mouvements")}
                  bottomSeparator="none"
                  selectedOption={settings.boost}
                  disabled={busy}
                  rgOptions={boostOptions}
                  onChange={({ data }) => changeMako({}, { boost: String(data) })}
                />
              </DescribedRow>
              {controlOptions.map(({ key, label, inputs }) => (
                <DescribedRow
                  key={key}
                  description={key === "camera"
                    ? t("Réduit les traînées lors des rotations de caméra. Peut augmenter légèrement la charge GPU.")
                    : t("Réduit les traînées lors des arrêts et changements de direction du personnage. Peut augmenter légèrement la charge GPU.")}
                >
                  <ProfileChoice
                    label={label}
                    bottomSeparator="none"
                    selectedOption={settings[key]}
                    disabled={busy}
                    rgOptions={Object.entries(inputs).map(([data, label]) => ({ data, label }))}
                    onChange={(o) => changeMako({}, { [key]: String(o.data) })}
                  />
                </DescribedRow>
              ))}
              <Row>
                <SliderField
                  label={t("Réserve GPU")}
                  description={t("Réduit automatiquement les FPS réels pour préserver une marge de puissance GPU pour la génération d'images.")}
                  bottomSeparator={running ? "none" : "standard"}
                  min={0}
                  max={reserves.length - 1}
                  step={1}
                  notchCount={reserves.length}
                  notchLabels={reserves.map(tick => ({ ...tick, label: t(tick.label) }))}
                  notchTicksVisible
                  showValue={false}
                  disabled={busy}
                  value={profile.settings.reserve / reserveStep}
                  onChange={(n) => changeMako({}, { reserve: n * reserveStep })}
                />
              </Row>
              {!running && (
                <DescribedRow description={t("Utilise Vulkan pour les jeux OpenGL comme Minecraft Java. Peut provoquer des blocages.")}>
                  <ToggleField
                    label={t("Compatibilité OpenGL (Zink)")}
                    bottomSeparator="none"
                    checked={profile.zink}
                    disabled={busy}
                    onChange={(zink) => edit({ zink })}
                  />
                </DescribedRow>
              )}
              {!running && (
                <Row>
                  <ToggleField
                    label={t("Compatibilité HDR")}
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
