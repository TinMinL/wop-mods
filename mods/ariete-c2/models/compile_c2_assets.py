r"""Compile C2 Ariete DAGs & TGAs with WT CDK daBuild-dev.exe and run binary readback checks.

Outputs in D:\WarThunderOffline\work\ariete-c2\models\out\:
  mod_ariete_c2_model.grp
  mod_ariete_c2_model.grpcache.bin
  mod_ariete_c2_tex.dxp.bin
  mod_ariete_c2_tex.dxp.bincache.bin
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

WORKSPACE = Path(r"D:\WarThunderOffline")
WOP_95 = WORKSPACE / "WarThunderOffline"
APP = WOP_95 / "work/su47-original/tooling/cdk/app"
DABUILD = APP / "dagor_cdk/windows-x86_64/daBuild-dev.exe"

STAGE = WORKSPACE / "work/ariete-c2/models"
SRC_EXPORT = STAGE / "export"
SRC_TEX = STAGE / "tex"
ASSETS = STAGE / "dabuild-assets"
BUILD_DIR = STAGE / "dabuild-out"
OUT_DIR = STAGE / "out"

RES_NAME = "mod_ariete_c2_model"
TEX_PACK = "mod_ariete_c2_tex"


def prepare_dabuild() -> None:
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

    (ASSETS / f"{RES_NAME}_fastphys.fastphys.blk").write_text(
        f'skeleton:t="{RES_NAME}_skeleton"\n',
        encoding="utf-8",
    )
    (ASSETS / f"{RES_NAME}_dmg_fastphys.fastphys.blk").write_text(
        f'skeleton:t="{RES_NAME}_dmg_skeleton"\n',
        encoding="utf-8",
    )
    (ASSETS / f"{RES_NAME}_char.animChar.blk").write_text(
        f"""no_anim_dist:r=150
no_render_dist:r=300
bsphere_rad:r=4.5
center:t="bone_turret"
autoRad:b=yes
useCharDep:b=yes
rootNode:t="root"
root_py_ofs:r=0
root_px_scale:r=1
root_py_scale:r=1
root_pz_scale:r=1
root_s_scale:r=1
dynModel:t="{RES_NAME}"
skeleton:t="{RES_NAME}_skeleton"
ref_fastPhys:t="{RES_NAME}_fastphys"
""",
        encoding="utf-8",
    )

    (ASSETS / ".folder.blk").write_text(
        f"""inherit_rules:b=no
export {{ package:t="pkg_local"; gameResPack:t="{RES_NAME}"; ddsxTexPack:t="{TEX_PACK}"; }}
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
  stopProcessing:b=false
  className:t="skeleton"
  name:t="$1_dm_skeleton"
  contents {{
    reduceNodes:b=no
    all_animated_nodes:b=yes
  }}
}}
virtual_res_blk {{
  find:t="^(.*)_dm\\.dag$"
  className:t="collision"
  name:t="$1_collision"
}}
virtual_res_blk {{
  find:t="^(.*_xray)\\.dag$"
  stopProcessing:b=false
  className:t="skeleton"
  name:t="$1_skeleton"
  contents {{
    reduceNodes:b=no
    all_animated_nodes:b=yes
  }}
}}
virtual_res_blk {{
  find:t="^(.*_xray)\\.dag$"
  className:t="dynModel"
  contents {{
    lod {{ range:r=3000; fname:t="$1.dag"; }}
    ref_skeleton:t="$1_skeleton"
    all_animated:b=yes
  }}
}}
virtual_res_blk {{
  find:t="^(.*)\\.lod00\\.dag$"
  stopProcessing:b=false
  className:t="skeleton"
  name:t="$1_skeleton"
  contents {{
    reduceNodes:b=no
    all_animated_nodes:b=yes
  }}
}}
virtual_res_blk {{
  find:t="^(.*)\\.lod00\\.dag$"
  className:t="dynModel"
  contents {{
    lod {{ range:r=40; }}
    lod {{ range:r=180; }}
    lod {{ range:r=420; }}
    lod {{ range:r=3000; }}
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
  types {{ type:t="tex"; type:t="dynModel"; type:t="skeleton"; type:t="collision"; type:t="animChar"; type:t="fastphys"; }}
  base:t="{ASSETS.as_posix()}"
  build {{
    writeGameResPackVer:i=2
    writeDdsxTexPackVer:i=2
    preferZSTD:b=yes
    dynModel {{ enableMeshNodeCollapse:b=no; setBonePerVertex:i=4; useDirectBones:b=yes; }}
  }}
  export {{
    package:t="pkg_local"
    types {{ type:t="tex"; type:t="dynModel"; type:t="skeleton"; type:t="collision"; type:t="animChar"; type:t="fastphys"; }}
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


def run_dabuild() -> None:
    cmd = [
        str(DABUILD),
        "-target:PC",
        "-nopbar",
        "-rebuild",
        str(BUILD_DIR / "application.blk"),
    ]
    res = subprocess.run(cmd, cwd=APP, capture_output=True, timeout=600)
    log_bytes = res.stdout + res.stderr
    (STAGE / "dabuild.log").write_bytes(log_bytes)
    text = log_bytes.decode("utf-8", errors="replace")
    print("=== daBuild tail ===")
    print(text[-2500:])
    if res.returncode != 0:
        raise SystemExit(f"daBuild failed with exit code {res.returncode}")
    if "0 failed" not in text:
        raise SystemExit("daBuild log did not report '0 failed'")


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


def verify_binary_readback(grp_path: Path, dxp_path: Path) -> None:
    grp_bytes = grp_path.read_bytes()
    assert grp_bytes[:4] == b"GRP2" and len(grp_bytes) > 100_000, f"Invalid GRP2 pack: {grp_path}"
    grp_hdr_len = struct.unpack_from("<I", grp_bytes, 8)[0] + 16
    grp_strs = {m.decode("ascii", errors="ignore") for m in re.findall(rb"[A-Za-z0-9_.\-*]{3,}", grp_bytes[16:grp_hdr_len])}

    expected_res = {
        RES_NAME, f"{RES_NAME}_skeleton", f"{RES_NAME}_char", f"{RES_NAME}_fastphys",
        f"{RES_NAME}_dm_skeleton", f"{RES_NAME}_collision",
        f"{RES_NAME}_dmg", f"{RES_NAME}_dmg_skeleton", f"{RES_NAME}_dmg_fastphys",
        f"{RES_NAME}_xray", f"{RES_NAME}_xray_skeleton",
    }
    missing_res = sorted(expected_res - grp_strs)
    assert not missing_res, f"Missing GRP2 resources: {missing_res}"

    # Verify DxP2 header strings
    dxp_bytes = dxp_path.read_bytes()
    assert dxp_bytes[:4] == b"DxP2"
    dxp_hdr_len = struct.unpack_from("<I", dxp_bytes, 12)[0] + 16
    dxp_strs = sorted({m.decode("ascii") for m in re.findall(rb"[A-Za-z0-9_.\-*]{3,}", dxp_bytes[16:dxp_hdr_len])})
    print("DxP2 textures:", dxp_strs)
    for tname in ("mod_ariete_c2_c", "mod_ariete_c2_n", "mod_ariete_c2_dark_c", "mod_ariete_c2_optic_c"):
        assert any(tname in s for s in dxp_strs), f"Missing texture {tname} in DxP2"

    print("GRP2 header resources OK:", sorted(expected_res))
    print("BINARY READBACK VERIFICATION PASSED!")


def main() -> None:
    prepare_dabuild()
    run_dabuild()

    output_dir = BUILD_DIR / "output"
    grp_candidates = list(output_dir.rglob(f"*{RES_NAME}.grp"))
    dxp_candidates = list(output_dir.rglob(f"*{TEX_PACK}.dxp.bin"))
    if not grp_candidates or not dxp_candidates:
        raise SystemExit(f"Compiled outputs missing under {output_dir}: grp={grp_candidates}, dxp={dxp_candidates}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    grp_dst = OUT_DIR / f"{RES_NAME}.grp"
    dxp_dst = OUT_DIR / f"{TEX_PACK}.dxp.bin"
    shutil.copy2(grp_candidates[0], grp_dst)
    shutil.copy2(dxp_candidates[0], dxp_dst)

    g_cache = OUT_DIR / f"{RES_NAME}.grpcache.bin"
    d_cache = OUT_DIR / f"{TEX_PACK}.dxp.bincache.bin"
    g_sz = derive_cache(grp_dst, g_cache)
    d_sz = derive_cache(dxp_dst, d_cache)

    verify_binary_readback(grp_dst, dxp_dst)

    for f in (grp_dst, g_cache, dxp_dst, d_cache):
        sha = hashlib.sha256(f.read_bytes()).hexdigest()
        print(f"ASSET_OK {f.name} size={f.stat().st_size} sha256={sha}")
    print(f"CACHES_DERIVED grpcache={g_sz} dxpcache={d_sz}")


if __name__ == "__main__":
    main()
