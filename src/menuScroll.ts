// Steam restores the dropdown's focus, but the settings list scrolls separately.
export function rememberMenuScroll(list: HTMLElement) {
  const origin = list.ownerDocument.activeElement;
  if (!origin || !list.contains(origin)) return;
  const top = list.scrollTop;
  return () => {
    const active = list.ownerDocument.activeElement;
    if (!list.contains(active)) return false;
    if (active === origin) list.scrollTop = top;
    return true;
  };
}
