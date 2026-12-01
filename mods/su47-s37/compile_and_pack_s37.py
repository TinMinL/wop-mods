"""Step 5 (v1.0.8): Compile 6 Soviet S-37 textures into DxP2, audit, package dual-vehicle su47_s37-1.0.8.zip & validate."""
import hashlib
import json
import shutil
import struct
import subprocess
import zipfile
from pathlib import Path

WOP_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
WORK_DIR = WOP_ROOT / "work/su47-soviet"
ACE_ASSETS = WOP_ROOT / "work/mod-manager/library/su47_ace/1.2.0/assets"
APP = WOP_ROOT / "work/su47-original/tooling/cdk/app"
DABUILD = APP / "dagor_cdk/windows-x86_64/daBuild-dev.exe"
WOPMOD = Path(r"D:\WarThunderOffline\wop模组制作通用接口兼管理器-v1.6\wopmod.py")
RUNTIME_PY = WOP_ROOT / "runtime/python/python.exe"

TEX_SRC = WORK_DIR / "tex"
ASSETS = WORK_DIR / "dabuild-assets"
BUILD_DIR = WORK_DIR / "dabuild-out"
MOD_BUILD = WORK_DIR / "mod-pkg"
NATIVE_DIR = WORK_DIR / "native"

MOD_ID = "su47_s37"
VEHICLE_ID = "mod_su47_s37_berkut"
VERSION = "1.0.8"

EXPECTED_TEX = {
    "su_47_gault_a*": ("DXT1", 4096, 4096),
    "su_47_n*": ("DXT5", 4096, 4096),
    "su_47_cockpit_body_a*": ("DXT1", 4096, 4096),
    "su_47_cockpit_body_n*": ("DXT5", 4096, 4096),
    "su_47_cockpit_compass_a*": ("DXT1", 512, 256),
    "su_47_cockpit_sight_a*": ("DXT5", 512, 512),
}


def setup_dabuild():
    for d in (ASSETS, BUILD_DIR):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
    (BUILD_DIR / "output/res").mkdir(parents=True)

    for stem in EXPECTED_TEX:
        fname = f"{stem.rstrip('*')}.tga"
        src = TEX_SRC / fname
        if not src.exists():
            raise SystemExit(f"Missing repainted TGA: {src}")
        shutil.copy2(src, ASSETS / fname)

    (ASSETS / ".folder.blk").write_text(
        """inherit_rules:b=no
export { package:t="pkg_local"; ddsxTexPack:t="su_47_soviet"; }
virtual_res_blk {
  find:t="^(.*_n)\\.tga$"
  className:t="tex"
  contents {
    convert:b=yes; fmt:t="DXT5"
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
  find:t="^(.*_sight_a)\\.tga$"
  className:t="tex"
  contents {
    convert:b=yes; fmt:t="DXT5"
    mipFilter:t="filterKaiser"; mipFilterAlpha:r=40; mipFilterStretch:r=2
    rtMipGen:b=yes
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
    convert:b=yes; fmt:t="DXT1"
    mipFilter:t="filterKaiser"; mipFilterAlpha:r=40; mipFilterStretch:r=2
    rtMipGen:b=yes
    addrU:t="wrap"; addrV:t="wrap"
    hqMip:i=0; mqMip:i=0; lqMip:i=1
    aniFunc:t="abs"; anisotropy:i=16
    mipOrdRev:b=no
  }
}
""",
        encoding="utf-8",
        newline="\n",
    )

    (BUILD_DIR / "application.blk").write_text(
        f"""shaders:t="{(APP / 'tools').as_posix()}"
assets {{
  types {{ type:t="tex"; }}
  base:t="{ASSETS.as_posix()}"
  build {{
    writeGameResPackVer:i=2
    writeDdsxTexPackVer:i=2
    preferZSTD:b=yes
  }}
  export {{
    package:t="pkg_local"
    types {{ type:t="tex"; }}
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
        newline="\n",
    )


def run_dabuild():
    cmd = [str(DABUILD), "-target:PC", "-nopbar", "-rebuild", str(BUILD_DIR / "application.blk")]
    res = subprocess.run(cmd, cwd=APP, capture_output=True, timeout=300)
    log_bytes = res.stdout + res.stderr
    (WORK_DIR / "dabuild.log").write_bytes(log_bytes)
    text = log_bytes.decode("utf-8", errors="replace")
    print("=== daBuild tail ===")
    print(text[-2000:])
    if res.returncode != 0 or "0 failed" not in text:
        raise SystemExit(f"daBuild failed (code={res.returncode})")


def binary_audit_dxp2(dxp_path: Path):
    data = dxp_path.read_bytes()
    magic, ver, tex_cnt, hdr_sz = struct.unpack_from("<4sIII", data, 0)
    if magic != b"DxP2" or tex_cnt != 6:
        raise SystemExit(f"DxP2 audit failed: magic={magic!r}, tex_cnt={tex_cnt}")

    ddsx_hdr_ofs = 16 + struct.unpack_from("<I", data, 32)[0]
    pos = 0x48
    names = []
    while len(names) < tex_cnt:
        end = data.index(b"\x00", pos)
        names.append(data[pos:end].decode("ascii"))
        pos = end + 1

    seen = {}
    for idx, full_name in enumerate(names):
        base = full_name.split("?", 1)[0]
        dd_magic, d3dfmt, flags, w, h, levels, _hq, _d, _bpp, _lq, mem_sz, packed_sz = struct.unpack_from(
            "<4s4sIHHBBHHHII", data, ddsx_hdr_ofs + idx * 32
        )
        assert dd_magic == b"DDSx"
        fmt = d3dfmt.decode("ascii")
        seen[base] = (fmt, w, h, levels, packed_sz)
        print(f"  AUDIT_TEX[{idx}]: {base:26s} fmt={fmt} {w}x{h} lv={levels} packed={packed_sz} B ({full_name})")

    if set(seen) != set(EXPECTED_TEX):
        raise SystemExit(f"DxP2 texture mismatch! got={set(seen)}, expected={set(EXPECTED_TEX)}")
    for k, (exp_fmt, exp_w, exp_h) in EXPECTED_TEX.items():
        got_fmt, got_w, got_h, _, _ = seen[k]
        if (got_fmt, got_w, got_h) != (exp_fmt, exp_w, exp_h):
            raise SystemExit(f"DxP2 spec mismatch for {k}: got {(got_fmt, got_w, got_h)}, expected {(exp_fmt, exp_w, exp_h)}")
    print(f"AUDIT_DXP2_PASSED: {dxp_path.name} ({len(data):,} B, 6/6 textures exact, 0 gault_2..8 bloat)")


def derive_dxp_cache(pack: Path, out: Path) -> int:
    head = pack.read_bytes()[:16]
    assert head[:4] == b"DxP2"
    size = struct.unpack_from("<I", head, 12)[0] + 16
    out.write_bytes(pack.read_bytes()[:size])
    return size


def package_mod(dxp_path: Path) -> Path:
    if MOD_BUILD.exists():
        shutil.rmtree(MOD_BUILD)
    (MOD_BUILD / "assets").mkdir(parents=True)
    (MOD_BUILD / "native").mkdir(parents=True)

    # 1. Reuse ONLY shell GRP + logic GRP (+ their caches) from su47_ace
    for fname in ("su_47.grp", "su_47.grpcache.bin", "su_47_logic.grp", "su_47_logic.grpcache.bin"):
        src = ACE_ASSETS / fname
        if not src.exists():
            raise SystemExit(f"Missing shell file: {src}")
        shutil.copy2(src, MOD_BUILD / "assets" / fname)

    # 2. Install our brand-new 6-texture Soviet DxP2 + derived cache
    dst_dxp = MOD_BUILD / "assets" / "su_47_soviet.dxp.bin"
    shutil.copy2(dxp_path, dst_dxp)
    derive_dxp_cache(dst_dxp, MOD_BUILD / "assets" / "su_47_soviet.dxp.bincache.bin")

    # 3. Install ground-truth Soviet unit BLK + Gold Premium Ace 10x BLK, FMs, 360 radar, wide flares & 9 custom missiles
    custom_missiles = (
        "su47_r77_1.blk",
        "su47_r73.blk",
        "su47_r27er.blk",
        "su47_r27et.blk",
        "su47_kh38mt.blk",
        "su47_kh38ml.blk",
        "su47_kh29l.blk",
        "su47_kh29te.blk",
        "su47_grom_1.blk",
    )
    for fname in (
        "su47_s37.blk",
        "su47_s37_ace.blk",
        "mod_su47_s37_fm.blk",
        "mod_su47_s37_ace_fm.blk",
        "su47_n035_360.blk",
        "su47_flares.blk",
        *custom_missiles,
    ):
        src = NATIVE_DIR / fname
        if not src.exists():
            raise SystemExit(f"Missing native BLK: {src}")
        shutil.copy2(src, MOD_BUILD / "native" / fname)

    native_file_entries = [
        {"source": f"native/{fname}", "target": f"gamedata/weapons/mod_{MOD_ID}/{fname}"}
        for fname in ("su47_n035_360.blk", "su47_flares.blk", *custom_missiles)
    ]

    manifest = {
        "specVersion": 1,
        "apiVersion": 1,
        "id": MOD_ID,
        "name": "Su-47 Berkut（S-37 苏联原型机 + 真金币皇牌空战 10x 无限制版）",
        "version": VERSION,
        "description": "v1.0.8 内测版：wpcost 全槽对齐彻底消除 Grom-1 购买提示 Bug；皇牌空战 10x 版改以真金币机 su_30mk2v_venezuela 为基底（10160 GE、金色底板与真实金币收益倍率）；全系 9 款自研导弹解锁 ±180° 离轴无限制 + 弹舱垂直弹射（-12 m/s）接 0.50~0.75s 延迟先抛后点机制！",
        "defaultEnabled": True,
        "requires": {
            "clientVersion": "2.61.0.11",
            "framework": ">=1.2 <2.0",
        },
        "capabilities": ["vehicle.asset", "vehicle.native", "weapon.native"],
        "nativeFiles": native_file_entries,
        "assets": [
            {
                "source": "assets/su_47.grp",
                "cache": "assets/su_47.grpcache.bin",
                "target": f"mod_{MOD_ID}_model.grp",
                "kind": "model",
            },
            {
                "source": "assets/su_47_logic.grp",
                "cache": "assets/su_47_logic.grpcache.bin",
                "target": f"mod_{MOD_ID}_logic.grp",
                "kind": "model",
            },
            {
                "source": "assets/su_47_soviet.dxp.bin",
                "cache": "assets/su_47_soviet.dxp.bincache.bin",
                "target": f"mod_{MOD_ID}_texture.dxp.bin",
                "kind": "texture",
            },
        ],
        "vehicles": "vehicles.json",
    }
    (MOD_BUILD / "mod.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    vehicles = [
        {
            "id": VEHICLE_ID,
            "base": "su_30sm2",
            "displayName": "Su-47 Berkut (S-37 苏联原型机)",
            "silver": 0,
            "gold": 0,
            "research": 0,
            "rank": 8,
            "battleRating": 13.7,
            "model": "mod_su47_s37_model",
            "nativeFile": "native/su47_s37.blk",
            "fm": "native/mod_su47_s37_fm.blk",
        },
        {
            "id": f"{VEHICLE_ID}_ace",
            "base": "su_30mk2v_venezuela",
            "displayName": "Su-47 Berkut (金币·皇牌空战 10x 版)",
            "silver": 0,
            "gold": 10160,
            "research": 0,
            "rank": 8,
            "battleRating": 13.7,
            "model": "mod_su47_s37_model",
            "nativeFile": "native/su47_s37_ace.blk",
            "fm": "native/mod_su47_s37_ace_fm.blk",
        },
    ]
    (MOD_BUILD / "vehicles.json").write_text(json.dumps(vehicles, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    zip_path = WORK_DIR / f"{MOD_ID}-{VERSION}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(MOD_BUILD.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(MOD_BUILD).as_posix())
    sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    print(f"ZIP_BUILT: {zip_path} ({zip_path.stat().st_size:,} B, SHA-256={sha})")
    return zip_path


def run_wopmod_validate(zip_path: Path):
    cmd = [str(RUNTIME_PY), "-X", "utf8", str(WOPMOD), "--root", str(WOP_ROOT), "validate", str(zip_path)]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("=== wopmod validate ===")
    print(res.stdout.strip())
    if res.stderr.strip():
        print("stderr:", res.stderr.strip())
    if res.returncode != 0:
        raise SystemExit(f"wopmod validate failed ({res.returncode})")


def main():
    setup_dabuild()
    run_dabuild()
    dxps = list((BUILD_DIR / "output").rglob("*su_47_soviet*.dxp.bin"))
    if not dxps:
        raise SystemExit("Compiled su_47_soviet.dxp.bin not found!")
    dxp_path = dxps[0]
    binary_audit_dxp2(dxp_path)
    zip_path = package_mod(dxp_path)
    run_wopmod_validate(zip_path)


if __name__ == "__main__":
    main()
