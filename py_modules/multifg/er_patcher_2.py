"""OptiMako port of helpme970/er-patcher-2, temporary offline mode only.

Upstream 86f0fd46f1281f479158db1147d423b511fbe87d, based on gurrgur's
er-patcher (MIT, licenses/er-patcher.txt). No permanent or gameplay patches.
"""
import hashlib
import re
import sys

# Upstream hashes the lower-case hex string, not the raw file.
REFERENCE = "d0b43e858310253a9b67911a28458d8b9d03e8933a2a73496123604d0c15fd42"
SIGNATURE = bytes.fromhex("74 4f 45 8b 94 cc")
ASSET = re.compile(r"(?:(?:Data\d+|DLC)\.b(?:dt|hd)|regulation\.bin|movie/\d+\.bk2|sd/sd(?:_dlc\d+)?\.b(?:dt|hd))",re.I)


def reference_build(data):
    digest = hashlib.sha256()
    for start in range(0,len(data),1<<20):
        digest.update(data[start:start+(1<<20)].hex().encode("ascii"))
    return digest.hexdigest()==REFERENCE


def ultrawide(data):
    # Apply -u only to an unambiguous, byte-aligned match.
    if data.count(SIGNATURE)!=1:
        return None
    data[data.index(SIGNATURE)] = 0xeb
    return data


def copy_game(source,target,wide):
    data = bytearray(source.read_bytes())
    if not reference_build(data):
        print("er-patcher-2: unrecognized Elden Ring build.",file=sys.stderr)
    if wide and ultrawide(data) is None:
        print("er-patcher-2: 16:10 signature missing or ambiguous.",file=sys.stderr)
    with target.open("xb") as stream:
        stream.write(data)


def mirror(source,dest,relative):
    # Use upstream hard links for Steam assets. Keep OptiScaler, other mods,
    # writable settings and caches separate from the hard-link inventory.
    if not source.is_symlink():
        if relative in ("movie","sd") and source.is_dir():
            dest.mkdir()
            for item in source.iterdir():
                mirror(item,dest/item.name,relative+"/"+item.name)
            return
        if ASSET.fullmatch(relative) and source.is_file():
            try:
                dest.hardlink_to(source)
                return
            except OSError:
                # A library can span mounts or lack hard-link support.
                pass
    dest.symlink_to(source,target_is_directory=source.is_dir())
