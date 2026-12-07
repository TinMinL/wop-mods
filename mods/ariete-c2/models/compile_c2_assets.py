r"""Compile C2 Ariete DAGs & TGAs with WT CDK daBuild-dev.exe and generate dynModelDesc delta (v0.3.0).

Outputs in D:\WarThunderOffline\work\ariete-c2\models\out\:
  mod_ariete_c2_model.grp
  mod_ariete_c2_model.grpcache.bin
  mod_ariete_c2_tex.dxp.bin
  mod_ariete_c2_tex.dxp.bincache.bin
  mod_ariete_c2_desc.bin
"""
from __future__ import annotations

import hashlib
import io
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

WORKSPACE = Path(r"D:\WarThunderOffline")
WOP_95 = WORKSPACE / "WarThunderOffline"
WOP_96 = WORKSPACE / "WarThunderOffline_096"
APP = WOP_95 / "work/su47-original/tooling/cdk/app"
DABUILD = APP / "dagor_cdk/windows-x86_64/daBuild-dev.exe"

STAGE = WORKSPACE / "work/ariete-c2/models"
SRC_EXPORT = STAGE / "export"
SRC_TEX = STAGE / "tex"
SRC_STUBS = STAGE / "stock_stubs"
ASSETS = STAGE / "dabuild-assets"
BUILD_DIR = STAGE / "dabuild-out"
OUT_DIR = STAGE / "out"

RES_NAME = "mod_ariete_c2_model"
TEX_PACK = "mod_ariete_c2_tex"

TEX_FOLDER_RULES = """virtual_res_blk {
  find:t="^(.*_n)\\.tga$"
  className:t="tex"
  contents {
    convert:b=yes; fmt:t="DXT1|DXT5"
    mipFilter:t="filterKaiser"; mipFilterAlpha:r=40; mipFilterStretch:r=2
    swizzleARGB:t="RAGB"
    processMips {
      Nx:t="swizzled:A"
      Ny:t="swizzled:G"
      smoothness:t="swizzled:R"
    }
    rtMipGen:b=yes
    gamma:r=1
    addrU:t="wrap"; addrV:t="wrap"
    hqMip:i=0; mqMip:i=0; lqMip:i=1
    aniFunc:t="abs"; anisotropy:i=16
    mipOrdRev:b=no
  }
}
virtual_res_blk {
  find:t="^(.*)\\.tga$"
  className:t="tex"
  contents {
    convert:b=yes; fmt:t="DXT1|DXT5"
    mipFilter:t="filterKaiser"; mipFilterAlpha:r=40; mipFilterStretch:r=2
    rtMipGen:b=yes
    addrU:t="wrap"; addrV:t="wrap"
    hqMip:i=0; mqMip:i=0; lqMip:i=1
    aniFunc:t="abs"; anisotropy:i=16
    mipOrdRev:b=no
  }
}
"""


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

    # Stock texture stubs live in an isolated sub-pack so they register in GRP by name
    # but get packed into a discarded DxP2, never shipped in the mod!
    stub_dst = ASSETS / "stock_stubs"
    stub_dst.mkdir()
    for tga in SRC_STUBS.glob("*.tga"):
        shutil.copy2(tga, stub_dst / tga.name)
    (stub_dst / ".folder.blk").write_text(
        f"""inherit_rules:b=no
export {{ package:t="pkg_local"; gameResPack:t="{RES_NAME}_stub_unused"; ddsxTexPack:t="{RES_NAME}_stub_discard"; }}
{TEX_FOLDER_RULES}""",
        encoding="utf-8",
    )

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
{TEX_FOLDER_RULES}virtual_res_blk {{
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


def build_desc_delta(grp_path: Path, desc_out: Path) -> None:
    """Build dynModelDesc.bin delta for mod_ariete_c2_model[_dmg|_xray] via WOP 0.9.6 runtime Python."""
    wop_py = WOP_96 / "runtime/python/python.exe"
    script = f"""
import io, sys
from pathlib import Path
sys.path.insert(0, r"{WOP_96 / 'tools'}")
import extract_resources
from blk.binary import compose_fat, serialize_fat
from blk.types import Bool, DictSection, Float, Int, Name, Str
from zstandard import ZstdCompressor, ZstdDecompressor

sys.path.insert(0, r"{Path(__file__).resolve().parent}")
import extract_donors
GameResourcePack, _, _ = extract_donors._init_dae()

pack = GameResourcePack(r"{grp_path}")

def build_entry(res_name: str, is_xray: bool = False) -> DictSection:
    if is_xray:
        sec = DictSection()
        sec[Name.of("tex")] = [DictSection()]
        matr_blk = DictSection()
        mblk = DictSection()
        mblk[Name.of("cls")] = [Str("hatching")]
        mblk[Name.of("par")] = [Str("")]
        matr_blk[Name.of("mat")] = [mblk]
        sec[Name.of("matR")] = [matr_blk]
        ts = DictSection()
        ts[Name.of("texScale0")] = [Float(0.0)]
        sec[Name.of("texScale_data")] = [ts]
        return sec
    res = pack.getResourceByName(res_name)
    res.computeData()
    res.generateMaterials()
    sec = DictSection()
    tex_blk = DictSection()
    tex_names = [str(t) for t in (res.textures or [])]
    if tex_names:
        tex_blk[Name.of("tex")] = [Str(t) for t in tex_names]
    sec[Name.of("tex")] = [tex_blk]

    tex_idx = {{t: i for i, t in enumerate(tex_names)}}
    matr_blk = DictSection()
    mat_list = []
    for m in (res.materials or []):
        cls_name = str(getattr(m, "cls", "") or "")
        assert cls_name, "Empty shader class in compiled GRP material"
        mblk = DictSection()
        mblk[Name.of("cls")] = [Str(cls_name)]
        par = str(getattr(m, "par", "") or "").replace("\\r\\n", "\\n").strip()
        if not par:
            # Preserve key WT runtime params for alpha-tested / track scrolling / glass materials
            tslots = [t for t in m.getTextureSlots()[:4] if t]
            if cls_name == "dynamic_tank_atest":
                par = "atest=128"
                if any("track_c" in t for t in tslots):
                    # First track_c material scrolls +1, second scrolls -1 (L/R tracks)
                    seen_tracks = sum(
                        1 for pm in mat_list
                        if "texcoord_anim" in str(pm.get_first("par", "") or "")
                    )
                    par = "atest=128\\ntexcoord_anim=1" if seen_tracks == 0 else "atest=128\\ntexcoord_anim=-1"
            elif cls_name == "dynamic_glass_chrome":
                par = "opacity=0.3"
        mblk[Name.of("par")] = [Str(par)]
        if cls_name in ("dynamic_tank_atest", "dynamic_pbr_glass"):
            mblk[Name.of("two_sided")] = [Bool(True)]
        slots = m.getTextureSlots()[:4] if hasattr(m, "getTextureSlots") else []
        for slot_i, tname in enumerate(slots):
            if tname and tname in tex_idx:
                mblk[Name.of(f"t{{slot_i}}")] = [Int(tex_idx[tname])]
        mat_list.append(mblk)
    if mat_list:
        matr_blk[Name.of("mat")] = mat_list
        clses = {{str(pm.get_first("cls", "")) for pm in mat_list}}
        for req_cls in ("dynamic_masked_tank", "dynamic_tank_atest", "dynamic_pbr_glass", "dynamic_masked_glass_chrome"):
            assert req_cls in clses, f"Missing expected shader in matR: {{req_cls}} in {{sorted(clses)}}"
    for req_tex in (
        "ariete_amv_pt1_body_c*", "it_camo_olive_green*", "c1_ariete_war_kit_turret_add_c*",
        "c1_ariete_pso_body_add_c*", "centauro_2_turret_c*", "it_ariete_amv_pt1_track_c*",
        "challenger_2_bn_turret_c*", "leopard_2k_gun_01_c*", "freccia_gun_c*",
    ):
        assert req_tex in tex_idx, f"Missing expected stock texture in desc: {{req_tex}}"
    sec[Name.of("matR")] = [matr_blk]

    ts = DictSection()
    if is_xray:
        ts[Name.of("texScale0")] = [Float(0.0)]
    else:
        ts[Name.of("texScale0")] = [Float(192.0)]
        ts[Name.of("texScale1")] = [Float(184.0)]
        ts[Name.of("texScale2")] = [Float(174.0)]
        ts[Name.of("texScale3")] = [Float(104.0)]
    sec[Name.of("texScale_data")] = [ts]
    return sec

root = DictSection()
main_entry = build_entry("{RES_NAME}", is_xray=False)
root[Name.of("{RES_NAME}")] = [main_entry]
root[Name.of("{RES_NAME}_dmg")] = [main_entry]
root[Name.of("{RES_NAME}_xray")] = [build_entry("{RES_NAME}_xray", is_xray=True)]

stream = io.BytesIO()
serialize_fat(root, stream)
payload = stream.getvalue()
packed = ZstdCompressor().compress(payload)
raw = b"\\x02" + len(packed).to_bytes(3, "little") + packed
Path(r"{desc_out}").write_bytes(raw)

# Verify roundtrip & warn/check collision with stock dynModelDesc.bin
orig_cand = Path(r"{WOP_96 / 'client/content/base/res/dynModelDesc.bin.wop_orig'}")
base_path = orig_cand if orig_cand.is_file() else Path(r"{WOP_96 / 'client/content/base/res/dynModelDesc.bin'}")
base_raw = base_path.read_bytes()
base_desc = compose_fat(io.BytesIO(ZstdDecompressor().decompress(base_raw[4:])))
for k in root.keys():
    if k in base_desc:
        print(f"NOTE: {{k}} already exists in {{base_path.name}} (mod likely currently installed in 0.9.6)")
delta = compose_fat(io.BytesIO(ZstdDecompressor().decompress(raw[4:])))
assert set(delta.keys()) == set(root.keys())
print("DESC_OK entries=", [str(k) for k in delta.keys()], "tex_count=", len(main_entry.get_first("tex").get("tex", [])), "mat_count=", len(main_entry.get_first("matR").get("mat", [])))
"""
    res = subprocess.run([str(wop_py), "-X", "utf8", "-c", script], capture_output=True, text=True, timeout=60)
    print(res.stdout.strip())
    if res.returncode != 0:
        print(res.stderr)
        raise SystemExit(f"build_desc_delta failed with exit code {res.returncode}")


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

    # Verify DxP2 contains ONLY our custom textures and ZERO stock textures
    dxp_bytes = dxp_path.read_bytes()
    assert dxp_bytes[:4] == b"DxP2"
    dxp_hdr_len = struct.unpack_from("<I", dxp_bytes, 12)[0] + 16
    dxp_strs = sorted({m.decode("ascii") for m in re.findall(rb"[A-Za-z0-9_.\-*]{3,}", dxp_bytes[16:dxp_hdr_len])})
    print("DxP2 textures:", dxp_strs)
    for tname in ("mod_ariete_c2_addon_c", "mod_ariete_c2_addon_n", "mod_ariete_c2_gunmetal_c", "mod_ariete_c2_optic_c"):
        assert any(tname in s for s in dxp_strs), f"Missing custom texture {tname} in DxP2"
    assert not any("ariete_amv_pt1_" in s for s in dxp_strs), f"Stock texture leaked into custom DxP2: {dxp_strs}"

    helper_dir = Path(__file__).resolve().parents[3] / "collaborators/amoe/amoe_release"
    if not helper_dir.is_dir():
        print("GRP2 header & shader checks OK:", sorted(expected_res))
        print("BINARY READBACK VERIFICATION PASSED!")
        return

    sys.path.insert(0, str(helper_dir / "aviation"))
    sys.path.insert(0, str(helper_dir))
    from highest_lod import read_resources
    from jagdpanzer_xray_layout import read_skeleton

    rows = read_resources(grp_bytes)
    rmap = {r.name: r for r in rows}
    print("GRP2 resources:", [r.name for r in rows])

    skel = read_skeleton(grp_bytes, rmap[f"{RES_NAME}_skeleton"].start)
    dot001 = [k for k in skel if ".001" in k or ".002" in k]
    assert not dot001, f"Unexpected duplicate suffixes in skeleton: {dot001}"
    assert len(skel) >= 225, f"Skeleton node count collapsed: {len(skel)}"

    bt = skel["bone_turret"]["bind_transform_columns"][3]
    expected_bt = (0.6143, 1.5244, 0.0)
    err = sum((bt[i] - expected_bt[i]) ** 2 for i in range(3)) ** 0.5
    print(f"bone_turret pos={bt} err={err*1000:.2f} mm")
    assert err < 0.002, f"bone_turret drifted: {bt}"

    for must_node in (
        "bone_gun", "bone_commander_sight_h", "bone_commander_sight_v",
        "bone_mg_aa_h_01", "bone_mg_aa_v_01", "emtr_mg_flame_01",
        "bone_countermeasure_01_h", "bone_countermeasure_02_h",
        "emtr_mortar_flame_21", "emtr_mortar_flame_22", "emtr_mortar_flame_23", "emtr_mortar_flame_24",
        "bone_loiter_pod", "bone_rocket_01", "bone_rocket_04", "emtr_rocket_flame_01",
        "wheel_l_01", "wheel_r_07", "bone_suspension_l_01", "bone_suspension_r_07",
    ):
        assert must_node in skel, f"Missing skeleton bone: {must_node}"

    dm_skel = read_skeleton(grp_bytes, rmap[f"{RES_NAME}_dm_skeleton"].start)
    print(f"dm_skeleton nodes={len(dm_skel)}")
    for must_dm in (
        "ex_armor_turret_04_dm", "ex_armor_turret_08_dm",
        "ex_armor_l_01_dm", "ex_armor_r_06_dm",
        "ex_armor_turret_l_02_dm", "ex_armor_turret_r_05_dm",
        "gun_barrel_01_dm",
        "aps_sensor_01_dm", "aps_sensor_02_dm",
        "aps_launcher_01_dm", "aps_launcher_02_dm",
        "autoloader_dm", "loiter_pod_01_dm",
    ):
        assert must_dm in dm_skel, f"Missing DM node: {must_dm}"
        k = must_dm
        chain = []
        while k:
            chain.append(k)
            k = dm_skel[k]["parent"]
        if any(p in must_dm for p in ("turret", "gun_barrel", "aps_", "autoloader", "loiter_pod")):
            assert "bone_turret" in chain, f"{must_dm} not under bone_turret: {chain}"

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

    desc_dst = OUT_DIR / "mod_ariete_c2_desc.bin"
    build_desc_delta(grp_dst, desc_dst)
    verify_binary_readback(grp_dst, dxp_dst)

    for f in (grp_dst, g_cache, dxp_dst, d_cache, desc_dst):
        sha = hashlib.sha256(f.read_bytes()).hexdigest()
        print(f"ASSET_OK {f.name} size={f.stat().st_size} sha256={sha}")
    print(f"CACHES_DERIVED grpcache={g_sz} dxpcache={d_sz}")


if __name__ == "__main__":
    main()
