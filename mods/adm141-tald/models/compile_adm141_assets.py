"""Compile ADM-141A / ADM-141C DAGs + TGA via CDK daBuild v1.38 into GRP2 + DxP2 + caches."""

import hashlib
from pathlib import Path
import re
import shutil
import struct
import subprocess

WOP_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
STAGE = Path(r"D:\WarThunderOffline\work\adm141-tald-mod\models")
APP = WOP_ROOT / "work/su47-original/tooling/cdk/app"
DABUILD = APP / "dagor_cdk/windows-x86_64/daBuild-dev.exe"

SRC_EXPORT = STAGE / "export"
SRC_TEX = STAGE / "tex"
ASSETS = STAGE / "dabuild-assets"
BUILD_DIR = STAGE / "dabuild-out"
OUT_DIR = STAGE / "out"

RES_NAME = "adm141_tald"
EXPECTED_VARIANTS = (
    "adm141a_folded",
    "adm141a_deployed",
    "adm141c_folded",
    "adm141c_deployed",
)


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


def read_header_strings(pack_path: Path, expected_magic: bytes):
    data = pack_path.read_bytes()
    magic = data[:4]
    if magic != expected_magic:
        raise SystemExit(f"Unexpected magic {magic!r} in {pack_path} (expected {expected_magic!r})")
    offset = 12 if magic == b"DxP2" else 8
    hdr_len = struct.unpack_from("<I", data, offset)[0] + 16
    hdr = data[:hdr_len]
    strings = sorted({m.decode("ascii") for m in re.findall(rb"[A-Za-z0-9_.\-*]{3,}", hdr[16:])})
    return hdr_len, strings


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


def main():
    prepare_dabuild()
    run_dabuild()

    output_dir = BUILD_DIR / "output"
    grp_candidates = list(output_dir.rglob(f"*{RES_NAME}.grp"))
    dxp_candidates = list(output_dir.rglob(f"*{RES_NAME}.dxp.bin"))
    if not grp_candidates or not dxp_candidates:
        raise SystemExit(f"Compiled outputs missing under {output_dir}: grp={grp_candidates}, dxp={dxp_candidates}")

    grp_src = grp_candidates[0]
    dxp_src = dxp_candidates[0]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    grp_dst = OUT_DIR / f"{RES_NAME}.grp"
    dxp_dst = OUT_DIR / f"{RES_NAME}.dxp.bin"
    shutil.copy2(grp_src, grp_dst)
    shutil.copy2(dxp_src, dxp_dst)

    g_cache = OUT_DIR / f"{RES_NAME}.grpcache.bin"
    d_cache = OUT_DIR / f"{RES_NAME}.dxp.bincache.bin"
    g_cache_sz = derive_cache(grp_dst, g_cache)
    d_cache_sz = derive_cache(dxp_dst, d_cache)

    _, grp_strings = read_header_strings(grp_dst, b"GRP2")
    _, dxp_strings = read_header_strings(dxp_dst, b"DxP2")
    print("GRP2 strings:", grp_strings)
    print("DxP2 strings:", dxp_strings)

    for variant in EXPECTED_VARIANTS:
        for res_name in (variant, f"{variant}_skeleton", f"{variant}_collision"):
            assert any(res_name in s for s in grp_strings), f"Missing {res_name} in GRP2 header!"
    assert any("adm141_tald_c" in s for s in dxp_strings), "Missing adm141_tald_c in DxP2 header!"
    assert any("adm141_tald_n" in s for s in dxp_strings), "Missing adm141_tald_n in DxP2 header!"

    for f in (grp_dst, g_cache, dxp_dst, d_cache):
        sha = hashlib.sha256(f.read_bytes()).hexdigest()
        print(f"ASSET_OK {f.name} size={f.stat().st_size} sha256={sha}")
    print(f"CACHES_DERIVED grpcache={g_cache_sz} dxpcache={d_cache_sz}")


if __name__ == "__main__":
    main()
