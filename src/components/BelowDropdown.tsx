import { useEffect, type ReactNode } from "react";
import {
  DialogButton,
  DropdownItem,
  DialogHeader,
  Focusable,
  ModalRoot,
  showModal,
  type DropdownOption,
  type SingleDropdownOption,
} from "@decky/ui";

type Props = {
  label: ReactNode;
  rgOptions: DropdownOption[];
  selectedOption: unknown;
  disabled?: boolean;
  onChange?(o: SingleDropdownOption): void;
  menuLabel?: string;
  onDialog?(open:boolean):void;
  strDefaultLabel?: string;
};

function flat(options: DropdownOption[]): SingleDropdownOption[] {
  return options.flatMap((o) => (o.options ? flat(o.options) : [o as SingleDropdownOption]));
}

// Steam hides scrollbars everywhere; a long list shows one so it's clear there are more choices below
const LIST_CSS = `
.multifg-picker-list::-webkit-scrollbar { display: block; width: 6px; }
.multifg-picker-list::-webkit-scrollbar-track { background: rgba(255, 255, 255, 0.1); border-radius: 3px; }
.multifg-picker-list::-webkit-scrollbar-thumb { background: rgba(255, 255, 255, 0.55); border-radius: 3px; }
`;

export function PickerModal({
  title,
  options,
  selected,
  onPick,
  onDialog,
  closeModal,
}: {
  title: ReactNode;
  options: SingleDropdownOption[];
  selected: unknown;
  onPick(o: SingleDropdownOption): void;
  closeModal?(): void;
  onDialog?(open:boolean):void;
}) {
  useEffect(()=>{
    onDialog?.(true);
    return ()=>onDialog?.(false);
  },[onDialog]);
  return (
    <ModalRoot onCancel={closeModal} closeModal={closeModal}>
      <DialogHeader>{title}</DialogHeader>
      <style>{LIST_CSS}</style>
      <Focusable
        className="multifg-picker-list"
        flow-children="column"
        style={{
          display: "flex",
          flexDirection: "column",
          gap: "6px",
          maxHeight: "60vh",
          overflowY: "auto",
          paddingRight: options.length > 6 ? "10px" : undefined,
        }}
      >
        {!options.length && <div>Aucun jeu installé détecté.</div>}
        {options.map((o, i) => (
          <DialogButton
            key={i}
            style={{ textAlign:"left", whiteSpace:"normal", overflowWrap:"anywhere", height:"auto", lineHeight:1.35, paddingBlock:12, flexShrink:0 }}
            onClick={() => {
              closeModal?.();
              onPick(o);
            }}
          >
            {o.data === selected ? "✓ " : ""}
            {o.label}
          </DialogButton>
        ))}
      </Focusable>
    </ModalRoot>
  );
}

// Native Steam field, with a centered chooser so long labels stay inside the QAM.
export function BelowDropdown({
  label,
  rgOptions,
  selectedOption,
  disabled,
  onChange,
  menuLabel,
  onDialog,
  strDefaultLabel,
}: Props) {
  const options = flat(rgOptions);

  const open = () => {
    onDialog?.(true);
    showModal(
      <PickerModal
        onDialog={onDialog}
        title={menuLabel ?? label}
        options={options}
        selected={selectedOption}
        onPick={(o) => onChange?.(o)}
      />,
    );
  };
  return (
    <DropdownItem label={label} rgOptions={rgOptions} selectedOption={selectedOption}
      disabled={disabled} strDefaultLabel={strDefaultLabel} onChange={onChange}
      onMenuWillOpen={open}
      renderButtonValue={value=>value==="Performance maximale"?"Perf. maximale":value}/>
  );
}
