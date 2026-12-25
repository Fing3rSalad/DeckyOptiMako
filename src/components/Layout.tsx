import { DialogButton, PanelSectionRow as Row, PanelSection, Field } from "@decky/ui";
import { version } from "../../package.json";

const dividerStyle = { color: "inherit", border: 0, borderTop: "1px solid currentColor", opacity: 0.12 };

export function SectionDivider({ afterFold }: { afterFold: boolean }) {
  // Steam fields already draw their bottom rule. Only a collapsed fold needs one.
  if (!afterFold) return <div data-optimako-divider="" aria-hidden style={{ height: 6 }} />;
  return (
    <hr
      data-optimako-divider=""
      aria-hidden
      style={{ ...dividerStyle, margin: "6px 16px" }}
    />
  );
}

export function Fold({
  label,
  open,
  toggle,
  update = false,
  afterField = false,
}: {
  afterField?: boolean;
  label: string;
  open: boolean;
  toggle: () => void;
  update?: boolean;
}) {
  return (
    <Row>
      <div style={{ display: "flex", paddingTop: afterField ? 14 : 8, paddingBottom: 8, width: "100%" }}>
        <DialogButton
          aria-expanded={open}
          onClick={toggle}
          aria-label={label + (update ? " · Mise à jour disponible" : "")}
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
            <span>
              {label}
              {update && (
                <span style={{ color: "var(--accent-color, var(--SystemAccentColor, currentColor))", marginLeft: 8 }}>
                  ●
                </span>
              )}
            </span>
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
      /* The divider supplies its own spacing regardless of Steam's section margin. */
      [data-optimako-panel] > div > :has(+ [data-optimako-divider]) { margin-bottom: 0; }
      /* Fill spare space in both Decky and Quick Tab without fixing the footer. */
      [data-optimako-panel],
      div:has(> [data-optimako-panel]),
      div:has(> div > [data-optimako-panel]) {
        display: flex;
        flex-direction: column;
        flex: 1 0 auto;
      }
      div:has(> div > [data-optimako-panel]) {
        height: auto !important;
        padding-bottom: 0 !important;
      }
      [data-optimako-panel] > div > :last-child { margin-bottom: 6px; }
      [data-optimako-panel] > footer { margin-top: auto; }
      [data-optimako-panel] > footer > :last-child { margin-bottom: 0; }
    `}</style>
  );
}
export function Footer() {
  return (
    <footer>
      <hr
        aria-hidden
        style={{ ...dividerStyle, margin: "0 16px 6px" }}
      />
      <PanelSection>
        <Row>
          <Field
            bottomSeparator="none"
            description={
              <span style={{ display: "block", width: "100%", textAlign: "center" }}>v{version}</span>
            }
          />
        </Row>
      </PanelSection>
    </footer>
  );
}
