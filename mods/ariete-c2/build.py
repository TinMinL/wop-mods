"""Build the C2 Ariete (公羊 C2) WOP 0.9.6 mod package.

Stage 1 (v0.1.0): Full C2 Ariete gameplay/BLK baseline reusing it_ariete_amv_pt1 3D model
so the registration, tech-tree placement, localization, optics, 12.7mm HMG, electric
turret drives, and dual-path modifications can be verified end-to-end before custom 3D.

Stage 3 (v0.2.0): Adds Blender+CDK compiled 3D model/collision/xray GRP & DXP assets
(WAR+PSO armor kit, Attila-D & Lothar-SD sights, 12.7mm HMG mount & muzzle emitter).
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import csv
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

WORKSPACE = Path(__file__).resolve().parents[3]
GAME_096 = WORKSPACE / "WarThunderOffline_096"
BASE_096 = GAME_096 / "data/client-base/2.61.0.11"
WORK_DIR = WORKSPACE / "work/ariete-c2"

sys.path.insert(0, str(GAME_096 / "tools"))
import extract_resources  # noqa: F401
from blk.text import serialize as serialize_blk_text
from blk.types import Bool, DictSection, Float, Float2, Int, Int2, Name, Str
from build_dynamic_battle_ratings import read_blk
from vromfs.bin import BinFile
from vromfs.vromfs import VromfsFile

MOD_ID = "ariete_c2"
UNIT_ID = "mod_ariete_c2_c2"
BASE_UNIT = "it_ariete_amv_pt1"
DONOR_CENTAURO2 = "it_centauro_2"
MODEL_RES_NAME = "mod_ariete_c2_model"
MODEL_GRP_NAME = "mod_ariete_c2_model.grp"
MODEL_GRPCACHE_NAME = "mod_ariete_c2_model.grpcache.bin"
MODEL_DXP_NAME = "mod_ariete_c2_tex.dxp.bin"
MODEL_DXPCACHE_NAME = "mod_ariete_c2_tex.dxp.bincache.bin"

ZIP_DATE_TIME = (2026, 12, 4, 0, 0, 0)
STAGE1_VERSION = "0.1.0"
STAGE3_VERSION = "0.2.1"


def _set_scalar(section: DictSection, key: str, value) -> None:
    section[Name.of(key)] = [value]


def _walk_sections(section: DictSection):
    yield section
    for vals in section.values():
        for v in vals:
            if isinstance(v, DictSection):
                yield from _walk_sections(v)


def _upgrade_common_weapons(cw: DictSection, centauro2_hmg: DictSection, *, stage: int) -> None:
    """Apply C2 all-electric turret speeds and 12.7mm M2HB roof HMG to a commonWeapons block."""
    weapons = cw.get(Name.of("Weapon"), [])
    has_hmg = False
    for w in weapons:
        trig = str(w.get_first("trigger", ""))
        if trig == "gunner0":
            # All-electric servo turret drive upgrade over AMV PT1 hydraulic baseline
            _set_scalar(w, "speedYaw", Float(45.0))
            _set_scalar(w, "speedPitch", Float(25.0))
        elif trig == "gunner2":
            has_hmg = True

    if not has_hmg:
        hmg = deepcopy(centauro2_hmg)
        _set_scalar(hmg, "trigger", Str("gunner2"))
        _set_scalar(hmg, "triggerGroup", Str("machinegun"))
        _set_scalar(hmg, "bullets", Int(400))
        _set_scalar(hmg, "speedYaw", Float(90.0))
        _set_scalar(hmg, "speedPitch", Float(90.0))
        if stage == 1:
            # Stage 1 uses ariete_amv_pt1 skeleton which has bone_mg_aa_h_01/v_01,
            # but no emtr_mg_flame_01 or gun_barrel_01_dm in dm_skeleton.
            _set_scalar(hmg, "emitter", Str("bone_mg_aa_v_01"))
            _set_scalar(hmg, "flash", Str("bone_mg_aa_v_01"))
            _set_scalar(hmg, "barrelDP", Str("gun_barrel_01_dm"))
            tur = hmg.get_first("turret")
            if isinstance(tur, DictSection):
                _set_scalar(tur, "head", Str("bone_mg_aa_h_01"))
                _set_scalar(tur, "gun", Str("bone_mg_aa_v_01"))
        else:
            # Stage 3 custom model includes bone_mg_aa_h_01/v_01 + emtr_mg_flame_01
            _set_scalar(hmg, "emitter", Str("emtr_mg_flame_01"))
            _set_scalar(hmg, "flash", Str("emtr_mg_flame_01"))
            _set_scalar(hmg, "barrelDP", Str("gun_barrel_01_dm"))
            tur = hmg.get_first("turret")
            if isinstance(tur, DictSection):
                _set_scalar(tur, "head", Str("bone_mg_aa_h_01"))
                _set_scalar(tur, "gun", Str("bone_mg_aa_v_01"))
        weapons.append(hmg)


def _upgrade_night_vision(nv: DictSection) -> None:
    """Upgrade gunner and commander thermals to Centauro II 3rd-gen 1200x800."""
    for role in ("gunnerThermal", "commanderViewThermal"):
        sub = nv.get_first(role)
        if not isinstance(sub, DictSection):
            sub = DictSection()
            nv[Name.of(role)] = [sub]
        _set_scalar(sub, "resolution", Int2((1200, 800)))
        _set_scalar(sub, "noiseFactor", Float(0.04))


def _upgrade_damage_parts(dp: DictSection, *, stage: int) -> None:
    """Upgrade WAR/PSO composite protection and spall liner in DamageParts."""
    # Strengthen composite side screens (ex_armor_body_l/r_01..06_dm)
    cs = dp.get_first("composite_screen")
    if isinstance(cs, DictSection):
        _set_scalar(cs, "armorThickness", Float(55.0))
        _set_scalar(cs, "hp", Float(900.0))

    # Strengthen internal aramid spall liner (spall_liner_01/02_dm)
    sl = dp.get_first("hull_spall_liner")
    if isinstance(sl, DictSection):
        _set_scalar(sl, "armorThickness", Float(30.0))
        _set_scalar(sl, "hp", Float(250.0))

    # Upgrade composite turret & hull NERA layers
    ia = dp.get_first("inner_armor")
    if isinstance(ia, DictSection):
        ct1 = ia.get_first("composite_armor_turret_01_dm")
        if isinstance(ct1, DictSection):
            _set_scalar(ct1, "armorThickness", Float(160.0))
        ch1 = ia.get_first("composite_armor_hull_01_dm")
        if isinstance(ch1, DictSection):
            _set_scalar(ch1, "armorThickness", Float(120.0))

    # Ensure WAR cheek/hull blocks are reinforced
    aa = dp.get_first("additional_armor")
    if isinstance(aa, DictSection):
        for k, th in (
            ("ex_armor_turret_04_dm", 180.0),
            ("ex_armor_turret_05_dm", 150.0),
            ("ex_armor_turret_06_dm", 160.0),
            ("ex_armor_turret_07_dm", 150.0),
            ("ex_armor_turret_08_dm", 180.0),
            ("ex_armor_body_l_07_dm", 160.0),
            ("ex_armor_body_r_07_dm", 160.0),
        ):
            sub = aa.get_first(k)
            if isinstance(sub, DictSection):
                _set_scalar(sub, "armorThickness", Float(th))

    # Stage 3 adds PSO side skirt collision parts aligned to compiled _collision
    if stage >= 3 and isinstance(aa, DictSection):
        for side in ("l", "r"):
            for idx in range(1, 7):
                name = f"ex_armor_{side}_{idx:02d}_dm"
                if Name.of(name) not in aa:
                    blk = DictSection()
                    _set_scalar(blk, "armorThickness", Float(80.0))
                    aa[Name.of(name)] = [blk]
            for idx in range(1, 6):
                name = f"ex_armor_turret_{side}_{idx:02d}_dm"
                if Name.of(name) not in aa:
                    blk = DictSection()
                    _set_scalar(blk, "armorThickness", Float(95.0))
                    aa[Name.of(name)] = [blk]


def build_unit_blk(aces: VromfsFile, *, stage: int) -> bytes:
    unit = read_blk(aces, f"gamedata/units/tankmodels/{BASE_UNIT}.blk")
    centauro2 = read_blk(aces, f"gamedata/units/tankmodels/{DONOR_CENTAURO2}.blk")

    # Find Centauro 2 12.7mm M2HB weapon block
    c2_hmg = None
    for w in centauro2.get_first("commonWeapons").get(Name.of("Weapon"), []):
        if "12_7mm_M2_HB" in str(w.get_first("blk", "")):
            c2_hmg = w
            break
    if c2_hmg is None:
        raise RuntimeError("Centauro 2 12.7mm M2HB weapon block not found")

    # Model assignment (Stage 1 keeps stock ariete_amv_pt1; Stage 3 switches to custom model)
    if stage >= 3:
        _set_scalar(unit, "model", Str(MODEL_RES_NAME))

    # Combat mass (58,000 kg full WAR + PSO configuration) and widened DST 570 P0 tracks (0.61 m)
    _set_scalar(unit, "mass", Float(58000.0))
    vp = unit.get_first("VehiclePhys")
    if isinstance(vp, DictSection):
        mass_sec = vp.get_first("Mass")
        if isinstance(mass_sec, DictSection):
            _set_scalar(mass_sec, "Empty", Float(56500.0))
            _set_scalar(mass_sec, "Fuel", Float(1500.0))
            _set_scalar(mass_sec, "TakeOff", Float(58000.0))
        tracks_sec = vp.get_first("tracks")
        if isinstance(tracks_sec, DictSection):
            _set_scalar(tracks_sec, "width", Float(0.61))

    # Commander panoramic sight (Attila-D from Centauro II)
    cv = unit.get_first("commanderView")
    c2_cv = centauro2.get_first("commanderView")
    if isinstance(cv, DictSection) and isinstance(c2_cv, DictSection):
        for fld in ("optics", "zoomOutFov", "zoomInFov", "sightSize"):
            if Name.of(fld) in c2_cv:
                cv[Name.of(fld)] = deepcopy(c2_cv[Name.of(fld)])

    # Night vision / 3rd-gen thermals: BOTH base nightVision AND modification night_vision_system!
    nv_base = unit.get_first("nightVision")
    if isinstance(nv_base, DictSection):
        _upgrade_night_vision(nv_base)
    else:
        nv_base = DictSection()
        _set_scalar(nv_base, "nightVisionDmPart", Str("fire_control_system_dm"))
        gt = DictSection()
        _set_scalar(gt, "resolution", Int2((1200, 800)))
        _set_scalar(gt, "noiseFactor", Float(0.04))
        nv_base[Name.of("gunnerThermal")] = [gt]
        ct = DictSection()
        _set_scalar(ct, "resolution", Int2((1200, 800)))
        _set_scalar(ct, "noiseFactor", Float(0.04))
        nv_base[Name.of("commanderViewThermal")] = [ct]
        unit[Name.of("nightVision")] = [nv_base]

    # Dual-path sync for all commonWeapons & nightVision across modifications!
    _upgrade_common_weapons(unit.get_first("commonWeapons"), c2_hmg, stage=stage)
    mods = unit.get_first("modifications")
    if isinstance(mods, DictSection):
        for sub in _walk_sections(mods):
            if Name.of("commonWeapons") in sub:
                for cw_blk in sub[Name.of("commonWeapons")]:
                    if isinstance(cw_blk, DictSection):
                        _upgrade_common_weapons(cw_blk, c2_hmg, stage=stage)
            if Name.of("nightVision") in sub:
                for nv_blk in sub[Name.of("nightVision")]:
                    if isinstance(nv_blk, DictSection):
                        _upgrade_night_vision(nv_blk)

    dp = unit.get_first("DamageParts")
    if isinstance(dp, DictSection):
        _upgrade_damage_parts(dp, stage=stage)

    out = io.StringIO()
    serialize_blk_text(unit, out, check_cycle=True)
    return out.getvalue().encode("utf-8")


def build_units_csv(lang: VromfsFile) -> bytes:
    buf = io.BytesIO()
    lang.unpack_into(PurePosixPath("lang/units.csv"), buf)
    base_rows = list(csv.reader(io.StringIO(buf.getvalue().decode("utf-8-sig"), newline=""), delimiter=";"))
    header = base_rows[0]
    col_en = header.index("<English>")
    col_zh = header.index("<Chinese>")
    col_tc = header.index("<TChinese>")
    ncols = len(header)

    entries = {
        f"{UNIT_ID}_shop": ("C2 Ariete", "公羊 C2", "公羊 C2"),
        f"{UNIT_ID}_0": ("C2 Ariete", "公羊 C2 主战坦克", "公羊 C2 主力戰車"),
        f"{UNIT_ID}_1": ("C2 Ariete", "公羊 C2", "公羊 C2"),
        f"{UNIT_ID}_2": ("MBT", "主战坦克", "主力戰車"),
    }

    rows = [header]
    for key, (en, zh, tc) in entries.items():
        row = [en] * ncols
        row[0] = key
        row[col_en] = en
        row[col_zh] = zh
        row[col_tc] = tc
        row[-2] = ""
        row[-1] = ""
        rows.append(row)

    out = io.StringIO(newline="")
    writer = csv.writer(out, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerows(rows)
    return ("\ufeff" + out.getvalue()).encode("utf-8")


def build_package(output_zip: Path, *, stage: int) -> dict:
    aces_path = BASE_096 / "aces.vromfs.bin"
    lang_path = GAME_096 / "client/lang.vromfs.bin"

    with BinFile(aces_path) as apack, VromfsFile(apack) as aces:
        unit_blk_bytes = build_unit_blk(aces, stage=stage)

    with BinFile(lang_path) as lpack, VromfsFile(lpack) as lang:
        units_csv_bytes = build_units_csv(lang)

    # Verify generated unit BLK has balanced braces and valid UTF-8
    blk_str = unit_blk_bytes.decode("utf-8")
    assert blk_str.count("{") == blk_str.count("}") and blk_str.count("{") > 50, "Unbalanced BLK braces"

    version = STAGE1_VERSION if stage == 1 else STAGE3_VERSION
    vehicle_entry = {
        "id": UNIT_ID,
        "base": BASE_UNIT,
        "displayName": "C2 Ariete",
        "rank": 8,
        "battleRating": 12.3,
        "previousUnit": BASE_UNIT,
        "nativeFile": f"native/{UNIT_ID}.blk",
    }
    mod_manifest = {
        "specVersion": 1,
        "apiVersion": 1,
        "id": MOD_ID,
        "name": "C2 Ariete 公羊 C2 主战坦克",
        "version": version,
        "description": "意大利 C2 Ariete（公羊 AMV 完全体）：1500马力动力包 + 加宽履带 + 全电驱炮塔 + Attila-D / Lothar-SD 三代热像 + 12.7mm 车顶重机枪 + WAR/PSO 复合装甲。",
        "defaultEnabled": True,
        "requires": {
            "clientVersion": "2.61.0.11",
            "framework": ">=1.2 <2.0",
        },
        "capabilities": [
            "vehicle.variant",
            "vehicle.native",
            "localization",
        ],
        "vehicles": "vehicles.json",
        "localization": [
            {
                "source": "loc/units.csv",
                "path": "lang/units.csv",
            }
        ],
    }

    files: dict[str, bytes] = {
        "vehicles.json": json.dumps([vehicle_entry], ensure_ascii=False, indent=2).encode("utf-8"),
        f"native/{UNIT_ID}.blk": unit_blk_bytes,
        "loc/units.csv": units_csv_bytes,
    }

    if stage >= 3:
        assets_dir = WORK_DIR / "models/out"
        required = [MODEL_GRP_NAME, MODEL_GRPCACHE_NAME, MODEL_DXP_NAME, MODEL_DXPCACHE_NAME]
        for fname in required:
            fpath = assets_dir / fname
            if not fpath.is_file():
                raise FileNotFoundError(f"Missing compiled Stage 3 asset: {fpath}")
            files[f"assets/{fname}"] = fpath.read_bytes()

        vehicle_entry["model"] = MODEL_RES_NAME
        files["vehicles.json"] = json.dumps([vehicle_entry], ensure_ascii=False, indent=2).encode("utf-8")
        mod_manifest["capabilities"].append("vehicle.asset")
        mod_manifest["assets"] = [
            {
                "source": f"assets/{MODEL_GRP_NAME}",
                "cache": f"assets/{MODEL_GRPCACHE_NAME}",
                "target": MODEL_GRP_NAME,
                "kind": "model",
            },
            {
                "source": f"assets/{MODEL_DXP_NAME}",
                "cache": f"assets/{MODEL_DXPCACHE_NAME}",
                "target": MODEL_DXP_NAME,
                "kind": "texture",
            },
        ]
        mod_manifest["names"] = [
            MODEL_RES_NAME,
            f"{MODEL_RES_NAME}_skeleton",
            f"{MODEL_RES_NAME}_char",
            f"{MODEL_RES_NAME}_fastphys",
            f"{MODEL_RES_NAME}_dm_skeleton",
            f"{MODEL_RES_NAME}_collision",
            f"{MODEL_RES_NAME}_dmg",
            f"{MODEL_RES_NAME}_dmg_skeleton",
            f"{MODEL_RES_NAME}_dmg_fastphys",
            f"{MODEL_RES_NAME}_xray",
            f"{MODEL_RES_NAME}_xray_skeleton",
            "emtr_mg_flame_01",
            "gun_barrel_01_dm",
        ]

    files["mod.json"] = json.dumps(mod_manifest, ensure_ascii=False, indent=2).encode("utf-8")

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output_zip, "w", compression=ZIP_DEFLATED, compresslevel=6) as zf:
        for rel in sorted(files):
            zi = ZipInfo(rel, date_time=ZIP_DATE_TIME)
            zi.compress_type = ZIP_DEFLATED
            zf.writestr(zi, files[rel])

    sha256 = hashlib.sha256(output_zip.read_bytes()).hexdigest()
    total_uncompressed = sum(len(v) for v in files.values())
    return {
        "stage": stage,
        "version": version,
        "zip": str(output_zip),
        "zipBytes": output_zip.stat().st_size,
        "uncompressedBytes": total_uncompressed,
        "sha256": sha256,
        "entries": sorted(files),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=int, default=1, choices=(1, 3))
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    if args.output is None:
        if args.stage == 1:
            args.output = WORK_DIR / f"dist/ariete_c2_wop96_v{STAGE1_VERSION}.zip"
        else:
            args.output = WORKSPACE / f"release/latest/ariete_c2_wop96_v{STAGE3_VERSION}.zip"

    info = build_package(args.output, stage=args.stage)
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
