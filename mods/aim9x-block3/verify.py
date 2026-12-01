"""Read back the manager's rebuilt archives and compare them with both inputs."""

from collections import Counter
import csv
import io
import json
from pathlib import Path, PurePosixPath
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import (
    AESA_WEAPON, BASE, BLOCK_52, BinFile, CHOICE, ID, LANG_PATH, LANG_SOURCE,
    NATIVE_WEAPONS, OLD_DEFAULT, OLD_WEAPON, PIDS_CHOICE, PIDS_SLOTS, SLOTS,
    VromfsFile, WINGTIP_CHOICE, WPCOST, choice, component, decode, load_original,
    member, menu_slots, preset_name, unit_slots, unit_target,
)


def rows(data):
    return {row[0]: row[1:] for row in csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";")
            if row}


def economics_key(path):
    path = PurePosixPath(str(path).lower())
    return f"{path.parent.name}_{path.stem}"


def verify(source, artifact, root, lang_base):
    original_weapons, plans = load_original(source)
    with (
        ZipFile(artifact) as package,
        BinFile(BASE / "aces.vromfs.bin") as base_packed, VromfsFile(base_packed) as base,
        BinFile(root / "client/aces.vromfs.bin") as active_packed, VromfsFile(active_packed) as active,
        BinFile(BASE / "char.vromfs.bin") as base_char_packed, VromfsFile(base_char_packed) as base_char,
        BinFile(root / "client/char.vromfs.bin") as active_char_packed, VromfsFile(active_char_packed) as active_char,
    ):
        assert package.namelist()[0] == "mod.json" and package.testzip() is None
        manifest = json.loads(package.read("mod.json"))
        assert list(manifest["loadouts"]["units"]) == list(plans)
        assert len(manifest["weaponPresets"]) == 6
        for name, target in ((OLD_WEAPON, OLD_WEAPON), (OLD_DEFAULT, OLD_DEFAULT), (OLD_DEFAULT, AESA_WEAPON)):
            assert member(active, f"{NATIVE_WEAPONS}/{target}.blk") == original_weapons[name]
        assert member(active_char, WPCOST) == package.read(manifest["wpcost"])
        original_menu = decode(member(base_char, WPCOST), base_char)
        active_menu = decode(member(active_char, WPCOST), active_char)
        assert {p: v for p, v in active_char.digests_table().items() if p.as_posix() != WPCOST} == {
            p: v for p, v in base_char.digests_table().items() if p.as_posix() != WPCOST
        }

        evidence = {}
        for unit, (_old_char, presets) in plans.items():
            target = unit_target(unit)
            raw_unit = member(active, target)
            assert raw_unit == package.read(manifest["loadouts"]["units"][unit]["nativeFile"])
            current = decode(raw_unit, active)
            original = decode(member(base, target), base)
            weapons = active_menu.get_first(unit).get_first("weapons")
            slots = unit_slots(current)
            economy = menu_slots(weapons)
            refs = current.get_first("weapon_presets")["preset"]
            evidence[unit] = {}
            for old_name, old_mounts in presets.items():
                name = preset_name(old_name)
                ref = next(item for item in refs if item.get_first("name") == name)
                path = str(ref.get_first("blk"))
                raw_preset = member(active, path)
                assert raw_preset == package.read(f"presets/{name}.blk")
                preset = decode(raw_preset, active)
                mounts = {int(item.get_first("slot")): str(item.get_first("preset")) for item in preset["Weapon"]}
                assert mounts == old_mounts and tuple(mounts) == SLOTS
                native_counts, menu_counts, emitters = Counter(), Counter(), set()
                for index, option in mounts.items():
                    for payload in choice(slots[index], option)["Weapon"]:
                        native_counts[economics_key(payload.get_first("blk"))] += int(payload.get_first("bullets"))
                        if payload.get_first("trigger") == "aam":
                            emitters.add(str(payload.get_first("emitter")))
                    menu_counts.update({str(k): int(n) for k, (n,) in economy[index].get_first(option).items()})
                fixed = weapons.pop(name)[0]
                assert dict(menu_counts) == {str(k): int(n) for k, (n,) in fixed.get_first("sum_weapons").items()}
                assert native_counts == menu_counts and len(emitters) == 6
                assert ref.get("reqModification", []) == fixed.get("reqModification", [])
                evidence[unit][old_name] = {
                    "mounts": mounts, "equipment": dict(menu_counts),
                    "unlock": [str(req) for req in fixed.get("reqModification", [])],
                }
                refs.remove(ref)
            for index in SLOTS:
                added = {WINGTIP_CHOICE, CHOICE}
                if unit == BLOCK_52 and index in PIDS_SLOTS:
                    mixed = next(mounts[index] for n, mounts in presets.items() if n.endswith("_mixed_pids"))
                    added.update((PIDS_CHOICE, mixed))
                presets_here = slots[index]["WeaponPreset"]
                presets_here[:] = [entry for entry in presets_here if entry.get_first("name") not in added]
                for name in added:
                    economy[index].pop(name, None)
            for name in (OLD_WEAPON, OLD_DEFAULT, AESA_WEAPON):
                weapons.pop(component(name), None)
            assert current == original, unit
        assert active_menu == original_menu

        with (
            BinFile(lang_base) as base_lang_packed, VromfsFile(base_lang_packed) as base_lang,
            BinFile(root / "client/lang.vromfs.bin") as active_lang_packed, VromfsFile(active_lang_packed) as active_lang,
        ):
            previous, current = rows(member(base_lang, LANG_PATH)), rows(member(active_lang, LANG_PATH))
            additions = rows(package.read(LANG_SOURCE))
            additions.pop("<ID|readonly|noverify>")
            assert previous.keys().isdisjoint(additions)
            assert current == previous | additions
        return {"units": evidence, "localizationRows": len(additions), "packageId": ID}


if __name__ == "__main__":
    print(json.dumps(verify(*(Path(argument) for argument in sys.argv[1:])), ensure_ascii=False, indent=2))
