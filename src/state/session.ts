import { useSyncExternalStore, useEffect } from "react";
import { Router } from "@decky/ui";
import { store, requestCache, panelVisibility } from "./store";
import { listStatus } from "./listStatus";
import { integrations, orphanProfiles, library, status, checkComponent, update } from "../backend";
import { timing, type Part, type Status } from "../model";
// One request per opening, shared by Decky and Quick Tab. No idle timers.
export const disabling = store(false);
export const components = store<Status | undefined>(undefined);
let messageTimer: ReturnType<typeof setTimeout> | undefined;
function publishStatus(value: Status) {
  clearTimeout(messageTimer);
  const previous = components.read();
  if (
    previous &&
    (previous.installed.patcher !== value.installed.patcher || previous.installed.ref !== value.installed.ref)
  )
    games.clear();
  components.write(value);
  if (value.expires > 0)
    messageTimer = setTimeout(() => {
      if (components.read() === value) components.write({ ...value, message: "", expires: 0 });
    }, value.expires);
}
let reading: Promise<void> | undefined;
export function loadComponents() {
  if (!reading)
    reading = (async () => {
      const initial = await status();
      publishStatus(initial);
      if (initial.busy || initial.checking) publishStatus(await status(true));
    })().finally(() => {
      reading = undefined;
    });
  return reading;
}

export async function runComponentAction(kind: Part, checkOnly: boolean) {
  if (reading) await reading;
  if (!checkOnly && kind === "mako" && Router.MainRunningApp) return false;
  const started = await (checkOnly ? checkComponent(kind) : update(kind));
  await loadComponents();
  return started;
}
export const activeProfiles = listStatus(integrations);
export const orphans = listStatus(orphanProfiles);
export const games = requestCache(library);
export const picker = store<string | null>(null);
export const pick = picker.write;
export const viewed = panelVisibility(() => {
  games.clear();
  pick(null);
});
export const dialog = store(false);
// Remember only the most recently viewed game, shared between both QAM entries.
const emptyFolds = { id: "", advanced: false, config: false };
const folds = store(emptyFolds);
let closeTimer: ReturnType<typeof setTimeout> | undefined;
export function onDialog(open: boolean) {
  clearTimeout(closeTimer);
  if (open) dialog.write(true);
  else closeTimer = setTimeout(() => dialog.write(false), timing.dialog);
}

export function useFolds(app: string | undefined) {
  const remembered = useSyncExternalStore(folds.subscribe, folds.read);
  const { advanced, config } = app && remembered.id === app ? remembered : emptyFolds;
  useEffect(() => {
    if (app && folds.read().id !== app) folds.write({ ...emptyFolds, id: app });
  }, [app]);
  const setConfig = (value: boolean) => folds.write({ ...folds.read(), config: value });
  const setAdvanced = (value: boolean) => folds.write({ ...folds.read(), advanced: value });
  return { advanced, config, setConfig, setAdvanced };
}
export function clearSession() {
  clearTimeout(closeTimer);
  clearTimeout(messageTimer);
  games.clear();
}
