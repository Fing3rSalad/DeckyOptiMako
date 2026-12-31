const heightProperty = "--optimako-panel-height";

// Keep the navigation outside the settings scrollport, even in non-flex themes.
export function observePanelHeight(panel: HTMLElement, viewport: HTMLElement) {
  const view = panel.ownerDocument.defaultView;
  if (!view) return;

  const measure = () => {
    const style = view.getComputedStyle(viewport);
    // Keep the last height while Steam hides the panel. An auto-sized list
    // expands to fit its contents and loses its scroll offset.
    if (!viewport.clientHeight) return;
    const bounds = viewport.getBoundingClientRect();
    if (!bounds.height) return;
    // Undo menu scaling and scrolling to get the panel's unscrolled layout offset.
    const scale = viewport.offsetHeight / bounds.height;
    const offset = (panel.getBoundingClientRect().top - bounds.top) * scale;
    const top = offset - viewport.clientTop + viewport.scrollTop;
    // Reserve the bottom spacing of Decky's wrappers so the outer menu cannot
    // scroll a few extra pixels when a theme adds padding or margins.
    let bottom = parseFloat(style.paddingBottom) || 0;
    for (let node = panel.parentElement; node && node !== viewport; node = node.parentElement) {
      const wrapper = view.getComputedStyle(node);
      bottom += (parseFloat(wrapper.paddingBottom) || 0) + (parseFloat(wrapper.marginBottom) || 0)
        + (parseFloat(wrapper.borderBottomWidth) || 0);
    }
    const available = viewport.clientHeight - top - bottom;
    const value = Math.max(0, Math.floor(available)) + "px";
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
