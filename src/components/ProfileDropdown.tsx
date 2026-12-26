import { useEffect, useState, useRef, type ComponentProps } from "react";
import { DropdownItem, useQuickAccessVisible } from "@decky/ui";
import { scroller } from "../touchScroll";
import { timing } from "../model";
import { onDialog } from "../state/session";

type Props = Omit<ComponentProps<typeof DropdownItem>, "onMenuOpened"> & { app: string };

export function ProfileDropdown({ app, ...props }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const qamVisible = useQuickAccessVisible();
  // Steam hides the QAM for the native dropdown. Keep this panel mounted,
  // including its draft and expanded sections, until selection or cancel.
  const [menu, setMenu] = useState<{
    button: HTMLElement;
    area: HTMLElement | null;
    top: number;
    app: string;
    closed?: boolean;
  }>();
  function openMenu() {
    const button = ref.current?.querySelector<HTMLElement>(
      '[role="combobox"],button[aria-haspopup="listbox"]'
    );
    if (!button) return;
    const area = scroller(button);
    onDialog(true);
    setMenu({ button, area, top: area?.scrollTop ?? 0, app });
  }
  useEffect(() => {
    if (!menu) return;
    if (menu.app !== app) {
      setMenu(undefined);
      onDialog(false);
      return;
    }
    if (menu.closed) return;
    const { button } = menu;
    const observer = new MutationObserver(finish);
    function finish() {
      if (button.getAttribute("aria-expanded") === "true") return;
      observer.disconnect();
      onDialog(false);
      setMenu((current) => (current && current === menu ? { ...current, closed: true } : current));
    }
    observer.observe(button, { attributes: true, attributeFilter: ["aria-expanded"] });
    // A rapid cancel can close Steam's menu before this effect subscribes.
    finish();
    return () => {
      observer.disconnect();
      if (button.getAttribute("aria-expanded") === "true") onDialog(false);
    };
  }, [menu, app]);
  useEffect(() => {
    if (!menu?.closed || !qamVisible || menu.app !== app) return;
    const { button, area, top } = menu;
    // Steam restores its previous gamepad target as the QAM comes back.
    // Wait for that handoff, but never override a new user action.
    const doc = button.ownerDocument;
    const clear = () => setMenu((current) => (current === menu ? undefined : current));
    const events = ["pointerdown", "touchstart", "wheel", "keydown", "vgp_ondirection"];
    for (const event of events) doc.addEventListener(event, clear, true);
    const timer = setTimeout(() => {
      if (button.isConnected && button.offsetWidth && button.getAttribute("aria-expanded") !== "true") {
        if (area) area.scrollTop = top;
        button.focus({ preventScroll: true });
      }
      clear();
    }, timing.focus);
    return () => {
      clearTimeout(timer);
      for (const event of events) doc.removeEventListener(event, clear, true);
    };
  }, [menu, qamVisible, app]);
  // Scope the lookup to this control when both MAKO and OptiScaler are enabled.
  return (
    <div ref={ref} style={{ display: "contents" }}>
      <DropdownItem {...props} onMenuOpened={openMenu} />
    </div>
  );
}
