import { definePlugin } from "@decky/api";
import { staticClasses } from "@decky/ui";
import { LuGalleryHorizontalEnd } from "react-icons/lu";
import { Content } from "./Content";
import { clearPanels } from "./state/panel";
import { clearSession } from "./state/session";

function PanelTitle() {
  // Steam owns the focusable wrapper and can replace its classes at any time.
  return (
    <div className={staticClasses.Title} style={{ flex: 1, minWidth: 0, whiteSpace: "normal" }}>
      Framegen et Upscaling
    </div>
  );
}

export default definePlugin(() => ({
  name: "OptiMako",
  titleView: <PanelTitle />,
  onDismount: () => {
    clearSession();
    clearPanels();
  },
  alwaysRender: true,
  content: <Content />,
  icon: <LuGalleryHorizontalEnd />,
}));
