"""Build the ADM-141A TALD / ADM-141C ITALD v0.2.2 WOP 0.9.5 mod package with true 2.61 PBR models."""

import argparse
from copy import deepcopy
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


WORKSPACE = Path(__file__).resolve().parents[2]
GAME = WORKSPACE / "WarThunderOffline"
BASE = GAME / "data/client-base/2.61.0.11"
sys.path.insert(0, str(GAME / "tools"))
import extract_resources  # noqa: F401  -- bundled Construct compatibility
from blk.binary.constructor import (
    InvNames,
    compose_partial_fat_zst,
    compose_slim_zst,
    compose_slim_zst_dict,
    serialize_fat_zst,
    serialize_slim_zst,
)
from blk.types import Bool, DictSection, Float, Float2, Int, Name, Str
from vromfs.bin import BinFile
from vromfs.vromfs import VromfsFile
from zstandard import ZstdCompressor


ID = "adm141_tald"
VERSION = "0.2.2"
ZIP_DATE_TIME = (2026, 12, 1, 0, 0, 0)
NATIVE_WEAPONS = f"gamedata/weapons/mod_{ID}"
WPCOST = "config/wpcost.blk"
LANG_PATH = "lang/units_weaponry.csv"
LANG_SOURCE = "loc/weapons.csv"
UI_LANG_PATH = "lang/ui.csv"
UI_LANG_SOURCE = "loc/ui.csv"
UNITS_LANG_PATH = "lang/units.csv"
UNITS_LANG_SOURCE = "loc/units.csv"

MODEL_OUT_DIR = Path(__file__).with_name("models") / "out"
MODEL_GRP_NAME = "adm141_tald.grp"
MODEL_GRPCACHE_NAME = "adm141_tald.grpcache.bin"
MODEL_DXP_NAME = "adm141_tald.dxp.bin"
MODEL_DXPCACHE_NAME = "adm141_tald.dxp.bincache.bin"

SEA_EAGLE_SOURCE = "gamedata/weapons/rocketguns/uk_sea_eagle_wo_radar_designation.blk"
BRU55_SOURCE = "gamedata/weapons/containers/bru_55_agm_154a1_jsow.blk"

WEAPON_141A = "us_adm_141a_tald"
WEAPON_141C = "us_adm_141c_itald"
BRU_141A = "bru_55_adm_141a_tald"
BRU_141C = "bru_55_adm_141c_itald"

ADM141A_MESH_FOLDED = "adm141a_folded"
ADM141A_MESH_DEPLOYED = "adm141a_deployed"
ADM141C_MESH_FOLDED = "adm141c_folded"
ADM141C_MESH_DEPLOYED = "adm141c_deployed"

FA18C = "fa_18c_late"
F14B = "f_14b"
FA18C_SLOTS = (2, 3, 7, 8)
F14B_SLOTS = (4, 5)


def put(section, key, *values):
    section[Name.of(key)] = list(values)


def set_scalar(section, key, value):
    put(section, key, value)


def ensure_section(parent, key):
    name = Name.of(key)
    existing = parent.get_first(name)
    if existing is not None:
        return existing
    sec = DictSection()
    parent[name] = [sec]
    return sec


def section(**fields):
    result = DictSection()
    for key, value in fields.items():
        put(result, key, value)
    return result


def put_new(target, key, value):
    if key in target:
        raise ValueError(f"目标配置已包含新增条目：{key}")
    put(target, key, value)


def member(archive, path):
    return archive.unpack_into(Path(path)).getvalue()


def decode(data, archive):
    if data[0] == 2:
        return compose_partial_fat_zst(io.BytesIO(data[1:]), archive.dctx)
    decoder = {4: compose_slim_zst, 5: compose_slim_zst_dict}[data[0]]
    return decoder(archive.nm, io.BytesIO(data), archive.dctx)


def encode(value, serializer, *args):
    output = io.BytesIO()
    serializer(value, *args, output)
    return output.getvalue()


def check_base(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"基础资源校验失败：{path}")


def unit_target(unit):
    return f"gamedata/flightmodels/{unit}.blk"


def unit_slots(unit):
    return {int(row.get_first("index")): row for row in unit.get_first("WeaponSlots")["WeaponSlot"]}


def menu_slots(weapons):
    return {int(row.get_first("index")): row for row in weapons.get_first("custom_presets")["slot"]}


def choice(slot, name):
    return next(row for row in slot["WeaponPreset"] if row.get_first("name") == name)


def component(name):
    return f"mod_{ID}_{name}"


def preset_name(stem):
    return f"mod_{ID}_{stem}"


def _clone_sea_eagle_shell(aces, preset_cost, mesh_folded, mesh_deployed):
    blk = decode(member(aces, SEA_EAGLE_SOURCE), aces)
    set_scalar(blk, "preset_cost", Int(preset_cost))
    set_scalar(blk, "mesh", Str(mesh_folded))
    set_scalar(blk, "mesh_deployed", Str(mesh_deployed))
    blk.pop(Name.of("shellAnimChar"), None)
    return blk


def _configure_level_autopilot(rocket, radar_mult, *, target_alt, angle_limits, req_accel_max=5.0):
    """Apply altitude-hold glide/cruise autopilot and shrink seeker range to prevent off-track dives."""
    set_scalar(rocket, "caliber", Float(0.25))
    set_scalar(rocket, "length", Float(2.34))
    set_scalar(rocket, "distFromCmToStab", Float(0.075))
    set_scalar(rocket, "rollStabilization", Bool(True))
    set_scalar(rocket, "rollStabilizationDelay", Float(0.5))
    set_scalar(rocket, "timeLife", Float(900.0))
    set_scalar(rocket, "maxDistance", Float(200000.0))
    set_scalar(rocket, "rangeMax", Float(200000.0))
    set_scalar(rocket, "explosiveMass", Float(0.05))
    set_scalar(rocket, "warheadMass", Float(1.0))

    guidance = rocket.get_first("guidance")
    if guidance is not None:
        set_scalar(guidance, "workTime", Float(900.0))
        set_scalar(guidance, "breakLockMaxTime", Float(900.0))
        set_scalar(guidance, "lockAfterLaunch", Bool(True))
        seeker = guidance.get_first("radarSeeker")
        if seeker is not None:
            set_scalar(seeker, "mandatoryDesignationSources", Bool(False))
            receiver = seeker.get_first("receiver")
            if receiver is not None:
                set_scalar(receiver, "range", Float(50.0))
                set_scalar(receiver, "rangeMax", Float(50.0))
        ap = guidance.get_first("guidanceAutopilot")
        if ap is not None:
            for idx in range(1, 6):
                ap.pop(Name.of(f"timeToHitToAltitude{idx}"), None)
            set_scalar(ap, "altitudeHoldEnabled", Bool(True))
            set_scalar(ap, "useAbsoluteAltitude", Bool(True))
            set_scalar(ap, "timeToHitToAltitude0", Float2.of((0.0, target_alt)))
            set_scalar(ap, "altitudeHoldAngleLimith", Float2.of(angle_limits))
            set_scalar(ap, "altitudeDiffToClimb", Float(0.2))
            set_scalar(ap, "altitudeRateRateToClimb", Float(0.20))
            set_scalar(ap, "climbDiffToAccelMult", Float(0.025))
            set_scalar(ap, "timeOut", Float(0.35))
            set_scalar(ap, "reqAccelMax", Float(req_accel_max))
            set_scalar(ap, "accelControlProp", Float(0.0177))
            set_scalar(ap, "accelControlIntg", Float(0.0713))
            set_scalar(ap, "accelControlDiff", Float(0.0018))
            set_scalar(ap, "accelControlIntgLim", Float(1.0))

    sig = ensure_section(rocket, "signature")
    radar = ensure_section(sig, "radar")
    set_scalar(radar, "multiplier", Float(radar_mult))
    return sig


def build_adm141a_blk(aces):
    """Unpowered ADM-141A TALD glider flying near-level off launch then naturally losing altitude as speed bleeds."""
    blk = _clone_sea_eagle_shell(aces, 50, ADM141A_MESH_FOLDED, ADM141A_MESH_DEPLOYED)
    rocket = blk.get_first("rocket")
    set_scalar(rocket, "bulletName", Str(WEAPON_141A))
    set_scalar(rocket, "iconType", Str("glide_bomb_default"))
    set_scalar(rocket, "mass", Float(180.0))
    set_scalar(rocket, "massEnd", Float(180.0))
    set_scalar(rocket, "dragCx", Float(0.018))
    set_scalar(rocket, "CxK", Float(0.45))
    set_scalar(rocket, "wingAreaMult", Float(5.0))
    set_scalar(rocket, "finsAoaHor", Float(0.18))
    set_scalar(rocket, "finsAoaVer", Float(0.16))
    set_scalar(rocket, "timeFire", Float(0.05))
    set_scalar(rocket, "force", Float(1.0))
    set_scalar(rocket, "fireDelay", Float(0.0))
    set_scalar(rocket, "machMax", Float(0.95))
    set_scalar(rocket, "fireEffect", Str(""))
    set_scalar(rocket, "smokeEffect", Str(""))
    set_scalar(rocket, "smokeEffect2", Str(""))
    set_scalar(rocket, "hazeEffect", Str(""))
    set_scalar(rocket, "hasTracerTrail", Bool(False))
    rocket.pop(Name.of("tracerTrail"), None)
    sig = _configure_level_autopilot(
        rocket, 50.0, target_alt=10.0, angle_limits=(-0.5, 0.2), req_accel_max=2.75
    )
    sig.pop(Name.of("infraRed"), None)
    return blk


def build_adm141c_blk(aces):
    """Turbojet ADM-141C ITALD using Sea Eagle blind-launch high-subsonic level cruise."""
    blk = _clone_sea_eagle_shell(aces, 80, ADM141C_MESH_FOLDED, ADM141C_MESH_DEPLOYED)
    rocket = blk.get_first("rocket")
    set_scalar(rocket, "bulletName", Str(WEAPON_141C))
    set_scalar(rocket, "iconType", Str("missile_air_to_uni_large"))
    set_scalar(rocket, "mass", Float(210.0))
    set_scalar(rocket, "massEnd", Float(165.0))
    set_scalar(rocket, "dragCx", Float(0.015))
    set_scalar(rocket, "CxK", Float(0.95))
    set_scalar(rocket, "wingAreaMult", Float(8.0))
    set_scalar(rocket, "finsAoaHor", Float(0.20))
    set_scalar(rocket, "finsAoaVer", Float(0.20))
    set_scalar(rocket, "timeFire", Float(300.0))
    set_scalar(rocket, "force", Float(1150.0))
    set_scalar(rocket, "machMax", Float(0.92))
    set_scalar(rocket, "fireEffect", Str(""))
    set_scalar(rocket, "smokeEffect", Str("smoke_exhaust_air"))
    set_scalar(rocket, "smokeEffect2", Str(""))
    set_scalar(rocket, "hazeEffect", Str(""))
    sig = _configure_level_autopilot(rocket, 80.0, target_alt=10.0, angle_limits=(-0.2, 0.2))
    ir = ensure_section(sig, "infraRed")
    set_scalar(ir, "rocketEngineBand", Int(1))
    return blk


def build_bru55_blk(aces, weapon_stem):
    blk = decode(member(aces, BRU55_SOURCE), aces)
    set_scalar(blk, "blk", Str(f"{NATIVE_WEAPONS}/{weapon_stem}.blk"))
    return blk


def clone_slot_option(slot, donor_opt, new_opt_name, target_blk, trigger, icon_type):
    opt = deepcopy(choice(slot, donor_opt))
    opt.pop(Name.of("reqModification"), None)
    set_scalar(opt, "name", Str(new_opt_name))
    set_scalar(opt, "iconType", Str(icon_type))
    for w in opt["Weapon"]:
        set_scalar(w, "trigger", Str(trigger))
        set_scalar(w, "blk", Str(target_blk))
    slot.add(Name.of("WeaponPreset"), opt)


def _atgm_wpcost_entry():
    return section(
        isWeaponForCustomSlot=Bool(True),
        atgmVisibilityType=Str("default"),
        weaponmask=Int(64),
    )


def register_fa18c_choices(unit, weapons):
    for stem in (WEAPON_141A, BRU_141A, WEAPON_141C, BRU_141C):
        put_new(weapons, component(stem), _atgm_wpcost_entry())

    slots, cost_slots = unit_slots(unit), menu_slots(weapons)
    for s in FA18C_SLOTS:
        slot, cost_slot = slots[s], cost_slots[s]
        specs = (
            (f"agm_154a1_slot{s}", f"adm_141a_slot{s}", f"{NATIVE_WEAPONS}/{WEAPON_141A}.blk", "atgm", "glide_bomb_default", WEAPON_141A),
            (f"agm_154a1_x2_slot{s}", f"adm_141a_x2_slot{s}", f"{NATIVE_WEAPONS}/{BRU_141A}.blk", "atgm", "glide_bomb_default_x2", BRU_141A),
            (f"agm_154a1_slot{s}", f"adm_141c_slot{s}", f"{NATIVE_WEAPONS}/{WEAPON_141C}.blk", "atgm", "missile_air_to_uni_large", WEAPON_141C),
            (f"agm_154a1_x2_slot{s}", f"adm_141c_x2_slot{s}", f"{NATIVE_WEAPONS}/{BRU_141C}.blk", "atgm", "glide_guided_bomb_middle_jdam_group_x2", BRU_141C),
        )
        for donor, opt_name, target_blk, trigger, icon, comp_stem in specs:
            clone_slot_option(slot, donor, opt_name, target_blk, trigger, icon)
            put_new(cost_slot, opt_name, section(**{component(comp_stem): Int(1)}))


def register_f14b_choices(unit, weapons):
    for stem in (WEAPON_141A, WEAPON_141C):
        put_new(weapons, component(stem), _atgm_wpcost_entry())

    slots, cost_slots = unit_slots(unit), menu_slots(weapons)
    for s in F14B_SLOTS:
        slot, cost_slot = slots[s], cost_slots[s]
        donor = f"us_gbu_38_x2_slot{s}"
        specs = (
            (f"adm_141a_x2_slot{s}", f"{NATIVE_WEAPONS}/{WEAPON_141A}.blk", "atgm", "glide_bomb_default_x2", WEAPON_141A),
            (f"adm_141c_x2_slot{s}", f"{NATIVE_WEAPONS}/{WEAPON_141C}.blk", "atgm", "glide_guided_bomb_middle_jdam_group_x2", WEAPON_141C),
        )
        for opt_name, target_blk, trigger, icon, comp_stem in specs:
            clone_slot_option(slot, donor, opt_name, target_blk, trigger, icon)
            put_new(cost_slot, opt_name, section(**{component(comp_stem): Int(2)}))


PRESET_SPECS = {
    FA18C: [
        {
            "stem": f"{FA18C}_adm141a",
            "mounts": {2: "adm_141a_x2_slot2", 3: "adm_141a_x2_slot3", 7: "adm_141a_x2_slot7", 8: "adm_141a_x2_slot8"},
            "image": "!#ui/gameuiskin#bomb_middle_02.avif",
            "en": "ADM-141A TALD x8",
            "zh": "ADM-141A TALD 滑翔诱饵 x8",
        },
        {
            "stem": f"{FA18C}_adm141c",
            "mounts": {2: "adm_141c_x2_slot2", 3: "adm_141c_x2_slot3", 7: "adm_141c_x2_slot7", 8: "adm_141c_x2_slot8"},
            "image": "!#ui/gameuiskin#atgm_heli_preset.avif",
            "en": "ADM-141C ITALD x8",
            "zh": "ADM-141C ITALD 涡喷诱饵 x8",
        },
        {
            "stem": f"{FA18C}_adm141a_sead",
            "mounts": {
                1: "aim_9m_default",
                2: "adm_141a_x2_slot2",
                3: "adm_141a_x2_slot3",
                4: "aim_120_default_slot4",
                6: "aim_120_default_slot6",
                7: "adm_141a_x2_slot7",
                8: "adm_141a_x2_slot8",
                9: "aim_9m_default",
            },
            "image": "!#ui/gameuiskin#bomb_middle_02.avif",
            "en": "ADM-141A TALD x8 + AIM-120B + AIM-9M",
            "zh": "ADM-141A TALD x8 + AIM-120B + AIM-9M",
        },
        {
            "stem": f"{FA18C}_adm141c_sead",
            "mounts": {
                1: "aim_9m_default",
                2: "adm_141c_x2_slot2",
                3: "adm_141c_x2_slot3",
                4: "aim_120_default_slot4",
                6: "aim_120_default_slot6",
                7: "adm_141c_x2_slot7",
                8: "adm_141c_x2_slot8",
                9: "aim_9m_default",
            },
            "image": "!#ui/gameuiskin#atgm_heli_preset.avif",
            "en": "ADM-141C ITALD x8 + AIM-120B + AIM-9M",
            "zh": "ADM-141C ITALD x8 + AIM-120B + AIM-9M",
        },
    ],
    F14B: [
        {
            "stem": f"{F14B}_adm141a",
            "mounts": {4: "adm_141a_x2_slot4", 5: "adm_141a_x2_slot5"},
            "image": "!#ui/gameuiskin#bomb_middle_02.avif",
            "en": "ADM-141A TALD x4",
            "zh": "ADM-141A TALD 滑翔诱饵 x4",
        },
        {
            "stem": f"{F14B}_adm141c",
            "mounts": {4: "adm_141c_x2_slot4", 5: "adm_141c_x2_slot5"},
            "image": "!#ui/gameuiskin#atgm_heli_preset.avif",
            "en": "ADM-141C ITALD x4",
            "zh": "ADM-141C ITALD 涡喷诱饵 x4",
        },
        {
            "stem": f"{F14B}_adm141a_cap",
            "mounts": {1: "aim_9m_default", 2: "aim_54c", 4: "adm_141a_x2_slot4", 5: "adm_141a_x2_slot5", 7: "aim_54c", 8: "aim_9m_default"},
            "image": "!#ui/gameuiskin#bomb_middle_02.avif",
            "en": "ADM-141A TALD x4 + AIM-54C + AIM-9M",
            "zh": "ADM-141A TALD x4 + AIM-54C + AIM-9M",
        },
        {
            "stem": f"{F14B}_adm141c_cap",
            "mounts": {1: "aim_9m_default", 2: "aim_54c", 4: "adm_141c_x2_slot4", 5: "adm_141c_x2_slot5", 7: "aim_54c", 8: "aim_9m_default"},
            "image": "!#ui/gameuiskin#atgm_heli_preset.avif",
            "en": "ADM-141C ITALD x4 + AIM-54C + AIM-9M",
            "zh": "ADM-141C ITALD x4 + AIM-54C + AIM-9M",
        },
    ],
}


def build_presets(unit, unit_name, weapons):
    native_slots, cost_slots = unit_slots(unit), menu_slots(weapons)
    default_preset = weapons.get_first(f"{unit_name}_default")
    base_mass_per_sec = float(default_preset.get_first("mass_per_sec")) if default_preset is not None else 9.98

    for spec in PRESET_SPECS[unit_name]:
        name = preset_name(spec["stem"])
        target = f"gamedata/flightmodels/weaponpresets/{name}.blk"
        definition = DictSection()
        required = []
        guidance = []
        atgm_vis = []
        counts = {}
        mask = 2
        total_bomb_mass = 0
        total_bomb_count = 0

        for index in sorted(spec["mounts"]):
            option = spec["mounts"][index]
            choice(native_slots[index], option)
            definition.add(Name.of("Weapon"), section(slot=Int(index), preset=Str(option)))
            for key, (quantity,) in cost_slots[index].get_first(option).items():
                if str(key) == "BannedWeaponPreset":
                    continue
                qty = int(quantity)
                data = weapons.get_first(key)
                counts[str(key)] = counts.get(str(key), 0) + qty
                mask |= int(data.get_first("weaponmask")) if Name.of("weaponmask") in data else 0
                if Name.of("totalGuidedBombMass") in data:
                    total_bomb_mass += int(data.get_first("totalGuidedBombMass")) * qty
                if Name.of("totalBombCount") in data:
                    total_bomb_count += int(data.get_first("totalBombCount")) * qty
                for field, results in (
                    ("reqModification", required),
                    ("aamGuidanceType", guidance),
                    ("atgmVisibilityType", atgm_vis),
                ):
                    for value in data.get(field, []):
                        if value not in results:
                            results.append(value)

        ref = section(name=Str(name), blk=Str(target))
        fixed = section(
            image=Str(spec["image"]),
            hasCountermeasures=Bool(True),
            mass_per_sec=Float(base_mass_per_sec),
            weaponmask=Int(mask),
        )
        if guidance:
            put(fixed, "aamGuidanceType", *guidance)
        if atgm_vis:
            put(fixed, "atgmVisibilityType", *atgm_vis)
        if total_bomb_mass > 0:
            set_scalar(fixed, "totalGuidedBombMass", Int(total_bomb_mass))
        if total_bomb_count > 0:
            set_scalar(fixed, "totalBombCount", Int(total_bomb_count))
        set_scalar(fixed, "sum_weapons", section(**{k: Int(v) for k, v in counts.items()}))
        if required:
            put(ref, "reqModification", *required)
            put(fixed, "reqModification", *required)

        unit.get_first("weapon_presets").add(Name.of("preset"), ref)
        put_new(weapons, name, fixed)
        yield name, target, definition


def _build_csv(lang, lang_path: str, labels: dict[str, tuple[str, str]]) -> bytes:
    reader = csv.reader(io.StringIO(member(lang, lang_path).decode("utf-8-sig")), delimiter=";")
    header = next(reader)
    existing_keys = {row[0] for row in reader if row}

    overlap = labels.keys() & existing_keys
    if overlap:
        raise ValueError(f"本地化键已存在（{lang_path}），不能覆盖：{sorted(overlap)}")

    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\n")
    writer.writerow(header)
    for key, (en, zh) in sorted(labels.items()):
        row = [key]
        for col in header[1:]:
            if col in ("<Comments>", "<max_chars>"):
                row.append("")
            elif col in ("<Chinese>", "<TChinese>", "<HChinese>"):
                row.append(zh)
            else:
                row.append(en)
        writer.writerow(row)
    return output.getvalue().encode("utf-8")


def localization(lang):
    labels = {}
    weapon_names = {
        WEAPON_141A: ("ADM-141A TALD", "ADM-141A TALD 滑翔诱饵"),
        WEAPON_141C: ("ADM-141C ITALD", "ADM-141C ITALD 涡喷诱饵"),
        BRU_141A: ("ADM-141A TALD x2 (BRU-55)", "ADM-141A TALD x2 (BRU-55)"),
        BRU_141C: ("ADM-141C ITALD x2 (BRU-55)", "ADM-141C ITALD x2 (BRU-55)"),
    }
    for stem, (en, zh) in weapon_names.items():
        for key in (stem, f"weapons/{stem}", f"weapons/{stem}/short"):
            labels[key] = (en, zh)

    for unit_specs in PRESET_SPECS.values():
        for spec in unit_specs:
            key = f"weapons/{preset_name(spec['stem'])}"
            labels[key] = (spec["en"], spec["zh"])

    return _build_csv(lang, LANG_PATH, labels)


def ui_localization(lang):
    labels = {
        f"mfd/f_18_wpn/{WEAPON_141A}": ("TALD", "TALD"),
        f"mfd/f_18_wpn/{WEAPON_141C}": ("ITALD", "ITALD"),
        f"ils/{WEAPON_141A}/f_15e/1": ("TALD", "TALD"),
        f"ils/{WEAPON_141A}/f_15e/2": ("TALD", "TALD"),
        f"ils/{WEAPON_141C}/f_15e/1": ("ITALD", "ITALD"),
        f"ils/{WEAPON_141C}/f_15e/2": ("ITALD", "ITALD"),
    }
    return _build_csv(lang, UI_LANG_PATH, labels)


def units_localization(lang):
    labels = {
        "mod_adm141_decoy_a_0": ("ADM-141A TALD", "ADM-141A 滑翔诱饵"),
        "mod_adm141_decoy_a_1": ("ADM-141A", "ADM-141A"),
        "mod_adm141_decoy_a_2": ("ADM-141A", "ADM-141A"),
        "mod_adm141_decoy_a_shop": ("ADM-141A TALD", "ADM-141A 滑翔诱饵"),
        "mod_adm141_decoy_c_0": ("ADM-141C ITALD", "ADM-141C 涡喷诱饵"),
        "mod_adm141_decoy_c_1": ("ADM-141C", "ADM-141C"),
        "mod_adm141_decoy_c_2": ("ADM-141C", "ADM-141C"),
        "mod_adm141_decoy_c_shop": ("ADM-141C ITALD", "ADM-141C 涡喷诱饵"),
    }
    return _build_csv(lang, UNITS_LANG_PATH, labels)


def build(output: Path):
    build_info = json.loads((GAME / "data/client-build.json").read_text("utf-8"))
    pins = build_info["resourceBuild"]
    aces_path, char_path = BASE / "aces.vromfs.bin", BASE / "char.vromfs.bin"
    check_base(aces_path, pins["baseAcesSHA256"])
    check_base(char_path, pins["baseCharSHA256"])

    compressor = ZstdCompressor()
    payload = {}
    native_files, preset_files, loadouts = [], [], {}

    with BinFile(char_path) as packed, VromfsFile(packed) as char:
        menu = decode(member(char, WPCOST), char)

    with BinFile(aces_path) as packed, VromfsFile(packed) as aces:
        names = InvNames(aces.nm)

        weapons_map = {
            WEAPON_141A: build_adm141a_blk(aces),
            WEAPON_141C: build_adm141c_blk(aces),
            BRU_141A: build_bru55_blk(aces, WEAPON_141A),
            BRU_141C: build_bru55_blk(aces, WEAPON_141C),
        }
        for stem, blk_sec in weapons_map.items():
            src = f"weapons/{stem}.blk"
            payload[src] = encode(blk_sec, serialize_slim_zst, names, compressor)
            native_files.append({"source": src, "target": f"{NATIVE_WEAPONS}/{stem}.blk"})

        for unit_name, register_fn in ((FA18C, register_fa18c_choices), (F14B, register_f14b_choices)):
            unit = decode(member(aces, unit_target(unit_name)), aces)
            weapons = menu.get_first(unit_name).get_first("weapons")
            register_fn(unit, weapons)
            presets = list(build_presets(unit, unit_name, weapons))
            src = f"native/{unit_name}.blk"
            payload[src] = encode(unit, serialize_slim_zst, names, compressor)
            loadouts[unit_name] = {"nativeFile": src, "presets": [name for name, _, _ in presets]}
            for name, target, definition in presets:
                p_src = f"presets/{name}.blk"
                payload[p_src] = encode(definition, serialize_slim_zst, names, compressor)
                preset_files.append({"source": p_src, "target": target})

        additions = list(names)[len(aces.nm):]

    lang_base = GAME / "work/mod-manager/lang-base/2.61.0.11/lang.vromfs.bin"
    if not lang_base.is_file():
        lang_base = GAME / "client/lang.vromfs.bin"
    with BinFile(lang_base) as packed, VromfsFile(packed) as lang:
        payload[LANG_SOURCE] = localization(lang)
        payload[UI_LANG_SOURCE] = ui_localization(lang)
        payload[UNITS_LANG_SOURCE] = units_localization(lang)

    for fname in (MODEL_GRP_NAME, MODEL_GRPCACHE_NAME, MODEL_DXP_NAME, MODEL_DXPCACHE_NAME):
        fpath = MODEL_OUT_DIR / fname
        if not fpath.is_file():
            raise FileNotFoundError(f"缺少编译模型资产：{fpath}")
        payload[f"assets/{fname}"] = fpath.read_bytes()

    payload["char/wpcost.blk"] = encode(menu, serialize_fat_zst, compressor)
    payload["README.md"] = Path(__file__).with_name("package-readme.md").read_bytes()

    manifest = {
        "specVersion": 1,
        "apiVersion": 1,
        "id": ID,
        "name": "ADM-141 TALD / ITALD 空中诱饵弹",
        "version": VERSION,
        "description": "ADM-141A TALD（-4.5° 自然无动力滑翔）与 ADM-141C ITALD（高亚音速平飞巡航），搭载自制四态折叠/展开 3D 模型与战术涂装，适配 F/A-18C Late 与 F-14B。",
        "defaultEnabled": False,
        "requires": {"clientVersion": "2.61.0.11", "framework": ">=1.2 <2.0"},
        "capabilities": ["weapon.native", "air.loadout", "char.wpcost", "vehicle.asset", "localization"],
        "assets": [
            {
                "source": f"assets/{MODEL_GRP_NAME}",
                "cache": f"assets/{MODEL_GRPCACHE_NAME}",
                "target": f"mod_{ID}_model.grp",
                "kind": "model",
            },
            {
                "source": f"assets/{MODEL_DXP_NAME}",
                "cache": f"assets/{MODEL_DXPCACHE_NAME}",
                "target": f"mod_{ID}_texture.dxp.bin",
                "kind": "texture",
            },
        ],
        "nativeFiles": native_files,
        "weaponPresets": preset_files,
        "loadouts": {"units": loadouts},
        "names": [str(name) for name in additions],
        "wpcost": "char/wpcost.blk",
        "localization": [
            {"source": LANG_SOURCE, "path": LANG_PATH},
            {"source": UI_LANG_SOURCE, "path": UI_LANG_PATH},
            {"source": UNITS_LANG_SOURCE, "path": UNITS_LANG_PATH},
        ],
    }

    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w") as package:
        entries = {
            "mod.json": (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
            **payload,
        }
        for path, data in entries.items():
            info = ZipInfo(filename=path, date_time=ZIP_DATE_TIME)
            package.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)

    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(f"{output.name}  {output.stat().st_size} B  entries={len(entries)}  sha256={digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.output)
