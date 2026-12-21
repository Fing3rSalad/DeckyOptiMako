# OptiMako

[DeckyOptiMako](https://github.com/Fing3rSalad/DeckyOptiMako) · Dans Decky, sélectionne **OptiMako** pour ouvrir **Framegen et Upscaling**.

Plugin en français pour Decky Loader sous Linux, testé sur Bazzite. La compatibilité dépend du GPU, du pilote et du jeu. Cette adaptation privée de [DeckyMultiFrameGen 1.8.0](https://github.com/ItszFinn/DeckyMultiFrameGen) conserve la sélection automatique du jeu et les deux composants principaux. Voir les [crédits du projet d’origine](CREDITS.md) et les licences incluses.

## Première utilisation

1. Dans les anciens plugins, retire les patchs de chaque jeu et leurs options de lancement avant de désinstaller ces plugins. Sauvegarde les profils que tu veux garder. Désinstaller un plugin peut laisser ses DLL dans les dossiers des jeux.
2. Dans les réglages développeur de Decky Loader, installe le ZIP OptiMako. Ouvre le panneau **OptiMako** et déroule **Composants**.
3. Installe OptiScaler et MAKO. L’installation d’OptiScaler prépare automatiquement FSR 4.1.2 Lite.
4. Jeu fermé, ouvre sa fiche Steam ou choisis-le dans le panneau. Active les composants souhaités, puis sélectionne **Appliquer au jeu**. Pour le premier essai, privilégie un jeu solo DirectX 12 sans anti-triche. Active la mise à l’échelle compatible dans les paramètres du jeu. Le modèle utilisé doit encore être confirmé dans le menu ou les journaux d’OptiScaler.
5. Pour retirer le patch, désactive les deux interrupteurs puis applique à nouveau. Fais-le avant de désinstaller OptiMako. Les profils MAKO et le moteur partagé restent sur le disque.

En jeu, seuls les réglages à chaud restent accessibles. **Réglages avancés** regroupe la limite de FPS réels et la réserve GPU. Jeu fermé, ce volet contient aussi la compatibilité HDR. **Configuration** regroupe le hook et les indications propres au jeu. Un point bleu sur **Composants** indique une mise à jour disponible. La ligne sous le profil indique les composants chargés à l’ouverture, même quand Steam met MAKO en pause. « FSR 4 Lite » indique que la DLL est chargée par le jeu, sans confirmer le modèle utilisé pour le rendu.

Depuis l’accueil, **Choisir un jeu** ouvre une fenêtre défilante. Ferme-la sans sélectionner de jeu pour revenir au panneau. Le bouton **Appliquer au jeu** apparaît au-dessus de **Mako FrameGen** pour les changements nécessitant un jeu fermé. Si MAKO est déjà activé, ses réglages à chaud sont enregistrés automatiquement, même hors jeu. Le choix manuel est temporaire. Fermer le panneau ou revenir d’une fiche de jeu réinitialise la sélection sans effacer les réglages. Les raccourcis hors Steam sont inclus, même les AppImages lancées via env. Le plugin examine le choix de compatibilité Steam par jeu, les exécutables et les bibliothèques graphiques installées. Les jeux Linux natifs identifiés et les raccourcis sans cible Windows proposent MAKO seul. En cas de doute pour un jeu Windows, OptiScaler reste visible même sans DLL DirectX ou de mise à l’échelle identifiable. Sa présence ne garantit pas la compatibilité du jeu. Son fonctionnement dépend de Vulkan et du lanceur utilisé.

## Reprise après une erreur

Le sélecteur liste les titres sans analyser chaque dossier de jeu. L’analyse de compatibilité se fait à la sélection. Si Steam ne confirme pas la nouvelle ligne de lancement, le profil reste en attente. Jeu fermé, vérifie les propriétés Steam puis sélectionne **Appliquer au jeu**. Si les options ont changé entre la lecture et l’écriture, OptiMako suspend cette dernière.

Lors d’un remplacement ou d’un retrait, OptiMako compare les fichiers du dossier OptiScaler aux empreintes enregistrées depuis la version 0.1.22. Pour les anciennes installations, il utilise les fichiers disponibles dans le cache de la même version. Déplace tout fichier personnalisé signalé avant de réessayer.

## Migration depuis Legion FrameGen

Avant de retirer l’ancienne entrée, sauvegarde ses dossiers dans ~/homebrew/settings et ~/homebrew/data. Pour une première migration, copie le contenu des deux dossiers Legion-FrameGen dans les dossiers OptiMako correspondants, sans écraser un profil plus récent. Si Quick Tab est utilisé, remplace son raccourci par OptiMako. Les anciennes commandes Steam et les profils MAKO legion-APPID restent reconnus. Le prochain clic sur **Appliquer au jeu** utilise les nouveaux identifiants.

## REFramework automatique

Jeu fermé, active OptiScaler et choisis **Appliquer au jeu**. OptiMako installe automatiquement REFramework pour tous les jeux Windows du catalogue officiel reconnu, y compris les ajouts des futures mises à jour. Le chargement standard utilise dinput8.dll avec une règle Proton. Rise conserve son chargement particulier. Les anciennes branches non-RT de RE2, RE3 et RE7 ne sont pas prises en charge. La détection repose sur les identifiants Steam ou le nom exact de l’exécutable des raccourcis Windows directs. Si OptiScaler est déjà actif sur un jeu nouvellement reconnu, réapplique son profil une fois, jeu fermé. MAKO seul ne déclenche aucune installation de REFramework.

À chaque mise à jour de REFramework, OptiMako lit le fichier [games.json](https://github.com/praydog/REFramework/blob/d8f215acbb7c69edfe959a8c60730f6910b12e52/tests/run/games.json) de la révision indiquée dans la publication. La r1480 incluse comme référence fournit également le catalogue hors ligne pour la première installation. La détection reste locale. Si le catalogue est indisponible, ambigu, perd plus de 10 % des identifiants connus ou change un identifiant ou exécutable protégé, la mise à jour est annulée. Les profils enregistrés ne sont pas modifiés.

**Monster Hunter Rise** utilise une variante pour le 16:10. REFramework est facultatif pour OptiScaler dans ce jeu, mais ce profil les installe ensemble. Le [guide d’OptiScaler](https://github.com/optiscaler/OptiScaler/wiki/Monster-Hunter-Rise) recommande le hook d3d12.dll et le chargement de REFramework sous le nom ReShade64.dll. Sélectionne DLSS dans le jeu. Si aucun fichier re2_fw_config.txt n’existe, le plugin active le correctif de format d’image et laisse les bandes noires désactivées. Si les raccourcis se chevauchent, OptiMako sépare les menus. Par défaut, **Inser** ouvre OptiScaler dans tous les jeux et **F10** ouvre REFramework. Les touches personnalisées distinctes sont conservées.

Le premier déploiement utilise le cache ou télécharge sur demande la [version universelle non-VR de praydog](https://github.com/praydog/REFramework-nightly/releases/tag/nightly-01480-d8f215acbb7c69edfe959a8c60730f6910b12e52). L’archive et la DLL sont vérifiées par SHA-256. Aucune vérification périodique supplémentaire. En cas de conflit avec une DLL existante, l’installation est bloquée. Depuis la version 0.1.23, OptiMako relève les chemins déjà présents avant la première installation. Au retrait, il vérifie les empreintes des copies de DLL dans `_storage_` et identifie les journaux et réglages générés par REFramework. Il retire uniquement les dossiers reconnus et vides. Les scripts, plugins, liens et fichiers étrangers restent en place. Depuis la 0.1.25, seuls les fichiers INI modifiés d’OptiScaler et les réglages de REFramework (y compris la disposition de son interface) sont sauvegardés dans `~/homebrew/data/OptiMako/recovery/`. Les DLL et journaux identifiés restent disponibles temporairement pour annuler le retrait en cas d’erreur. Ils ne sont pas archivés. Seule la dernière sauvegarde automatique réussie de chaque jeu est conservée. Une erreur ou une opération sans fichier à sauvegarder laisse la précédente intacte. Les réglages graphiques internes du jeu restent sous ton contrôle.

Pour les anciens profils sans inventaire initial, le nettoyage automatique se limite aux fichiers dont OptiMako peut établir la provenance. Une DLL gérée qui a été remplacée bloque le retrait afin de protéger sa nouvelle version.

## Restauration automatique

À la réactivation, OptiMako reprend les préférences de la dernière sauvegarde reconnue pour ce jeu. Il réutilise les clés présentes dans les mêmes sections du modèle actuel d’OptiScaler et de fakenvapi. Les chemins de chargement, plugins, filtres de processus et paramètres imposés par OptiMako restent ceux du modèle actuel. Sans sauvegarde compatible, les valeurs par défaut s’appliquent.

Pour REFramework, le plugin restaure les réglages et la disposition de l’interface si les fichiers correspondants sont absents. Une configuration personnelle déjà présente reste prioritaire. Sur Rise, les réglages restaurés conservent le chargement spécial, le correctif 16:10 et le démarrage avec le menu fermé. Les options graphiques du jeu, dont le DLSS, restent indépendantes.

## DirectX 11 expérimental

OptiScaler sélectionne automatiquement le chemin DX11 vers DX12 avec Dx11Upscaler=fsr31_12. Ce réglage ne force pas le jeu à changer de moteur de rendu. Réapplique les profils existants pour mettre à jour leur INI. Les réglages DX11 personnalisés sont conservés. Le fonctionnement sous Proton dépend du jeu et de son intégration temporelle.

Pour Baldur’s Gate 3, utilise la version Windows via Proton et le mode DirectX 11. Le plugin recherche bg3_dx11.exe et active UseFsr2Dx11Inputs pour cette entrée FSR 2.2. Vérifie le modèle actif dans OptiScaler avant de conclure que Lite fonctionne.

## Diagnostic et réinitialisation

Les volets ouverts sont mémorisés pour le dernier jeu pendant la session Decky. Un changement de jeu les replie. La cible adaptative des nouveaux profils utilise la fréquence active arrondie fournie par xrandr, entre 30 et 240 FPS. Sans information disponible, elle reste à 144. Les profils déjà enregistrés conservent leur cible.

Depuis l’accueil, **Composants → Profils orphelins** lance une recherche ponctuelle. Reconnecte les bibliothèques externes avant de confirmer la suppression individuelle des réglages. Les manifestes Steam en cours de téléchargement, les sessions MAKO actives et les dossiers OptiScaler encore présents sont protégés. Les sauvegardes des jeux restent intactes.

Après une mise à jour réussie via OptiMako, **Composants** permet de restaurer la version précédente de MAKO ou du cache OptiScaler. Une seule version antérieure est conservée par composant. Réapplique ensuite les profils OptiScaler concernés. Aucun changement de version n’est effectué automatiquement.

À l’ouverture du profil, jeu fermé, OptiMako vérifie les fichiers gérés et les options Steam. Les empreintes sont mémorisées jusqu’à modification des fichiers. Les éléments manquants peuvent être réinstallés avec **Réparer le profil**. Après un changement de build Steam ou pour un ancien profil sans build, une DLL remplacée peut être réparée après confirmation. La copie de sécurité se trouve dans le dossier preserved des données du plugin. Annule si le fichier appartient à un mod. Une vérification préalable signale notamment un hook déjà occupé ou une directive Wine incompatible.

En jeu, une ligne indique les modules détectés dans le processus et l’état indiqué par MAKO au moment de l’ouverture. Aucun suivi continu. « Rendu FSR détecté » exige des appels de rendu répétés dans un journal récent. Les journaux ne sont pas activés par le plugin. La présence d’une DLL ne confirme pas le modèle utilisé pour le rendu. L’ouverture du menu Steam peut suspendre MAKO.

Jeu fermé, ouvre **Composants**, puis sélectionne **Réinitialiser ce profil…**. Après confirmation, les composants du jeu sont désactivés et les options Steam d’origine restaurées. La prochaine activation reprend les valeurs par défaut et ignore la précédente sauvegarde de préférences. Les autres jeux restent inchangés.

## Versions et réglages

- [REFramework](https://github.com/praydog/REFramework-nightly/releases) suit les versions universelles non-VR. La vérification est quotidienne et l’installation manuelle. L’archive est contrôlée par empreinte SHA-256 avant extraction de la DLL 64 bits. Une mise à jour du cache ne modifie aucun jeu en cours.

- [OptiScaler](https://github.com/optiscaler/OptiScaler/releases/latest) suit uniquement les versions stables officielles. La 0.9.5 fournit directement le modèle INT8 Lite. Si une nouvelle version ne fournit plus cette bibliothèque, le plugin récupère FSR 4.1.2 Lite dans le cache vérifié ou dans l’archive officielle 0.9.5. Il contrôle les empreintes et refuse les modèles de configuration incompatibles. Les réglages DirectX 12 sont Dx12Upscaler=fsr31, UpscalerIndex=0, Fsr4Update=true, Fsr4ForceEnableInt8=3, OptiDllPath=OptiScaler et FGOutput=nofg. Le hook par défaut est dxgi.dll. Les autres choix sont winmm.dll, version.dll, dbghelp.dll, d3d12.dll, wininet.dll et winhttp.dll. Le plugin adapte la directive WINEDLLOVERRIDES et conserve les fichiers du jeu. Change de hook jeu fermé. Un conflit de fichiers bloque l’application.
- [MAKO Renderer](https://github.com/eugeniosegala/MAKO/releases) utilise le programme d’installation Linux officiel partagé dans ~/.local. Le profil optimako-APPID utilise MAKO FG, un multiplicateur de 2 à 4 et l’un des quatre modes de qualité. En jeu, le multiplicateur et le mode sont enregistrés directement dans le profil MAKO. **1X** suspend la génération en laissant le moteur chargé. Sélectionne à nouveau un multiplicateur pour reprendre. Augmenter le multiplicateur peut entraîner une brève interruption ou nécessiter une relance. En mode adaptatif, le multiplicateur fixe un plafond et la cible correspond aux FPS après génération. La limite de FPS réels agit avant génération. La réserve GPU (5 à 20 %) dépend de la télémétrie AMD. Ces trois réglages sont désactivés par défaut. La compatibilité HDR est lue au démarrage. La mise à l’échelle MAKO est désactivée. Le fichier conf.toml précédent est sauvegardé avant modification.
- **Compatibilité HDR** apparaît sous MAKO. Active le HDR dans Steam, coche cette option, applique le profil et relance le jeu. Active ensuite le HDR dans le jeu. Le réglage est désactivé par défaut. Chaque jeu utilise sa propre copie de launcher.conf, actualisée à chaque application du profil.
- La première ouverture du panneau chaque jour vérifie les versions d’OptiScaler, de MAKO et des composants facultatifs installés. Le résultat persiste après redémarrage. Decky signale chaque nouvelle version une seule fois par composant installé. Clique sur **À jour** ou **Version indisponible** pour revérifier uniquement ce composant, sans installation ni changement du calendrier automatique. **Mettre à jour** télécharge et vérifie l’archive du composant choisi. Les mises à jour sont manuelles. Pour OptiScaler, REFramework et OptiPatcher, réapplique chaque profil concerné après une mise à jour. FSR reste en 4.1.2 Lite. Un changement de format chez les auteurs peut nécessiter une adaptation.
- L’application sélectionne automatiquement le dossier de l’exécutable. Les jeux à lanceurs multiples peuvent nécessiter une adaptation. Les fichiers d’une installation étrangère ne sont pas repris. Les réglages personnalisés sont sauvegardés hors du jeu au retrait ou à la réapplication.

## OptiPatcher

Pour les jeux Windows reconnus, **Appliquer au jeu** installe automatiquement [OptiPatcher](https://github.com/optiscaler/OptiPatcher) avec OptiScaler. Sur un profil déjà actif, réapplique le profil une fois, jeu fermé. L’option DLSS du jeu fournit ensuite les données à OptiScaler. Dans le menu **Inser**, la mention **(OP)** confirme l’application du correctif. Le chargement du fichier ASI seul ne le garantit pas.

Le catalogue local [optipatcher.json](py_modules/multifg/optipatcher.json) reprend les identifiants d’exécutables de la révision indiquée dans son champ source. La détection utilise les noms complets, y compris les variantes Unreal Win64 et WinGDK, sans dépendre de la langue du titre ni d’une bibliothèque particulière. Les noms génériques et certains jeux à restrictions sont exclus. La détection est limitée au profil ouvert. Ce catalogue intégré sert au premier démarrage et de secours hors ligne. À l’installation ou à la mise à jour d’OptiPatcher, OptiMako lit la révision indiquée dans la [publication officielle](https://github.com/optiscaler/OptiPatcher/releases/tag/rolling) et extrait les noms d’exécutables du fichier OptiPatcher/dllmain.cpp de cette révision. Aucun code téléchargé pour cette extraction n’est exécuté. Si la révision est ambiguë, si l’empreinte du fichier ASI est incorrecte ou si plus de 10 % des identifiants connus d’une catégorie disparaissent, la mise à jour est annulée. Sinon le fichier et le catalogue sont remplacés ensemble. La détection reste locale et les jeux existants ne sont modifiés qu’en réappliquant leur profil. Consulte aussi la [liste officielle](https://github.com/optiscaler/OptiPatcher/blob/main/GameSupport.md). Évite les jeux protégés par un anti-triche.

Le fichier officiel est vérifié par SHA-256, mis en cache et copié dans OptiScaler/plugins. OptiMako suit la date UTC du fichier de la publication rolling dans **Composants**. Après une mise à jour, réapplique les profils concernés. Le retrait d’OptiScaler retire la copie gérée et préserve les fichiers personnels.

Pour [Palworld](https://github.com/optiscaler/OptiScaler/wiki/Palworld) sur Steam, OptiMako ajoute l’argument -dx12 si aucune API graphique n’est déjà précisée. Choisis TSR avant de sélectionner DLSS dans le jeu.

## Compilation

Avec Node.js 24, pnpm et Python 3.10 ou plus récent, lance `pnpm install --frozen-lockfile`, `pnpm typecheck`, `pnpm test`, puis `pnpm package`. Le ZIP se trouve dans out/. Sur la console, curl, 7z et Bash sont nécessaires. Aucun binaire AMD, MAKO ou OptiScaler n’est inclus.

Licence GPL-3.0-or-later. Les bibliothèques téléchargées restent soumises à leurs licences respectives.
