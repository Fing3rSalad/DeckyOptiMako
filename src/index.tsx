import { definePlugin } from "@decky/api";
import { staticClasses } from "@decky/ui";
import { LuGalleryHorizontalEnd } from "react-icons/lu";
import { Content } from "./Content";
import { clearPanels } from "./state/panel";
import { clearSession } from "./state/session";

export default definePlugin(() => ({
  name: "OptiMako",
  titleView: (
    <div data-optimako-title="" className={staticClasses.Title} style={{ whiteSpace: "normal" }}>
      Framegen et Upscaling
    </div>
  ),
  onDismount: () => {
    clearSession();
    clearPanels();
  },
  alwaysRender: true,
  content: <Content />,
  icon: <LuGalleryHorizontalEnd />,
}));
