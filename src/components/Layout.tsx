import { t, message } from "../i18n.ts";
import { ButtonItem, DialogButton, PanelSection, PanelSectionRow as Row, gamepadDialogClasses } from "@decky/ui";
import { toaster } from "@decky/api";
import { pluginRelease } from "../backend";
import { releaseText } from "../releaseNotes.ts";
import { confirmation } from "../dialogs";
import { version } from "../../package.json";
import { useEffect, useRef, useState } from "react";

export function PanelDivider({ footer = false }: { footer?: boolean }) {
  const separator = gamepadDialogClasses?.StandaloneFieldSeparator;
  return (
    <div
      aria-hidden
      className={separator}
      style={{
        ...(!separator && { borderTop: "1px solid currentColor", opacity: 0.2 }),
        flexShrink: 0, margin: footer ? "0 16px 6px" : "0 16px",
      }}
    />
  );
}

export function Fold({
  label,
  open,
  toggle,
  afterField = false,
}: {
  afterField?: boolean;
  label: string;
  open: boolean;
  toggle: () => void;
}) {
  return (
    <Row>
      <div style={{ display: "flex", paddingTop: afterField ? 14 : 8, paddingBottom: 8, width: "100%" }}>
        <DialogButton
          aria-expanded={open}
          onClick={toggle}
          aria-label={label}
          style={{ width: "100%", minWidth: 0 }}
        >
          <span
            style={{
              display: "flex",
              width: "100%",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 12,
              textAlign: "left",
            }}
          >
            <span>{label}</span>
            <span
              aria-hidden
              style={{
                width: 7,
                height: 7,
                flexShrink: 0,
                marginRight: 2,
                borderRight: "2px solid currentColor",
                borderBottom: "2px solid currentColor",
                transform: open ? "rotate(225deg)" : "rotate(45deg)",
              }}
            />
          </span>
        </DialogButton>
      </div>
    </Row>
  );
}

export function PanelStyles() {
  return (
    <style>{`
      [data-optimako-panel] {
        display: flex;
        flex-direction: column;
        height: var(--optimako-panel-height, auto);
        flex: 0 0 auto;
      }
      [data-optimako-settings] {
        flex: 1 1 auto;
        min-height: 0;
        overflow-y: auto;
        touch-action: pan-x;
        overscroll-behavior: contain;
        scroll-padding-top: 56px;
        scrollbar-width: none;
        display: flex;
        flex-direction: column;
      }
      [data-optimako-panel] .optimako-focused {
        outline: 2px solid currentColor;
        outline-offset: 1px;
      }
      [data-optimako-settings]::-webkit-scrollbar { display: none; }
      [data-optimako-settings] > * { flex-shrink: 0; }
      /* Keep the profile header and settings as close as rows in one section. */
      [data-optimako-settings][data-compact-profile] > :first-child:has(+ :not(footer)) {
        margin-bottom: 0;
        padding-bottom: 0;
      }
      [data-optimako-settings][data-compact-profile] > :first-child + :not(footer) {
        margin-top: 0;
        padding-top: 0;
      }
      [data-optimako-settings] > :has(+ footer) { margin-bottom: 6px; }
      [data-optimako-settings] > footer { margin-top: auto; }
      [data-optimako-settings] > footer > :last-child { margin-bottom: 0; }
    `}</style>
  );
}
type Release = Awaited<ReturnType<typeof pluginRelease>>;
let cached: { label: string; until: number } | undefined;
let checking: Promise<Release> | undefined;

function lookup() {
  return checking ??= pluginRelease("").finally(() => { checking = undefined; });
}

function remember(result?: Release) {
  const label = !result || result.status === "error" ? "Réessayer la vérification"
    : result.status === "current" ? "À jour" : "MaJ disponible";
  cached = { label, until: Date.now() + 30 * 60_000 };
  return label;
}

function ReleaseNotes({ notes }: { notes: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [overflow, setOverflow] = useState(false);
  useEffect(() => {
    const node = box.current;
    if (!node) return;
    const measure = () => setOverflow(node.scrollHeight > node.clientHeight + 1);
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    measure();
    return () => observer.disconnect();
  }, [notes]);
  function page(direction: number) {
    const node = box.current;
    if (node) node.scrollTop += direction * Math.max(1, node.clientHeight - 24);
  }
  return (
    <div style={{ display: "flex", gap: 10, marginBottom: 12 }}>
      <div ref={box} style={{ flex: 1, minWidth: 0, maxHeight: "30vh", overflowY: "auto",
        whiteSpace: "pre-wrap", overflowWrap: "anywhere", fontSize: 15, lineHeight: 1.4 }}>
        {releaseText(notes || "") || t("Notes de version indisponibles.")}
      </div>
      {overflow && <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <DialogButton aria-label={t("Page précédente")} style={{ minWidth: 44 }} onClick={() => page(-1)}>↑</DialogButton>
        <DialogButton aria-label={t("Page suivante")} style={{ minWidth: 44 }} onClick={() => page(1)}>↓</DialogButton>
      </div>}
    </div>
  );
}

export function Footer() {
  const [status, setStatus] = useState(() =>
    cached && cached.until > Date.now() ? cached.label : ""
  );
  const [progress, setProgress] = useState("");
  const pending = useRef(false);
  useEffect(() => {
    if (status) return;
    let active = true;
    lookup().then(remember, () => remember()).then(label => {
      if (active) setStatus(label);
    });
    return () => { active = false; };
  }, [status]);
  const notify = (body: string) => toaster.toast({ title: "OptiMako", body });
  const failed = () => notify(t("Impossible de vérifier la mise à jour. Réessaie plus tard."));
  async function check(token = "") {
    if (pending.current) return;
    pending.current = true;
    setProgress(token ? t("Téléchargement…") : t("Vérification…"));
    try {
      const result = await (token ? pluginRelease(token) : lookup());
      setStatus(remember(result));
      if (result.status === "error") notify(message(result.message));
      else if (result.status === "current") notify(t("OptiMako est à jour."));
      else {
        const action = result.status === "available" ? () => check(result.token) : undefined;
        const info = action
          ? t("Télécharger le ZIP dans {0} ? Installe-le ensuite depuis les réglages développeur de Decky Loader.", result.path)
          : result.status === "saved"
            ? t("ZIP vérifié dans ") + result.path + t(". Installe-le via Decky Loader → Développeur.")
            : result.path + t(" existe déjà et diffère de la publication. Fichier conservé.");
        if (token) notify(info);
        else confirmation(failed)(
          t("Notes de version") + " · OptiMako " + result.version,
          <>
            <ReleaseNotes notes={result.notes} />
            <div style={{ fontSize: 14, overflowWrap: "anywhere" }}>{info}</div>
          </>,
          action ? t("Télécharger") : t("Fermer"),
          action
        );
      }
    } catch {
      setStatus(remember());
      failed();
    } finally {
      pending.current = false;
      setProgress("");
    }
  }
  return (
    <footer>
      <PanelDivider footer />
      <PanelSection>
        <Row>
          <ButtonItem layout="below" onClick={() => void check()}>
            <span style={{ display: "flex", flexDirection: "column", textAlign: "center", lineHeight: 1.2 }}>
              <span>OptiMako {version}</span>
              <span aria-live="polite" style={{ fontSize: 12 }}>
                {progress || t(status) || t("Vérification…")}
              </span>
            </span>
          </ButtonItem>
        </Row>
      </PanelSection>
    </footer>
  );
}
