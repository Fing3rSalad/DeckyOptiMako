import { t } from "../i18n.ts";
import { Focusable } from "@decky/ui";
import type { RefObject } from "react";
import { LuBoxes, LuLayers, LuMaximize } from "react-icons/lu";
import { adjacentPage, type Page } from "../model";

const icons = { Framegen: LuLayers, Upscaling: LuMaximize, Composants: LuBoxes };

export function PageBar({
  page, profileName, currentPage, navigate, update, onFocusBar,
}: {
  page: Page;
  profileName?: string;
  onFocusBar: () => void;
  currentPage: RefObject<HTMLDivElement>;
  navigate: (direction: -1 | 1) => void;
  update: boolean;
}) {
  function item(direction: -1 | 0 | 1) {
    const name = direction ? adjacentPage(page, direction) : page;
    const Icon = icons[name];
    const badge = update && name === "Composants";
    return (
      <Focusable
        ref={direction ? undefined : currentPage}
        role={direction ? "button" : "status"}
        tabIndex={0}
        aria-current={direction ? undefined : "page"}
        aria-label={t(name) + (badge ? t(" · Mise à jour disponible") : "")}
        onGamepadFocus={onFocusBar}
        onClick={direction ? () => navigate(direction) : undefined}
        onActivate={direction ? () => navigate(direction) : undefined}
        focusClassName="optimako-focused"
        style={{
          display: "flex", alignItems: "center", justifyContent: "center", gap: 6,
          flex: direction ? "0 0 34px" : "1 1 auto", height: 34, position: "relative",
          borderRadius: 20, fontSize: 14, fontWeight: 600, cursor: direction ? "pointer" : "default",
          color: "#fff",
          background: direction ? "#ffffff14" : "#ffffff24",
        }}
      >
        <Icon size={17} aria-hidden />
        {!direction && <span aria-live="polite">{t(name)}</span>}
        {badge && <span aria-hidden style={{
          position: "absolute", right: 2, top: 1, background: "var(--SystemAccentColor, #63ceff)",
          width: 7, height: 7, borderRadius: "50%",
        }} />}
      </Focusable>
    );
  }
  const hint = { color: "#fff", border: "1px solid #ffffff55", borderRadius: 4, padding: "2px 3px", fontSize: 11, fontWeight: 700 };
  return (
    <div data-optimako-navigation="" style={{ flexShrink: 0, minWidth: 0, padding: profileName ? "8px 10px 4px" : "8px 10px" }}>
      <Focusable flow-children="row" style={{ display: "flex", alignItems: "center", gap: 5 }}>
        <span aria-hidden style={hint}>L1</span>
        {item(-1)}
        {item(0)}
        {item(1)}
        <span aria-hidden style={hint}>R1</span>
      </Focusable>
      {profileName && (
        <div
          title={profileName}
          style={{
            display: "flex", justifyContent: "center", gap: 4, marginTop: 7,
            fontSize: 12, lineHeight: "16px", color: "#fff", whiteSpace: "nowrap",
            contain: "inline-size",
          }}
        >
          <span style={{ flexShrink: 0 }}>{t("Profil actif :")}</span>
          <strong style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" }}>{profileName}</strong>
        </div>
      )}
    </div>
  );
}
