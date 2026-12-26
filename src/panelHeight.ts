const heightProperty = "--optimako-panel-height";

// Only the plugin owns this minimum. A long panel still grows and scrolls normally.
export function observePanelHeight(panel: HTMLElement, viewport: HTMLElement) {
  const view = panel.ownerDocument.defaultView;
  if (!view) return;

  const measure = () => {
    const style = view.getComputedStyle(viewport);
    // The old layout only expanded into free space in a vertical flex container.
    if (!viewport.clientHeight || !style.display.endsWith("flex") || style.flexDirection !== "column") {
      panel.style.removeProperty(heightProperty);
      return;
    }
    const bounds = viewport.getBoundingClientRect();
    if (!bounds.height) return;
    // Undo menu scaling and scrolling to get the panel's unscrolled layout offset.
    const scale = viewport.offsetHeight / bounds.height;
    const offset = (panel.getBoundingClientRect().top - bounds.top) * scale;
    const top = offset - viewport.clientTop + viewport.scrollTop;
    const available = viewport.clientHeight - top - parseFloat(style.paddingBottom);
    const value = Math.max(0, available) + "px";
    if (panel.style.getPropertyValue(heightProperty) !== value) {
      panel.style.setProperty(heightProperty, value);
    }
  };

  // The sticky title can wrap independently of the size of the viewport.
  const observer = new view.ResizeObserver(measure);
  observer.observe(viewport);
  for (let node: HTMLElement | null = panel; node && node !== viewport; node = node.parentElement) {
    if (node.previousElementSibling) observer.observe(node.previousElementSibling);
  }
  measure();
  return () => {
    observer.disconnect();
    panel.style.removeProperty(heightProperty);
  };
}
