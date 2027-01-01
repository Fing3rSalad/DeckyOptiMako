"""Per-profile vkBasalt configuration for MAKO's private layer."""
import json
import re
import shlex
import time
from pathlib import Path

# Persist ordered identifiers, never file paths supplied by the UI. Future
# imports can extend this registry after resolving their assets separately.
EFFECTS = {
    "makoHDRLook": ("FakeHDR", ("HDRPower","shaderPower",0,800,100),
                    ("radius1","shaderRadius1",0,8000,1000), ("radius2","shaderRadius2",0,8000,1000)),
    "makoVibrance": ("Vibrance", ("Vibrance","shaderVibrance",-100,100,100)),
    "makoClarity": ("Clarity", ("Strength","shaderClarity",0,100,100)),
    "makoCurves": ("Curves", ("Contrast","shaderContrast",-100,100,100)),
    "makoCartoon": ("Cartoon",),
    "optiMakoCel": ("OptiMakoCel", ("Intensity","shaderIntensity",50,150,100)),
}

# A linear edge response picks up softer outlines on low-resolution textures.
FIXED_UNIFORMS = {"makoCartoon": {"Power": 1.15, "EdgeSlope": 1.0}}


def validate(opts):
    chain = opts["shaderChain"].split(":") if opts["shaderChain"] else []
    if (len(set(chain)) != len(chain) or not set(chain).issubset(EFFECTS)
            or opts["shaderAA"] not in ("none","smaa","fxaa")
            or opts["shaderSharpen"] not in ("none","cas","dls")
            or any(not 50 <= value <= 150 for key,value in opts.items() if key.startswith("shaderIntensity_"))
            or not all(0 <= opts[k] <= 100 for k in ("shaderSharpness","shaderDenoise"))
            or any(not low <= opts[key] <= high for _,*params in EFFECTS.values()
                   for _,key,low,high,_ in params)):
        raise ValueError("Options de profil invalides.")
    return chain


def path(home, app):
    if not re.fullmatch(r"[0-9]{1,10}",app):
        raise ValueError("Jeu invalide.")
    return home/".config/mako-render"/f"optimako-{app}.vkBasalt.conf"


def prefix(config):
    return "ENABLE_VKBASALT=1 VKBASALT_CONFIG_FILE=" + shlex.quote(str(config)) + " "


def render(home, opts, *, generation=None):
    chain = validate(opts)
    strength = opts["shaderIntensity"]/100
    folder = home/".local/share/mako-render/vkbasalt-shaders"
    aa, sharp = opts["shaderAA"], opts["shaderSharpen"]
    order = [effect for effect in (aa,*chain,sharp) if effect != "none"]
    lines = ["# OptiMako", "effects = " + ":".join(order), "enableOnLaunch = True",
             "toggleKey = Home", f"makoReloadGeneration = {time.time_ns() if generation is None else generation}"]
    for effect in chain:
        filename,*params = EFFECTS[effect]
        bundled = effect == "optiMakoCel"
        asset = (Path(__file__).resolve().parent if bundled else folder)/(filename+".fx")
        if generation is None and (not asset.is_file() or (not bundled and not (folder/"ReShade.fxh").is_file())):
            raise ValueError("Shaders MAKO introuvables. Réinstalle MAKO Renderer.")
        lines.append(f"{effect} = {json.dumps(str(asset),ensure_ascii=False)}")
        uniforms = {}
        for uniform,key,low,high,divisor in params:
            value = opts[key]
            if key in ("shaderVibrance","shaderContrast","shaderClarity","shaderPower"):
                # Scale the difference from a neutral exponent of 1 for FakeHDR.
                base = divisor if key == "shaderPower" else 0
                value = base + (value-base)*strength
            uniforms[uniform] = min(high,max(low,value))/divisor
        uniforms.update(FIXED_UNIFORMS.get(effect, {}))
        for uniform,value in uniforms.items():
            name = f"makoShader_{effect.encode().hex()}_{uniform.encode().hex()}_0"
            lines.append(f"{name} = {value:.3f}")
    if sharp != "none":
        amount = min(1,opts["shaderSharpness"]/100*strength)
        lines.append(f'{sharp}Sharpness = {amount:.2f}')
    if sharp == "dls":
        lines.append(f'dlsDenoise = {opts["shaderDenoise"]/100:.2f}')
    return ("\n".join(lines)+"\n").encode()
