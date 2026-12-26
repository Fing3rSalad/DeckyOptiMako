import { DialogButton, PanelSectionRow as Row, PanelSection, Field, gamepadDialogClasses } from "@decky/ui";
import { version } from "../../package.json";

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
      /* Keep the profile actions and settings as close as rows in one section. */
      [data-optimako-settings][data-picked-profile] > :first-child:has(+ :not(footer)) {
        margin-bottom: 0;
        padding-bottom: 0;
      }
      [data-optimako-settings][data-picked-profile] > :first-child + :not(footer) {
        margin-top: 0;
        padding-top: 0;
      }
      [data-optimako-settings] > :has(+ footer) { margin-bottom: 6px; }
      [data-optimako-settings] > footer { margin-top: auto; }
      [data-optimako-settings] > footer > :last-child { margin-bottom: 0; }
    `}</style>
  );
}
export function Footer() {
  return (
    <footer>
      <PanelDivider footer />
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
