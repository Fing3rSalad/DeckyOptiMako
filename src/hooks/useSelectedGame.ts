import { useEffect, useLayoutEffect, useState, useSyncExternalStore, type RefObject } from "react";
import { useQuickAccessVisible } from "@decky/ui";
import { dialog, viewed, picker, pick } from "../state/session";
import { detectedGame, type SelectedGame } from "../steam";

const idle = () => () => {};
const noGame = () => null;
export function useSelectedGame(ref: RefObject<HTMLDivElement>) {
  const qamVisible = useQuickAccessVisible();
  const modalOpen = useSyncExternalStore(dialog.subscribe, dialog.read);
  // Steam focuses the original dropdown when closing its menu. Keep the
  // profile mounted across a temporary QAM hide, including cancellation.
  const [menuOpen, setMenuOpen] = useState(false);
  const onMenuOpened = () => setMenuOpen(true);
  const onPanelFocus = () => {
    if (qamVisible) setMenuOpen(false);
  };
  useLayoutEffect(() => {
    if (qamVisible) setMenuOpen(false);
  }, [qamVisible]);
  const shown = qamVisible || modalOpen || menuOpen;
  const opened = useSyncExternalStore(viewed.subscribe, viewed.read);
  const visible = shown && opened;
  useEffect(() => {
    if (!shown || !ref.current) return;
    return viewed.watch(ref.current);
  }, [shown, ref]);
  const picked = useSyncExternalStore(picker.subscribe, picker.read);

  const detected = useSyncExternalStore(
    visible ? detectedGame.subscribe : idle,
    visible ? detectedGame.read : noGame
  );
  const selected: SelectedGame = detected || (picked ? { appid: picked, source: "picked" } : null);
  useEffect(() => {
    if (selected?.source === "running" || selected?.source === "library") pick(null);
  }, [selected?.source]);
  const app = visible ? selected?.appid : undefined;

  return { shown, visible, qamVisible, selected, app, onMenuOpened, onPanelFocus };
}
