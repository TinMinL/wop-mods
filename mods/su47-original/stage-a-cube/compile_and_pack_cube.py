"""Stage A: Compile checkerboard probe DAG/TGA with CDK daBuild into GRP2/DxP2 and package as WOP v1.6 ZIP."""
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

WOP_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
WORK = WOP_ROOT / "work/su47-original"
STAGE = WORK / "stage-a-cube"
APP = WORK / "tooling/cdk/app"
DABUILD = APP / "dagor_cdk/windows-x86_64/daBuild-dev.exe"

SRC_EXPORT = STAGE / "export"
SRC_TEX = STAGE / "tex"
ASSETS = STAGE / "dabuild-assets"
BUILD_DIR = STAGE / "dabuild-out"
MOD_BUILD = STAGE / "mod-pkg"
STOCK_UNIT = STAGE / "stock/i-15_1934_unit.txt"

RES_NAME = "su47orig_cube"
MOD_ID = "su47orig_cube"
VEHICLE_ID = "mod_su47orig_cube_probe"
VERSION = "0.1.0"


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

    (ASSETS / ".folder.blk").write_text(
        f"""inherit_rules:b=no
export {{ package:t="pkg_local"; gameResPack:t="{RES_NAME}"; ddsxTexPack:t="{RES_NAME}"; }}
virtual_res_blk {{
  find:t="^(.*)\\.tga$"
  className:t="tex"
  contents {{ convert:b=yes; fmt:t="DXT1"; mipOrdRev:b=no; hqMip:i=0; mqMip:i=0; lqMip:i=0; }}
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
    lod {{ range:r=10000; }}
    ref_skeleton:t="$1_skeleton"; all_animated:b=no;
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


def read_grp2_names(grp_path: Path):
    data = grp_path.read_bytes()
    magic = data[:4]
    if magic != b"GRP2":
        return magic, []
    # GRP2 header: magic(4), version/pad(4), restDataSize(4), totalSize(4)
    # Name table starts right after header; extract printable null-terminated strings in header cache region
    hdr_len = struct.unpack_from("<I", data, 8)[0] + 16
    hdr = data[:hdr_len]
    # Also parse exact name table from GRP2 header if needed; show strings in header
    import re
    strings = [m.decode("ascii") for m in re.findall(rb"[A-Za-z0-9_.\-*]{3,}", hdr[16:])]
    return magic.decode("ascii"), hdr_len, strings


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


def build_mod_zip(grp_path: Path, dxp_path: Path):
    if MOD_BUILD.exists():
        shutil.rmtree(MOD_BUILD)
    (MOD_BUILD / "assets").mkdir(parents=True)
    (MOD_BUILD / "native").mkdir(parents=True)

    # 1. Unit BLK from stock 2.61.0.11 i-15_1934, only swapping model name
    text = STOCK_UNIT.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    swapped = False
    for idx, line in enumerate(lines):
        if line.startswith("model:t="):
            lines[idx] = f'model:t="{RES_NAME}"\n'
            swapped = True
            break
    if not swapped:
        raise SystemExit("model:t= not found in stock i-15_1934 unit BLK")
    unit_blk = MOD_BUILD / "native" / f"{RES_NAME}.blk"
    unit_blk.write_text("".join(lines), encoding="utf-8", newline="\n")

    # 2. Copy compiled GRP2 + DxP2 and derive verified caches
    dst_grp = MOD_BUILD / "assets" / f"{RES_NAME}.grp"
    dst_dxp = MOD_BUILD / "assets" / f"{RES_NAME}.dxp.bin"
    shutil.copy2(grp_path, dst_grp)
    shutil.copy2(dxp_path, dst_dxp)
    gsize = derive_cache(dst_grp, MOD_BUILD / "assets" / f"{RES_NAME}.grpcache.bin")
    dsize = derive_cache(dst_dxp, MOD_BUILD / "assets" / f"{RES_NAME}.dxp.bincache.bin")

    # 3. Manifest & vehicles.json
    manifest = {
        "specVersion": 1,
        "apiVersion": 1,
        "id": MOD_ID,
        "name": "Su-47 原创管线 Stage-A 棋盘格小样",
        "version": VERSION,
        "description": "Stage A 最小原创验证资产：Blender 4.5.16 + dag4blend 2.13.1 + CDK daBuild 编译的紫黄棋盘格测试体（苏联空军 I 级独立测试位，不覆盖原版与现有模组）。",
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
            "base": "i-15_1934",
            "displayName": "Su-47 Stage-A 棋盘格探针",
            "silver": 0,
            "research": 0,
            "gold": 0,
            "rank": 1,
            "battleRating": 1.0,
            "model": f"mod_{MOD_ID}_model",
            "nativeFile": f"native/{RES_NAME}.blk",
        }
    ]
    (MOD_BUILD / "vehicles.json").write_text(
        json.dumps(vehicles, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # 4. Pack single ZIP with mod.json at root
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
        "grpBytes": dst_grp.stat().st_size,
        "grpCacheBytes": gsize,
        "dxpBytes": dst_dxp.stat().st_size,
        "dxpCacheBytes": dsize,
        "unitBlkBytes": unit_blk.stat().st_size,
    }


def main():
    prepare_dabuild()
    run_dabuild()

    grp = BUILD_DIR / f"output/pkg_local/res/pkg_local_{RES_NAME}.grp"
    dxp = BUILD_DIR / f"output/pkg_local/res/pkg_local_{RES_NAME}.dxp.bin"
    if not grp.is_file() or not dxp.is_file():
        print("Files under output:")
        for p in sorted((BUILD_DIR / "output").rglob("*")):
            print(" ", p)
        raise SystemExit("Expected compiled GRP/DXP not found")

    magic, hdr_len, strings = read_grp2_names(grp)
    print(f"COMPILED GRP: {grp.name} ({grp.stat().st_size} B), magic={magic}, hdr_cache={hdr_len} B")
    print("GRP strings:", strings)
    print(f"COMPILED DXP: {dxp.name} ({dxp.stat().st_size} B), magic={dxp.read_bytes()[:4]!r}")

    summary = build_mod_zip(grp, dxp)
    print("PACKAGE_SUMMARY:", json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
