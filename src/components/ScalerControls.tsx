import { PanelSectionRow as Row, SliderField, ToggleField } from "@decky/ui";
import { t } from "../i18n.ts";
import { formatScale, type LiveProfile } from "../model";
import type { Panel } from "../state/panel";
import { MakoLaunchOptions } from "./MakoLaunchOptions";

export function ScalerControls({ profile, busy, edit, running = false }: {
  profile: LiveProfile;
  busy: boolean;
  edit: Panel["edit"];
  running?: boolean;
}) {
  const { settings } = profile;
  return (
    <>
      {running && profile.spatial?.nativeFallback && (
        <Row><div style={{ color: "#ffc46b", fontSize: "13px" }}>
          {profile.spatial.fp16Unavailable
            ? t("Mode natif · FP16 indisponible. Désactive FP16 et réapplique le profil, jeu fermé.")
            : t("Mode natif actif à la place de MAKO Scaler.")}
        </div></Row>
      )}
      {!running && (
        <Row>
          <ToggleField
            label={t("Suréchantillonnage")}
            description={!settings.autoScale && settings.scaleTenths !== 20
              ? t("Ancien facteur conservé · {0}. Modifier ce réglage le remplace par 2×.", formatScale(settings.scaleTenths / 10))
              : t("Désactivé · jusqu’à 2× dans la limite de la cible Gamescope. Activé · 2× même au-delà, avec un coût GPU accru.")}
            checked={!settings.autoScale && settings.supersampling} disabled={busy}
            onChange={(supersampling) => edit({}, { supersampling, autoScale: false, scaleTenths: 20 })}
          />
        </Row>
      )}
      <Row>
        <SliderField
          label={t("Netteté · {0} %", settings.sharpness)}
          min={0} max={100} step={1} minimumDpadGranularity={1} showValue={false}
          value={settings.sharpness} disabled={busy}
          onChange={(sharpness) => edit({}, { sharpness }, running)}
        />
      </Row>
      <Row>
        <ToggleField
          label={t("SMAA avant agrandissement")}
          description={t("À la résolution du jeu. SDR uniquement")}
          checked={settings.smaa} disabled={busy}
          onChange={(smaa) => edit({}, { smaa }, running)}
        />
      </Row>
      {!running && <MakoLaunchOptions checked={settings.fp16} busy={busy} edit={edit} />}
      {!running && settings.scalerOnly && (
        <>
          <Row><ToggleField label={t("Compatibilité HDR")} checked={profile.hdr} disabled={busy}
            onChange={(hdr) => edit({ hdr })} /></Row>
          <Row><ToggleField label={t("Compatibilité OpenGL (Zink)")} checked={profile.zink} disabled={busy}
            onChange={(zink) => edit({ zink })} /></Row>
        </>
      )}
    </>
  );
}
