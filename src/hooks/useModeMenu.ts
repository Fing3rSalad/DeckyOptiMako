import { useEffect, useState, type RefObject } from "react";
import { scroller } from "../touchScroll";
import { timing } from "../model";
import { onDialog } from "../state/session";

export function useModeMenu(ref: RefObject<HTMLDivElement>, app: string | undefined, qamVisible: boolean) {
  // Steam hides the QAM for the native dropdown. Keep this panel mounted,
  // including its draft and expanded sections, until selection or cancel.
  const [modeMenu, setModeMenu] = useState<{
    button: HTMLElement;
    area: HTMLElement;
    top: number;
    app?: string;
    closed?: boolean;
  }>();
  function openMode() {
    const button = ref.current?.querySelector<HTMLElement>(
      '[role="combobox"],button[aria-haspopup="listbox"]'
    );
    const area = scroller(button ?? null);
    if (!button || !area) return;
    onDialog(true);
    setModeMenu({ button, area, top: area.scrollTop, app });
  }
  useEffect(() => {
    if (!modeMenu) return;
    if (modeMenu.app !== app) {
      setModeMenu(undefined);
      onDialog(false);
      return;
    }
    if (modeMenu.closed) return;
    const { button } = modeMenu;
    const observer = new MutationObserver(finish);
    function finish() {
      if (button.getAttribute("aria-expanded") === "true") return;
      observer.disconnect();
      onDialog(false);
      setModeMenu((current) => (current && current === modeMenu ? { ...current, closed: true } : current));
    }
    observer.observe(button, { attributes: true, attributeFilter: ["aria-expanded"] });
    // A rapid cancel can close Steam's menu before this effect subscribes.
    finish();
    return () => {
      observer.disconnect();
      if (button.getAttribute("aria-expanded") === "true") onDialog(false);
    };
  }, [modeMenu, app]);
  useEffect(() => {
    if (!modeMenu?.closed || !qamVisible || modeMenu.app !== app) return;
    const { button, area, top } = modeMenu;
    // Steam restores its previous gamepad target as the QAM comes back.
    // Wait for that handoff, but never override a new user action.
    const doc = button.ownerDocument;
    const clear = () => setModeMenu((current) => (current === modeMenu ? undefined : current));
    const events = ["pointerdown", "touchstart", "wheel", "keydown", "vgp_ondirection"];
    for (const event of events) doc.addEventListener(event, clear, true);
    const timer = setTimeout(() => {
      if (button.isConnected && button.offsetWidth && button.getAttribute("aria-expanded") !== "true") {
        area.scrollTop = top;
        button.focus({ preventScroll: true });
      }
      clear();
    }, timing.focus);
    return () => {
      clearTimeout(timer);
      for (const event of events) doc.removeEventListener(event, clear, true);
    };
  }, [modeMenu, qamVisible, app]);
  return openMode;
}
