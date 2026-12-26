"""Profile defaults shared by Decky and the Python backend."""
import json
from pathlib import Path

_values = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
HOOKS = tuple(_values["hooks"])
DEFAULT_HOOK = HOOKS[0]
RISE_HOOK = _values["riseHook"]
MODES = tuple(_values["modes"])
DEFAULT_MODE = _values["mode"]
DEFAULT_FACTOR = _values["factor"]
TUNING = _values["tuning"]
INPUT_OPTIONS = {"camera": _values["cameraInputs"], "movement": _values["movementInputs"],
                 "boost": _values["motionBoost"]}
FPS = _values["fps"]
RESERVES = tuple(i * _values["reserveStep"] for i in range(_values["reserveLevels"]))
