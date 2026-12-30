# Crédits et notices

## Elden Ring

Le lanceur temporaire adapte [er-patcher-2 de helpme970](https://github.com/helpme970/er-patcher-2/tree/86f0fd46f1281f479158db1147d423b511fbe87d), issu d’er-patcher de gurrgur ([licence MIT](licenses/er-patcher.txt)). [ERSS-FG par huutaiii](https://www.patreon.com/collection/170306?view=expanded) est téléchargé séparément par l’utilisateur.

## Développement d’OptiMako

**Codex d’OpenAI**, un agent de programmation fondé sur un grand modèle de langage (LLM), a écrit l’intégralité du nouveau code et des modifications apportées au code existant pour OptiMako. **Fing3rSalad** a guidé le développement et testé le plugin sur sa Lenovo Legion Go 2.

OptiMako est une adaptation de [DeckyMultiFrameGen](https://github.com/ItszFinn/DeckyMultiFrameGen), issu des travaux d’ItszFinn, de MWGIH et des contributeurs du projet. Le code du plugin est distribué sous [GPL-3.0-or-later](LICENSE).

## Code, données et interface

| Origine | Utilisation | Notice |
| --- | --- | --- |
| [Decky Framegen](https://github.com/xXJSONDeruloXx/Decky-Framegen), Kurt Himebauch | Bibliothèques Steam et sélection de l’exécutable | [BSD-3-Clause](licenses/Decky-Framegen%20%28BSD-3-Clause%29.txt) |
| [DeckyHelixSRManager](https://github.com/PeroTuncay/DeckyHelixSRManager), PeroTuncay | Raccourcis hors Steam et options de lancement | [Unlicense](licenses/DeckyHelixSRManager%20%28Unlicense%29.txt) |
| [MAKO](https://github.com/eugeniosegala/MAKO), Eugenio Segala et contributeurs | Intégration du moteur et des profils | [Licence](licenses/mako/LICENSE.md) et [notices](licenses/mako/THIRD_PARTY_NOTICES.md) |
| [REFramework](https://github.com/praydog/REFramework), praydog | Identifiants Steam et exécutables de référence | [MIT](licenses/REFramework.txt) |
| [OptiPatcher](https://github.com/optiscaler/OptiPatcher), OptiScaler | Catalogue d’exécutables de référence | [MIT](licenses/OptiPatcher.txt) |
| [Decky](https://github.com/SteamDeckHomebrew) | API du plugin et composants d’interface | [LGPL-2.1](licenses/Decky-LGPL-2.1.txt) |
| [Lucide](https://lucide.dev/) et [React Icons](https://react-icons.github.io/react-icons/) | Icône du panneau | [Lucide](licenses/Lucide.txt), [React Icons](licenses/react-icons.txt) |
| [tslib](https://github.com/microsoft/tslib) | Utilitaires TypeScript | [Notice Microsoft](licenses/tslib.txt) |

L’intégration de REFramework s’inspire également de [fsr4-lite-steamos](https://github.com/drew1522/fsr4-lite-steamos) et du [wiki OptiScaler](https://github.com/optiscaler/OptiScaler/wiki).

## Téléchargements séparés

Le ZIP du plugin ne contient aucun binaire graphique. [OptiScaler](https://github.com/optiscaler/OptiScaler/releases), [MAKO Renderer](https://github.com/eugeniosegala/MAKO/releases), [REFramework](https://github.com/praydog/REFramework-nightly/releases) et [OptiPatcher](https://github.com/optiscaler/OptiPatcher/releases) sont téléchargés depuis leurs publications respectives. Consulte leurs conditions, notamment celles des modèles et bibliothèques tiers.

Des notices historiques provenant de DeckyMultiFrameGen sont conservées dans [licenses](licenses/), notamment celles de HelixSR, FSR4 Injector et des adaptations de Cyboman. OptiMako ne télécharge pas ces composants, ANR FG ou l’installateur de pilotes AMD.

Le projet est indépendant des éditeurs de jeux, de Valve, de Decky Loader, d’AMD, de NVIDIA et des projets cités.

## UnityUpscalerBridge

[UnityUpscalerBridge 0.5.2](https://github.com/cdozdil/UnityUpscalerBridge/releases/tag/v0.5.2) de cdozdil (GPL-3.0) est téléchargé séparément pour les neuf profils sans réglage URP. Pour les dix autres, OptiMako 1.0.4 fournit une variante avec suivi de l’échelle de rendu dans main.cpp et optimako_scale.h. Le code source complet modifié, les licences et le script de compilation build.bat sont inclus dans bridge/source.zip. [Code source et licence](https://github.com/cdozdil/UnityUpscalerBridge/tree/v0.5.2).
