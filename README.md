# OptiMako

OptiMako ajoute le panneau **Framegen et Upscaling** à [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader). Il gère par jeu la mise à l’échelle avec OptiScaler et la génération d’images avec MAKO. L’interface est en français.

**Version expérimentale.** Les essais en jeu ont été réalisés sur une Legion Go 2 sous Bazzite avec un Radeon 890M. La compatibilité dépend du jeu, du pilote et du matériel. Le profil OptiScaler impose **FSR 4.1.2 INT8 Lite**, y compris sur les autres GPU.

> **Avant de commencer**
>
> Réserve ces modifications aux jeux solo compatibles. Évite les jeux protégés par un anti-triche. OptiMako ne détecte pas tous les systèmes de protection. Il modifie les options de lancement Steam et peut ajouter des DLL au dossier du jeu. Retire les intégrations de tes anciens plugins avant de les désinstaller et sauvegarde tes réglages personnels.

## Que puis-je activer ?

| Jeu | OptiScaler | MAKO |
| --- | --- | --- |
| Windows sous Proton, DirectX 12 | Oui si le jeu fournit une entrée compatible | Selon le rendu Vulkan |
| Windows sous Proton, DirectX 11 | Expérimental | Selon le rendu Vulkan |
| Linux natif ou AppImage | Masqué si identifié comme natif | Selon le rendu Vulkan |
| Raccourci hors Steam | Si le plugin trouve une cible Windows | Selon le lanceur et le rendu |

OptiScaler utilise une entrée de mise à l’échelle temporelle du jeu, par exemple DLSS, FSR 2/3 ou XeSS. Sa présence dans le panneau ne garantit pas qu’une entrée fonctionne. Consulte la [liste de compatibilité d’OptiScaler](https://github.com/optiscaler/OptiScaler/wiki/Compatibility-List) pour les particularités de chaque titre.

Si un autre gestionnaire a déjà activé OptiScaler ou MAKO, consulte le [nettoyage des installations externes](GUIDE.md#installation-externe) avant de changer de plugin.

## Installer et configurer

1. Prépare Decky Loader sous Linux et vérifie que `curl`, `7z` et Bash sont disponibles. Prévois une connexion Internet pour les téléchargements et un accès en écriture au jeu. Lance le jeu une première fois sans mod, puis ferme-le.
2. Télécharge le fichier **OptiMako-X.Y.Z.zip** joint à la [version souhaitée](https://github.com/Fing3rSalad/DeckyOptiMako/releases). Dans les réglages développeur de Decky, installe ce ZIP directement. Les archives de code source générées par GitHub ne contiennent pas l’interface compilée.
3. Ouvre **OptiMako**. Utilise **R1** et **L1** ou touche les icônes latérales pour passer de **Framegen** (MAKO) à **Upscaling** (OptiScaler) et à **Composants**. Les modifications du profil restent en attente quand tu changes de panneau. Ouvre **Composants**. Installe OptiScaler, MAKO ou les deux. Le [canal OptiScaler](GUIDE.md#régler-optiscaler) se choisit par jeu dans **Upscaling → Configuration**. Stable est le choix par défaut. Nightly est expérimental et dispose de son propre cache. MAKO utilise son programme d’installation officiel dans `~/.local` et peut donc partager son moteur avec d’autres outils.
4. Jeu fermé, ouvre sa fiche Steam ou utilise **Choisir un jeu** depuis l’accueil. Vérifie le nom sous **Profil actif**. Active les composants souhaités, puis sélectionne **Appliquer au jeu** au-dessus de **Mako FrameGen**. Attends la confirmation de Steam.
5. Pour OptiScaler, active une entrée compatible dans les paramètres du jeu. Appuie sur **Inser** pour vérifier la version FSR et le modèle actif. Avec OptiScaler 0.9.5, cherche **FSR 4.1.2** et **Active: INT8 Lite**. Pour MAKO, commence par **2X** en mode **Équilibré**.

Lorsque le jeu est reconnu, OptiMako installe automatiquement **REFramework** ou **OptiPatcher** avec OptiScaler. Ces composants peuvent être chargés même si le jeu n’en a pas strictement besoin. MAKO seul ne les installe pas. [Consulter les exceptions, les réglages et les procédures de dépannage](GUIDE.md).

## Mettre à jour

**OptiMako** — À l’ouverture du panneau, le bouton de version affiche le résultat de la vérification de la dernière publication stable sur GitHub. Ce résultat est conservé 30 minutes. Appuie sur **A** pour relancer la vérification à tout moment. Si une mise à jour est disponible, confirme le téléchargement. OptiMako vérifie l’empreinte SHA-256 du ZIP et le dépose dans ton dossier de téléchargements. Installe ensuite ce ZIP depuis **Decky Loader → Développeur**, sans supprimer les données du plugin. La publication doit être accessible sans connexion à GitHub et contenir le ZIP installable.

**Composants**

La première ouverture du panneau chaque jour déclenche une vérification des versions. Elle ne s’exécute pas en continu. **À jour** permet une vérification manuelle. **Mettre à jour** remplace le composant choisi dans le cache ou, pour MAKO, le moteur partagé. Ferme les jeux concernés avant l’opération.

Les catalogues suivent les versions de REFramework et d’OptiPatcher. Pour mettre à jour les fichiers d’un jeu déjà configuré ou nouvellement reconnu, ouvre son profil et réapplique-le.

## Retirer les modifications

Retirer le plugin de Decky laisse les intégrations actives dans les jeux. Consulte le [guide de désinstallation](GUIDE.md#désinstaller-optimako) pour les conséquences et la récupération.

**Avant de désinstaller OptiMako**, ferme les jeux puis choisis **Composants → Désactiver toutes les intégrations** depuis l’accueil Steam. Confirme et vérifie le bilan. Tu peux aussi désactiver les deux interrupteurs de chaque profil puis sélectionner **Appliquer au jeu**. Vérifie ses options de lancement dans Steam. Les fichiers gérés sont retirés et la ligne d’origine est restaurée si elle n’a pas été modifiée entre-temps. En cas de conflit, conserve les fichiers personnels et suis le [guide de récupération](GUIDE.md#récupération).

Les profils, les préférences sauvegardées, le cache et le moteur partagé de MAKO peuvent rester sur le disque. La vérification des fichiers par Steam ne garantit pas la suppression des fichiers ajoutés par un mod.

## Confidentialité et signalement

La sélection des jeux et la lecture des profils se font localement. Les options de lancement d’origine et modifiées sont conservées dans les profils. Elles peuvent contenir des chemins personnels ou des identifiants. Les vérifications et installations contactent GitHub et ses services de téléchargement. Consulte le [guide](GUIDE.md#données-locales) avant de partager un journal.

Pour signaler un problème, précise la version du plugin, la distribution Linux, le GPU, le jeu, son API graphique, la version de Proton, les composants actifs et les étapes de reproduction. Supprime les noms de compte, jetons et chemins privés. Ne joins ni profil complet ni DLL.

## Compiler depuis les sources

Dans une copie propre sous Linux avec Node.js 24, pnpm 11 et Python 3.10 ou plus récent accessible par `python3`, exécute

```sh
pnpm install --frozen-lockfile --ignore-scripts
pnpm package
```

La commande vérifie les types, lance les tests Python et JavaScript, compile l’interface puis crée `out/OptiMako-X.Y.Z.zip`. Les tests sont aussi accessibles avec `pnpm test`. Aucun jeu ni composant graphique n’est requis pour ces tests.

Chaque compilation avec `pnpm build` ou `pnpm package` incrémente le dernier numéro de version dans `package.json`. Inclus ce fichier dans le commit de la version. Pour travailler sans changer de version, utilise `pnpm watch`.

## Origine et licence

Adaptation de [DeckyMultiFrameGen](https://github.com/ItszFinn/DeckyMultiFrameGen), distribuée sous [GPL-3.0-or-later](LICENSE). Voir les [crédits et notices](CREDITS.md). Les composants graphiques sont téléchargés séparément et conservent leurs licences respectives.
