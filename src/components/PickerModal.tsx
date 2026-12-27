import { t } from "../i18n.ts";
import { useEffect, type ReactNode } from "react";
import { DialogButton, DialogHeader, Focusable, ModalRoot, type SingleDropdownOption } from "@decky/ui";

export function PickerModal({
  title,
  options,
  onPick,
  onDialog,
  closeModal,
}: {
  title: ReactNode;
  options: SingleDropdownOption[];
  onPick(o: SingleDropdownOption): void;
  closeModal?(): void;
  onDialog?(open: boolean): void;
}) {
  useEffect(() => {
    onDialog?.(true);
    return () => onDialog?.(false);
  }, [onDialog]);
  return (
    <ModalRoot onCancel={closeModal} closeModal={closeModal}>
      <DialogHeader>{title}</DialogHeader>
      <Focusable
        className="multifg-picker-list"
        flow-children="column"
        style={{
          display: "flex",
          flexDirection: "column",
          gap: "6px",
          maxHeight: "60vh",
          overflowY: "auto",
        }}
      >
        {!options.length && <div>{t("Aucun jeu installé détecté.")}</div>}
        {options.map((o, i) => (
          <DialogButton
            key={i}
            style={{
              textAlign: "left",
              whiteSpace: "normal",
              overflowWrap: "anywhere",
              height: "auto",
              lineHeight: 1.35,
              paddingBlock: 12,
              flexShrink: 0,
            }}
            onClick={() => {
              closeModal?.();
              onPick(o);
            }}
          >
            {o.label}
          </DialogButton>
        ))}
      </Focusable>
    </ModalRoot>
  );
}
