import { t } from "./i18n.ts";
import { showModal, ConfirmModal } from "@decky/ui";
import type { ReactNode } from "react";
import { onDialog } from "./state/session";
export function confirmation(error: () => void) {
  function confirm(title: string, description: ReactNode, action: string, run?: () => Promise<void>) {
    onDialog(true);
    try {
      showModal(
        <ConfirmModal
          bAlertDialog={!run}
          strTitle={title}
          strDescription={description}
          strOKButtonText={action}
          strCancelButtonText={t("Annuler")}
          onOK={() => {
            onDialog(false);
            void run?.();
          }}
          onCancel={() => onDialog(false)}
          onEscKeypress={() => onDialog(false)}
        />,
        undefined,
        { fnOnClose: () => onDialog(false) }
      );
    } catch {
      onDialog(false);
      error();
    }
  }
  return confirm;
}
