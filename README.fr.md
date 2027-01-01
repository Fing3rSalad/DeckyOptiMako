![OptiMako — Génération d’images et mise à l’échelle pour Decky Loader](docs/images/optimako-banner.svg)

[![Téléchargements sur GitHub (dernière version)](https://img.shields.io/github/downloads/Fing3rSalad/DeckyOptiMako/latest/total?label=T%C3%A9l%C3%A9chargements%20%28derni%C3%A8re%20version%29&logo=github)](https://github.com/Fing3rSalad/DeckyOptiMako/releases/latest)

[English](README.md)

**Configurez une fois la génération d’images et la mise à l’échelle pour chaque jeu, puis appuyez sur Jouer dans Steam.**

OptiMako est un plugin [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) pour Linux. Il télécharge [MAKO](https://github.com/eugeniosegala/MAKO) et [OptiScaler](https://github.com/optiscaler/OptiScaler), installe les fichiers nécessaires à chaque jeu et configure ses options de lancement dans Steam. Vous pouvez utiliser l’un ou l’autre de ces outils, ou les combiner dans un même profil.

**OptiMako configure OptiScaler avec FSR 4.1.2 Lite (INT8) par défaut.** Il télécharge et vérifie la bibliothèque pour les versions Stable et Nightly. Vous n’avez rien à installer séparément pour profiter de FSR.

[Télécharger la dernière version](https://github.com/Fing3rSalad/DeckyOptiMako/releases/latest) · [Première configuration](#première-configuration) · [Utilisation quotidienne](#utilisation-quotidienne) · [Désinstallation](#désinstallation)

<p align="center">
  <img src="docs/images/framegen.png" width="42%" alt="Profil de Monster Hunter Rise avec MAKO en mode Fixe, multiplicateur 2X et préréglage Équilibré">
  <img src="docs/images/upscaling.png" width="42%" alt="Même profil avec OptiScaler, l’option Nightly et les instructions propres à Monster Hunter Rise pour REFramework">
</p>

> [!WARNING]
> Réservez OptiMako aux jeux solo compatibles. **Évitez les jeux équipés d’un système anti-triche.** OptiMako peut ajouter des DLL au dossier du jeu et ne détecte pas tous les systèmes de protection. Avant de passer à OptiMako, sauvegardez vos réglages personnalisés et retirez les intégrations existantes avec l’outil qui les a installées.

## Pourquoi MAKO et OptiScaler ?

**OptiScaler** permet à un jeu compatible de calculer l’image à une résolution inférieure. Par défaut, **FSR 4.1.2 Lite (INT8)** reconstruit ensuite l’image à la résolution cible. **MAKO** génère des images intermédiaires pour fluidifier les mouvements. Par exemple, si un jeu tourne à 45 images par seconde de façon stable, MAKO en mode 2X vise 90 images affichées par seconde. Le jeu continue de traiter vos commandes à sa cadence d’origine.

**Pourquoi j’ai choisi MAKO plutôt que Lossless Scaling.** Sur ma Legion Go 2, Lossless Scaling sollicite davantage le GPU. À mes yeux, la qualité d’image est équivalente ou inférieure à celle de MAKO, et je ressens autant de latence, voire plus. Le développement de Lossless Scaling me semble aussi avancer moins vite. Enfin, MAKO est gratuit et Lossless Scaling est payant.

En se limitant à un outil par fonction, OptiMako peut automatiser toute la configuration, du choix des fichiers propres à chaque jeu à la restauration des options de lancement d’origine. La prise en charge d’autres outils comme **HelixSR** demanderait de maintenir des procédures supplémentaires d’installation, de configuration et de désinstallation. Si la mise à l’échelle intégrée au jeu vous convient, vous pouvez la conserver et activer uniquement MAKO.

### Mon jeu est-il compatible ?

| Type de jeu | Points à vérifier |
| --- | --- |
| Jeu Windows sous Proton | OptiScaler nécessite une technologie de reconstruction temporelle compatible comme DLSS, FSR 2/3 ou XeSS. Privilégiez DirectX 12. La prise en charge de DirectX 11 reste expérimentale. MAKO nécessite un rendu Vulkan compatible. |
| Jeu Linux natif ou AppImage | Essayez MAKO avec Vulkan. OptiMako masque OptiScaler lorsqu’il détecte une version native. |
| Raccourci non-Steam ou Flatpak | Vérifiez quel exécutable le lanceur démarre. MAKO prend en charge les lanceurs Flatpak reconnus. Pour utiliser OptiScaler, OptiMako doit pouvoir identifier le jeu Windows. |

Les essais ont été réalisés sur une **Legion Go 2 sous Bazzite équipée d’un Radeon 890M**. OptiMako utilise le même modèle FSR Lite sur les autres GPU. Les résultats varient selon le jeu, le pilote et le matériel. Consultez la [liste de compatibilité d’OptiScaler](https://github.com/optiscaler/OptiScaler/wiki/Compatibility-List) pour connaître les prérequis de chaque jeu.

Ouvrez **Upscaling → Compatibilité OptiScaler** pour consulter le wiki communautaire avant d’activer OptiScaler. OptiMako recherche le titre localement et actualise la liste à la prochaine consultation après 24 heures. La dernière copie reste accessible hors ligne. Si le jeu manque à la liste, il peut être référencé sous un autre nom.

## Première configuration

1. Installez Decky Loader. Vérifiez que Bash, `curl` et `7z` sont disponibles, que vous pouvez écrire dans le dossier du jeu et que vous avez accès à Internet. Lancez le jeu une première fois sans modification, puis quittez-le.
2. Téléchargez **OptiMako-X.Y.Z.zip** dans la section **Assets** de la [dernière version](https://github.com/Fing3rSalad/DeckyOptiMako/releases/latest). Installez directement ce ZIP dans **Paramètres de Decky → Développeur**. Les archives de code source générées par GitHub ne contiennent pas l’interface compilée.
3. Dans Decky, ouvrez **Framegen et Upscaling**. Utilisez **L1 / R1** ou touchez les icônes latérales pour changer d’onglet. Dans **Composants**, installez **MAKO**, **OptiScaler Stable** ou les deux. MAKO utilise son programme d’installation officiel et peut partager son moteur avec d’autres outils.
4. Ouvrez la fiche du jeu dans la bibliothèque Steam, puis rouvrez le panneau et vérifiez le **Profil actif**. Dans **Framegen**, activez MAKO et commencez par **Fixe → 2X → Équilibré**. Dans **Upscaling**, choisissez **Désactivé**, **OptiScaler** ou **MAKO Scaler**. Les deux moteurs fonctionnent aussi sans génération d’images. Pour rester sur la version stable, laissez **Utiliser Optiscaler Nightly** désactivé. La capture ci-dessus montre la version expérimentale facultative.
5. Ajustez les réglages dans les deux onglets selon vos besoins, puis sélectionnez **Appliquer au jeu** en haut du panneau et attendez la confirmation. Pour les jeux reconnus, OptiMako configure également REFramework ou OptiPatcher avec OptiScaler. Si vous activez uniquement MAKO, ces outils ne sont pas ajoutés.
6. Lancez le jeu depuis Steam. Si vous avez activé OptiScaler, choisissez une entrée compatible dans les paramètres graphiques du jeu en suivant les indications de l’onglet **Upscaling**. Par exemple, dans Monster Hunter Rise, sélectionnez **DLSS** en entrée. OptiScaler peut alors utiliser **FSR 4.1.2 Lite** en sortie. Appuyez sur **Inser** pour vérifier que **FSR 4.1.2** et **INT8 Lite** apparaissent dans l’overlay d’OptiScaler.

### Elden Ring sur Steam

**Jeu hors ligne uniquement.** Ce profil concerne Elden Ring (Steam 1245620). Il lance une copie temporaire du jeu et conserve le lanceur protégé d’origine. Avant de rejouer en ligne, désactivez le profil, appliquez la modification et vérifiez que Steam a rétabli les options de lancement d’origine.

1. Lancez le jeu sans mod jusqu’au menu principal, puis quittez-le. La configuration testée sur Legion Go 2 associe **OptiScaler Nightly**, **ERSS-FG 4.14.1** et **FSR 4.1.2 Lite**.
2. Dans **Upscaling**, activez OptiScaler et sélectionnez **Créer le raccourci Patreon d’ERSS-FG**. En mode Bureau, ouvrez `ERSS-FG Patreon.desktop` dans Téléchargements et connectez-vous avec un compte Patreon gratuit.
3. Dans la [collection de huutaiii](https://www.patreon.com/collection/170306?view=expanded), ouvrez la dernière publication ERSS et téléchargez la pièce jointe **ERSS-FG** (`ERSS-FG-v*-Release.7z` ou `ERSS-FG-v*-Releases.7z`). Laissez l’archive dans Téléchargements sans l’extraire. OptiMako vérifie l’empreinte SHA-256 de la 4.14.1. Il accepte les versions suivantes de même structure sans pouvoir en vérifier l’origine.
4. Revenez en mode Jeu, désactivez le correctif 16/10 si votre écran est au format 16/9 et appliquez le profil. Le premier import sélectionne l’archive compatible la plus récente. Pour mettre à jour ERSS-FG, sélectionnez ensuite la nouvelle version sur la page du jeu et réappliquez le profil.
5. Lancez le jeu depuis Steam. OptiMako vérifie le préfixe Proton et installe ou répare Visual C++ x64 depuis Steamworks Shared si nécessaire. FSR démarre en mode **Qualité**. **F1** ouvre ERSS-FG et **Inser** ouvre OptiScaler.

La [réinitialisation du profil](GUIDE.md#elden-ring-sur-steam) supprime les fichiers gérés, les réglages et les journaux d’installation. Elle conserve les sauvegardes du jeu, le préfixe Proton, Visual C++ et l’archive téléchargée.

### Minecraft Java avec Prism Launcher (Flatpak)

Fermez Minecraft et quittez complètement Prism Launcher. Dans le profil du raccourci Steam de Prism, activez **MAKO ×2** et **Réglages avancés → Compatibilité OpenGL (Zink)**. Appliquez le profil puis relancez le jeu depuis Steam. Zink traduit les appels OpenGL en Vulkan pour MAKO. OptiScaler est inutile pour cette configuration.

Sur Steam Deck à 70 Hz, avec une limite de 35 FPS dans MAKO, **F3** dans Minecraft indiquait 35 FPS et Steam affichait 70 FPS avec les images générées. Comparez les compteurs en jeu, menu d’accès rapide fermé. Consultez le [guide du raccourci Prism](GUIDE.md#minecraft-java-avec-prism-launcher) pour reproduire ce test.

### Puis-je changer d’upscaler dans l’overlay d’OptiScaler ?

Oui, si OptiScaler propose une autre méthode de mise à l’échelle compatible avec votre jeu et votre GPU. OptiMako configure la sortie par défaut lors de l’installation des fichiers du jeu. Il n’impose pas FSR pendant la partie.

Si vous enregistrez votre choix dans `OptiScaler.ini`, il est normalement conservé quand vous relancez le jeu ou réappliquez le même profil sans modification. **Réinstaller OptiScaler pour ce jeu, passer de Stable à Nightly ou inversement, ou appliquer une mise à jour d’OptiScaler peut rétablir FSR 4.1.2 Lite.** Après ces opérations, vérifiez la sortie active dans l’overlay.

### Que change OptiMako dans Steam ?

Ouvrez **Propriétés → Général → Options de lancement** pour voir la commande qu’OptiMako a préparée pour ce jeu. Sur la capture ci-dessous, Steam n’en affiche qu’une partie. **Vous n’avez rien à copier ni à modifier.** OptiMako conserve la commande d’origine pour la restaurer lors de la désinstallation.

![Options de lancement de Monster Hunter Rise dans Steam avec la règle de chargement des DLL de Wine et le profil MAKO du jeu](docs/images/launch-options.png)

## Utilisation quotidienne

| Où ouvrez-vous le panneau ? | Actions disponibles |
| --- | --- |
| **Accueil de Steam**, aucun jeu en cours | Installez ou mettez à jour les composants et gérez les intégrations de tous vos jeux. Utilisez **Choisir un jeu** pour ouvrir le profil d’un jeu installé ou d’un raccourci non-Steam. **Fermer le profil** vous ramène aux réglages généraux. |
| **Fiche du jeu dans la bibliothèque** | Le panneau sélectionne automatiquement le jeu. Une fois le jeu fermé, modifiez ses réglages et sélectionnez **Appliquer au jeu**. Les autres jeux conservent leurs réglages. |
| **En jeu** | Le jeu en cours est prioritaire. Vérifiez quels composants sont chargés et ajustez en direct les réglages MAKO disponibles. Quittez le jeu avant d’ajouter ou de retirer des composants. |

Une fois le profil configuré, **lancez le jeu comme d’habitude**. Rouvrez le panneau uniquement pour vérifier ou modifier un réglage. La sélection manuelle d’un jeu est temporaire. Les profils appliqués restent enregistrés. L’interface suit la langue de Steam et prend en charge le français, l’anglais, l’allemand et l’espagnol. Pour les autres langues, elle s’affiche en anglais.

- **Pour comparer la fluidité et la réactivité**, activez puis désactivez **Suspendre la génération** en jeu. Si les commandes manquent de réactivité, vérifiez le nombre d’images réellement calculées par seconde avant d’augmenter le multiplicateur.
- **Pour régler MAKO**, commencez par le mode **Fixe** pour garder un multiplicateur constant. Le mode **Adaptatif** fait varier le multiplicateur jusqu’au maximum choisi. Le mode **Cible** permet de choisir la cadence de rendu réelle et tient compte de la limite d’images par seconde définie dans Steam. OptiMako ne modifie pas cette limite.
- **Si une option est grisée**, fermez le jeu et vérifiez si un composant manque ou a déjà été installé par un autre outil. Avant de confirmer un nettoyage, examinez les fichiers et les options de lancement concernés.

## Mises à jour

**Plugin** — Sélectionnez le bouton qui affiche la **version d’OptiMako** au bas du panneau et appuyez sur **A** pour vérifier immédiatement les mises à jour sur GitHub. Les résultats des vérifications automatiques restent en cache pendant 30 minutes. Si une mise à jour est disponible, parcourez les notes de version en anglais avec les flèches avant de confirmer le téléchargement. Le plugin vérifie l’empreinte SHA-256 et le contenu du ZIP. Installez ensuite manuellement le ZIP depuis votre dossier Téléchargements dans **Paramètres de Decky → Développeur**.

**Composants** — À la première ouverture du panneau chaque jour, OptiMako recherche les mises à jour des composants. Fermez les jeux concernés avant de lancer une mise à jour. Appliquez de nouveau les profils existants pour mettre à jour les fichiers de chaque jeu. Une mise à jour du moteur MAKO peut aussi affecter les autres outils qui le partagent.

## Désinstallation

**Désactivez les intégrations avant de désinstaller le plugin.** Si vous supprimez OptiMako depuis Decky, les fichiers ajoutés aux jeux et les options de lancement restent en place.

- **Pour un seul jeu**, quittez le jeu, désactivez MAKO et OptiScaler, puis sélectionnez **Appliquer au jeu**.
- **Pour tous les jeux**, quittez tous les jeux et revenez à l’accueil de Steam. Ouvrez **Composants → Désactiver toutes les intégrations**, confirmez et vérifiez le résultat.

OptiMako supprime les fichiers qu’il gère et restaure les options de lancement d’origine lorsqu’il peut le faire sans risque. Si vous avez modifié la commande manuellement, vérifiez qu’il n’y a pas de conflit avant de relancer le jeu. Les profils, les caches et le moteur partagé de MAKO peuvent rester sur le disque. Consultez le [guide de récupération](GUIDE.md#récupération) pour plus de détails.

## Aide et confidentialité

La sélection des jeux et les profils restent sur votre appareil. Les téléchargements et les recherches de mises à jour sollicitent GitHub et les services associés. Pour [signaler un problème](https://github.com/Fing3rSalad/DeckyOptiMako/issues), indiquez la version du plugin, votre distribution Linux, votre GPU, le jeu, l’API graphique, la version de Proton, les composants actifs et les étapes pour reproduire le problème. Les options de lancement peuvent contenir des chemins privés ou des identifiants. Masquez les données sensibles dans les journaux et évitez de publier des profils complets ou des DLL.

### Avertissements possibles de l’audit DeckyHub

**Changes system startup** — Lors du retrait d’une intégration existante de MAKO ou d’OptiScaler, OptiMako [examine `LD_PRELOAD`](py_modules/multifg/external.py) dans les options de lancement Steam du jeu. Il retire uniquement les entrées qu’il reconnaît comme des bibliothèques de cette intégration. Il conserve les autres bibliothèques et ne modifie aucun fichier de démarrage du système.

**Reads private data** — OptiMako [copie les variables d’environnement du processus](py_modules/multifg/fsr4lite.py) avec `os.environ.copy()` pour que des outils comme `curl` puissent utiliser les bibliothèques du système. Dans la copie transmise à ces outils, il rétablit `LD_LIBRARY_PATH` à partir de `LD_LIBRARY_PATH_ORIG` ou vide la variable si la valeur d’origine est indisponible. Cette étape ne recherche aucun identifiant et n’envoie pas le contenu de l’environnement sur le réseau.

<details>
<summary>Compiler à partir du code source</summary>

Sous Linux, avec Node.js 24, pnpm 11 et Python 3.10 ou une version ultérieure accessible via `python3`, exécutez les commandes suivantes.

```sh
pnpm install --frozen-lockfile --ignore-scripts
pnpm package
```

Ces commandes installent les dépendances, vérifient les types, exécutent les tests Python et JavaScript, compilent l’interface et vérifient l’archive `out/OptiMako-X.Y.Z.zip`. Le numéro de version provient de `package.json`. Utilisez `pnpm test` pour lancer uniquement les tests ou `pnpm watch` pour recompiler l’interface à chaque modification pendant le développement.

</details>

## Crédits et licence

**OpenAI Codex**, un agent de programmation assisté par IA, a écrit tout le nouveau code et effectué toutes les modifications de code d’OptiMako. **Fing3rSalad** a guidé le développement et testé le plugin sur sa Lenovo Legion Go 2.

OptiMako s’appuie sur [DeckyMultiFrameGen](https://github.com/ItszFinn/DeckyMultiFrameGen) et est distribué sous licence [GPL-3.0-or-later](LICENSE). Consultez les [crédits et mentions](CREDITS.md) pour connaître les auteurs d’origine et les contributions de tiers. Les composants graphiques sont téléchargés séparément et conservent leurs licences respectives.

## UnityUpscalerBridge

Sur les [19 jeux Steam sélectionnés](py_modules/multifg/unity_bridge.json), activez OptiScaler et appliquez le profil, jeu fermé. Dix profils URP utilisent une variante incluse avec ses sources dans bridge/source.zip. Après la mise à jour depuis la 1.0.3, réappliquez une fois le profil, jeu fermé, puis utilisez le curseur de 50 à 100 % en jeu dans Upscaling. Pour les neuf autres jeux, OptiMako télécharge, vérifie et met en cache [UnityUpscalerBridge 0.5.2](https://github.com/cdozdil/UnityUpscalerBridge/releases/tag/v0.5.2). L’onglet Upscaling indique les réglages à choisir dans le jeu. MAKO seul ne déclenche aucun téléchargement du bridge. Désactiver OptiScaler retire le bridge du jeu.

House Flipper 2 a été testé sur Steam Deck. Les 18 autres profils sont expérimentaux sous Proton. Vérifiez la résolution interne et le modèle actif dans l’overlay OptiScaler.
