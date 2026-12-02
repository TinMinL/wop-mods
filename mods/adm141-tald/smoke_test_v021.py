"""Isolated manager-smoke setup & full wopmod v1.6 lifecycle test for adm141_tald."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

WOP_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
WORK = Path(r"D:\WarThunderOffline\work\adm141-tald-mod")
PY = WOP_ROOT / "runtime/python/python.exe"
WOPMOD = Path(r"D:\WarThunderOffline\wop模组制作通用接口兼管理器-v1.6\wopmod.py")
SMOKE = WORK / "manager-smoke"
ZIP_PATH = WORK / "dist/adm141_tald_wop95_v0.2.2.zip"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rm_ro(func, path, exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def setup_smoke():
    if (SMOKE / "runtime").exists():
        subprocess.run(["cmd", "/c", "rmdir", str(SMOKE / "runtime")], check=True)
    if SMOKE.exists():
        shutil.rmtree(SMOKE, onexc=_rm_ro)

    (SMOKE / "client/content/base/res").mkdir(parents=True)
    (SMOKE / "client/win64").mkdir(parents=True)
    (SMOKE / "data/client-base/2.61.0.11").mkdir(parents=True)
    (SMOKE / "Mod").mkdir(parents=True)
    (SMOKE / "work").mkdir(parents=True)

    ignore_git = shutil.ignore_patterns(".git", "__pycache__")
    for d in ("backend", "tools"):
        shutil.copytree(WOP_ROOT / d, SMOKE / d, ignore=ignore_git)
    for d in ("blk-tool", "vromfs-tool", "python-libs"):
        if (WOP_ROOT / "work" / d).is_dir():
            shutil.copytree(WOP_ROOT / "work" / d, SMOKE / "work" / d, ignore=ignore_git)

    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(SMOKE / "runtime"), str(WOP_ROOT / "runtime")],
        check=True,
        capture_output=True,
    )

    base_aces = WOP_ROOT / "data/client-base/2.61.0.11/aces.vromfs.bin"
    base_char = WOP_ROOT / "data/client-base/2.61.0.11/char.vromfs.bin"
    shutil.copy2(base_aces, SMOKE / "data/client-base/2.61.0.11/aces.vromfs.bin")
    shutil.copy2(base_char, SMOKE / "data/client-base/2.61.0.11/char.vromfs.bin")
    shutil.copy2(base_aces, SMOKE / "client/aces.vromfs.bin")
    shutil.copy2(base_char, SMOKE / "client/char.vromfs.bin")

    lang_base = WOP_ROOT / "work/mod-manager/lang-base/2.61.0.11/lang.vromfs.bin"
    if not lang_base.is_file():
        lang_base = WOP_ROOT / "client/lang.vromfs.bin"
    shutil.copy2(lang_base, SMOKE / "client/lang.vromfs.bin")

    asset_base = WOP_ROOT / "work/mod-manager/asset-base/2.61.0.11"
    if not (asset_base / "grp_hdr.vromfs.bin").is_file():
        asset_base = WOP_ROOT / "client/content/base/res"
    shutil.copy2(asset_base / "grp_hdr.vromfs.bin", SMOKE / "client/content/base/res/grp_hdr.vromfs.bin")
    shutil.copy2(asset_base / "dynModelDesc.bin", SMOKE / "client/content/base/res/dynModelDesc.bin")

    for rel in (
        "client/win64/aces.exe",
        "client/win64/cefprocess.exe",
        "client/gui.vromfs.bin",
        "client/game.vromfs.bin",
    ):
        (SMOKE / rel).write_bytes(f"smoke-pin:{rel}\n".encode("utf-8"))

    shutil.copy2(WOP_ROOT / "data/unit-catalog.json", SMOKE / "data/unit-catalog.json")
    bj = json.loads((WOP_ROOT / "data/client-build.json").read_text(encoding="utf-8-sig"))
    bj["patchedSHA256"] = sha256(SMOKE / "client/win64/aces.exe")
    bj["cefHelperSHA256"] = sha256(SMOKE / "client/win64/cefprocess.exe")
    bj["guiSHA256"] = sha256(SMOKE / "client/gui.vromfs.bin")
    bj["gameSHA256"] = sha256(SMOKE / "client/game.vromfs.bin")
    bj["acesSHA256"] = sha256(SMOKE / "client/aces.vromfs.bin")
    bj["charSHA256"] = sha256(SMOKE / "client/char.vromfs.bin")
    bj["langSHA256"] = sha256(SMOKE / "client/lang.vromfs.bin")
    bj["modsFingerprint"] = "none"
    (SMOKE / "data/client-build.json").write_text(json.dumps(bj, indent=2) + "\n", encoding="utf-8")
    (SMOKE / "Mod/config.json").write_text('{"apiVersion": 1, "enabled": {}}\n', encoding="utf-8")
    return lang_base


def run_cmd(cmd, label, logs):
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    logs.append(f"=== {label} ===\n{res.stdout.strip()}")
    print(f"$ {label} -> exit={res.returncode}")
    if res.stdout.strip():
        print(res.stdout.strip()[:1200])
    if res.stderr.strip():
        print("STDERR:", res.stderr.strip()[:1200])
    if res.returncode != 0:
        raise SystemExit(f"{label} failed with {res.returncode}")
    return res.stdout


def main():
    lang_base = setup_smoke()
    logs = []
    run_cmd([str(PY), "-X", "utf8", str(WOPMOD), "--root", str(SMOKE), "validate", str(ZIP_PATH)], "validate", logs)
    run_cmd([str(PY), "-X", "utf8", str(WOPMOD), "--root", str(SMOKE), "framework", "install"], "framework install", logs)
    run_cmd([str(PY), "-X", "utf8", str(WOPMOD), "--root", str(SMOKE), "install", str(ZIP_PATH), "--enable"], "install --enable", logs)
    run_cmd([str(PY), "-X", "utf8", str(WOPMOD), "--root", str(SMOKE), "verify"], "verify (installed)", logs)
    readback = run_cmd([str(PY), "-X", "utf8", str(WORK / "verify.py"), str(ZIP_PATH), str(SMOKE), str(lang_base)], "verify.py", logs)
    (WORK / "installed-readback.json").write_text(readback, encoding="utf-8")
    run_cmd([str(PY), "-X", "utf8", str(WOPMOD), "--root", str(SMOKE), "disable", "adm141_tald"], "disable", logs)
    run_cmd([str(PY), "-X", "utf8", str(WOPMOD), "--root", str(SMOKE), "remove", "adm141_tald"], "remove", logs)
    run_cmd([str(PY), "-X", "utf8", str(WOPMOD), "--root", str(SMOKE), "verify"], "verify (removed)", logs)

    res_dir = SMOKE / "client/content/base/res"
    assert not (res_dir / "mod_adm141_tald_model.grp").exists(), "GRP not cleaned up!"
    assert not (res_dir / "mod_adm141_tald_texture.dxp.bin").exists(), "DXP not cleaned up!"
    (WORK / "manager-final.log").write_text("\n".join(logs) + "\nCLEANUP_VERIFIED_OK\n", encoding="utf-8")
    print("SMOKE_LIFECYCLE_ALL_OK")


if __name__ == "__main__":
    main()
