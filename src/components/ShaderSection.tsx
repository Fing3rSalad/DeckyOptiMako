import { useState } from "react";
import { menuGuard } from "../menuGuard";
import { DropdownItem, Field, PanelSection, PanelSectionRow as Row, SliderField, ToggleField } from "@decky/ui";
import { t } from "../i18n.ts";
import { currentLook, selectShaders, shaderPresets, switchLook, type LiveProfile } from "../model";
import type { Panel } from "../state/panel";

function intensityTip(preset: string) {
  switch (preset) {
    case "natural": return t("Relève légèrement le contraste et les couleurs.");
    case "vivid": return t("Rend les couleurs plus éclatantes.");
    case "detail": return t("Accentue les détails et les contours.");
    case "soft-hdr":
    case "hdr": return t("Renforce le contraste entre ombres et lumières.");
    case "cinema": return t("Renforce le contraste et atténue les couleurs.");
    case "cel": return t("Accentue les contours et les aplats de couleur.");
    default: return undefined;
  }
}

export function ShaderSection({ profile, busy, edit, running, onMenuWillOpen, onMenuOpened }: {
  profile: LiveProfile;
  busy: boolean;
  edit: Panel["edit"];
  running: boolean;
  onMenuWillOpen: () => void;
  onMenuOpened: () => void;
}) {
  const { settings: s } = profile;
  const [aaMenu] = useState(() => menuGuard());
  const [presetMenu] = useState(() => menuGuard());
  if (running && !s.shaders)
    return <PanelSection><Row><Field label={t("Ferme le jeu pour activer les shaders.")} /></Row></PanelSection>;

  const menu = { disabled: busy, onMenuOpened };
  const selected = currentLook(s);
  const tip = intensityTip(selected);
  const options: { data: string; label: string }[] = shaderPresets.map(({ data, label }) => ({ data, label: t(label) }));
  if (selected === "custom") options.push({ data: selected, label: t("Personnalisé") });

  return <PanelSection>
    {!running && <Row><ToggleField label={t("Activer les shaders")}
      description={t("Réglables en jeu, avec ou sans génération et agrandissement.")}
      checked={s.shaders} disabled={busy} onChange={on => edit(selectShaders(profile, on))} /></Row>}
    {running && profile.shaderLayer === false && <Row><Field label={t("Shaders non détectés")} /></Row>}
    {s.shaders && <>
      <Row><DropdownItem {...menu} label={t("Anticrénelage final")} selectedOption={s.shaderAA}
        onMenuWillOpen={() => aaMenu.beforeOpen(onMenuWillOpen)}
        rgOptions={[
          { data: "none", label: t("Désactivé") },
          { data: "fxaa", label: t("Doux (FXAA)") },
          { data: "smaa", label: t("Net (SMAA)") },
        ]}
        description={s.scaler && s.smaa && s.shaderAA !== "none"
          ? t("Le SMAA avant agrandissement est aussi sélectionné.") : undefined}
        onChange={({ data }) => {
          aaMenu.selected();
          if (data !== s.shaderAA) edit({}, { shaderAA: data }, running);
        }} /></Row>
      <Row><DropdownItem {...menu} label={t("Préréglage")} selectedOption={selected} rgOptions={options}
        onMenuWillOpen={() => presetMenu.beforeOpen(onMenuWillOpen)}
        description={selected === "custom" ? t("Choisir un préréglage remplacera tes anciens réglages.") : undefined}
        onChange={({ data }) => {
          presetMenu.selected();
          const preset = shaderPresets.find(p => p.data === data);
          if (preset && data !== selected) edit({}, switchLook(s, preset), running);
        }} /></Row>
      {tip && <Row><SliderField label={t("Intensité · {0} %", s.shaderIntensity)} tooltip={tip}
        min={50} max={150} step={5} minimumDpadGranularity={5} resetValue={100}
        showValue={false} value={s.shaderIntensity} disabled={busy}
        onChange={shaderIntensity => edit({}, { shaderIntensity }, running)} /></Row>}
    </>}
  </PanelSection>;
}
