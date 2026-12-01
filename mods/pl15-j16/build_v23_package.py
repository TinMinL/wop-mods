"""Build pl15 v2.3: visible-rack presets only (triple 3/10, bomb twins 5/8,
belly twins 6/7, singles elsewhere), plus PL-12/PL-12A per-slot options."""
import io
import json
import sys
from copy import deepcopy
from pathlib import Path

GAME = Path(r"D:\WarThunderOffline\WarThunderOffline")
BASE = GAME / "data/client-base/2.61.0.11/aces.vromfs.bin"
OUT = Path(r"D:\WarThunderOffline\pl15-port")
PKG = OUT / "package_v23" / "pl15_flankers"

sys.path.insert(0, str(OUT))
import build_package as bp
from blk.types import DictSection, Int, Name, Str

PREFIX = "mod_pl15_flankers_"
VARIANTS = {
    "pl15": dict(weapon="gamedata/weapons/rocketguns/cn_pl15.blk", unlock="cn_pl12",
                 single="missile_type_s_air_to_air_midrange",
                 twin="missile_type_s_air_to_air_midrange_group",
                 triple="missile_type_s_air_to_air_midrange_group_x3",
                 component="rocketguns_cn_pl15", trigger="aam"),
    "kh38ml": dict(weapon="gamedata/weapons/rocketguns/su_kh_38ml.blk", unlock=None,
                   single="missile_air_to_uni_smal",
                   twin="missile_air_to_uni_smal_group",
                   triple="missile_air_to_uni_smal_x3",
                   component="rocketguns_su_kh_38ml", trigger="atgm"),
    "kh38mt": dict(weapon="gamedata/weapons/rocketguns/su_kh_38mt.blk", unlock=None,
                   single="missile_air_to_uni_large",
                   twin="missile_air_to_uni_large_group",
                   triple="missile_air_to_uni_large_x3",
                   component="rocketguns_su_kh_38mt", trigger="atgm"),
    "pl12": dict(weapon="gamedata/weapons/rocketguns/cn_pl12.blk", unlock="cn_pl12",
                 single="missile_type_b_air_to_air_midrange",
                 twin="missile_type_s_air_to_air_midrange_group",
                 triple="missile_type_s_air_to_air_midrange_group_x3",
                 component="rocketguns_cn_pl12", trigger="aam"),
    "pl12a": dict(weapon="gamedata/weapons/rocketguns/cn_pl12a.blk", unlock="cn_pl12a",
                  single="missile_type_f_air_to_air_midrange",
                  twin="missile_type_s_air_to_air_midrange_group",
                  triple="missile_type_s_air_to_air_midrange_group_x3",
                  component="rocketguns_cn_pl12a", trigger="aam"),
}

BELLY = {6: ("twin_pylon_8", ["pl_12_missile_015", "pl_12_missile_016"],
             ["twin_pylon_8", "twin_pylon_8_pl12_launcher_1", "twin_pylon_8_pl12_launcher_2"], ["pylon_2_pl12_launcher"]),
         7: ("twin_pylon_1", ["pl_12_missile_001", "pl_12_missile_002"],
             ["twin_pylon_1", "twin_pylon_1_pl12_launcher_1", "twin_pylon_1_pl12_launcher_2"], ["pylon_1_pl12_launcher"])}
BOMB = {5: ("250_3_x2_slot5", ["pylon_9_china_gp_250_3_001", "pylon_9_china_gp_250_3_002"]),
        8: ("250_3_x2_slot8", ["pylon_10_china_gp_250_3_002", "pylon_10_china_gp_250_3_001"])}
TRIPLE = {3: ("pylon_3", ["pylon_3_ch_lgb_gb250_mod_ik_001", "pylon_3_ch_lgb_gb250_mod_ik_002", "pylon_3_ch_lgb_gb250_mod_ik_003"],
              "pylon_3_ch_triple_bomb_adapter"),
          10: ("pylon_4", ["pylon_3_ch_lgb_gb250_mod_ik_004", "pylon_3_ch_lgb_gb250_mod_ik_005", "pylon_3_ch_lgb_gb250_mod_ik_006"],
               "pylon_4_ch_triple_bomb_adapter")}


def put(block, key, value):
    block[Name.of(key)] = [value]


def apply_weapon(weapon, spec):
    put(weapon, "blk", Str(spec["weapon"]))
    put(weapon, "trigger", Str(spec["trigger"]))
    weapon.pop(Name.of("machLimit"), None)
    return weapon


def make_single(slot, source, spec, name):
    block = deepcopy(source)
    put(block, "name", Str(name))
    put(block, "iconType", Str(spec["single"]))
    if spec["unlock"]:
        put(block, "reqModification", Str(spec["unlock"]))
    else:
        block.pop(Name.of("reqModification"), None)
    apply_weapon(block.get_first("Weapon"), spec)
    return block


def make_multi(source, spec, name, emitters, icon, show_add, hide_add):
    block = deepcopy(source)
    put(block, "name", Str(name))
    put(block, "iconType", Str(icon))
    if spec["unlock"]:
        put(block, "reqModification", Str(spec["unlock"]))
    else:
        block.pop(Name.of("reqModification"), None)
    single = source.get_first("Weapon")
    mounts = []
    for j, emitter in enumerate(emitters):
        weapon = deepcopy(single)
        apply_weapon(weapon, spec)
        put(weapon, "emitter", Str(emitter))
        put(weapon, "order", Int(j + 1))
        mounts.append(weapon)
    block[Name.of("Weapon")] = mounts
    show = block.get_first("ShowNodes")
    if show is None:
        show = DictSection()
        block.add(Name.of("ShowNodes"), show)
    old_nodes = [str(n) for n in show.get("node", [])]
    show[Name.of("node")] = [Str(n) for n in old_nodes if n not in hide_add]
    for node in show_add:
        show.add(Name.of("node"), Str(node))
    if hide_add:
        hide = block.get_first("HideNodes")
        if hide is None:
            hide = DictSection()
            block.add(Name.of("HideNodes"), hide)
        for node in hide_add:
            hide.add(Name.of("node"), Str(node))
    return block


def add_preset(section, name, mounts):
    top = DictSection()
    for slot, preset in mounts:
        mount = DictSection()
        mount.add(Name.of("slot"), Int(slot))
        mount.add(Name.of("preset"), Str(preset))
        top.add(Name.of("Weapon"), mount)
    ref = DictSection()
    ref.add(Name.of("name"), Str(name))
    ref.add(Name.of("blk"), Str(f"gamedata/flightmodels/weaponpresets/{name}.blk"))
    section.get_first("weapon_presets").add(Name.of("preset"), ref)
    return top


def main():
    PKG.mkdir(parents=True, exist_ok=True)
    (PKG / "native").mkdir(exist_ok=True)
    (PKG / "presets").mkdir(exist_ok=True)
    built_units = {}
    with bp.BinFile(BASE) as packed:
        with bp.VromfsFile(packed) as archive:
            dctx = archive.dctx
            base_len = len(archive.nm)
            buf = io.BytesIO()
            archive.unpack_into(Path("gamedata/flightmodels/j_16.blk"), buf)
            section = bp.compose_slim_zst_dict(archive.nm, io.BytesIO(buf.getvalue()), dctx)
            slots = {int(s.get_first("index")): s for s in section.get_first("WeaponSlots")["WeaponSlot"]}
            outer_source = {}
            for slot in (1, 12):
                outer_source[slot] = next(p for p in slots[slot]["WeaponPreset"] if str(p.get_first("name")) == f"pl8b_default_slot{slot}")
            source_single = {}
            for index in range(2, 12):
                source_single[index] = next(p for p in slots[index]["WeaponPreset"] if str(p.get_first("name")) == f"pl12_slot{index}" or str(p.get_first("name")).startswith(f"pl12_slot{index}"))
            bomb_source = {i: next(p for p in slots[i]["WeaponPreset"] if str(p.get_first("name")) == BOMB[i][0]) for i in BOMB}
            choices = {}
            presets = {}
            for variant, spec in VARIANTS.items():
                names = {}
                for index in range(2, 12):
                    name = f"{PREFIX}{variant}_{index}"
                    block = make_single(index, source_single[index], spec, name)
                    slots[index].add(Name.of("WeaponPreset"), block)
                    names.setdefault("single", {})[index] = name
                for index, (_, emitters) in BOMB.items():
                    name = f"{PREFIX}{variant}_twin_{index}"
                    block = make_multi(bomb_source[index], spec, name, emitters, spec["twin"],
                                       [f"pylon_{9 if index == 5 else 10}"], [])
                    slots[index].add(Name.of("WeaponPreset"), block)
                    names.setdefault("twin", {})[index] = name
                for index, (rack, emitters, show_add, hide_add) in BELLY.items():
                    name = f"{PREFIX}{variant}_belly_{index}"
                    block = make_multi(source_single[index], spec, name, emitters, spec["twin"], show_add, hide_add)
                    slots[index].add(Name.of("WeaponPreset"), block)
                    names.setdefault("belly", {})[index] = name
                for index, (pylon, emitters, adapter) in TRIPLE.items():
                    name = f"{PREFIX}{variant}_triple_{index}"
                    block = make_multi(source_single[index], spec, name, emitters, spec["triple"],
                                       [f"{adapter}_01", adapter], [])
                    slots[index].add(Name.of("WeaponPreset"), block)
                    names.setdefault("triple", {})[index] = name
                for index in (1, 12):
                    name = f"{PREFIX}{variant}_outer_{index}"
                    block = make_single(index, outer_source[index], spec, name)
                    slots[index].add(Name.of("WeaponPreset"), block)
                    names.setdefault("outer", {})[index] = name
                choices[variant] = names
                if variant in ("pl15", "kh38ml", "kh38mt"):
                    base = [(i, names["single"][i]) for i in range(2, 12)]
                    mid = [(i, names["triple"][i] if i in TRIPLE else names["twin"][i] if i in BOMB else names["single"][i]) for i in range(2, 12)] + [(i, names["outer"][i]) for i in (1, 12)]
                    full = [(i, names["triple"][i] if i in TRIPLE else names["twin"][i] if i in BOMB else names["belly"][i] if i in BELLY else names["single"][i]) for i in range(2, 12)] + [(i, names["outer"][i]) for i in (1, 12)]
                    presets[f"{PREFIX}j16_{variant}_10"] = base
                    presets[f"{PREFIX}j16_{variant}_18"] = mid
                    presets[f"{PREFIX}j16_{variant}_20"] = full
            preset_sections = {name: add_preset(section, name, mounts) for name, mounts in presets.items()}
            inv = bp.InvNames(archive.nm)
            cctx = bp.ZstdCompressor()
            out = io.BytesIO()
            bp.serialize_slim_zst(section, inv, cctx, out)
            (PKG / "native" / "j_16.blk").write_bytes(out.getvalue())
            for name, preset in preset_sections.items():
                pbuf = io.BytesIO()
                bp.serialize_slim_zst(preset, inv, cctx, pbuf)
                (PKG / "presets" / f"{name}.blk").write_bytes(pbuf.getvalue())
            names_seq = [None] * len(inv)
            for name, index in inv.items():
                names_seq[index] = name
            added = [str(names_seq[i]) for i in range(base_len, len(names_seq))]
            # j_11b / j_15t keep their simple presets
            for unit in ("j_11b", "j_15t"):
                ubuf = io.BytesIO()
                archive.unpack_into(Path(f"gamedata/flightmodels/{unit}.blk"), ubuf)
                usec = bp.compose_slim_zst_dict(archive.nm, io.BytesIO(ubuf.getvalue()), dctx)
                built_units[unit] = usec
            # serialize j_16 already done; j_11b/j_15t unchanged overlay not needed
    manifest = {
        "specVersion": 1, "apiVersion": 1, "id": "pl15_flankers",
        "name": "J-16 满配实验（三联/双联）", "version": "2.3.0",
        "description": "仅保留满配/最小预设：PL-15 10/18/20，Kh-38ML/MT 10/18/20；另含 PL-12/PL-12A 单槽三联/双联选项。",
        "defaultEnabled": False,
        "requires": {"clientVersion": "2.61.0.11", "framework": ">=1.2 <2.0"},
        "capabilities": ["air.loadout", "char.wpcost"], "wpcost": "char/wpcost.blk",
        "weaponPresets": [{"source": f"presets/{p.name}", "target": f"gamedata/flightmodels/weaponpresets/{p.name}"} for p in sorted((PKG / 'presets').glob('*.blk'))],
        "loadouts": {"units": {"j_16": {"nativeFile": "native/j_16.blk", "presets": sorted(presets.keys())}}},
        "names": added,
    }
    (PKG / "mod.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("built", PKG, "names", len(added), "presets", len(presets))
    for name in sorted(presets):
        print(" ", name)


if __name__ == "__main__":
    main()
