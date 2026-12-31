import { t } from "../i18n.ts";
import { SliderField } from "@decky/ui";
import { choiceLabels, selectChoice, type Choice } from "../model";

// Keep the QAM open. Steam retains gamepad focus throughout the change.
export function ProfileChoice({
  label, disabled, selectedOption, rgOptions, onChange, bottomSeparator,
}: {
  label: string;
  disabled: boolean;
  selectedOption: string;
  rgOptions: Choice[];
  onChange: (choice: Choice) => void;
  bottomSeparator?: "none";
}) {
  const index = rgOptions.findIndex(({ data }) => data === selectedOption);
  return (
    <SliderField
      label={t(label) + " · " + t(rgOptions[index]?.label ?? selectedOption)}
      disabled={disabled}
      bottomSeparator={bottomSeparator}
      min={0}
      max={rgOptions.length - 1}
      step={1}
      minimumDpadGranularity={1}
      notchCount={rgOptions.length}
      notchLabels={choiceLabels(rgOptions).map(tick => ({ ...tick, label: t(tick.label) }))}
      notchTicksVisible={false}
      showValue={false}
      value={Math.max(0, index)}
      onChange={(n) => {
        const next = selectChoice(rgOptions, selectedOption, n);
        if (!disabled && next) onChange(next);
      }}
    />
  );
}
