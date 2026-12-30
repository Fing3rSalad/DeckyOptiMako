import { useEffect, useState } from "react";
import { Field, PanelSectionRow as Row } from "@decky/ui";
import { optiCompatibility, type WikiResult } from "../backend";
import { t } from "../i18n.ts";
import { Fold } from "./Layout";

export function OptiCompatibility({ title, afterField = false }: { title: string; afterField?: boolean }) {
  const [open, setOpen] = useState(false);
  const [result, setResult] = useState<WikiResult>();
  useEffect(() => {
    if (!open) return;
    let active = true;
    setResult(undefined);
    optiCompatibility(title).then(
      data => { if (active) setResult(data); },
      () => { if (active) setResult({ error: true }); },
    );
    return () => { active = false; };
  }, [open, title]);

  const status = { yes: t("Compatible"), partial: t("Selon le système"), no: t("Incompatible") };
  const method = { main: "OptiScaler", mod: t("Mod requis"), luma: "Luma UE", unity: "Unity Upscaler Bridge" };
  const rows = result && "rows" in result ? result.rows : [];
  return (
    <>
      <Fold afterField={afterField} label={t("Compatibilité OptiScaler")} open={open} toggle={() => setOpen(!open)} />
      {open && <>
        {result && "stale" in result && result.stale && (
          <Row><Field focusable={false} label={t("Copie locale · mise à jour impossible")} /></Row>
        )}
        {!rows.length && (
          <Row><Field focusable={false} label={!result ? t("Lecture du wiki…") :
            "error" in result ? t("Wiki indisponible") : t("Aucune correspondance · compatibilité inconnue")} /></Row>
        )}
        {rows.map((entry, index) => (
          <Row key={index}>
            <Field
              focusable
              bottomSeparator={index + 1 < rows.length ? "standard" : "none"}
              label={method[entry.section]}
              description={
                <div style={{ whiteSpace: "pre-line", overflowWrap: "anywhere", lineHeight: 1.4 }}>
                  <div>{status[entry.status]}</div>
                  {entry.inputs && <div>{t("Entrées")} · {entry.inputs}</div>}
                  {entry.patcher && <div>{t("OptiPatcher pris en charge")}</div>}
                  {entry.notes && <div style={{ marginTop: 6 }}>{entry.notes}</div>}
                </div>
              }
            />
          </Row>
        ))}
      </>}
    </>
  );
}
