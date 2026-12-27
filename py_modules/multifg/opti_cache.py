"""Verify prepared OptiScaler bundles before copying or retiring them."""
import hashlib
import json
import shutil
from . import cleanup, fsr4lite as amd

MANIFEST = ".optimako-cache.json"
# Exact pre-manifest trees observed during migration. Proxy and support DLL
# hashes were cross-checked against existing game manifests. These are local
# compatibility fingerprints, not publisher signatures.
LEGACY = {
    "0.9.5": "e54840643bd2a23393567149812878291cd8ee1efe9ee10fd373c76b4d400f33",
    "nightly-20261225-586c83c8": "fd976f6d1f0738613a6f7cc917f5b504b05d08064099216fce7075227c27dbd9",
    "nightly-20261226-7c163702": "2c06e6745826c1564c7df99b8a0ee6e8520e1b6526e2c84679324aaa479a01b6",
}


def scan(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Dossier de cache OptiScaler inattendu.")
    files = {}
    pending = [root]
    while pending:
        for path in pending.pop().iterdir():
            name = path.relative_to(root).as_posix()
            if path.is_symlink():
                raise ValueError(f"Lien inattendu dans le cache OptiScaler ({name}).")
            if path.is_dir() and (name == "OptiScaler" or name.startswith("OptiScaler/")):
                pending.append(path)
                continue
            if (not (name in ("version","dxgi.dll","OptiScaler.ini",MANIFEST) or name.startswith("OptiScaler/"))
                    or not cleanup.regular(root,name)):
                raise ValueError(f"Fichier inattendu dans le cache OptiScaler ({name}).")
            files[name] = amd.digest(path)
    if not {"version","dxgi.dll","OptiScaler.ini","OptiScaler/"+amd.UPSCALER} <= files.keys():
        raise ValueError("Cache OptiScaler incomplet. Vérifie le composant.")
    return files


def seal(root):
    """Only called on a newly prepared, checksum-verified download."""
    files = scan(root)
    with (root/MANIFEST).open("x",encoding="utf-8") as out:
        json.dump(files,out,sort_keys=True)


def verified(root):
    files = scan(root)
    if MANIFEST not in files:
        version = (root/"version").read_text().strip()
        if LEGACY.get(version) != hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest():
            raise ValueError("Ancien cache OptiScaler non reconnu. Déplace le dossier du canal hors du cache puis réinstalle-le.")
        return files
    path = root/MANIFEST
    try:
        if path.stat().st_size > 262144:
            raise ValueError
        expected = json.loads(path.read_bytes())
        if not isinstance(expected,dict) or MANIFEST in expected:
            raise ValueError
    except (ValueError,RecursionError) as exc:
        raise ValueError("Inventaire du cache OptiScaler illisible. Cache conservé.") from exc
    actual = {k:v for k,v in files.items() if k != MANIFEST}
    if actual != expected:
        name = next(k for k in sorted(actual.keys() | expected.keys())
                    if k not in actual or actual[k] != expected.get(k))
        raise ValueError(f"Cache OptiScaler modifié ({name}). Vérifie le fichier avant de continuer.")
    return files


def stage(root,staged,hook,files):
    # Copy only verified paths. Check the destination before any local INI edits.
    for name,digest in files.items():
        if name in ("version",MANIFEST):
            continue
        dest = staged/(hook if name=="dxgi.dll" else name)
        dest.parent.mkdir(parents=True,exist_ok=True)
        if not cleanup.regular(root,name):
            raise ValueError(f"Cache OptiScaler modifié ({name}).")
        shutil.copy2(root/name,dest)
        if amd.digest(dest)!=digest:
            raise ValueError(f"Copie OptiScaler non vérifiée ({name}).")
    if verified(root)!=files:
        raise ValueError("Cache OptiScaler modifié pendant la copie.")
    # Reuse the staged digest only while the file identity is unchanged.
    lite = "OptiScaler/"+amd.UPSCALER
    if not cleanup.regular(staged,lite):
        raise ValueError("Copie FSR Lite inattendue.")
    if amd.digest(staged/lite)!=amd.SHA412 or files[lite]!=amd.SHA412:
        raise ValueError("Bibliothèque FSR 4.1.2 Lite non reconnue. Installation précédente conservée.")
