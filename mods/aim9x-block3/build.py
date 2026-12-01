"""Rebuild the original two-aircraft AIM-9X mod for WOP 0.9.5."""

import argparse
from copy import deepcopy
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


WORKSPACE = Path(__file__).resolve().parents[2]
GAME = WORKSPACE / "WarThunderOffline"
BASE = GAME / "data/client-base/2.61.0.11"
sys.path.insert(0, str(GAME / "tools"))
import extract_resources  # noqa: F401  -- bundled Construct compatibility
from blk.binary.constructor import (
    InvNames,
    compose_fat,
    compose_partial_fat_zst,
    compose_slim_zst,
    compose_slim_zst_dict,
    serialize_fat_zst,
    serialize_slim_zst,
)
from blk.types import DictSection, Int, Name, Str
from vromfs.bin import BinFile
from vromfs.vromfs import VromfsFile
from zstandard import ZstdCompressor


ID = "aim9x_block3"
VERSION = "1.1.0"
BLOCK_50 = "f_16c_block_50"
BLOCK_52 = "f_16c_block_52_aesa"
PRESET_SUFFIXES = {
    BLOCK_50: ("", "_mixed"),
    BLOCK_52: ("", "_mixed", "_pids", "_mixed_pids"),
}
CHOICE = "aim_9x_block_3"
WINGTIP_CHOICE = f"{CHOICE}_wingtip_default"
PIDS_CHOICE = f"{CHOICE}_pids"
NATIVE_WEAPONS = f"gamedata/weapons/mod_{ID}"
OLD_WEAPON = "us_aim9x_block3_sidewinder"
OLD_DEFAULT = f"{OLD_WEAPON}_default"
AESA_WEAPON = f"{OLD_WEAPON}_aesa"
WPCOST = "config/wpcost.blk"
AIM9M = "us_aim_9m"
PIDS = "PIDS_false_thermal_targets"
SLOTS = (1, 2, 3, 9, 10, 11)
WINGTIPS = (1, 11)
PIDS_SLOTS = (3, 9)
LANG_PATH = "lang/units_weaponry.csv"
LANG_SOURCE = "loc/weapons.csv"
MOUNT = re.compile(r'"slot":i\s*=\s*(\d+)\s*"preset":t\s*=\s*"([^"]+)"')


def put(section, key, *values):
    section[Name.of(key)] = list(values)


def section(**fields):
    result = DictSection()
    for key, value in fields.items():
        put(result, key, value)
    return result


def member(archive, path):
    return archive.unpack_into(Path(path)).getvalue()


def decode(data, archive):
    if data[0] == 2:
        return compose_partial_fat_zst(io.BytesIO(data[1:]), archive.dctx)
    decoder = {4: compose_slim_zst, 5: compose_slim_zst_dict}[data[0]]
    return decoder(archive.nm, io.BytesIO(data), archive.dctx)


def check_base(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"基础资源校验失败：{path}")


def legacy_name(unit, suffix):
    return f"{unit}_{CHOICE}{suffix}"


def preset_name(old_name):
    return f"mod_{ID}_{old_name}"


def unit_target(unit):
    return f"gamedata/flightmodels/{unit}.blk"


def load_original(source):
    with ZipFile(source) as package:
        manifest = json.loads(package.read("mod.json"))
        if manifest["id"] != ID or manifest["version"] != "1.0.0":
            raise ValueError("请提供完整的 0.9.0 原包")
        files = {item["target"]: item["source"] for item in manifest["files"]}
        native = {item["target"]: item["source"] for item in manifest["nativeFiles"]}
        weapons = {name: package.read(native[f"{NATIVE_WEAPONS}/{name}.blk"])
                   for name in (OLD_WEAPON, OLD_DEFAULT)}
        units = {}
        for unit, suffixes in PRESET_SUFFIXES.items():
            path = f"config/wpcost_weapons/{unit}.blk"
            menu = compose_fat(io.BytesIO(package.read(files[path])))
            presets = {}
            for suffix in suffixes:
                name = legacy_name(unit, suffix)
                target = f"gamedata/flightmodels/weaponpresets/{name}.blk"
                raw = package.read(files[target]).decode("utf-8-sig")
                mounts = {int(slot): option for slot, option in MOUNT.findall(raw)}
                if tuple(mounts) != SLOTS or menu.get_first(name) is None:
                    raise ValueError(f"旧预设没有与菜单对应的六个挂点：{name}")
                presets[name] = mounts
            units[unit] = (menu, presets)
        return weapons, units


def unit_slots(unit):
    return {int(row.get_first("index")): row for row in unit.get_first("WeaponSlots")["WeaponSlot"]}


def menu_slots(weapons):
    return {int(row.get_first("index")): row
            for row in weapons.get_first("custom_presets")["slot"]}


def choice(slot, name):
    return next(row for row in slot["WeaponPreset"] if row.get_first("name") == name)


def donor_name(index):
    return "aim_9m_wingtip_default" if index in WINGTIPS else "aim_9m"


def mount_weapon(unit, index):
    if index in WINGTIPS:
        return OLD_DEFAULT
    return AESA_WEAPON if unit == BLOCK_52 else OLD_WEAPON


def component(name):
    return f"mod_{ID}_{name}"


def put_new(target, key, value):
    if key in target:
        raise ValueError(f"目标配置已包含新增条目：{key}")
    put(target, key, value)


def add_pids(slot, base_choice, new_name):
    option = deepcopy(choice(slot, "pids"))
    option.pop(Name.of("reqModification"))
    put(option, "name", Str(new_name))
    put(option, "iconType", base_choice.get_first("iconType"))
    for countermeasure in option["Weapon"]:
        put(countermeasure, "reqModification", Str(PIDS))
    missile = deepcopy(base_choice.get_first("Weapon"))
    put(missile, "reqModification", *base_choice["reqModification"])
    option["Weapon"].insert(0, missile)
    for node in base_choice.get_first("ShowNodes")["node"]:
        if str(node).startswith("launcher_"):
            option.get_first("ShowNodes").add(Name.of("node"), node)
    slot.add(Name.of("WeaponPreset"), option)


def build_choices(unit, unit_name, weapons, old_menu, presets):
    slots, cost_slots = unit_slots(unit), menu_slots(weapons)
    for name in dict.fromkeys(mount_weapon(unit_name, index) for index in SLOTS):
        donor = OLD_WEAPON if name == AESA_WEAPON else name
        copy = deepcopy(old_menu.get_first(f"rocketguns_{donor}"))
        put_new(weapons, component(name), copy)

    for index in SLOTS:
        slot, cost_slot = slots[index], cost_slots[index]
        option_name = WINGTIP_CHOICE if index in WINGTIPS else CHOICE
        weapon = mount_weapon(unit_name, index)
        option = deepcopy(choice(slot, donor_name(index)))
        put(option, "name", Str(option_name))
        put(option.get_first("Weapon"), "blk", Str(f"{NATIVE_WEAPONS}/{weapon}.blk"))
        slot.add(Name.of("WeaponPreset"), option)
        put_new(cost_slot, option_name, section(**{component(weapon): Int(1)}))

    if unit_name == BLOCK_52:
        hybrid = presets[legacy_name(unit_name, "_mixed_pids")]
        for index in PIDS_SLOTS:
            slot, cost_slot = slots[index], cost_slots[index]
            for combined, plain in ((PIDS_CHOICE, CHOICE), (hybrid[index], hybrid[index].removesuffix("_pids"))):
                add_pids(slot, choice(slot, plain), combined)
                costs = deepcopy(cost_slot.get_first(plain))
                for key, values in cost_slot.get_first("pids").items():
                    put(costs, key, *values)
                put_new(cost_slot, combined, costs)


def build_presets(unit, weapons, old_menu, legacy_presets):
    native_slots, cost_slots = unit_slots(unit), menu_slots(weapons)
    for old_name, mounts in legacy_presets.items():
        name = preset_name(old_name)
        path = f"gamedata/flightmodels/weaponpresets/{name}.blk"
        definition = DictSection()
        required = []
        guidance = []
        counts = {}
        for index, option in mounts.items():
            choice(native_slots[index], option)
            definition.add(Name.of("Weapon"), section(slot=Int(index), preset=Str(option)))
            for key, (quantity,) in cost_slots[index].get_first(option).items():
                data = weapons.get_first(key)
                counts[key] = counts.get(key, 0) + int(quantity)
                for field, results in (("reqModification", required), ("aamGuidanceType", guidance)):
                    for value in data.get(field, []):
                        if value not in results:
                            results.append(value)
        ref = section(name=Str(name), blk=Str(path))
        fixed = deepcopy(old_menu.get_first(old_name))
        put(fixed, "aamGuidanceType", *guidance)
        put(fixed, "sum_weapons", section(**{str(key): Int(value) for key, value in counts.items()}))
        if required:
            put(ref, "reqModification", *required)
            put(fixed, "reqModification", *required)
        unit.get_first("weapon_presets").add(Name.of("preset"), ref)
        put_new(weapons, name, fixed)
        yield name, path, definition


def localization(lang):
    reader = csv.reader(io.StringIO(member(lang, LANG_PATH).decode("utf-8-sig")), delimiter=";")
    header = next(reader)
    labels = {}
    for weapon in (OLD_WEAPON, OLD_DEFAULT, AESA_WEAPON):
        for key in (weapon, f"weapons/{weapon}", f"weapons/{weapon}/short"):
            labels[key] = "AIM-9X Block III"
    for unit, suffixes in PRESET_SUFFIXES.items():
        for suffix in suffixes:
            key = f"weapons/{preset_name(legacy_name(unit, suffix))}"
            description = "AIM-9X Block III"
            if "_mixed" in suffix:
                description += " + AIM-120A" if unit == BLOCK_50 else " + AIM-120C"
            if "_pids" in suffix:
                description += " + PIDS"
            labels[key] = description
    if labels.keys() & {row[0] for row in reader if row}:
        raise ValueError("本地化键已经存在，不能覆盖")

    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\n")
    writer.writerow(header)
    for key, label in sorted(labels.items()):
        writer.writerow([key] + [label if column not in ("<Comments>", "<max_chars>") else ""
                                 for column in header[1:]])
    return output.getvalue().encode("utf-8")


def encode(value, serializer, *args):
    output = io.BytesIO()
    serializer(value, *args, output)
    return output.getvalue()


def build(source, output):
    build_info = json.loads((GAME / "data/client-build.json").read_text("utf-8"))
    pins = build_info["resourceBuild"]
    aces_path, char_path = BASE / "aces.vromfs.bin", BASE / "char.vromfs.bin"
    check_base(aces_path, pins["baseAcesSHA256"])
    check_base(char_path, pins["baseCharSHA256"])
    weapon_bytes, legacy_units = load_original(source)
    compressor = ZstdCompressor()
    payload = {}
    native_files, preset_files, loadouts = [], [], {}
    for name, original in ((OLD_WEAPON, OLD_WEAPON), (OLD_DEFAULT, OLD_DEFAULT), (AESA_WEAPON, OLD_DEFAULT)):
        source_path = f"weapons/{original}.blk"
        payload[source_path] = weapon_bytes[original]
        native_files.append({"source": source_path, "target": f"{NATIVE_WEAPONS}/{name}.blk"})

    with BinFile(char_path) as packed, VromfsFile(packed) as char:
        menu = decode(member(char, WPCOST), char)
    with BinFile(aces_path) as packed, VromfsFile(packed) as aces:
        names = InvNames(aces.nm)
        for unit_name, (old_menu, old_presets) in legacy_units.items():
            unit = decode(member(aces, unit_target(unit_name)), aces)
            weapons = menu.get_first(unit_name).get_first("weapons")
            build_choices(unit, unit_name, weapons, old_menu, old_presets)
            presets = list(build_presets(unit, weapons, old_menu, old_presets))
            path = f"native/{unit_name}.blk"
            payload[path] = encode(unit, serialize_slim_zst, names, compressor)
            loadouts[unit_name] = {"nativeFile": path, "presets": [name for name, _, _ in presets]}
            for name, target, preset in presets:
                source_path = f"presets/{name}.blk"
                payload[source_path] = encode(preset, serialize_slim_zst, names, compressor)
                preset_files.append({"source": source_path, "target": target})
        additions = list(names)[len(aces.nm):]

    lang_base = GAME / "work/mod-manager/lang-base/2.61.0.11/lang.vromfs.bin"
    if not lang_base.is_file():
        lang_base = GAME / "client/lang.vromfs.bin"
    with BinFile(lang_base) as packed, VromfsFile(packed) as lang:
        payload[LANG_SOURCE] = localization(lang)
    payload["char/wpcost.blk"] = encode(menu, serialize_fat_zst, compressor)
    payload["README.md"] = Path(__file__).with_name("package-readme.md").read_bytes()

    manifest = {
        "specVersion": 1, "apiVersion": 1, "id": ID, "name": "AIM-9X Block III", "version": VERSION,
        "description": "F-16C Block 50 与 Block 52 AESA 的 AIM-9X Block III，合计六套预设。",
        "defaultEnabled": False,
        "requires": {"clientVersion": "2.61.0.11", "framework": ">=1.2 <2.0"},
        "capabilities": ["weapon.native", "air.loadout", "char.wpcost", "localization"],
        "nativeFiles": native_files, "weaponPresets": preset_files, "loadouts": {"units": loadouts},
        "names": [str(name) for name in additions], "wpcost": "char/wpcost.blk",
        "localization": [{"source": LANG_SOURCE, "path": LANG_PATH}],
    }
    with ZipFile(output, "w") as package:
        entries = {"mod.json": (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
                   **payload}
        for path, data in entries.items():
            package.writestr(ZipInfo(path), data, compress_type=ZIP_DEFLATED, compresslevel=9)
    print(f"{output.name}  {output.stat().st_size} B  {hashlib.sha256(output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.source, args.output)
