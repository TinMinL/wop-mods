"""Stage B v3.0: Compile Animated Su-47 (exterior + 1st-person cockpit + 4K PBR) via CDK daBuild and pack WOP v1.6 ZIP."""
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
STAGE = WORK / "stage-b-v3-su47"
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
VERSION = "0.3.0"


EXTERIOR_ANIMTREE = """export:b=yes
root:t="fifo3"

initAnimState{
  fifo3{
    fifo3:t="default"
  }
  defMorphTime:r=0.15
  defNodeName:t="*"
}

stateDesc{
  defMorphTime:r=0.15
  defNodeName:t="*"
  chan{
    name:t="root"
    fifo3:t="fifo3"
    nodeMask:t=""
    cond_target:i=1
  }
  state{
    name:t="regular"
    root{
      name:t="__regular"
    }
  }
}

AnimBlendCtrl{
  fifo3{
    name:t="fifo3"
    varname:t="fifo"
  }
  paramsCtrl{
    name:t="#rot_wheels"
    changeParam{
      param:t="p_wheel_rotate_1"
      changeRate:r=0
      mod:r=360
      variableChangeRate:b=yes
    }
    changeParam{
      param:t="p_wheel_rotate_2"
      changeRate:r=0
      mod:r=360
      variableChangeRate:b=yes
    }
    changeParam{
      param:t="p_wheel_rotate_3"
      changeRate:r=0
      mod:r=360
      variableChangeRate:b=yes
    }
  }
  rotateNode{
    name:t="~~rotate_wheel_c"
    targetNode:t="wheel_c"
    param:t="p_wheel_rotate_1"
    relativeRot:b=yes
    dirAxis:p3=0, 1, 0
    kMul:r=180
  }
  rotateNode{
    name:t="~~rotate_wheel_l"
    targetNode:t="wheel_l"
    param:t="p_wheel_rotate_2"
    relativeRot:b=yes
    dirAxis:p3=0, 1, 0
    kMul:r=180
  }
  rotateNode{
    name:t="~~rotate_wheel_r"
    targetNode:t="wheel_r"
    param:t="p_wheel_rotate_3"
    relativeRot:b=yes
    dirAxis:p3=0, 1, 0
    kMul:r=180
  }
  rotateNode{
    name:t="~~aileron_l"
    targetNode:t="aileron_l"
    param:t="p_ailerons_l"
    relativeRot:b=yes
    dirAxis:p3=0, 1, 0
    kMul:r=25
  }
  rotateNode{
    name:t="~~aileron_r"
    targetNode:t="aileron_r"
    param:t="p_ailerons_r"
    relativeRot:b=yes
    dirAxis:p3=0, 1, 0
    kMul:r=25
  }
  rotateNode{
    name:t="~~elevator"
    targetNode:t="elevator0"
    targetNode:t="elevator1"
    targetNode:t="elevon1_l"
    targetNode:t="elevon1_r"
    param:t="p_elevator"
    relativeRot:b=yes
    dirAxis:p3=0, 1, 0
    kMul:r=22
  }
  rotateNode{
    name:t="~~rudder"
    targetNode:t="rudder0"
    targetNode:t="rudder1"
    param:t="p_rudder"
    relativeRot:b=yes
    dirAxis:p3=0, 1, 0
    kMul:r=26
  }
  rotateNode{
    name:t="~~flaps"
    targetNode:t="flap_l"
    targetNode:t="flap_r"
    param:t="p_flaps"
    relativeRot:b=yes
    dirAxis:p3=0, 1, 0
    kMul:r=32
  }
  hub{
    name:t="__regular"
    const:b=yes
    child{ name:t="#rot_wheels" }
    child{ name:t="~~rotate_wheel_c" }
    child{ name:t="~~rotate_wheel_l" }
    child{ name:t="~~rotate_wheel_r" }
    child{ name:t="~~aileron_l" }
    child{ name:t="~~aileron_r" }
    child{ name:t="~~elevator" }
    child{ name:t="~~rudder" }
    child{ name:t="~~flaps" }
  }
}
"""

COCKPIT_ANIMTREE = """export:b=yes
root:t="fifo3"

initAnimState{
  fifo3{
    fifo3:t="default"
  }
  defMorphTime:r=0.15
  defNodeName:t="*"
}

stateDesc{
  defMorphTime:r=0.15
  defNodeName:t="*"
  chan{
    name:t="root"
    fifo3:t="fifo3"
    nodeMask:t=""
    cond_target:i=1
  }
  state{
    name:t="regular"
    root{
      name:t="__regular"
    }
  }
}

AnimBlendCtrl{
  fifo3{
    name:t="fifo3"
    varname:t="fifo"
  }
  paramsCtrl{
    name:t="#cp_idle"
    changeParam{
      param:t="cpIdle"
      changeRate:r=0
      mod:r=360
      variableChangeRate:b=no
    }
  }
  hub{
    name:t="__regular"
    const:b=yes
    child{ name:t="#cp_idle" }
  }
}
"""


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

    (ASSETS / f"{RES_NAME}_animtree.animTree.blk").write_text(EXTERIOR_ANIMTREE, encoding="utf-8", newline="\n")
    (ASSETS / f"{RES_NAME}_cockpit_animtree.animTree.blk").write_text(COCKPIT_ANIMTREE, encoding="utf-8", newline="\n")

    (ASSETS / f"{RES_NAME}_char.animChar.blk").write_text(
        f"""export:b=yes
export_PC:b=yes
no_anim_dist:r=1500
no_render_dist:r=5000
bsphere_rad:r=16
center:t="fuse"
autoRad:b=yes
useCharDep:b=no
rootNode:t="fuse"
root_py_ofs:r=0
root_px_scale:r=1
root_py_scale:r=1
root_pz_scale:r=1
root_s_scale:r=1
dynModel:t="{RES_NAME}"
skeleton:t="{RES_NAME}_skeleton"
animTree:t="{RES_NAME}_animtree"
ref_states {{ state:t="regular" }}
""",
        encoding="utf-8",
        newline="\n",
    )

    (ASSETS / f"{RES_NAME}_cockpit_char.animChar.blk").write_text(
        f"""export:b=yes
export_PC:b=yes
no_anim_dist:r=500
no_render_dist:r=500
bsphere_rad:r=12
center:t="fuse"
autoRad:b=yes
useCharDep:b=no
rootNode:t="fuse"
root_py_ofs:r=0
root_px_scale:r=1
root_py_scale:r=1
root_pz_scale:r=1
root_s_scale:r=1
dynModel:t="{RES_NAME}_cockpit"
skeleton:t="{RES_NAME}_cockpit_skeleton"
animTree:t="{RES_NAME}_cockpit_animtree"
ref_states {{ state:t="regular" }}
""",
        encoding="utf-8",
        newline="\n",
    )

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
  find:t="^(.*_cockpit)\\.lod00\\.dag$"
  className:t="dynModel"
  contents {{
    lod {{ range:r=3500; }}
    ref_skeleton:t="$1_skeleton"
    all_animated:b=yes
  }}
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
  types {{ type:t="tex"; type:t="dynModel"; type:t="skeleton"; type:t="collision"; type:t="animTree"; type:t="animChar"; }}
  base:t="{ASSETS.as_posix()}"
  build {{
    writeGameResPackVer:i=2
    writeDdsxTexPackVer:i=2
    preferZSTD:b=yes
    dynModel {{ enableMeshNodeCollapse:b=no; setBonePerVertex:i=4; useDirectBones:b=yes; }}
  }}
  export {{
    package:t="pkg_local"
    types {{ type:t="tex"; type:t="dynModel"; type:t="skeleton"; type:t="collision"; type:t="animTree"; type:t="animChar"; }}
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

    # Patch stock su_27sm unit BLK:
    # 1. model:t="su47_orig"
    # 2. gearSinkRangeLR:r=0.04 & gearSinkRangeC:r=0.04 (fixes rear tire sinking into runway!)
    # 3. pelvisTargetNode:t="pilot1" & headPos:p3=6.10, 1.18, 0.0 & mirror:b=no & aligned HUD/device coords
    text = STOCK_UNIT.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    exact_replacements = {
        'model:t="su_27sm"': ('model', f'model:t="{RES_NAME}"'),
        'gearSinkRangeLR:r=0.38': ('gearSinkRangeLR', 'gearSinkRangeLR:r=0.04'),
        'gearSinkRangeC:r=0.22': ('gearSinkRangeC', 'gearSinkRangeC:r=0.04'),
        'pelvisTargetNode:t="Bip01 Pelvis01"': ('pelvisTargetNode', 'pelvisTargetNode:t="pilot1"'),
        'headPos:p3=7.8, 1.08, -0.012': ('headPos', 'headPos:p3=6.10, 1.18, 0.0'),
        'headPosOnShooting:p3=7.9, 1.08, -0.012': ('headPosOnShooting', 'headPosOnShooting:p3=6.20, 1.18, 0.0'),
        'mirror:b=yes': ('mirror', 'mirror:b=no'),
        'pos:p3=8.8, 1.08, -0.012': ('ilsPos', 'pos:p3=7.10, 1.18, 0.0'),
        'pos:p3=8.431, 0.55, -0.01': ('fullDevicesPos', 'pos:p3=6.54, 0.82, 0.0'),
        'lightPos:p3=8.398, 0.645, 0.0': ('lightPos', 'lightPos:p3=6.55, 0.90, 0.0'),
    }
    patch_hits = {k: 0 for k, _ in exact_replacements.values()}
    for idx, line in enumerate(lines):
        stripped = line.strip()
        indent = line[: len(line) - len(line.lstrip())]
        if stripped in exact_replacements:
            tag, new_stmt = exact_replacements[stripped]
            lines[idx] = f"{indent}{new_stmt}\n"
            patch_hits[tag] += 1
    missing_patches = [k for k, cnt in patch_hits.items() if cnt == 0]
    if missing_patches:
        raise SystemExit(f"Expected stock su_27sm lines not found: {missing_patches}")
    print("UNIT_BLK_PATCH_HITS:", patch_hits)
    unit_blk = MOD_BUILD / "native" / f"{RES_NAME}.blk"
    unit_blk.write_text("".join(lines), encoding="utf-8", newline="\n")

    dst_grp = MOD_BUILD / "assets" / f"{RES_NAME}.grp"
    dst_dxp = MOD_BUILD / "assets" / f"{RES_NAME}.dxp.bin"
    shutil.copy2(grp_path, dst_grp)
    shutil.copy2(dxp_path, dst_dxp)
    derive_cache(dst_grp, MOD_BUILD / "assets" / f"{RES_NAME}.grpcache.bin")
    derive_cache(dst_dxp, MOD_BUILD / "assets" / f"{RES_NAME}.dxp.bincache.bin")

    manifest = {
        "specVersion": 1,
        "apiVersion": 1,
        "id": MOD_ID,
        "name": "Su-47 Berkut（原创 S-37 修长精模 v0.3）",
        "version": VERSION,
        "description": "原创 S-37 / Su-47 v0.3：修长鹅颈鼻锥与拉开鸭翼/前掠翼间距 + 17度低矮外倾双垂尾 + 原创第一人称座舱 + 闭壳玻璃/ikPilot座椅点位/HUD + animChar/animTree 舵面与机轮动画 + 校准起落架下沉量。",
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
            "displayName": "Su-47 Berkut (原创精模 v0.3)",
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
    print("STAGE_B_V3_PACKAGE_SUMMARY:", json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
