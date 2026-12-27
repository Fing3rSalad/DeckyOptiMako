import translations from "./translations.json" with { type: "json" };

// French source strings are the keys. Columns are English, Spanish and German.
type Locale = "fr" | "en" | "es" | "de";
const columns = { en: 0, es: 1, de: 2 };
const catalog: Record<string, string[]> = translations;
const listeners = new Set<() => void>();
let current: Locale = "fr";
let request = 0;

export function localeFor(language: string): Locale {
  switch (language.trim().toLowerCase().split(/[-_]/)[0]) {
    case "fr": case "french": return "fr";
    case "de": case "german": return "de";
    case "es": case "spanish": case "latam": return "es";
    default: return "en";
  }
}

export const language = () => current;
export function subscribeLanguage(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

// Called at startup and when opening the panel. Ignore late replies after unload.
export function followSteam(settings?: { GetCurrentLanguage?(): Promise<string> }) {
  const id = ++request;
  function apply(value: string) {
    if (id !== request) return;
    const next = localeFor(value);
    if (next === current) return;
    current = next;
    listeners.forEach(listener => listener());
  }
  const fallback = globalThis.document?.documentElement?.lang || "english";
  async function read() {
    try {
      const value = await settings?.GetCurrentLanguage?.();
      apply(value || fallback);
    } catch { apply(fallback); }
  }
  void read();
  return () => { if (id === request) request++; };
}

export function t(source: string, ...args: (string | number | undefined)[]): string {
  const key = source.trim();
  const translated = current === "fr" ? undefined : catalog[key]?.[columns[current]];
  const text = translated ? source.replace(key, () => translated) : source;
  return args.length ? text.replace(/\{(\d+)\}/g, (_, i) => String(args[Number(i)] ?? "")) : text;
}

// Backend diagnostics sometimes include a file name, version or recovery path.
// Translate known boundaries only. Never translate paths or Steam launch lines.
const prefixes = [
  "Sauvegarde dans external-backups/", "Conflit possible avec", "Le fichier", "Origine de",
  "Retour arrière incomplet (", "Fichier inattendu (", "Sauvegarde impossible (",
  "Sauvegarde incomplète (", "Nettoyage interrompu (", "Cache OptiScaler modifié (",
  "Copie OptiScaler non vérifiée (", "Lien inattendu dans le cache OptiScaler (",
  "Fichier inattendu dans le cache OptiScaler (", "OptiScaler incompatible avec Rise (",
  "OptiScaler incompatible avec le profil Lite (", "Nightly incomplète (",
  "Sauvegarde non reconnue dans", "Sauvegarde incomplète ou modifiée dans",
  "Sauvegarde modifiée pendant la vérification dans", "Chemin MAKO inattendu. Vérifie",
  "Élément inattendu dans la sauvegarde. Vérifie", "Fichier MAKO inattendu. Vérifie",
  "Copie de récupération impossible pour", "Retour arrière impossible. Vérifie",
  "Opération interrompue. Vérifie les fichiers avant de continuer. Récupération dans",
];
const suffixes = Object.keys(catalog).filter(key => /^[a-z]|^[.)]/.test(key) && key.length > 9)
  .sort((a, b) => b.length - a.length);

export function message(text: string): string {
  if (!text || current === "fr") return text;
  if (Object.prototype.hasOwnProperty.call(catalog, text.trim())) return t(text);
  const prefix = prefixes.find(key => text.startsWith(key));
  const rest = text.slice(prefix?.length ?? 0);
  if (prefix?.endsWith("(")) {
    const tail = suffixes.find(key => key.startsWith(")") && rest.includes(key));
    if (tail) return t(prefix) + rest.replace(tail, () => t(tail));
  }
  const suffix = suffixes.find(key => rest.endsWith(" " + key) || (key.startsWith(".") && rest.endsWith(key)));
  if (prefix || suffix) {
    return (prefix ? t(prefix) : "") + (suffix ? rest.slice(0, -suffix.length) + t(suffix) : rest);
  }
  return text.split(/(?<=\.) (?=[A-ZÉ])/).map(part => t(part)).join(" ");
}
