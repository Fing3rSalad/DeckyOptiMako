import { PanelSectionRow as Row, ToggleField } from "@decky/ui";
import { t } from "../i18n.ts";
import type { Panel } from "../state/panel";

export function MakoLaunchOptions({ checked, busy, edit }: { checked: boolean; busy: boolean; edit: Panel["edit"] }) {
  return (
    <Row>
      <ToggleField
        label={t("Utiliser FP16")}
        description={t("Peut réduire la charge GPU. Désactive pour forcer le FP32 dans ce jeu.")}
        checked={checked}
        disabled={busy}
        onChange={(fp16) => edit({}, { fp16 })}
      />
    </Row>
  );
}
