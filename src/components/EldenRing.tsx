import { useEffect, useState } from "react";
import { ButtonItem, Field, PanelSectionRow as Row, ToggleField } from "@decky/ui";
import { erssArchives, erssPatreon } from "../backend";
import { t } from "../i18n.ts";
import type { LiveProfile } from "../model";
import type { Panel } from "../state/panel";

const label = (name: string) => name.replace("-v", " ").replace(/-Releases?\.7z$/, "");

export function EldenRing({ profile, busy, edit }: {
  profile: LiveProfile;
  busy: boolean;
  edit: Panel["edit"];
}) {
  const [files, setFiles] = useState<string[]>([]);
  const [shortcut, setShortcut] = useState<"idle" | "busy" | "ready" | "failed">("idle");
  async function createShortcut() {
    setShortcut("busy");
    const ready = await erssPatreon(profile.id).catch(() => false);
    setShortcut(ready ? "ready" : "failed");
  }
  const installed = profile.erssVersion?.startsWith("ERSS-FG-") ? profile.erssVersion : undefined;
  const latest = files[0];
  useEffect(() => {
    setFiles([]);
    let active = true;
    const scan = () => erssArchives(profile.id).then(list => {
      if (active) setFiles(list);
    }, () => { if (active) setFiles([]); });
    void scan();
    const timer = setInterval(scan, 4000);
    return () => { active = false; clearInterval(timer); };
  }, [profile.id, installed]);
  return <>
    <Row><Field focusable={false} label={t("Hors ligne uniquement")}
      description={t("Désactive le profil avant de rejouer en ligne.")}
    /></Row>
    <Row><Field focusable={false} label={t("FSR · Qualité par défaut")}
      description={installed ? label(installed) : latest
        ? label(latest) + " · " + t("Archive détectée. Applique le profil pour l’importer automatiquement.")
        : t("Place l’archive officielle ERSS-FG dans Téléchargements puis applique le profil.")}
    /></Row>
    {installed && (profile.erssImport || latest) && <Row><ButtonItem layout="below" disabled={busy}
      description={t("Applique le profil pour mettre à jour ERSS-FG.")}
      onClick={() => edit({ erssImport: profile.erssImport ? undefined : latest })}>
      {profile.erssImport ? t("Annuler la mise à jour") : t("Mettre à jour vers {0}", label(latest))}
    </ButtonItem></Row>}
    <Row><ToggleField label={t("Correctif 16/10")} checked={profile.wide ?? true}
      description={t("Désactive sur écran 16/9. Le jeu reste hors ligne.")}
      disabled={busy} onChange={wide => edit({ wide })} /></Row>
    <Row><ButtonItem layout="below" disabled={shortcut === "busy"}
      description={t("En mode Bureau, ouvre Téléchargements et clique sur « ERSS-FG Patreon.desktop ». Connecte-toi avec un compte Patreon gratuit.")}
      onClick={() => void createShortcut()}>
      {t("Créer le raccourci Patreon d’ERSS-FG")}
    </ButtonItem></Row>
    {(shortcut === "ready" || shortcut === "failed") && <Row><Field focusable={false}
      label={shortcut === "ready" ? t("Raccourci prêt dans Téléchargements.") : t("Impossible de créer le raccourci.")} /></Row>}
    <Row><Field focusable={false} label={t("Dernière version d’ERSS")}
      description={t("Télécharge ERSS-FG-v*-Releases.7z ou ERSS-FG-v*-Release.7z. Laisse l’archive dans Téléchargements sans l’extraire, puis reviens en mode Jeu pour appliquer le profil.")} /></Row>
  </>;
}
