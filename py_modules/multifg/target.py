"""Détection des exécutables adaptée de Decky Framegen (voir licenses)."""
import os, re, subprocess, decky
from pathlib import Path
BAD_EXE_SUBSTRINGS = [
    "crashreport",
    "crashreportclient",
    "crashsender",
    "eac",
    "easyanticheat",
    "beclient",
    "eosbootstrap",
    "benchmark",
    "uninstall",
    "setup",
    "launcher",
    "updater",
    "bootstrap",
    "_redist",
    "prereq",
]

class Target:
    def _normalized_path_string(self, value: str) -> str:
        normalized = value.lower().replace("\\", "/")
        normalized = normalized.replace("z:/", "/")
        normalized = normalized.replace("//", "/")
        return normalized

    def _candidate_executables(self, install_root: Path) -> list[Path]:
        if not install_root.exists():
            return []
        candidates: list[Path] = []
        try:
            for folder, _, names in os.walk(install_root):
                for name in names:
                    if name.casefold().endswith(".exe"):
                        exe = Path(folder)/name
                        if not exe.is_symlink() and exe.is_file():
                            candidates.append(exe)
        except Exception as exc:
            decky.logger.error(f"[Framegen] exe scan failed for {install_root}: {exc}")
        return candidates

    def _exe_score(self, exe: Path, install_root: Path, game_name: str) -> int:
        normalized = self._normalized_path_string(str(exe))
        name = exe.name.lower()
        score = 0
        if normalized.endswith("-win64-shipping.exe"):
            score += 300
        if "shipping.exe" in name:
            score += 220
        if "/binaries/win64/" in normalized:
            score += 200
        if "/win64/" in normalized:
            score += 80
        if name.endswith(".x64.exe"):
            score += 150   # Digital Extremes' Evolution engine: Soulframe.x64.exe, Warframe.x64.exe
        if exe.parent == install_root:
            score += 20
        sanitized_game = re.sub(r"[^a-z0-9]", "", game_name.lower())
        sanitized_name = re.sub(r"[^a-z0-9]", "", exe.stem.lower())
        sanitized_root = re.sub(r"[^a-z0-9]", "", install_root.name.lower())
        if sanitized_game and sanitized_game in sanitized_name:
            score += 120
        if sanitized_root and sanitized_root in sanitized_name:
            score += 90
        for bad in BAD_EXE_SUBSTRINGS:
            if bad in normalized:
                score -= 200
        score -= len(exe.parts)
        return score

    def _is_bad_exe(self, exe: Path) -> bool:
        normalized = self._normalized_path_string(str(exe))
        return any(bad in normalized for bad in BAD_EXE_SUBSTRINGS)

    def _best_running_executable(self, candidates: list[Path]) -> Path | None:
        if not candidates:
            return None
        try:
            result = subprocess.run(["ps", "-eo", "args="], capture_output=True, text=True, errors="replace", timeout=5, check=True)
            process_lines = result.stdout.splitlines()
        except Exception as exc:
            decky.logger.error(f"[Framegen] running exe scan failed: {exc}")
            raise ValueError("Impossible de vérifier si le jeu est fermé.") from exc
        normalized_candidates = []
        for exe in candidates:
            name = self._normalized_path_string(str(exe))
            # Proton maps Steam libraries to drive letters as well as Z:.
            marker = "/steamapps/common/"
            suffix = name[name.rfind(marker):] if marker in name else name
            normalized_candidates.append((exe,suffix))
        matches: list[tuple[int, Path]] = []
        for line in process_lines:
            normalized_line = self._normalized_path_string(line)
            for exe, normalized_exe in normalized_candidates:
                if normalized_exe in normalized_line:
                    matches.append((len(normalized_exe), exe))
        if not matches:
            return None
        matches.sort(key=lambda item: item[0], reverse=True)
        return matches[0][1]

    def _guess_patch_target(self, game_info: dict) -> tuple[Path, Path | None]:
        install_root = Path(game_info["install_path"])
        candidates = self._candidate_executables(install_root)
        if not candidates:
            return install_root, None
        if str(game_info.get("appid")) == "1086940":
            dx11 = next((exe for exe in candidates if exe.name.lower() == "bg3_dx11.exe"), None)
            if dx11:
                return dx11.parent, dx11
        # A running launcher isn't the game (Soulframe: Tools/Launcher.exe stays open next to the game and failed
        # with OptiScaler in its folder), so only a running exe that doesn't look like a launcher/updater wins
        running_exe = self._best_running_executable(
            [exe for exe in candidates if not self._is_bad_exe(exe)] or candidates)
        if running_exe and not self._is_bad_exe(running_exe):
            return running_exe.parent, running_exe
        best = max(candidates, key=lambda exe: self._exe_score(exe, install_root, game_info["name"]))
        return best.parent, best

    def _is_game_running(self, game_info: dict) -> bool:
        install_root = Path(game_info["install_path"])
        candidates = self._candidate_executables(install_root)
        return self._best_running_executable(candidates) is not None
