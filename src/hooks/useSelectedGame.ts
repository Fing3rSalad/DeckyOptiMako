import { useEffect, useSyncExternalStore, type RefObject } from "react";
import { useQuickAccessVisible } from "@decky/ui";
import { dialog, viewed, picker, pick, games } from "../state/session";
import { detectedGame, type SelectedGame } from "../steam";

const idle = () => () => {};
const noGame = () => null;
export function useSelectedGame(ref: RefObject<HTMLDivElement>) {
  const qamVisible = useQuickAccessVisible();
  const modalOpen = useSyncExternalStore(dialog.subscribe, dialog.read);
  const shown = qamVisible || modalOpen;
  const opened = useSyncExternalStore(viewed.subscribe, viewed.read);
  const visible = shown && opened;
  useEffect(() => {
    if (!shown) {
      viewed.write(false);
      games.clear();
      return;
    }
    if (opened || !ref.current) return;
    const Observer = ref.current.ownerDocument.defaultView?.IntersectionObserver;
    if (!Observer) {
      viewed.write(true);
      return;
    }
    const observer = new Observer((items) => {
      if (items.some((i) => i.isIntersecting)) viewed.write(true);
    });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [shown, opened, ref]);
  const picked = useSyncExternalStore(picker.subscribe, picker.read);

  const detected = useSyncExternalStore(
    visible ? detectedGame.subscribe : idle,
    visible ? detectedGame.read : noGame
  );
  const selected: SelectedGame = detected || (picked ? { appid: picked, source: "picked" } : null);
  useEffect(() => {
    if (!visible) pick(null);
  }, [visible]);
  useEffect(() => {
    if (selected?.source === "running" || selected?.source === "library") pick(null);
  }, [selected?.source]);
  const app = visible ? selected?.appid : undefined;

  return { visible, qamVisible, selected, app };
}
