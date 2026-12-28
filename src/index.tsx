import { useSyncExternalStore } from "react";
import { t, subscribeLanguage, language, followSteam } from "./i18n.ts";
import { definePlugin } from "@decky/api";
import { Router, staticClasses } from "@decky/ui";
import { Content } from "./Content";
import { clearPanels, syncRunningLimit } from "./state/panel";
import { watchSteamLimit } from "./state/steamLimit";
import { clearSession } from "./state/session";

function PanelTitle() {
  useSyncExternalStore(subscribeLanguage, language);
  // Steam owns the focusable wrapper and can replace its classes at any time.
  return (
    <div className={staticClasses.Title} style={{ flex: 1, minWidth: 0, whiteSpace: "normal" }}>{t("Framegen et Upscaling")}</div>
  );
}

export default definePlugin(() => {
  const stopLanguage = followSteam(SteamClient.Settings);
  const stop = watchSteamLimit(
    (SteamClient as unknown as { Settings?: Parameters<typeof watchSteamLimit>[0] }).Settings,
    () => {
      const app = Router.MainRunningApp;
      return app ? String(Number(app.appid) >>> 0) : undefined;
    },
    syncRunningLimit
  );
  return {
    name: "OptiMako",
    titleView: <PanelTitle />,
    onDismount: () => {
      stopLanguage();
      stop();
      clearSession();
      clearPanels();
    },
    alwaysRender: true,
    content: <Content />,
    icon: (
      <svg width="1em" height="1em" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M2 7v14h15 M6 2h16v15H6Z M14 5.5h4.5V10 M9.5 9v4.5H14 M10 13l8-7" />
      </svg>
    ),
  };
});
