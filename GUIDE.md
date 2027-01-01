# Guide d’OptiMako

[Installation et retrait](README.md) · [Récupération](#récupération) · [Données locales](#données-locales)

## Mise à jour d’OptiMako

Quand une mise à jour est disponible, sélectionne le bouton de version en bas du panneau pour lire les notes en anglais avant de télécharger le ZIP. Les flèches permettent de parcourir les notes à la manette. Si le ZIP est déjà présent, OptiMako indique s’il correspond à la publication et conserve le fichier. L’installation reste manuelle dans les réglages développeur de Decky Loader.

## MAKO Scaler

Installe MAKO dans **Composants**. Jeu fermé, choisis **Upscaling → Moteur → MAKO Scaler**. Si tu remplaces OptiScaler, applique le profil pour retirer ses fichiers et modifier les options Steam. La génération d’images reste indépendante dans **Framegen**. Désactive **Génération MAKO** pour utiliser le scaler seul.

Jeu fermé, règle **Suréchantillonnage** puis applique le profil. Pour un jeu en 1280 × 800 avec une cible Gamescope de 1920 × 1200, voici les résolutions attendues sur une surface compatible.

| Suréchantillonnage | Comportement | Sortie |
|---|---|---|
| Désactivé par défaut | Jusqu’à 2× sans dépasser la cible Gamescope | 1920 × 1200 |
| Activé | 2× même au-delà de la cible, avec une charge GPU accrue | 2560 × 1600 |

Les anciens profils conservent leur facteur personnalisé. Modifier le suréchantillonnage remplace ce facteur par 2×. Le réglage **Utiliser FP16** est commun à MAKO Scaler et MAKO FG. Désactive-le pour forcer le FP32 sur ce jeu.

En jeu, **Upscaling** affiche les résolutions source et effective rapportées par MAKO. Pour éviter les ralentissements pendant une bascule, les réglages de résolution restent verrouillés. La netteté et le SMAA restent modifiables quand le scaler est actif. Le SMAA nécessite MAKO Renderer 5.8 ou plus récent et lisse les contours avant agrandissement en SDR uniquement.

## Shaders

Jeu fermé, ouvre **Shaders**, active les shaders et choisis les effets avant d’appliquer le profil. MAKO Renderer fournit vkBasalt et les effets. Tu peux les utiliser seuls, sans activer la génération ni l’agrandissement. Évite les options de lancement MangoHud ou vkBasalt en parallèle.

Les deux menus restent disponibles en jeu. **Anticrénelage final** lisse l’image après l’agrandissement et avant le préréglage. **Doux (FXAA)** adoucit aussi les petits détails. **Net (SMAA)** les préserve davantage. Si tu utilises déjà le SMAA avant agrandissement, commence avec l’anticrénelage final désactivé.

Dans **Préréglage**, essaie **Naturel** pour une légère retouche, **Couleurs vives** pour un jeu terne ou **Image nette** pour une image floue. **HDR doux** et **HDR Look (SDR)** simulent deux intensités de HDR sur une image SDR. **Cinéma** renforce le contraste et atténue les couleurs. **Cel-shading** souligne les contours et ravive les couleurs, y compris sur les interfaces.

**Cel-shading** reprend le principe du [MMJ Cel Shader de MMJuno](https://github.com/libretro/glsl-shaders/blob/master/cel/presets/MMJ_Cel_Shader_variant.glsl) avec les réglages du [port ReShade](https://pastebin.com/yW8RVTGX). Il lisse les textures et simplifie les dégradés. Pour un jeu PS1, essaie une résolution interne de 4× dans l’émulateur.

Le curseur **Intensité** ajuste le rendu de 50 à 150 % par pas de 5 %. Chaque jeu mémorise une intensité par préréglage. Au premier essai, elle vaut 100 %. Si tu changes de préréglage ou choisis **Désactivé**, tu retrouveras ton réglage en revenant dessus. L’anticrénelage reste indépendant.

Choisis **Désactivé** pour comparer avec l’image d’origine tout en conservant l’anticrénelage choisi. Un ancien profil **Personnalisé** conserve ses effets jusqu’à ce que tu choisisses un préréglage. Les changements sont enregistrés par jeu et peuvent provoquer une brève saccade.

## Elden Ring sur Steam

Après l’installation Steam, lance une première fois le jeu sans mod jusqu’au menu pour qu’il crée sa configuration graphique. Quitte le jeu, ouvre **Elden Ring → Upscaling** et sélectionne **OptiScaler** pour activer le profil Elden Ring. La configuration testée sur Legion Go 2 associe OptiScaler Nightly, ERSS-FG 4.14.1 et FSR 4.1.2 Lite. Le profil cible uniquement le jeu Steam 1245620. Il ne concerne pas Nightreign.

1. Sélectionne **Créer le raccourci Patreon d’ERSS-FG**. Passe en mode Bureau, ouvre **Téléchargements** et clique sur **ERSS-FG Patreon.desktop**. Connecte-toi avec un compte Patreon gratuit et ouvre la dernière publication ERSS dans la [collection de huutaiii](https://www.patreon.com/collection/170306?view=expanded). Choisis le fichier **ERSS-FG** (`ERSS-FG-v*-Releases.7z` ou `ERSS-FG-v*-Release.7z`). Laisse l’archive dans **Téléchargements** sans l’extraire et reviens en mode Jeu. OptiMako fournit le mot de passe automatiquement lors de l’import.
2. À la première installation, applique le profil pour importer la version la plus récente détectée. Pour une mise à jour ultérieure, choisis **Mettre à jour vers…** sur la page du jeu puis applique le profil. Le lanceur charge ERSS-FG via `D3D12.dll` et OptiScaler via `winmm.dll`. Le correctif 16/10 est actif par défaut. Désactive-le sur écran 16/9.
3. Au premier lancement, le profil règle FSR sur **Qualité**. **Inser** ouvre OptiScaler et **F1** ouvre ERSS-FG. Les modifications ultérieures sont conservées à la fermeture normale du jeu.
4. **Jeu hors ligne uniquement.** Lance le jeu depuis Steam avec les options générées. Le lanceur intègre le mode temporaire d’[er-patcher-2](https://github.com/helpme970/er-patcher-2). Il vérifie la version, partage les données du jeu par liens physiques quand le disque le permet, crée une copie temporaire de l’exécutable et laisse le lanceur protégé d’origine intact. Si le motif du correctif n’est pas unique, la copie conserve le format d’origine. Pour revenir au jeu en ligne, désactive le profil Elden Ring, applique puis vérifie la restitution des options Steam.

Avant chaque lancement avec ERSS-FG, OptiMako vérifie les quatre DLL Visual C++ x64 du préfixe Proton 1245620. Si nécessaire, il installe ou répare la version 14.52.37025 avec le redistribuable de Steamworks Shared vérifié par SHA-256, puis contrôle les DLL avant de démarrer le jeu. Si le paquet manque ou a changé, vérifie les fichiers de Steamworks Common Redistributables dans Steam. Une version plus récente complète est conservée.

OptiMako accepte ERSS-FG 4.14.1 et les versions plus récentes qui conservent le même format. L’empreinte SHA-256 de la 4.14.1 est vérifiée. Pour les versions suivantes, les contrôles du contenu et des CRC ne garantissent pas l’origine du fichier. Utilise uniquement les archives de l’auteur. Aucune DLL ERSS-FG n’est distribuée avec OptiMako.

Après une fermeture forcée, les copies temporaires ne sont jamais proposées comme cibles d’installation. Au prochain lancement hors ligne ou à la prochaine application ou désactivation du profil, OptiMako retire les sessions interrompues reconnues et conserve leurs journaux et réglages dans `~/.config/optimako/1245620/recovery-*`. Les dossiers contenant des fichiers inconnus ou un exécutable différent sont laissés en place.

**Composants → Réinitialiser ce profil** retire les fichiers gérés, les réglages locaux d’ERSS et d’ERSS-FG, leurs caches et journaux reconnus, le profil MAKO propre au jeu et les options de lancement ajoutées. Dans le préfixe Proton 1245620, la réinitialisation supprime également le fichier `pixie` d’ERSS-FG et les trois journaux d’installation Visual C++ d’OptiMako. Les sauvegardes du jeu, le préfixe Proton et ses éventuelles sauvegardes, Visual C++ et l’archive téléchargée restent disponibles. La réinitialisation retire aussi le raccourci Patreon créé par OptiMako s’il est intact. La désactivation retire les fichiers gérés du jeu. Si tu as modifié les options de lancement pendant l’utilisation de ce profil, rétablis la ligne générée ou la ligne d’origine avant le retrait.

## Choisir un profil

Le panneau donne la priorité au jeu lancé, puis à la fiche Steam ouverte. Depuis l’accueil, **Choisir un jeu** liste les jeux installés et les raccourcis hors Steam. Quitter la fenêtre sans choisir ramène au panneau. La sélection manuelle est temporaire. Fermer le panneau ou quitter la fiche ne supprime aucun réglage.

Si tu modifies les options de lancement Steam à la main, conserve le bloc ajouté par OptiMako et un seul `%command%`. En cas de commande ambiguë, le plugin bloque le retrait. Sauvegarde ta ligne actuelle avant de la corriger. Si tu as déjà rétabli la ligne d’origine à l’identique, tu peux désactiver le composant puis appliquer le profil, y compris pour un raccourci Flatpak.

L’analyse se fait à la sélection. Elle utilise le choix de compatibilité Steam, les exécutables et les bibliothèques graphiques. Les dossiers de lanceurs multiples, les émulateurs et les raccourcis complexes peuvent rendre le résultat incertain. Vérifie la cible avant d’appliquer. Quand le profil est ouvert depuis Decky et Quick Tab, les deux vues partagent les mêmes réglages.

## Compatibilité OptiScaler

Dans **Upscaling**, ouvre **Compatibilité OptiScaler** même si OptiScaler est désactivé. OptiMako télécharge la [liste communautaire](https://github.com/optiscaler/OptiScaler/wiki/Compatibility-List) et recherche le titre localement. La copie est actualisée à la consultation après 24 h et reste utilisable hors ligne. Les notes conservent la langue du wiki. Vérifie les prérequis et les restrictions Linux avant d’activer le profil. Aucune option ne change automatiquement.

La liste est partielle. Un titre localisé ou un raccourci renommé peut aussi empêcher la correspondance.

## Installation externe

**Nettoyer** détecte aussi un ancien fichier `FRAMEGEN_PATCH`, seul ou à côté d’une installation FSR4Lite. OptiMako vérifie le jeu, le dossier cible et l’absence de sauvegardes à restaurer, puis sauvegarde le marqueur avec les autres fichiers reconnus. Les chemins de DLL et les options Steam inscrits dans ce fichier ne suffisent pas à autoriser leur modification. Si le marqueur est invalide ou mentionne des sauvegardes, utilise le gestionnaire d’origine.

Si Decky se déconnecte pendant le nettoyage, garde le jeu fermé et rouvre son profil. OptiMako vérifie le journal de l’opération avant de rétablir les options Steam. Une modification manuelle est conservée. Si les fichiers ou le profil ont changé, vérifie le dossier du jeu et les propriétés Steam avant de relancer. Le journal de conflit reste dans les réglages OptiMako sous le nom `external-APPID-conflict-….json`. Il peut contenir des options personnelles.

Jeu fermé, OptiMako recherche les intégrations à l’ouverture du profil. Un interrupteur grisé accompagné de **Nettoyer** signale une installation externe. Utilise de préférence son gestionnaire d’origine. Pour retirer l’intégration détectée avec OptiMako, sélectionne **Nettoyer**, vérifie la ligne Steam proposée puis confirme. Si les deux composants sont externes, traite chacun séparément. La désactivation collective concerne uniquement les profils d’OptiMako.

Le contrôle porte sur les emplacements habituels des exécutables, les marqueurs internes des DLL candidates, les lanceurs, les variables MAKO et les options Steam identifiables. Une DLL générique comme `dxgi.dll` ou une surcharge Wine isolée ne suffit pas à attribuer un fichier à OptiScaler. Les scripts opaques, liens, dossiers partagés et installations atypiques peuvent nécessiter une intervention depuis l’autre gestionnaire. Les fichiers inconnus restent en place et peuvent bloquer une nouvelle installation. Ne supprime pas les DLL natives du jeu.

Pour une installation FSR4Lite, OptiMako vérifie le manifeste local, la DLL de chargement, l’exécutable et les fichiers déclarés avant de proposer le retrait. Il conserve les fichiers non répertoriés, sauf le journal identifié d’OptiScaler. Si le manifeste est illisible, mentionne ReShade, prévoit des sauvegardes à restaurer ou contient une entrée inconnue, utilise le gestionnaire d’origine. Lorsque la ligne d’origine est connue, OptiMako la rétablit à l’identique si la seule différence est le marqueur de commande ajouté par le lanceur. Il conserve les autres modifications manuelles.

Avant de confirmer le nettoyage, vérifie la liste des fichiers et la ligne Steam proposées. Sans manifeste FSR4Lite, le nettoyage des fichiers nécessite une DLL de chargement reconnue. Si seuls des éléments ambigus subsistent, vérifie-les avec le gestionnaire d’origine.

Le nettoyage enregistre les fichiers retirés et la commande précédente dans `external-backups/APPID-…/` sous les données OptiMako. Si une restauration échoue, OptiMako poursuit les autres copies et indique les fichiers à vérifier. Pour une restauration manuelle, jeu fermé, consulte `restore.json` et recopie les fichiers de `files/` aux chemins relatifs indiqués, sans écraser un mod ou une mise à jour. Rétablis la ligne Steam seulement si elle est toujours adaptée. Garde ces copies privées. Elles peuvent contenir des options personnelles. Le moteur MAKO partagé et les réglages de l’autre gestionnaire sont conservés. Celui-ci peut réactiver son intégration.

Après le retrait d’une installation externe d’OptiScaler, les nouvelles copies complètes sont temporaires. Quand Steam confirme les options du même jeu et qu’OptiMako vérifie le remplacement d’OptiScaler dans le même dossier, les anciennes DLL et les journaux reconnus sont retirés. Les préférences INI externes restent dans `files/`, avec leur inventaire et l’ancienne commande dans `preferences.json`. Elles restent distinctes de la dernière sauvegarde de préférences gérée dans `recovery/`.

Jeu fermé, **Composants → Nettoyer les sauvegardes…** calcule l’espace récupérable et présente les jeux concernés avant confirmation. Les copies antérieures à la beta19 nécessitent cette action manuelle. Une copie nettoyée ne permet plus de restaurer l’installation complète. Une archive incomplète, modifiée, contenant un fichier inconnu ou liée à un conflit reste protégée. Si les fichiers changent après l’aperçu, relance l’analyse. Les caches Stable et Nightly, les profils et les sauvegardes MAKO restent en place.

Pour un raccourci hors Steam déjà supprimé, ouvre **Composants → Profils orphelins → À nettoyer**. Le retrait vérifie le dossier et l’inventaire d’origine avant de toucher aux fichiers gérés. En cas de disque inaccessible ou de dossier partagé, vérifie les autres profils et reconnecte les supports. Le nettoyage ne recrée pas le raccourci. Il conserve le profil, que tu peux ensuite supprimer séparément.

## Jeux et lanceurs Flatpak

Ferme le jeu et quitte complètement son lanceur. Active MAKO dans le profil Steam puis applique le profil, même si MAKO était déjà actif avant la mise à jour. Relance depuis Steam. Pour un jeu OpenGL comme Minecraft Java avec Prism Launcher, active aussi **Réglages avancés → Compatibilité OpenGL (Zink)**.

OptiMako reconnaît les raccourcis qui ciblent directement `flatpak` avec la commande `run` et les scripts standard de Flatpak dans `exports/bin`. Les scripts personnalisés qui masquent la commande Flatpak ne sont pas détectés. Un lanceur qui ouvre un second environnement isolé peut nécessiter un raccourci direct vers le jeu.

L’application reçoit un accès en lecture aux fichiers Vulkan, au moteur et à la configuration de MAKO pour ce lancement. Seul le dossier d’état `runtime-state` reçoit un accès en écriture. Les permissions permanentes de Flatpak restent inchangées.

### Minecraft Java avec Prism Launcher

Configuration testée sous SteamOS avec Prism Launcher en Flatpak et MAKO Renderer 5.9.0 installé par le plugin Decky MAKO. Depuis OptiMako 1.0.5, ce profil peut utiliser Zink avec le lanceur partagé `mako-run`.

1. Quitte Minecraft et ferme complètement Prism, y compris dans la zone de notification.
2. Conserve ton raccourci Steam s’il lance déjà directement l’instance via Flatpak. Pour en créer un, indique `flatpak` comme cible et `run org.prismlauncher.PrismLauncher --launch "Demo"` comme options de lancement. Remplace `Demo` par l’identifiant de ton instance Prism.
3. Dans OptiMako, ouvre le profil de ce raccourci. Active **MAKO ×2**, puis **Réglages avancés → Compatibilité OpenGL (Zink)**. Laisse OptiScaler désactivé.
4. Pour reproduire le test à 70 Hz, règle la limite de base de MAKO sur **35 FPS**. Applique le profil et lance Minecraft depuis Steam.
5. Entre dans un monde et ferme le menu d’accès rapide. Ouvre **F3** avec un clavier ou associe cette touche à un bouton via Steam Input. Sur le Deck testé, Minecraft affichait **35 FPS** et le compteur Steam **70 FPS**. Le compteur Steam seul ne suffit pas à vérifier le doublement.

Pour vérifier Zink, cherche `zink` dans la ligne `OpenGL Renderer` du fichier `logs/latest.log` de l’instance. Si le jeu se bloque, quitte aussi Prism, désactive Zink et réapplique le profil avant de relancer.

## Régler MAKO

Dans **Framegen**, utilise MAKO Renderer 5.8.0 ou plus récent pour profiter de tous ces réglages.

Pour changer le type de génération, le mode MAKO, le lissage, la caméra ou le déplacement, sélectionne le curseur et utilise gauche ou droite. Le choix s’affiche à côté du nom du réglage. En jeu, si tu t’arrêtes sur une valeur intermédiaire, le plugin peut déjà l’appliquer.

| Commande | Effet |
| --- | --- |
| 1X | Suspend la génération, le moteur reste chargé. Sélectionne 2X, 3X ou 4X pour reprendre. |
| Fixe | MAKO applique le multiplicateur choisi à chaque image réelle. |
| Adaptatif | Le multiplicateur devient un plafond. La cible désigne les FPS après génération. |
| Partitionné | Choisis les FPS réels. OptiMako conserve ta préférence pendant la pause et ajuste la cible si la limite Steam l’impose. Le rapport visé compare la sortie à la cible réelle. Il ne mesure ni les images produites ni la latence. Pour une sortie de 90 FPS, 72 FPS réels donnent ×1,25. Si les commandes semblent moins réactives, essaie 45 FPS réels (×2) ou désactive la limite Steam. OptiMako laisse tes réglages Steam inchangés. |
| Cible FPS | Pour un nouveau profil, le plugin essaie de lire la fréquence active avec `xrandr`. La valeur de repli est 144 FPS, dans une plage de 30 à 240. |
| Fréquence estimée | En mode partitionné, ce curseur apparaît uniquement si la fréquence est inconnue. Indique la fréquence de l’écran en Hz pour corriger le calcul sans changer le mode d’affichage. La détection automatique reprend la priorité dès qu’une mesure est disponible. |
| FPS réels max. | En mode fixe, choisis un plafond de 30 à 144 FPS avant génération ou désactive-le avec Off. En modes adaptatif et partitionné, le curseur disparaît et le plafond manuel reste en mémoire pour le retour au mode fixe. Une limite plus basse fixée dans le jeu reste déterminante. |

### Réglages avancés

| Commande | Effet |
| --- | --- |
| Cadence lissée | Activée par défaut, elle stabilise le rythme d’affichage. En mode partitionné ou fixe avec un plafond de FPS réels, le plugin la masque et la désactive. Il rétablit ton choix en mode adaptatif ou fixe sans plafond. |
| Lissage des mouvements (Motion Boost) | Désactivé, moyen, fort ou extrême. Les rotations paraissent plus fluides, mais les détails en mouvement perdent en netteté dans les images générées. |
| Caméra et Déplacement | Choisis les commandes utilisées dans le jeu pour aider MAKO à limiter les traînées lors des changements de direction. Les commandes du jeu restent inchangées. Si les traînées ou la charge GPU augmentent, remets les deux sur « Désactivé ». |
| Réserve GPU | Off, 5 %, 10 %, 15 % ou 20 %. Son efficacité dépend de la télémétrie AMD. |
| Compatibilité OpenGL (Zink) | Pour Minecraft Java en OpenGL, mets MAKO Renderer à jour, ferme le jeu et son lanceur, active Zink dans les réglages avancés de MAKO, applique puis relance depuis Steam. Zink traduit OpenGL en Vulkan. Désactive-le si le jeu se bloque ou utilise déjà Vulkan. |
| Compatibilité HDR | Active le HDR dans Steam et le jeu. Coche cette option jeu fermé, applique le profil et relance. |

En jeu, seuls les réglages à chaud restent accessibles. Les réglages de génération sont enregistrés automatiquement si MAKO est déjà activé. Une hausse du multiplicateur peut interrompre brièvement le rendu ou nécessiter une relance. La mise à l’échelle MAKO est désactivée. OptiMako désactive la génération d’images interne d’OptiScaler pour éviter de cumuler les deux moteurs.

En mode partitionné, OptiMako réagit aux notifications de Steam sans surveillance périodique. Si la limite change pendant une sauvegarde, la dernière valeur est relue après celle-ci. Si le service reste occupé après trois nouvelles tentatives, rouvre le panneau une fois la sauvegarde terminée pour resynchroniser la cible.

Le panneau Steam peut suspendre temporairement MAKO. L’indication du plugin reflète l’état lu à l’ouverture. Pour évaluer le résultat, referme le panneau, laisse le mode adaptatif se stabiliser puis compare la fréquence de base et la sortie.

## Régler OptiScaler

Jeu fermé, active OptiScaler dans le profil puis ouvre **OptiScaler → Configuration**. Laisse **Utiliser Optiscaler Nightly** désactivé pour garder **Stable**, le choix initial des nouveaux profils. Active cet interrupteur pour suivre les [préversions v10](https://github.com/optiscaler/OptiScaler-nightly/releases). Si le canal manque, installe-le dans **Composants**, puis sélectionne **Appliquer au jeu**. Le changement concerne uniquement ce profil. Désactiver OptiScaler conserve le choix. Réinitialiser le profil rétablit Stable.

À l’accueil, **Composants** permet de gérer Stable et la Nightly installée séparément. Dans un profil, seul le canal choisi apparaît. Les deux caches disposent de leurs propres vérifications, notifications et versions de secours. La vérification quotidienne commune inclut la Nightly si elle est installée. Une mise à jour du cache laisse les jeux intacts jusqu’à la prochaine application des profils concernés.

Lors de la migration depuis le sélecteur global, chaque jeu équipé conserve la version effectivement installée. Le cache Nightly existant est déplacé sans téléchargement. Les deux formats de configuration restent séparés dans la sauvegarde des préférences du jeu. Si un mod inconnu bloque le remplacement, déplace-le hors du dossier OptiScaler avant de réessayer.

La nightly utilise notamment Fsr4GpuSupport=4, Fsr4Model=3, Dx12Upscaler=ffx et Dx11Upscaler=ffx_12. FakeNVAPI est intégré. Les deux bibliothèques AMD supplémentaires (amdxcffx64.dll et amdvkffx64.dll) proviennent de [GitLab](https://gitlab.com/db1261/fsr4-files) ou du miroir de secours indiqué par [fsr4-lite-steamos](https://github.com/drew1522/fsr4-lite-steamos/blob/main/sml_assets.py). Leurs empreintes SHA-256 sont fixées dans le plugin. Si elles ne correspondent pas, le changement est annulé.

Par défaut, OptiMako suit les [versions stables](https://github.com/optiscaler/OptiScaler/releases) et utilise la bibliothèque FSR 4.1.2 vérifiée. Si la nouvelle archive ne la contient pas, il essaie le cache, puis l’archive officielle 0.9.5. Le profil impose notamment `Fsr4ForceEnableInt8=3`, `Fsr4Update=true`, `Dx12Upscaler=fsr31`, `OptiDllPath=OptiScaler` et `FGOutput=nofg`.

**Configuration** permet de choisir le hook, jeu fermé. Le choix par défaut est `dxgi.dll`. Les autres choix sont `winmm.dll`, `version.dll`, `dbghelp.dll`, `d3d12.dll`, `wininet.dll` et `winhttp.dll`. OptiMako adapte `WINEDLLOVERRIDES`. Une directive Wine déjà présente peut bloquer l’application. Conserve une copie de ta ligne avant de modifier manuellement les propriétés Steam.

Sous Proton, OptiScaler prend en charge **DirectX 12**. La prise en charge de **DirectX 11** reste expérimentale. Sur Stable, elle utilise `Dx11Upscaler=fsr31_12`. Pour Baldur’s Gate 3, sélectionne la version Windows et DirectX 11. Le plugin recherche `bg3_dx11.exe` et active `UseFsr2Dx11Inputs`. La compatibilité dépend du rendu du jeu. Le rendu Vulkan natif n’a pas été validé dans ce profil Lite.

En jeu, **Upscaling → Indicateurs de fonctionnement** affiche le chargement d’OptiScaler et de FSR 4 Lite, ainsi que d’OptiPatcher et de REFramework si le profil les utilise. Si le jeu démarre encore, rouvre le profil après le chargement. La ligne **Rendu FSR** apparaît uniquement si un journal récent contient des appels répétés. Les journaux détaillés restent désactivés par défaut. Le chargement de la bibliothèque ne garantit pas que le jeu utilise le modèle Lite.

Sous les indicateurs, **Configuration appliquée** affiche en lecture seule le canal et la version d’OptiScaler, la DLL de hook et les versions disponibles de REFramework et d’OptiPatcher. Ces valeurs proviennent du profil enregistré pour le jeu. Les changements effectués dans le menu Inser ne sont pas suivis en direct.

Dans Steam Input, tu peux associer **Inser** à un bouton pour contrôler le modèle actif dans OptiScaler et **F10** à un autre pour ouvrir REFramework.

## Composants automatiques

La détection reste locale et les catalogues sont actualisés pendant l’installation ou la mise à jour des composants. Une source illisible, une révision invalide ou la disparition de plus de 10 % des identifiants de référence bloque la mise à jour. Le catalogue intégré sert de secours. Une évolution du format en amont peut nécessiter une nouvelle version d’OptiMako.

### REFramework

Si la DLL du cache manque ou ne correspond plus à son empreinte, ferme le jeu puis choisis **Composants → Réparer REFramework**. OptiMako télécharge la dernière publication vérifiée, même si sa version est identique. Lors d’une réparation à révision identique, la DLL divergente reste dans `reframework/recovery-*` dans les données du plugin. Lors d’un changement de révision, elle reste sous son ancien nom. Les fichiers du jeu restent inchangés jusqu’à la prochaine application du profil.

La version universelle non-VR provient des [publications de praydog](https://github.com/praydog/REFramework-nightly/releases). La première installation automatique utilise le cache ou la version de référence r1480. Chaque mise à jour associe la DLL à la liste [games.json](https://github.com/praydog/REFramework/blob/d8f215acbb7c69edfe959a8c60730f6910b12e52/tests/run/games.json) de la révision correspondante. Des contrôles supplémentaires protègent les identifiants déjà connus.

Un AppID Steam reconnu ou le nom exact de l’exécutable d’un raccourci Windows direct déclenche l’installation avec OptiScaler. Le chargement standard utilise `dinput8.dll`. Les anciennes branches Steam non-RT de Resident Evil 2, 3 et 7 sont exclues. La présence dans le catalogue REFramework ne garantit pas la disponibilité du DLSS ni celle de FSR 4.

**Monster Hunter Rise** utilise `d3d12.dll` pour OptiScaler et `ReShade64.dll` pour REFramework, conformément au [guide du jeu](https://github.com/optiscaler/OptiScaler/wiki/Monster-Hunter-Rise). Le profil géré active le correctif 16/10. Une configuration personnelle préexistante reste prioritaire. Choisis DLSS dans le jeu. Par défaut, **Inser** ouvre OptiScaler et **F10** ouvre REFramework. Les raccourcis personnalisés distincts sont conservés.

### OptiPatcher

OptiMako vérifie le nom complet de l’exécutable, y compris les variantes Unreal Win64 et WinGDK. Les noms génériques et certains jeux à restrictions sont exclus. Le [catalogue embarqué](py_modules/multifg/optipatcher.json) est remplacé dans le cache par les identifiants extraits de `OptiPatcher/dllmain.cpp` à la révision de la [publication rolling](https://github.com/optiscaler/OptiPatcher/releases/tag/rolling). Ce fichier source est analysé comme du texte. OptiMako affiche la date UTC du fichier ASI et compare les horodatages complets pour détecter les mises à jour publiées le même jour.

Le fichier `OptiScaler/plugins/OptiPatcher.asi` est installé et le chargement ASI est activé dans le jeu. Avec OptiScaler 0.9.5, la mention **(OP)** dans son panneau confirme que le correctif est appliqué. La présence du module en mémoire ne suffit pas. Voir la [liste officielle](https://github.com/optiscaler/OptiPatcher/blob/main/GameSupport.md).

**Palworld** sur Steam reçoit `-dx12` si la ligne ne précise pas déjà une API graphique reconnue. Sélectionne TSR puis DLSS dans le jeu. [Guide Palworld](https://github.com/optiscaler/OptiScaler/wiki/Palworld).

## Récupération

| Symptôme | Action conseillée |
| --- | --- |
| Options Steam non confirmées | Ferme le jeu, vérifie les propriétés Steam, puis rouvre le profil et réapplique-le. Une réponse Steam absente ne vaut pas une ligne vide. |
| Fichier déjà présent ou remplacé | Identifie le propriétaire de la DLL. Déplace la copie personnelle avant de réessayer. Annule la réparation si tu souhaites conserver un mod à cet emplacement. |
| Fichiers absents après vérification Steam | Attends la fin du téléchargement puis utilise **Réparer le profil**. Une DLL remplacée après changement de version du jeu peut être conservée dans `preserved/` après confirmation. |
| Lanceur MAKO absent | Réinstalle MAKO puis réapplique le profil, ou désactive MAKO et applique le changement pour retirer le lanceur des options Steam. |
| Le jeu ne démarre plus | Désactive les composants et applique le profil. Si nécessaire, restaure tes options Steam sauvegardées et vérifie les fichiers du jeu. Ne supprime pas en bloc les DLL, les scripts ou les dossiers de mods. |
| Une mise à jour Nightly pose problème | Désactive **Utiliser Optiscaler Nightly** et réapplique le profil pour repasser à Stable. OptiMako ne propose plus de retour à une version précédente des composants. |
| Profil illisible | Sauvegarde le fichier concerné dans un dossier privé. Restaure une copie valide et vérifie la ligne Steam avant de poursuivre. Ne crée pas de profil vierge par-dessus une installation active. |

**Réinitialiser ce profil…** désactive les composants, rétablit les options gérées et ignore les préférences sauvegardées à la prochaine activation. Cette action est distincte du retrait habituel, qui conserve les préférences.

Après désinstallation d’un jeu, reconnecte d’abord toutes les bibliothèques externes. Depuis l’accueil, ouvre **Composants → Profils orphelins**. Si un jeu porte la mention **À nettoyer**, sélectionne-le ou ouvre sa fiche Steam. Désactive l’interrupteur puis choisis **Appliquer au jeu** pour retirer les fichiers gérés et rétablir les options Steam en conservant tes préférences. **Réinitialiser ce profil…** permet aussi de repartir des réglages par défaut. Si le disque contenant les fichiers OptiScaler est inaccessible ou si Steam réinstalle le jeu, le nettoyage est bloqué.

Pour effacer ensuite les réglages du profil, retourne dans **Profils orphelins** et confirme sa suppression individuelle.

## Désinstaller OptiMako

Retirer OptiMako depuis Decky laisse les options Steam et les fichiers déployés en place. OptiScaler, OptiPatcher et REFramework se chargent depuis le dossier du jeu. Steam lance MAKO via `~/.local/bin/mako-launch` ou l’ancien `mako-run`, avec les réglages de `~/.config/mako-render/`. Ces composants peuvent donc continuer à fonctionner sans le panneau. Les commandes Decky, la détection des mises à jour et les réparations depuis le plugin deviennent indisponibles.

Pour revenir à la configuration initiale, ferme les jeux et reconnecte les bibliothèques externes. Depuis l’accueil Steam, ouvre **Composants → Désactiver toutes les intégrations**. Vérifie la liste puis confirme avec **Tout désactiver**. L’action retire les fichiers gérés d’OptiScaler, d’OptiPatcher et de REFramework, désactive MAKO et restaure les options de lancement des jeux Steam et des raccourcis. Les profils et les réglages sont conservés.

Le bilan compte uniquement les restaurations confirmées par Steam. Chaque jeu est traité séparément. Si des options ont été modifiées à la main, traite ce profil individuellement. En cas d’interruption, relance l’action pour les profils restants. Termine ces vérifications **avant** de retirer le plugin. Vérifie les options de lancement, y compris celles des raccourcis hors Steam. Si tu as déjà supprimé le plugin, réinstalle-le en conservant ses données et vérifie que les profils sont retrouvés. Si les profils manquent, garde une copie des lignes Steam et des mods personnels avant toute intervention manuelle.

**N’efface pas le lanceur MAKO tant qu’une ligne Steam l’utilise.** Son absence peut empêcher le jeu de démarrer. MAKO est partagé avec d’autres applications. Désactiver un profil ne désinstalle pas son moteur.

## Données locales

Les emplacements suivants correspondent à une installation Decky classique. Les dossiers réels sont fournis par Decky.

| Emplacement | Contenu |
| --- | --- |
| `~/homebrew/settings/OptiMako/` | Profils `game-APPID.json`, options Steam originales et écrites, inventaires et état des vérifications quotidiennes. |
| `~/homebrew/data/OptiMako/` | Caches de composants, catalogues et éventuelles versions précédentes. |
| `recovery/` dans les données | Dernière sauvegarde de préférences reconnue par jeu. Les DLL et journaux ne font pas partie des nouvelles sauvegardes. |
| `preserved/` dans les données | Copies de fichiers remplacés lors d’une réparation confirmée. |
| `~/.config/mako-render/` | Configuration partagée, profils `optimako-APPID`, copie précédente de `conf.toml` et réglages HDR par jeu. |

Si une opération est interrompue, OptiMako indique le chemin du dossier caché `.optimako-deploy-…` dans le jeu ou `.optimako-restore-…` lors d’une récupération. Ferme le jeu et conserve ce dossier en entier. `old/` contient les originaux déplacés qui n’ont pas encore été remis en place. `new/` peut contenir des fichiers préparés. Le marqueur `pending` bloque une nouvelle opération sur cette cible. Compare les fichiers avec le profil de jeu ou l’inventaire du composant avant toute restauration manuelle. Ne supprime pas le marqueur pour forcer une réinstallation.

Lors d’une mise à jour interrompue, conserve aussi le dossier `.optimako-snapshot-…` dans les données OptiMako. Son sous-dossier `old/` peut contenir la sauvegarde précédente du composant. Dans `recovery/`, les dossiers `.partial-…` correspondent à des copies inachevées qu’OptiMako ignore à la restauration.

Depuis la 0.1.128, si une mise à jour du moteur MAKO a été interrompue après la préparation du journal, ferme les jeux et ouvre **Composants → Récupérer MAKO**. Cette action rétablit uniquement les fichiers de la sauvegarde vérifiée. Les fichiers divergents sont copiés sous `mako-recovery-*/journal/divergences-*/` dans les données OptiMako. Les nouveaux fichiers étrangers à la sauvegarde restent en place. Après un arrêt brutal, le plugin ne peut pas dater les modifications manuelles. Vérifie tes modifications avant de confirmer. Une première installation sans version précédente ne dispose pas de cette récupération.

Quand tu désactives MAKO pour un jeu, OptiMako attend la confirmation des options Steam puis retire le profil `optimako-APPID` de la liste MAKO. Les réglages restent dans OptiMako pour recréer le profil à la réactivation. Au démarrage, OptiMako vérifie aussi les anciens profils désactivés.

Lors d’une réinitialisation, OptiMako retire aussi l’ancien profil du jeu dans `conf.toml` après migration vers un TOML individuel, si les réglages enregistrés permettent de le reproduire. Le profil global sélectionné et les profils personnalisés restent en place. Le fichier de lancement `optimako-APPID.conf` est retiré après confirmation Steam si son empreinte correspond à la copie générée. Les anciens fichiers sans empreinte doivent correspondre exactement aux réglages de lancement enregistrés. Il est reporté si MAKO est en cours d’utilisation ou si la configuration ne peut pas être vérifiée. Le nettoyage nécessite un lecteur TOML complet et la validation par `mako-cli`. La configuration précédente reste dans `conf.toml.optimako.bak`.

Si le retrait d’un profil orphelin échoue, conserve le dossier `.optimako-forget-…` indiqué dans `~/.config/mako-render/`. Compare les lanceurs de `old/` avec les fichiers en place avant de rétablir un original. Vérifie également `conf.toml` et sa copie `conf.toml.optimako.bak`. Un profil encore sélectionné comme profil global dans MAKO doit être désélectionné avant son retrait.

Au démarrage, OptiMako supprime les anciennes sauvegardes `previous-opti`, `previous-nightly` et `previous-mako` après vérification de leur contenu et de l’installation actuelle. Les dossiers modifiés ou nécessaires à une récupération sont conservés. Une mise à jour de MAKO crée une copie temporaire supprimée après validation.

Depuis la 0.1.127, chaque nouveau téléchargement OptiScaler vérifié produit un inventaire `.optimako-cache.json` dans le cache du canal. Le plugin vérifie les fichiers avant le déploiement, la mise à jour et la restauration. Les modèles et DLL du cache doivent rester intacts. Conserve les préférences dans le jeu. La désactivation du profil reste possible si le cache est endommagé.

Les anciennes installations sans inventaire sont reconnues hors ligne si leur contenu correspond exactement aux références de migration Stable 0.9.5 ou Nightly du 25 ou 26 décembre 2026. Pour un cache non reconnu, ferme les jeux et attends la fin des opérations. Dans `~/homebrew/data/OptiMako/`, déplace uniquement le dossier concerné (`opti` ou `nightly`) vers un emplacement de sauvegarde hors du plugin, puis réinstalle le canal depuis **Composants**. Le téléchargement peut fournir une version plus récente. Si le message concerne une ancienne sauvegarde non reconnue, conserve aussi son dossier `previous-opti` ou `previous-nightly` à part. Ne modifie pas les inventaires et ne déplace pas les fichiers du jeu.

À la réactivation, les préférences compatibles d’OptiScaler et de fakenvapi sont fusionnées avec le modèle courant. Sur Nightly v10, cela inclut les préférences de l’onglet personnalisé enregistrées en jeu. Les chemins, les plugins et les paramètres imposés par OptiMako restent contrôlés par ce modèle. Les préférences et la disposition de REFramework sont restaurées si les fichiers correspondants sont absents. Les paramètres graphiques internes du jeu ne sont pas sauvegardés par OptiMako.

La détection peut lire les raccourcis de plusieurs comptes Steam locaux. Les profils sont indexés par AppID et partagés dans l’installation Decky. Sur une machine partagée, contrôle les options de lancement de chaque compte avant de modifier un profil.

Pour migrer depuis Legion FrameGen, sauvegarde ses dossiers de réglages et de données. Copie les fichiers correspondants dans les dossiers OptiMako sans écraser un profil plus récent. Si nécessaire, remplace le raccourci Quick Tab. Les profils historiques enregistrés restent reconnus. Sans manifeste, le plugin laisse les anciennes options de lancement en place.

## Échelle de rendu URP

En passant de 1.0.3 à 1.0.4, fermez le jeu et réappliquez le profil OptiScaler une fois. Le bouton « Réparer le profil » installe la variante du bridge qui accepte les changements en jeu.

Dans Upscaling, choisissez de 50 à 100 % par pas de 5 %. Jeu fermé, appliquez le profil. En jeu, relâchez le curseur pour enregistrer la valeur sans relancer. Le message de confirmation indique que le bridge a reçu la consigne. Vérifiez le résultat dans l’overlay OptiScaler, car la résolution affichée par Decky est une estimation. À 100 %, le bridge laisse le jeu contrôler la résolution. Un changement effectué directement dans le menu OptiScaler ne synchronise pas le curseur Decky.

Ce curseur concerne Dinkum, Timberborn, The Planet Crafter, Shape of Dreams, Nuclear Option, Soulstone Survivors, SWORN, Castlevania: Belmont’s Curse, Egging On et Touhou Dystopian. Le réglage agit sur le chemin TAA d’URP lorsque celui-ci est disponible.

## UnityUpscalerBridge 0.5.2

Appliquez le profil OptiScaler, jeu fermé. Pour les jeux ci-dessous, OptiMako installe automatiquement le bridge. Les réglages des menus du jeu restent manuels. Sur les profils utilisant le TAA d’URP, OptiMako propose une échelle initiale de 75 % quand le bridge contrôle la résolution. Ajustez-la dans Upscaling. Vérifiez dans l’overlay que la résolution interne est inférieure à la résolution de sortie et que le modèle actif est INT8 Lite.

| Jeu Steam | AppID | Réglage |
|---|---|---|
| Castlevania: Belmont's Curse | 4231820 | OptiMako active Force TAA automatiquement. |
| Cities: Skylines II | 949230 | Choisis DLSS en jeu. |
| Dinkum | 1062520 | Force TAA automatique. Teste en DirectX 11 après le vol du dirigeable pour éviter les artefacts de l’intro. |
| Egging On | 2897610 | Choisis TAA en jeu. |
| House Flipper 2 | 1190970 | Choisis DLSS ou TAA en jeu. |
| Into the Dead: Our Darkest Days | 2239710 | Choisis DLSS en jeu. |
| LEGO Builder's Journey | 1544360 | Utilise DirectX 12 et choisis DLSS ou TAA. Évite le FSR 1 du jeu. |
| Lost in Random: The Eternal Die | 2564520 | Active TAA et règle l’échelle de rendu du jeu à 75 %. |
| Nuclear Option | 2168680 | OptiMako active Force TAA automatiquement. |
| PEAK | 3527290 | Choisis STP en jeu. |
| POOLS | 2663530 | Choisis DLSS, FSR ou TAA en jeu. |
| SWORN | 1763250 | Choisis TAA en jeu. |
| Shape of Dreams | 2444750 | Désactive la résolution dynamique en jeu pour conserver le TAA. |
| Sons of the Forest | 1326470 | Choisis DLSS ou TAA. Le bridge ne prend pas en charge le FSR 3 du jeu. |
| Soulstone Survivors | 2066020 | Choisis TAA en jeu. |
| The Planet Crafter | 1284190 | OptiMako active Force TAA automatiquement. |
| Timberborn | 1062090 | Utilise DirectX 11. OptiMako active Force TAA automatiquement. |
| Touhou Dystopian | 3265060 | Le bridge active le TAA automatiquement. |
| Warhammer 40,000: Rogue Trader | 2186680 | Active TAA et FSR en jeu. La qualité FSR règle la résolution interne. |
