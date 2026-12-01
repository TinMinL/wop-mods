"""Isolated manager-lab smoke test & DXP/GRP readback for Stage A checkerboard probe.

Never writes to formal game files, Mod/, or Save/.
"""
import hashlib
import io
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

WOP_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
PY = WOP_ROOT / "runtime/python/python.exe"
WOPMOD = Path(r"D:\WarThunderOffline\wop模组制作通用接口兼管理器-v1.6\wopmod.py")
STAGE = WOP_ROOT / "work/su47-original/stage-a-cube"
ZIP_PATH = STAGE / "su47orig_cube-0.1.0.zip"
LAB = WOP_ROOT / "work/su47-original/manager-lab"

sys.path.insert(0, str(WOP_ROOT / "tools"))
import extract_resources  # noqa: F401
from blk.binary import compose_partial_fat
from vromfs.bin import BinFile
from vromfs.vromfs import VromfsFile


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def inspect_dxp_and_grp():
    dxp = STAGE / "mod-pkg/assets/su47orig_cube.dxp.bin"
    grp = STAGE / "mod-pkg/assets/su47orig_cube.grp"
    d = dxp.read_bytes()
    g = grp.read_bytes()
    dxp_hdr_len = struct.unpack_from("<I", d, 12)[0] + 16
    grp_hdr_len = struct.unpack_from("<I", g, 8)[0] + 16
    dxp_names = [m.decode("ascii") for m in re.findall(rb"[A-Za-z0-9_.\-*]{3,}", d[16:dxp_hdr_len])]
    grp_names = [m.decode("ascii") for m in re.findall(rb"[A-Za-z0-9_.\-*]{3,}", g[16:grp_hdr_len])]
    # Inspect DDSx header after dxp_hdr_len (or inside pack): look for b'DDSx'
    ddsx_pos = d.find(b"DDSx")
    ddsx_info = None
    if ddsx_pos != -1 and ddsx_pos + 24 <= len(d):
        fourcc, d3d_fmt, flags, w, h, levels, hq_part = struct.unpack_from("<4s4sIHHBB", d, ddsx_pos)
        ddsx_info = {
            "offset": ddsx_pos,
            "fourcc": fourcc.decode("ascii"),
            "d3d_fmt": d3d_fmt.decode("ascii", "replace"),
            "flags": hex(flags),
            "width": w,
            "height": h,
            "levels": levels,
        }
    print("DXP inspect:", {"size": len(d), "hdr_len": dxp_hdr_len, "names": dxp_names, "ddsx": ddsx_info})
    print("GRP inspect:", {"size": len(g), "hdr_len": grp_hdr_len, "names": grp_names})


def run_wopmod(*args):
    cmd = [str(PY), "-X", "utf8", str(WOPMOD), "--root", str(LAB), *args]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(f"$ wopmod {' '.join(args)} -> exit={res.returncode}")
    if res.stdout.strip():
        print(res.stdout.strip()[:1200])
    if res.stderr.strip():
        print("STDERR:", res.stderr.strip()[:1200])
    if res.returncode != 0:
        raise SystemExit(f"wopmod failed: {' '.join(args)}")


def _rm_ro(func, path, exc):
    import os, stat
    os.chmod(path, stat.S_IWRITE)
    func(path)


def setup_lab():
    if (LAB / "runtime").exists():
        # Remove directory junction safely without recursing into real runtime/
        subprocess.run(["cmd", "/c", "rmdir", str(LAB / "runtime")], check=True)
    if LAB.exists():
        shutil.rmtree(LAB, onexc=_rm_ro)
    (LAB / "client/content/base/res").mkdir(parents=True)
    (LAB / "data/client-base/2.61.0.11").mkdir(parents=True)
    (LAB / "Mod").mkdir(parents=True)
    (LAB / "work").mkdir(parents=True)

    # Copy read-only framework/tools/metadata (skip .git)
    ignore_git = shutil.ignore_patterns(".git", "__pycache__")
    for d in ("backend", "tools"):
        shutil.copytree(WOP_ROOT / d, LAB / d, ignore=ignore_git)
    for d in ("blk-tool", "vromfs-tool", "python-libs"):
        if (WOP_ROOT / "work" / d).is_dir():
            shutil.copytree(WOP_ROOT / "work" / d, LAB / "work" / d, ignore=ignore_git)
    # Symlink or junction runtime? Just copy not needed since we pass PY externally,
    # except rebuild_mod_resources/wopmod might look for root/runtime/python/python.exe -> create directory junction
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(LAB / "runtime"), str(WOP_ROOT / "runtime")],
        check=True,
        capture_output=True,
    )

    # Base archives (use clean 2.61.0.11 client-base aces/char so no ACL issue)
    base_aces = WOP_ROOT / "data/client-base/2.61.0.11/aces.vromfs.bin"
    base_char = WOP_ROOT / "data/client-base/2.61.0.11/char.vromfs.bin"
    shutil.copy2(base_aces, LAB / "data/client-base/2.61.0.11/aces.vromfs.bin")
    shutil.copy2(base_char, LAB / "data/client-base/2.61.0.11/char.vromfs.bin")
    shutil.copy2(base_aces, LAB / "client/aces.vromfs.bin")
    shutil.copy2(base_char, LAB / "client/char.vromfs.bin")

    # lang & asset base
    if (WOP_ROOT / "client/lang.vromfs.bin").is_file():
        shutil.copy2(WOP_ROOT / "client/lang.vromfs.bin", LAB / "client/lang.vromfs.bin")
    asset_base = WOP_ROOT / "work/mod-manager/asset-base/2.61.0.11"
    if (asset_base / "grp_hdr.vromfs.bin").is_file():
        shutil.copy2(asset_base / "grp_hdr.vromfs.bin", LAB / "client/content/base/res/grp_hdr.vromfs.bin")
        shutil.copy2(asset_base / "dynModelDesc.bin", LAB / "client/content/base/res/dynModelDesc.bin")
    else:
        shutil.copy2(WOP_ROOT / "client/content/base/res/grp_hdr.vromfs.bin", LAB / "client/content/base/res/grp_hdr.vromfs.bin")
        shutil.copy2(WOP_ROOT / "client/content/base/res/dynModelDesc.bin", LAB / "client/content/base/res/dynModelDesc.bin")

    # Placeholder pinned files for isolated rebuild_mod_resources.py hash checks
    (LAB / "client/win64").mkdir(parents=True, exist_ok=True)
    for rel, key in (
        ("client/win64/aces.exe", "patchedSHA256"),
        ("client/win64/cefprocess.exe", "cefHelperSHA256"),
        ("client/gui.vromfs.bin", "guiSHA256"),
        ("client/game.vromfs.bin", "gameSHA256"),
    ):
        (LAB / rel).write_bytes(f"lab-pin:{rel}\n".encode("utf-8"))

    # data metadata
    shutil.copy2(WOP_ROOT / "data/unit-catalog.json", LAB / "data/unit-catalog.json")
    build_json = json.loads((WOP_ROOT / "data/client-build.json").read_text(encoding="utf-8-sig"))
    build_json["patchedSHA256"] = sha256(LAB / "client/win64/aces.exe")
    build_json["cefHelperSHA256"] = sha256(LAB / "client/win64/cefprocess.exe")
    build_json["guiSHA256"] = sha256(LAB / "client/gui.vromfs.bin")
    build_json["gameSHA256"] = sha256(LAB / "client/game.vromfs.bin")
    build_json["acesSHA256"] = sha256(LAB / "client/aces.vromfs.bin")
    build_json["charSHA256"] = sha256(LAB / "client/char.vromfs.bin")
    build_json["modsFingerprint"] = "none"
    (LAB / "data/client-build.json").write_text(json.dumps(build_json, indent=2) + "\n", encoding="utf-8")
    (LAB / "Mod/config.json").write_text('{"apiVersion": 1, "enabled": {}}\n', encoding="utf-8")


def readback_installed():
    # 1. Check files exist in content/base/res
    res_dir = LAB / "client/content/base/res"
    grp = res_dir / "mod_su47orig_cube_model.grp"
    dxp = res_dir / "mod_su47orig_cube_texture.dxp.bin"
    assert grp.is_file() and dxp.is_file(), "Deployed GRP/DXP missing"

    # 2. Check grp_hdr.vromfs.bin contains our cache files and respacks.blk entries
    with BinFile(res_dir / "grp_hdr.vromfs.bin") as bf:
        with VromfsFile(bf) as vf:
            names = [m.as_posix() for m in vf.meta.names_data]
            assert "mod_su47orig_cube_model.grpcache.bin" in names, "grpcache missing from grp_hdr"
            assert "mod_su47orig_cube_texture.dxp.bincache.bin" in names, "dxpcache missing from grp_hdr"
            buf = io.BytesIO()
            vf.unpack_into(Path("respacks.blk"), buf)
            raw = buf.getvalue()
            sec = compose_partial_fat(io.BytesIO(raw[1:]))
            gp = [str(v) for v in sec.get_first(next(k for k in sec.keys() if str(k) == "gameResPacks")).values() for v in v]
            dp = [str(v) for v in sec.get_first(next(k for k in sec.keys() if str(k) == "ddsxTexPacks")).values() for v in v]
            assert "mod_su47orig_cube_model.grp" in gp, "grp missing from respacks"
            assert "mod_su47orig_cube_texture.dxp.bin" in dp, "dxp missing from respacks"

    # 3. Check aces.vromfs.bin contains gamedata/flightmodels/mod_su47orig_cube_probe.blk
    with BinFile(LAB / "client/aces.vromfs.bin") as bf:
        with VromfsFile(bf) as vf:
            names_lower = {m.as_posix().lower(): m for m in vf.meta.names_data}
            unit_key = "gamedata/flightmodels/mod_su47orig_cube_probe.blk"
            assert unit_key in names_lower, f"{unit_key} missing from rebuilt aces"
            ubuf = io.BytesIO()
            vf.unpack_into(names_lower[unit_key], ubuf)
            first = ubuf.getvalue().decode("utf-8", "replace").splitlines()[0]
            assert 'model:t="su47orig_cube"' in first, f"Unexpected unit first line: {first}"

    print("READBACK_OK: grp_hdr caches, respacks.blk, deployed GRP/DXP, and aces flightmodels unit BLK all verified!")


def main():
    inspect_dxp_and_grp()
    setup_lab()
    aces_before = sha256(LAB / "client/aces.vromfs.bin")
    hdr_before = sha256(LAB / "client/content/base/res/grp_hdr.vromfs.bin")
    desc_before = sha256(LAB / "client/content/base/res/dynModelDesc.bin")

    run_wopmod("validate", str(ZIP_PATH))
    run_wopmod("install", str(ZIP_PATH), "--enable")
    run_wopmod("verify")
    readback_installed()

    run_wopmod("disable", "su47orig_cube")
    run_wopmod("remove", "su47orig_cube")
    aces_after = sha256(LAB / "client/aces.vromfs.bin")
    hdr_after = sha256(LAB / "client/content/base/res/grp_hdr.vromfs.bin")
    desc_after = sha256(LAB / "client/content/base/res/dynModelDesc.bin")
    assert aces_before == aces_after, "aces did not restore byte-for-byte"
    assert hdr_before == hdr_after, "grp_hdr did not restore byte-for-byte"
    assert desc_before == desc_after, "dynModelDesc did not restore byte-for-byte"
    assert not (LAB / "client/content/base/res/mod_su47orig_cube_model.grp").exists()
    print("ROLLBACK_OK: aces, grp_hdr, dynModelDesc restored byte-exact, deployed assets removed!")


if __name__ == "__main__":
    main()
