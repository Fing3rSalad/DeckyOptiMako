![OptiMako — Frame generation and upscaling for Decky Loader](docs/images/optimako-banner.svg)

[![Downloads on GitHub (latest release)](https://img.shields.io/github/downloads/Fing3rSalad/DeckyOptiMako/latest/total?label=Downloads%20%28latest%20release%29&logo=github)](https://github.com/Fing3rSalad/DeckyOptiMako/releases/latest)

[Français](README.fr.md)

**Set up frame generation and upscaling once per game, then press Play in Steam.**

OptiMako is a [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin for Linux. It downloads [MAKO](https://github.com/eugeniosegala/MAKO) and [OptiScaler](https://github.com/optiscaler/OptiScaler), sets up the files each game needs and writes its Steam launch options. You can use either tool on its own or run both from the same profile.

**OptiMako sets up OptiScaler with FSR 4.1.2 Lite (INT8) by default.** It downloads and verifies the library for both Stable and Nightly. No separate FSR installation is needed.

[Download the latest release](https://github.com/Fing3rSalad/DeckyOptiMako/releases/latest) · [First setup](#first-setup) · [Everyday use](#everyday-use) · [Removal](#removal)

<p align="center">
  <img src="docs/images/framegen.png" width="42%" alt="Monster Hunter Rise profile with MAKO set to Fixed, 2X and Balanced">
  <img src="docs/images/upscaling.png" width="42%" alt="The same profile with OptiScaler, its Nightly option and game-specific REFramework instructions">
</p>

> [!WARNING]
> Use OptiMako with compatible single-player games. **Avoid games with anti-cheat.** OptiMako can add DLLs to the game folder and cannot detect every protection system. Back up custom settings and remove previous integrations with their original manager before switching.

## Why MAKO and OptiScaler?

**OptiScaler** lets a compatible game render at a lower resolution. By default, **FSR 4.1.2 Lite (INT8)** reconstructs the image at the target resolution. **MAKO** generates intermediate frames to make motion look smoother. For instance, if a game renders a steady 45 FPS, MAKO at 2X targets 90 displayed FPS. The game still processes input at its underlying rate.

**Why I chose MAKO over Lossless Scaling.** On my Legion Go 2, Lossless Scaling uses more GPU resources. To my eyes, its image quality is at best on par with MAKO's, and input lag feels the same or worse. From what I've seen, development also moves more slowly on Lossless Scaling. MAKO is free, while Lossless Scaling is a paid app.

Focusing on one tool for each job lets OptiMako automate the whole setup, from choosing game-specific files to restoring the original launch options. Supporting other tools such as **HelixSR** would mean maintaining additional installation, configuration and removal paths. If you already like a game's built-in upscaler, you can keep it and enable MAKO alone.

### Will my game work?

| Game | What to try |
| --- | --- |
| Windows game under Proton | OptiScaler needs a compatible temporal input such as DLSS, FSR 2/3 or XeSS. DirectX 12 is the main path. DirectX 11 support is experimental. MAKO needs a compatible Vulkan rendering path. |
| Native Linux game or AppImage | Try MAKO with Vulkan. OptiScaler is hidden when OptiMako detects a native build. |
| Non-Steam shortcut or Flatpak | Check which executable the launcher starts. MAKO supports recognized Flatpak launchers. OptiScaler requires an identifiable Windows game. |

Tested on a **Legion Go 2 running Bazzite with a Radeon 890M**. OptiMako uses the same FSR Lite model on other GPUs. Results depend on the game, driver and hardware. Check the [OptiScaler compatibility list](https://github.com/optiscaler/OptiScaler/wiki/Compatibility-List) for game-specific requirements.

Open **Upscaling → OptiScaler compatibility** to check the community wiki before enabling OptiScaler. OptiMako matches the game title locally and refreshes the cached list on demand after 24 hours. You can still read the last copy offline. A missing entry can mean the game is listed under a different name.

## First setup

1. Install Decky Loader. Make sure Bash, `curl` and `7z` are available, the game folder is writable and you have an internet connection. Launch the unmodified game once, then quit.
2. Download **OptiMako-X.Y.Z.zip** from the [release assets](https://github.com/Fing3rSalad/DeckyOptiMako/releases/latest). In **Decky Settings → Developer**, install the ZIP directly. GitHub's automatic source archives lack the compiled interface.
3. Open **Frame generation & upscaling** in Decky. Press **L1 / R1** or tap the side icons to switch tabs. Under **Components**, install **MAKO**, **OptiScaler Stable** or both. MAKO uses its official installer and may share its engine with other tools.
4. Open the game's Steam library page, then reopen the panel. Check **Active profile**. Under **Framegen**, enable MAKO and start with **Fixed → 2X → Balanced**. Under **Upscaling**, choose **Off**, **OptiScaler** or **MAKO Scaler**. You can leave frame generation off with either upscaler. Leave **Use OptiScaler Nightly** off for Stable. The screenshot above shows the optional experimental channel.
5. Switch between tabs as needed, then select **Apply to game** near the top and wait for confirmation. For recognized titles, OptiMako also sets up REFramework or OptiPatcher with OptiScaler. MAKO alone skips these extras.
6. Launch from Steam. If you enabled OptiScaler, follow the hint in **Upscaling** to choose a supported input in the game's graphics settings. For example, Monster Hunter Rise uses **DLSS** as the input. OptiScaler can still use **FSR 4.1.2 Lite** for the output. Press **Insert** to check for **FSR 4.1.2** and **INT8 Lite** in the OptiScaler overlay.

### Elden Ring on Steam

**Offline play only.** This profile is for Elden Ring (Steam app 1245620). It launches a temporary copy of the game and leaves the original protected launcher intact. Before playing online, disable the profile, apply the change and check that Steam has restored your original launch options.

1. Run the unmodified game once to the main menu, then quit. The setup tested on Legion Go 2 uses **OptiScaler Nightly**, **ERSS-FG 4.14.1** and **FSR 4.1.2 Lite**.
2. Enable OptiScaler under **Upscaling** and select **Create ERSS-FG Patreon shortcut**. In Desktop Mode, open `ERSS-FG Patreon.desktop` in Downloads and sign in with a free Patreon account.
3. In [huutaiii’s collection](https://www.patreon.com/collection/170306?view=expanded), open the latest ERSS post and download the **ERSS-FG** attachment (`ERSS-FG-v*-Release.7z` or `ERSS-FG-v*-Releases.7z`). Leave it unopened in Downloads. OptiMako checks the SHA-256 hash for 4.14.1. Newer archives with the same layout can be imported, but their origin cannot be verified by the plugin.
4. Return to Gaming Mode, turn off the 16:10 fix for a 16:9 display and apply the profile. The first setup imports the newest compatible archive. To update ERSS-FG later, select the new version on this game's page and reapply.
5. Launch from Steam. OptiMako checks the Proton prefix and installs or repairs Visual C++ x64 from Steamworks Shared if needed. FSR starts in **Quality** mode. Press **F1** for ERSS-FG or **Insert** for OptiScaler.

Resetting the profile removes managed files, settings and installation logs. Your saves, Proton prefix, Visual C++ runtime and downloaded archive stay in place.

### Minecraft Java with Prism Launcher (Flatpak)

Close Minecraft and fully quit Prism Launcher. In the Steam shortcut’s OptiMako profile, enable **MAKO ×2** and **Advanced settings → OpenGL compatibility (Zink)**. Apply the profile and start the game from Steam. Zink translates OpenGL calls to Vulkan for MAKO. This setup works without OptiScaler.

For a direct shortcut, set the Steam target to `flatpak` and the launch options to `run org.prismlauncher.PrismLauncher --launch "Demo"` before applying the profile. Replace `Demo` with your Prism instance ID.

On a Steam Deck at 70 Hz with a 35 FPS base cap in MAKO, Minecraft’s **F3** screen showed 35 FPS while Steam counted 70 FPS including generated frames. Compare both counters in a world with the Steam Quick Access Menu closed.

### Can I switch upscalers in the OptiScaler overlay?

Yes, if OptiScaler offers another compatible output for your game and GPU. OptiMako sets the default when it installs the game files. It does not enforce FSR during gameplay.

If you save your choice to `OptiScaler.ini`, simply relaunching the game or reapplying an unchanged profile normally leaves it in place. **Reinstalling OptiScaler for the game, switching between Stable and Nightly, or deploying an updated build can reset the output to FSR 4.1.2 Lite.** Check the overlay again after those changes.

### What changes in Steam?

Open **Properties → General → Launch Options** to see the line OptiMako prepared for this game. Steam only shows part of it below. **You don't need to copy or edit it.** OptiMako keeps the original line for removal.

![Steam launch options for Monster Hunter Rise showing a Wine DLL override and the game's MAKO profile](docs/images/launch-options.png)

## Everyday use

| Where you open the panel | What you can do |
| --- | --- |
| **Steam Home** with no game running | Install or update components, manage integrations across games, or use **Choose a game** to open an installed title or non-Steam shortcut. **Close profile** returns to the general controls. |
| **A game's library page** | The panel selects that title automatically. With the game closed, change its setup and choose **Apply to game**. Other games keep their own settings. |
| **In game** | The running game takes priority. Check which components loaded and adjust supported MAKO settings live. Quit the game before adding or removing components. |

Once configured, **launch the game as usual**. You only need the panel to check or change something. The manual game selection is temporary. Applied profiles persist. The interface follows Steam's language and supports English, French, German and Spanish, with English as the fallback.

- **To compare motion and responsiveness**, toggle **Pause frame generation** while playing. If movement feels sluggish, check the real frame rate before increasing the multiplier.
- **To tune MAKO**, start with Fixed for a constant multiplier. Adaptive varies the multiplier up to your chosen maximum. Target lets you choose the real frame rate and accounts for Steam's frame limit. OptiMako leaves Steam's limit unchanged.
- **If a switch is unavailable**, close the game and check for a missing component or an external installation. Review the proposed files and launch options before confirming any cleanup.

## Updates

**Plugin** — Select the **OptiMako version button** at the bottom of the panel and press **A** to check GitHub immediately. Automatic checks are cached for 30 minutes. When an update is available, use the arrows to scroll through the English release notes. Confirm the download, then install the verified ZIP from your Downloads folder through **Decky Settings → Developer**. The plugin checks the SHA-256 digest and archive contents. Installation remains manual.

**Components** — The first panel opening each day checks for component updates. Close affected games before updating. Reapply existing profiles to deploy updated game files. MAKO engine updates can also affect other tools that share it.

## Removal

**Disable integrations before uninstalling the plugin.** Removing OptiMako from Decky leaves game files and launch options in place.

- **One game** — Quit the game, turn off both switches and select **Apply to game**.
- **All games** — Quit all games and return to Steam Home. Open **Components → Disable all integrations**, confirm and review the results.

OptiMako removes managed files and restores the original launch options when safe. If you edited the line manually, check for conflicts before relaunching. Profiles, caches and the shared MAKO engine may remain on disk. See the [detailed recovery guide in French](GUIDE.md#récupération).

## Help and privacy

Game selection and profiles stay local. Downloads and update checks contact GitHub and related services. [Report an issue](https://github.com/Fing3rSalad/DeckyOptiMako/issues) with your plugin version, Linux distribution, GPU, game, graphics API, Proton version, active components and steps to reproduce. Launch options can contain private paths or credentials. Redact logs and avoid posting complete profiles or DLLs.

### Possible DeckyHub audit warnings

**Changes system startup** — When removing an existing MAKO or OptiScaler integration, OptiMako [checks `LD_PRELOAD`](py_modules/multifg/external.py) in the game's Steam launch options. It removes only the library entries it recognizes as belonging to that integration. It leaves other libraries in place and does not change system startup files.

**Reads private data** — OptiMako [copies the process environment](py_modules/multifg/fsr4lite.py) with `os.environ.copy()` so tools such as `curl` can use the system libraries. In the copy passed to these tools, it restores `LD_LIBRARY_PATH` from `LD_LIBRARY_PATH_ORIG` or clears it if the original value is unavailable. This step does not search for credentials or upload the environment.

<details>
<summary>Build from source</summary>

On Linux with Node.js 24, pnpm 11 and Python 3.10+ available as `python3`, run

```sh
pnpm install --frozen-lockfile --ignore-scripts
pnpm package
```

This checks types, runs the Python and JavaScript tests, builds the interface and verifies `out/OptiMako-X.Y.Z.zip`. The version comes from `package.json`. Use `pnpm test` for tests alone or `pnpm watch` during development.

</details>

## Credits and license

**OpenAI Codex**, an AI coding agent, wrote all the new code and modifications for OptiMako. **Fing3rSalad** guided development and tested the plugin on his Lenovo Legion Go 2.

OptiMako builds on [DeckyMultiFrameGen](https://github.com/ItszFinn/DeckyMultiFrameGen) and is distributed under [GPL-3.0-or-later](LICENSE). See [credits and notices](CREDITS.md) for the original authors and third-party contributions. Graphics components are downloaded separately and retain their own licenses.

## UnityUpscalerBridge

For [19 Steam games](py_modules/multifg/unity_bridge.json), enable OptiScaler and apply the profile while the game is closed. OptiMako includes a modified bridge with source in bridge/source.zip for ten URP profiles. Close the game and reapply once after upgrading from 1.0.3, then use the 50–100% slider in Upscaling while playing. For the other nine games, OptiMako downloads, verifies and caches [UnityUpscalerBridge 0.5.2](https://github.com/cdozdil/UnityUpscalerBridge/releases/tag/v0.5.2). Follow the game-specific guidance in Upscaling. MAKO alone never downloads the bridge. Disabling OptiScaler removes the bridge from the game.

House Flipper 2 was tested on Steam Deck. The other 18 profiles are experimental under Proton. Check the internal resolution and active model in the OptiScaler overlay.
