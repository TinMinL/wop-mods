"""Stage B v2.0: Compile High-Fidelity Original Su-47 (S-37 Berkut) with CDK daBuild into GRP2/DxP2 and package WOP v1.6 ZIP."""
import hashlib
import json
import re
import shutil
import struct
import subprocess
import zipfile
from pathlib import Path

WOP_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
WORK = WOP_ROOT / "work/su47-original"
STAGE = WORK / "stage-b-v2-su47"
APP = WORK / "tooling/cdk/app"
DABUILD = APP / "dagor_cdk/windows-x86_64/daBuild-dev.exe"

SRC_EXPORT = STAGE / "export"
SRC_TEX = STAGE / "tex"
ASSETS = STAGE / "dabuild-assets"
BUILD_DIR = STAGE / "dabuild-out"
MOD_BUILD = STAGE / "mod-pkg"
STOCK_UNIT = WORK / "stage-b-blockout/stock/su_27sm_unit.txt"

RES_NAME = "su47_orig"
MOD_ID = "su47orig_b"
VEHICLE_ID = "mod_su47orig_b_su47"
VERSION = "0.2.0"


def prepare_dabuild():
    if ASSETS.exists():
        shutil.rmtree(ASSETS)
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    ASSETS.mkdir(parents=True)
    BUILD_DIR.mkdir(parents=True)

    for dag in SRC_EXPORT.glob("*.dag"):
        shutil.copy2(dag, ASSETS / dag.name)
    for tga in SRC_TEX.glob("*.tga"):
        shutil.copy2(tga, ASSETS / tga.name)

    # Exact official Gaijin CDK aircrafts/.folder.blk rules:
    # - _n.tga uses swizzleARGB="RAGB" + gamma=1 + normal mip processing
    # - _c.tga uses DXT1|DXT5 + Kaiser mips
    # - dynModel uses all_animated:b=yes for real control surface & wheel rotation!
    (ASSETS / ".folder.blk").write_text(
        f"""inherit_rules:b=no
export {{ package:t="pkg_local"; gameResPack:t="{RES_NAME}"; ddsxTexPack:t="{RES_NAME}"; }}
virtual_res_blk {{
  find:t="^(.*_n)\\.tga$"
  className:t="tex"
  contents {{
    convert:b=yes; fmt:t="DXT1|DXT5"
    mipFilter:t="filterKaiser"; mipFilterAlpha:r=40; mipFilterStretch:r=2
    swizzleARGB:t="RAGB"
    processMips {{
      Nx:t="swizzled:A"
      Ny:t="swizzled:G"
      smoothness:t="swizzled:R"
    }}
    rtMipGen:b=yes
    gamma:r=1
    addrU:t="wrap"; addrV:t="wrap"
    hqMip:i=0; mqMip:i=0; lqMip:i=1
    aniFunc:t="abs"; anisotropy:i=16
    mipOrdRev:b=no
  }}
}}
virtual_res_blk {{
  find:t="^(.*)\\.tga$"
  className:t="tex"
  contents {{
    convert:b=yes; fmt:t="DXT1|DXT5"
    mipFilter:t="filterKaiser"; mipFilterAlpha:r=40; mipFilterStretch:r=2
    rtMipGen:b=yes
    addrU:t="wrap"; addrV:t="wrap"
    hqMip:i=0; mqMip:i=0; lqMip:i=1
    aniFunc:t="abs"; anisotropy:i=16
    mipOrdRev:b=no
  }}
}}
virtual_res_blk {{
  find:t="^(.*)_dm\\.dag$"
  className:t="collision"
  name:t="$1_collision"
}}
virtual_res_blk {{
  find:t="^(.*)\\.lod00\\.dag$"
  stopProcessing:b=false
  className:t="skeleton"
  name:t="$1_skeleton"
  reduceNodes:b=no
}}
virtual_res_blk {{
  find:t="^(.*)\\.lod00\\.dag$"
  className:t="dynModel"
  contents {{
    lod {{ range:r=70; }}
    lod {{ range:r=220; }}
    lod {{ range:r=600; }}
    lod {{ range:r=3500; }}
    ref_skeleton:t="$1_skeleton"
    all_animated:b=yes
  }}
}}
""",
        encoding="utf-8",
    )

    (BUILD_DIR / "application.blk").write_text(
        f"""shaders:t="{(APP / 'tools').as_posix()}"
assets {{
  types {{ type:t="tex"; type:t="dynModel"; type:t="skeleton"; type:t="collision"; }}
  base:t="{ASSETS.as_posix()}"
  build {{
    writeGameResPackVer:i=2
    writeDdsxTexPackVer:i=2
    preferZSTD:b=yes
    dynModel {{ enableMeshNodeCollapse:b=no; setBonePerVertex:i=4; useDirectBones:b=yes; }}
  }}
  export {{
    package:t="pkg_local"
    types {{ type:t="tex"; type:t="dynModel"; type:t="skeleton"; type:t="collision"; }}
    cache:t="/cache"
    destination {{
      PC:t="/output/res"
      additional {{ PC:t="output"; suffix:t="res/"; gluePackage:t="_"; }}
    }}
    packages {{ defaultOn:b=yes; "::main":b=no; dontScanOtherFolders:b=yes; pkg_local {{}} }}
    destGrpHdrCache {{ gameRelatedPath:t="."; PC:t="output/grp_hdr.vromfs.bin"; pkg_local:b=no; }}
    packlist:t="resPacks.blk"
    plugins {{ folder:t="*common"; }}
  }}
}}
""",
        encoding="utf-8",
    )


def run_dabuild():
    cmd = [
        str(DABUILD),
        "-target:PC",
        "-nopbar",
        "-rebuild",
        str(BUILD_DIR / "application.blk"),
    ]
    res = subprocess.run(cmd, cwd=APP, capture_output=True, timeout=300)
    log_bytes = res.stdout + res.stderr
    (STAGE / "dabuild.log").write_bytes(log_bytes)
    text = log_bytes.decode("utf-8", errors="replace")
    print("=== daBuild tail ===")
    print(text[-2500:])
    if res.returncode != 0:
        raise SystemExit(f"daBuild failed with exit code {res.returncode}")


def derive_cache(pack: Path, out: Path) -> int:
    with pack.open("rb") as fh:
        head = fh.read(16)
        magic = head[:4]
        if magic not in (b"GRP2", b"DxP2"):
            raise SystemExit(f"Unexpected pack magic {magic!r} in {pack}")
        offset = 12 if magic == b"DxP2" else 8
        size = struct.unpack_from("<I", head, offset)[0] + 16
        fh.seek(0)
        body = fh.read(size)
    out.write_bytes(body)
    return size


def inspect_pack(pack: Path):
    data = pack.read_bytes()
    magic = data[:4].decode("ascii")
    offset = 12 if magic == "DxP2" else 8
    hdr_len = struct.unpack_from("<I", data, offset)[0] + 16
    names = [m.decode("ascii") for m in re.findall(rb"[A-Za-z0-9_.\-*]{3,}", data[16:hdr_len])]
    return {"file": pack.name, "bytes": len(data), "magic": magic, "cacheBytes": hdr_len, "names": names}


def build_mod_zip(grp_path: Path, dxp_path: Path):
    if MOD_BUILD.exists():
        shutil.rmtree(MOD_BUILD)
    (MOD_BUILD / "assets").mkdir(parents=True)
    (MOD_BUILD / "native").mkdir(parents=True)

    # 1. Unit BLK from 2.61.0.11 stock su_27sm: update model + cockpit headPos matching our S-37 eye point
    text = STOCK_UNIT.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    swapped = False
    for idx, line in enumerate(lines):
        if line.startswith("model:t="):
            lines[idx] = f'model:t="{RES_NAME}"\n'
            swapped = True
        elif line.strip().startswith("headPos:p3="):
            indent = line[: len(line) - len(line.lstrip())]
            lines[idx] = f"{indent}headPos:p3=4.85, 1.18, 0.0\n"
        elif line.strip().startswith("headPosOnShooting:p3="):
            indent = line[: len(line) - len(line.lstrip())]
            lines[idx] = f"{indent}headPosOnShooting:p3=4.95, 1.18, 0.0\n"
    if not swapped:
        raise SystemExit("model:t= not found in stock su_27sm unit BLK")
    unit_blk = MOD_BUILD / "native" / f"{RES_NAME}.blk"
    unit_blk.write_text("".join(lines), encoding="utf-8", newline="\n")

    # 2. Copy compiled GRP2 + DxP2 and derive verified caches
    dst_grp = MOD_BUILD / "assets" / f"{RES_NAME}.grp"
    dst_dxp = MOD_BUILD / "assets" / f"{RES_NAME}.dxp.bin"
    shutil.copy2(grp_path, dst_grp)
    shutil.copy2(dxp_path, dst_dxp)
    derive_cache(dst_grp, MOD_BUILD / "assets" / f"{RES_NAME}.grpcache.bin")
    derive_cache(dst_dxp, MOD_BUILD / "assets" / f"{RES_NAME}.dxp.bincache.bin")

    # 3. Manifest & vehicles.json
    manifest = {
        "specVersion": 1,
        "apiVersion": 1,
        "id": MOD_ID,
        "name": "Su-47 Berkut（原创 S-37 高精度自建 v0.2）",
        "version": VERSION,
        "description": "100% 原创自建高精度 Su-47 (S-37 金雕) 模型：21,450 面 LOD00 + 4 档渐进 LOD + 4096x4096 PBR _c/_n（RAGB 金属度/光滑度/法线）+ 隐身折线机身与半圆进气道 + 左右不对称长短尾撑 + 16度外倾双垂尾 + 16片羽状金属喷口 + 透明座舱盖/K-36座椅/HUD/飞行员 + 真铰链可动舵面与机轮。",
        "defaultEnabled": True,
        "requires": {
            "clientVersion": "2.61.0.11",
            "framework": ">=1.2 <2.0",
        },
        "capabilities": ["vehicle.asset", "vehicle.native"],
        "assets": [
            {
                "source": f"assets/{RES_NAME}.grp",
                "cache": f"assets/{RES_NAME}.grpcache.bin",
                "target": f"mod_{MOD_ID}_model.grp",
                "kind": "model",
            },
            {
                "source": f"assets/{RES_NAME}.dxp.bin",
                "cache": f"assets/{RES_NAME}.dxp.bincache.bin",
                "target": f"mod_{MOD_ID}_texture.dxp.bin",
                "kind": "texture",
            },
        ],
        "vehicles": "vehicles.json",
    }
    (MOD_BUILD / "mod.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    vehicles = [
        {
            "id": VEHICLE_ID,
            "base": "su_27sm",
            "displayName": "Su-47 Berkut (原创精模)",
            "silver": 0,
            "research": 0,
            "gold": 0,
            "rank": 8,
            "battleRating": 13.0,
            "model": f"mod_{MOD_ID}_model",
            "nativeFile": f"native/{RES_NAME}.blk",
        }
    ]
    (MOD_BUILD / "vehicles.json").write_text(
        json.dumps(vehicles, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    zip_path = STAGE / f"{MOD_ID}-{VERSION}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(MOD_BUILD.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(MOD_BUILD).as_posix())

    sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    return {
        "zip": str(zip_path),
        "zipBytes": zip_path.stat().st_size,
        "zipSha256": sha,
        "grpInspect": inspect_pack(dst_grp),
        "dxpInspect": inspect_pack(dst_dxp),
        "unitBlkBytes": unit_blk.stat().st_size,
    }


def main():
    prepare_dabuild()
    run_dabuild()
    grp = BUILD_DIR / f"output/pkg_local/res/pkg_local_{RES_NAME}.grp"
    dxp = BUILD_DIR / f"output/pkg_local/res/pkg_local_{RES_NAME}.dxp.bin"
    if not grp.is_file() or not dxp.is_file():
        raise SystemExit("Expected compiled GRP/DXP not found")
    summary = build_mod_zip(grp, dxp)
    print("STAGE_B_V2_PACKAGE_SUMMARY:", json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
