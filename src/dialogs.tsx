import { showModal, ConfirmModal } from "@decky/ui";
import { onDialog } from "./state/session";
export function confirmation(error: () => void) {
  function confirm(title: string, description: string, action: string, run: () => Promise<void>) {
    onDialog(true);
    try {
      showModal(
        <ConfirmModal
          strTitle={title}
          strDescription={description}
          strOKButtonText={action}
          strCancelButtonText="Annuler"
          onOK={() => {
            onDialog(false);
            void run();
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
