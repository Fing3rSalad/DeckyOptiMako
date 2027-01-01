// Steam returns focus to the dropdown during selection. Reject a second
// activation of that control while the menu closes, including on reselect.
export function menuGuard(now = () => performance.now()) {
  let reopenAt = 0;
  return {
    selected() {
      reopenAt = now() + 350;
    },
    beforeOpen(savePosition: () => void) {
      // Steam checks for false even though Decky's callback type is void.
      if (now() < reopenAt) return false;
      savePosition();
      return true;
    },
  };
}
