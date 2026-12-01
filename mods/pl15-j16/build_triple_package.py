"""Build the pl15_flankers v1.5 (air.loadout) package for WOP 0.9.5 / 2.61.0.11."""
import io
import json
import sys
from copy import deepcopy
from pathlib import Path

GAME = Path(r"D:\WarThunderOffline\WarThunderOffline")
BASE = GAME / "data/client-base/2.61.0.11/aces.vromfs.bin"
OUT = Path(r"D:\WarThunderOffline\pl15-port")
PKG = OUT / "package_triple" / "pl15_flankers"

for relative in ("work/python-libs", "work/vromfs-tool/src", "work/blk-tool/src"):
    sys.path.insert(0, str(GAME / relative))

import construct as ct

_read, _write, _seek, _tell = ct.stream_read, ct.stream_write, ct.stream_seek, ct.stream_tell
ct.stream_read = lambda s, l, path="(vromfs)": _read(s, l, path)
ct.stream_write = lambda s, d, length=None, path="(vromfs)": _write(s, d, len(d) if length is None else length, path)
ct.stream_seek = lambda s, o, whence=0, path="(vromfs)": _seek(s, o, whence, path)
ct.stream_tell = lambda s, path="(vromfs)": _tell(s, path)

from vromfs.bin import BinFile
from vromfs.vromfs import VromfsFile
from blk.binary.constructor import InvNames, compose_slim_zst, compose_slim_zst_dict, serialize_slim_zst
from blk.types import DictSection, Float, Int, Name, Str
from zstandard import ZstdCompressor

MOD_ID = "pl15_flankers"
PREFIX = f"mod_{MOD_ID}_"
WEAPON = "gamedata/weapons/rocketguns/cn_pl15.blk"
PL8B = "gamedata/weapons/rocketguns/cn_pl8b_default.blk"
UNLOCK = "cn_pl12"

SINGLES = {
    "j_11b": {3: "pl12_slot3", 4: "pl12_slot4_default", 5: "pl12_slot5",
              6: "pl12_slot6", 7: "pl12_slot7_default", 8: "pl12_slot8"},
    "j_15t": {3: "pl12_slot3", 4: "pl12_slot4", 5: "pl12_slot5", 6: "pl12_slot6",
              7: "pl12_slot7", 8: "pl12_slot8", 9: "pl12_slot9", 10: "pl12_slot10"},
    "j_16": {2: "pl12_slot2", 3: "pl12_slot3", 4: "pl12_slot4", 5: "pl12_slot5",
             6: "pl12_slot6", 7: "pl12_slot7", 8: "pl12_slot8", 9: "pl12_slot9",
             10: "pl12_slot10", 11: "pl12_slot11"},
}

HEAVY = {3: "250_3_x2_slot3", 5: "250_3_x2_slot5", 8: "250_3_x2_slot8", 10: "250_3_x2_slot10"}
OUTER = {1: "pl8b_default_slot1", 12: "pl8b_default_slot12"}
BELLY = {
    6: dict(source="pl12_slot6", rack="twin_pylon_8",
            emitters=["pl_12_missile_015", "pl_12_missile_016"],
            show=["twin_pylon_8", "twin_pylon_8_pl12_launcher_1", "twin_pylon_8_pl12_launcher_2"],
            hide=["pylon_2_pl12_launcher"]),
    7: dict(source="pl12_slot7", rack="twin_pylon_1",
            emitters=["pl_12_missile_001", "pl_12_missile_002"],
            show=["twin_pylon_1", "twin_pylon_1_pl12_launcher_1", "twin_pylon_1_pl12_launcher_2"],
            hide=["pylon_1_pl12_launcher"]),
}


def put(block, key, value):
    block[Name.of(key)] = [value]


def clone_single(slot, source):
    added = deepcopy(source)
    put(added, "name", Str(f"{PREFIX}{slot}"))
    put(added, "reqModification", Str(UNLOCK))
    put(added.get_first("Weapon"), "blk", Str(WEAPON))
    return f"{PREFIX}{slot}", added


def clone_heavy(index, source):
    added = deepcopy(source)
    put(added, "name", Str(f"{PREFIX}heavy_{index}"))
    put(added, "reqModification", Str(UNLOCK))
    put(added, "iconType", Str("missile_type_b_air_to_air_midrange_group"))
    for weapon in added["Weapon"]:
        put(weapon, "blk", Str(WEAPON))
        put(weapon, "trigger", Str("aam"))
        weapon.pop(Name.of("machLimit"), None)
    return f"{PREFIX}heavy_{index}", added


def clone_outer(index, source):
    added = deepcopy(source)
    put(added, "name", Str(f"{PREFIX}outer_{index}"))
    put(added, "reqModification", Str(UNLOCK))
    put(added.get_first("Weapon"), "blk", Str(WEAPON))
    put(added.get_first("Weapon"), "trigger", Str("aam"))
    return f"{PREFIX}outer_{index}", added


def clone_belly(index, spec, source):
    added = deepcopy(source)
    put(added, "name", Str(f"{PREFIX}belly_{index}"))
    put(added, "reqModification", Str(UNLOCK))
    put(added, "iconType", Str("missile_type_b_air_to_air_midrange_group"))
    single = source.get_first("Weapon")
    mounts = []
    for offset, emitter in enumerate(spec["emitters"]):
        mount = deepcopy(single)
        put(mount, "emitter", Str(emitter))
        put(mount, "order", Int(index + offset * 12))
        put(mount, "blk", Str(WEAPON))
        put(mount, "trigger", Str("aam"))
        mount.pop(Name.of("machLimit"), None)
        mounts.append(mount)
    added[Name.of("Weapon")] = mounts
    show = added.get_first("ShowNodes")
    nodes = [n for n in show.get("node", []) if str(n) not in spec["hide"]]
    show[Name.of("node")] = nodes
    for node in spec["show"]:
        show.add(Name.of("node"), Str(node))
    hide = added.get_first("HideNodes")
    if hide is None:
        hide = DictSection()
        added.add(Name.of("HideNodes"), hide)
    for node in spec["hide"]:
        hide.add(Name.of("node"), Str(node))
    return f"{PREFIX}belly_{index}", added


def add_full(section, name, mounts, name_of_source):
    preset_path = f"gamedata/flightmodels/weaponpresets/{name}.blk"
    top = DictSection()
    for slot, preset in mounts:
        mount = DictSection()
        mount.add(Name.of("slot"), Int(slot))
        mount.add(Name.of("preset"), Str(preset))
        top.add(Name.of("Weapon"), mount)
    ref = DictSection()
    ref.add(Name.of("name"), Str(name))
    ref.add(Name.of("blk"), Str(preset_path))
    section.get_first("weapon_presets").add(Name.of("preset"), ref)
    return top


def build_unit(section, unit):
    slots = {int(s.get_first("index")): s for s in section.get_first("WeaponSlots")["WeaponSlot"]}
    choice_names = {}
    added = {}

    for index, source_name in SINGLES[unit].items():
        station = slots[index]
        source = next((p for p in station["WeaponPreset"] if str(p.get_first("name")) == source_name), None)
        if source is None:
            raise SystemExit(f"{unit}: {source_name} missing on slot {index}")
        name, block = clone_single(index, source)
        station.add(Name.of("WeaponPreset"), block)
        choice_names[(unit, index)] = name
        added[name] = block

    presets = {}
    if unit == "j_16":
        for index, source_name in HEAVY.items():
            station = slots[index]
            source = next((p for p in station["WeaponPreset"] if str(p.get_first("name")) == source_name), None)
            if source is None:
                raise SystemExit(f"j_16: {source_name} missing on slot {index}")
            name, block = clone_heavy(index, source)
            station.add(Name.of("WeaponPreset"), block)
            added[name] = block
        for index, source_name in OUTER.items():
            station = slots[index]
            source = next((p for p in station["WeaponPreset"] if str(p.get_first("name")) == source_name), None)
            if source is None:
                raise SystemExit(f"j_16: {source_name} missing on slot {index}")
            name, block = clone_outer(index, source)
            station.add(Name.of("WeaponPreset"), block)
            added[name] = block
        for index, spec in BELLY.items():
            station = slots[index]
            source = next((p for p in station["WeaponPreset"] if str(p.get_first("name")) == spec["source"]), None)
            if source is None:
                raise SystemExit(f"j_16: belly source missing on slot {index}")
            name, block = clone_belly(index, spec, source)
            station.add(Name.of("WeaponPreset"), block)
            added[name] = block

        bases = [2, 4, 9, 11]
        singles14 = [2, 4, 6, 7, 9, 11]
        heavy_mounts = [(i, f"{PREFIX}heavy_{i}") for i in HEAVY]
        belly_mounts = [(i, f"{PREFIX}belly_{i}") for i in BELLY]
        outer15 = [(i, f"{PREFIX}outer_{i}") for i in OUTER]
        pl8 = [(i, OUTER[i]) for i in OUTER]
        presets[f"{PREFIX}j_16"] = [(i, f"{PREFIX}{i}") for i in SINGLES["j_16"]]
        presets[f"{PREFIX}j16_14"] = [(i, f"{PREFIX}{i}") for i in singles14] + heavy_mounts
        presets[f"{PREFIX}j16_14_2"] = presets[f"{PREFIX}j16_14"] + pl8
        presets[f"{PREFIX}j16_16"] = presets[f"{PREFIX}j16_14"] + outer15
        presets[f"{PREFIX}j16_belly_16_2"] = [(i, f"{PREFIX}{i}") for i in bases] + heavy_mounts + belly_mounts + pl8
        presets[f"{PREFIX}j16_belly_18"] = [(i, f"{PREFIX}{i}") for i in bases] + heavy_mounts + belly_mounts + outer15

        # Kh-38ML / Kh-38MT：沿用同样的 18 个挂点，武器改为 atgm 触发组。
        kh_variants = {
            "kh38ml": ("gamedata/weapons/rocketguns/su_kh_38ml.blk", "guided_bomb_green"),
            "kh38mt": ("gamedata/weapons/rocketguns/su_kh_38mt.blk", "guided_bomb_grey"),
        }
        for suffix, (weapon_path, icon) in kh_variants.items():
            kh_choice = {}

            def kh_block(source_block, new_name, station_index):
                block = deepcopy(source_block)
                put(block, "name", Str(new_name))
                block.pop(Name.of("reqModification"), None)
                put(block, "iconType", Str(icon))
                for weapon in block["Weapon"]:
                    put(weapon, "blk", Str(weapon_path))
                    put(weapon, "trigger", Str("atgm"))
                    weapon.pop(Name.of("machLimit"), None)
                slots[station_index].add(Name.of("WeaponPreset"), block)
                return block

            for index in (2, 4, 9, 11):
                name = f"{PREFIX}{suffix}_{index}"
                kh_block(added[f"{PREFIX}{index}"], name, index)
                kh_choice[index] = name
            for index in HEAVY:
                name = f"{PREFIX}{suffix}_heavy_{index}"
                kh_block(added[f"{PREFIX}heavy_{index}"], name, index)
                kh_choice[index] = name
            for index in BELLY:
                name = f"{PREFIX}{suffix}_belly_{index}"
                kh_block(added[f"{PREFIX}belly_{index}"], name, index)
                kh_choice[index] = name
            for index in OUTER:
                name = f"{PREFIX}{suffix}_outer_{index}"
                kh_block(added[f"{PREFIX}outer_{index}"], name, index)
                kh_choice[index] = name
            presets[f"{PREFIX}j16_{suffix}_18"] = [(i, kh_choice[i]) for i in range(1, 13)]

        # 三联炸弹适配器：3 / 10 号挂点
        triple_blocks = {}
        triple_choice = {}
        for index, pylon, emitters in (
            (3, "pylon_3", ("pylon_3_ch_lgb_gb250_mod_ik_001", "pylon_3_ch_lgb_gb250_mod_ik_002", "pylon_3_ch_lgb_gb250_mod_ik_003")),
            (10, "pylon_4", ("pylon_3_ch_lgb_gb250_mod_ik_004", "pylon_3_ch_lgb_gb250_mod_ik_005", "pylon_3_ch_lgb_gb250_mod_ik_006")),
        ):
            source_block = added[f"{PREFIX}{index}"]
            block = deepcopy(source_block)
            put(block, "name", Str(f"{PREFIX}triple_{index}"))
            put(block, "reqModification", Str(UNLOCK))
            put(block, "iconType", Str("missile_air_to_uni_middle_x3"))
            single = source_block.get_first("Weapon")
            mounts = []
            for j, emitter in enumerate(emitters):
                weapon = deepcopy(single)
                put(weapon, "emitter", Str(emitter))
                put(weapon, "order", Int(index + j * 12))
                mounts.append(weapon)
            block[Name.of("Weapon")] = mounts
            show = block.get_first("ShowNodes")
            old_nodes = [str(n) for n in show.get("node", [])]
            show[Name.of("node")] = [Str(pylon)]
            hide = block.get_first("HideNodes")
            if hide is None:
                hide = DictSection()
                block.add(Name.of("HideNodes"), hide)
            for node in old_nodes:
                if node != pylon:
                    hide.add(Name.of("node"), Str(node))
            for node in (f"{pylon}_ch_triple_bomb_adapter_01", f"{pylon}_ch_triple_bomb_adapter"):
                show.add(Name.of("node"), Str(node))
            slots[index].add(Name.of("WeaponPreset"), block)
            triple_blocks[index] = block
            triple_choice[index] = f"{PREFIX}triple_{index}"

        triple_mounts = [(i, triple_choice.get(i, f"{PREFIX}{i}")) for i in range(2, 12)]
        presets[f"{PREFIX}j16_triple_14"] = triple_mounts
        presets[f"{PREFIX}j16_triple_16"] = triple_mounts + [(i, f"{PREFIX}outer_{i}") for i in (1, 12)]

        # 三联 Kh-38ML / MT：同样的 3/10 适配器，武器换成 Kh-38
        for suffix, (weapon_path, icon) in kh_variants.items():
            kh_triple_choice = {}
            for index in (3, 10):
                block = deepcopy(triple_blocks[index])
                put(block, "name", Str(f"{PREFIX}{suffix}_triple_{index}"))
                block.pop(Name.of("reqModification"), None)
                put(block, "iconType", Str("missile_air_to_uni_middle_x3"))
                for weapon in block["Weapon"]:
                    put(weapon, "blk", Str(weapon_path))
                    put(weapon, "trigger", Str("atgm"))
                    weapon.pop(Name.of("machLimit"), None)
                slots[index].add(Name.of("WeaponPreset"), block)
                kh_triple_choice[index] = f"{PREFIX}{suffix}_triple_{index}"
            kh_mounts = [(i, kh_triple_choice.get(i, f"{PREFIX}{suffix}_{i}")) for i in range(2, 12)]
            presets[f"{PREFIX}j16_{suffix}_triple_14"] = kh_mounts
            presets[f"{PREFIX}j16_{suffix}_triple_16"] = kh_mounts + [(i, f"{PREFIX}{suffix}_outer_{i}") for i in (1, 12)]

        # 2-11 号隐藏双联：20 发预设（外观可能仍是单挂，见 README）
        twin_choice = {}
        for index in range(2, 12):
            source_block = added[f"{PREFIX}{index}"]
            block = deepcopy(source_block)
            put(block, "name", Str(f"{PREFIX}twin_{index}"))
            put(block, "reqModification", Str(UNLOCK))
            put(block, "iconType", Str("missile_type_b_air_to_air_midrange_group"))
            single = source_block.get_first("Weapon")
            mounts = []
            for j, emitter in enumerate((f"pylon_{index}_ch_pft15_launcher_1", f"pylon_{index}_ch_pft15_launcher_2")):
                weapon = deepcopy(single)
                put(weapon, "emitter", Str(emitter))
                put(weapon, "order", Int(index + j * 12))
                mounts.append(weapon)
            block[Name.of("Weapon")] = mounts
            show = block.get_first("ShowNodes")
            old_nodes = [str(n) for n in show.get("node", [])]
            hide = block.get_first("HideNodes")
            if hide is None:
                hide = DictSection()
                block.add(Name.of("HideNodes"), hide)
            for node in old_nodes:
                if node != f"pylon_{index}":
                    hide.add(Name.of("node"), Str(node))
            slots[index].add(Name.of("WeaponPreset"), block)
            twin_choice[index] = f"{PREFIX}twin_{index}"
        presets[f"{PREFIX}j16_twin_20"] = [(i, twin_choice[i]) for i in range(2, 12)]
    else:
        presets[f"{PREFIX}{unit}"] = [(i, f"{PREFIX}{i}") for i in SINGLES[unit]]

    built = {}
    for name, mounts in presets.items():
        built[name] = add_full(section, name, mounts, unit)
    return built, choice_names


def main():
    PKG.mkdir(parents=True, exist_ok=True)
    (PKG / "native").mkdir(exist_ok=True)
    (PKG / "presets").mkdir(exist_ok=True)

    built_units = {}
    with BinFile(BASE) as packed:
        with VromfsFile(packed) as archive:
            dctx = archive.dctx
            base_len = len(archive.nm)
            for unit in SINGLES:
                buf = io.BytesIO()
                archive.unpack_into(Path(f"gamedata/flightmodels/{unit}.blk"), buf)
                section = compose_slim_zst_dict(archive.nm, io.BytesIO(buf.getvalue()), dctx)
                presets, choices = build_unit(section, unit)
                built_units[unit] = (section, presets)

            inv = InvNames(archive.nm)
            cctx = ZstdCompressor()
            for unit, (section, presets) in built_units.items():
                out = io.BytesIO()
                serialize_slim_zst(section, inv, cctx, out)
                (PKG / "native" / f"{unit}.blk").write_bytes(out.getvalue())
                for name, preset in presets.items():
                    pbuf = io.BytesIO()
                    serialize_slim_zst(preset, inv, cctx, pbuf)
                    (PKG / "presets" / f"{name}.blk").write_bytes(pbuf.getvalue())

            names_seq = [None] * len(inv)
            for name, index in inv.items():
                names_seq[index] = name
            added_names = [str(names_seq[i]) for i in range(base_len, len(names_seq))]

            for unit, (section, presets) in built_units.items():
                raw = (PKG / "native" / f"{unit}.blk").read_bytes()
                back = compose_slim_zst(names_seq, io.BytesIO(raw), dctx)
                refs = {str(e.get_first("name")) for e in back.get_first("weapon_presets")["preset"]}
                for name in presets:
                    assert name in refs, (unit, name)

    manifest = {
        "specVersion": 1,
        "apiVersion": 1,
        "id": MOD_ID,
        "name": "J-11B / J-15T / J-16 PL-15 挂载",
        "version": "2.2.0",
        "description": "实验版：J-16 3/10 号挂点三联（PL-15 与 Kh-38ML/MT），2-11 号双联 20 发预设；保留 2.1 的机腹与 Kh-38 预设。",
        "defaultEnabled": False,
        "requires": {"clientVersion": "2.61.0.11", "framework": ">=1.2 <2.0"},
        "capabilities": ["air.loadout", "char.wpcost"],
        "wpcost": "char/wpcost.blk",
        "weaponPresets": [
            {"source": f"presets/{path.name}",
             "target": f"gamedata/flightmodels/weaponpresets/{path.name}"}
            for path in sorted((PKG / "presets").glob("*.blk"))
        ],
        "loadouts": {
            "units": {
                unit: {"nativeFile": f"native/{unit}.blk", "presets": sorted(built_units[unit][1].keys())}
                for unit in SINGLES
            }
        },
        "names": added_names,
    }
    (PKG / "mod.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("built", PKG, "added names", len(added_names))
    for unit in SINGLES:
        print(unit, "unit", (PKG / "native" / f"{unit}.blk").stat().st_size,
              "presets", len(built_units[unit][1]))
    print("preset files", len(list((PKG / 'presets').glob('*.blk'))))


if __name__ == "__main__":
    main()
