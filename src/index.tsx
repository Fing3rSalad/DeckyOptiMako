import { definePlugin } from "@decky/api";
import { staticClasses } from "@decky/ui";
import { useLayoutEffect, useRef } from "react";
import { LuGalleryHorizontalEnd } from "react-icons/lu";
import { Content } from "./Content";
import { clearPanels } from "./state/panel";
import { clearSession } from "./state/session";

function PanelTitle() {
  const label = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    // Decky and Quick Tab make the wrapper sticky. Theme the entire bar once.
    const header = label.current?.parentElement;
    const view = header?.ownerDocument.defaultView;
    if (!header || !view || !staticClasses.Title) return;
    const classes = staticClasses.Title.split(/\s+/).filter(Boolean);
    const added = classes.filter(name => !header.classList.contains(name));
    const syncTitle = () => {
      for (const name of classes) {
        if (!header.classList.contains(name)) header.classList.add(name);
      }
    };
    syncTitle();
    // Steam can reset the wrapper classes on resume.
    const observer = new view.MutationObserver(syncTitle);
    observer.observe(header, { attributes: true, attributeFilter: ["class"] });

    const scroller = header.parentElement;
    const style = scroller && view.getComputedStyle(scroller);
    const previous = scroller?.style.scrollPaddingTop;
    let resize: ResizeObserver | undefined;
    if (scroller && style && ["auto", "scroll"].includes(style.overflowY)) {
      const minimum = parseFloat(style.scrollPaddingTop) || 0;
      // Leave room for the label above the focused control, as in Legion Go 2 Controller.
      const update = () => {
        scroller.style.scrollPaddingTop = Math.max(minimum, header.offsetHeight + 56) + "px";
      };
      update();
      resize = new view.ResizeObserver(update);
      resize.observe(header);
    }
    return () => {
      observer.disconnect();
      resize?.disconnect();
      if (resize && scroller) scroller.style.scrollPaddingTop = previous ?? "";
      header.classList.remove(...added);
    };
  }, []);
  return (
    <span ref={label} style={{ alignSelf: "center", minWidth: 0, whiteSpace: "normal" }}>
      Framegen et Upscaling
    </span>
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
