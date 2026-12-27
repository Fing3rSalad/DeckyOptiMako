import { message, t } from "./i18n.ts";
import { finishLaunch, readLaunchOptions } from "./launchOptions.ts";
import type { confirmLaunch, disableProfile, integrations } from "./backend";

type Targets = Awaited<ReturnType<typeof integrations>>;

// Each game has its own durable pending state. Confirm Steam before continuing.
export async function disableBatch(
  items: Targets,
  disable: typeof disableProfile,
  confirm: typeof confirmLaunch,
  running: () => boolean,
  progress: (text: string) => void
) {
  const failures: string[] = [];
  let done = 0;
  for (const [index, item] of items.entries()) {
    if (running()) {
      failures.push(t("Jeu lancé. Opération interrompue."));
      break;
    }
    progress(t("Désactivation ") + (index + 1) + "/" + items.length + " · " + item.name);
    try {
      if (!item.token) {
        failures.push(item.name + t(" · Profil illisible ou modifié."));
        continue;
      }
      const current = await readLaunchOptions(Number(item.id));
      if (current === null) {
        failures.push(item.name + t(" · Options Steam indisponibles."));
        continue;
      }
      if (running()) {
        failures.push(t("Jeu lancé. Opération interrompue."));
        break;
      }
      const result = await disable(item.id, current, item.token);
      const problem =
        result.launch === undefined
          ? result.error || t("Retrait impossible.")
          : await finishLaunch(item.id, current, result.launch, confirm, running);
      if (problem) failures.push(item.name + " · " + message(problem));
      else done++;
    } catch {
      failures.push(item.name + t(" · Connexion interrompue. Vérifie le profil."));
    }
  }
  return { done, failures };
}
