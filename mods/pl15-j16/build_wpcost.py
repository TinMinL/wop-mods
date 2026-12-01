"""Build char/wpcost.blk overlay for pl15_flankers 2.61.0.11 (all presets)."""
import io
import json
import sys
from copy import deepcopy
from pathlib import Path

GAME = Path(r"D:\WarThunderOffline\WarThunderOffline")
BASE = GAME / "data/client-base/2.61.0.11/aces.vromfs.bin"
PKG = Path(r"D:\WarThunderOffline\pl15-port\package\pl15_flankers")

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
from blk.binary.constructor import compose_slim_zst, compose_partial_fat_zst, serialize_fat_zst
from blk.types import DictSection, Int, Name, Str
from zstandard import ZstdCompressor

MOD_ID = "pl15_flankers"
PREFIX = f"mod_{MOD_ID}_"
COMPONENT = "rocketguns_cn_pl15"
UNLOCK = "cn_pl12"

DONOR = {"j_11b": "j_11b_pl_12", "j_15t": "j_15t_pl12", "j_16": "j_16_pl12"}
SINGLES = {
    "j_11b": [3, 4, 5, 6, 7, 8],
    "j_15t": [3, 4, 5, 6, 7, 8, 9, 10],
    "j_16": [2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
}
PRESETS = {
    "j_16": {
        "j_16": {"pl15": 10},
        "j16_14": {"pl15": 14},
        "j16_14_2": {"pl15": 14, "pl8": 2},
        "j16_16": {"pl15": 16},
        "j16_belly_16_2": {"pl15": 16, "pl8": 2},
        "j16_belly_18": {"pl15": 18},
    },
    "j_11b": {"j_11b": {"pl15": 6}},
    "j_15t": {"j_15t": {"pl15": 8}},
}
CHOICES = {
    unit: [(i, f"{PREFIX}{i}", 1) for i in slots]
    for unit, slots in SINGLES.items()
}
CHOICES["j_16"] += [
    (i, f"{PREFIX}heavy_{i}", 2) for i in (3, 5, 8, 10)
] + [
    (i, f"{PREFIX}outer_{i}", 1) for i in (1, 12)
] + [
    (i, f"{PREFIX}belly_{i}", 2) for i in (6, 7)
]


def put(block, key, value):
    block[Name.of(key)] = [value]


def main():
    char_base = GAME / "data/client-base/2.61.0.11/char.vromfs.bin"
    char_path = char_base if char_base.is_file() else GAME / "client/char.vromfs.bin"
    with BinFile(char_path) as packed:
        with VromfsFile(packed) as archive:
            buf = io.BytesIO()
            archive.unpack_into(Path("config/wpcost.blk"), buf)
            section = compose_slim_zst(archive.nm, io.BytesIO(buf.getvalue()), archive.dctx)

            for unit in SINGLES:
                unit_section = section.get_first(Name.of(unit))
                weapons = unit_section.get_first("weapons")
                donor = weapons.get_first("rocketguns_cn_pl12")
                if donor is None:
                    raise SystemExit(f"{unit}: rocketguns_cn_pl12 missing")
                if weapons.get_first(COMPONENT) is None:
                    weapons.add(Name.of(COMPONENT), deepcopy(donor))
                preset_donor = weapons.get_first(DONOR[unit])
                if preset_donor is None:
                    raise SystemExit(f"{unit}: {DONOR[unit]} missing")
                pl8_component = None
                pl8_preset = weapons.get_first("j_16_pl8b") if unit == "j_16" else None
                if pl8_preset is not None:
                    summary = pl8_preset.get_first("sum_weapons")
                    if summary is not None:
                        pl8_component = str(next(iter(summary.keys())))
                for suffix, counts in PRESETS[unit].items():
                    preset = deepcopy(preset_donor)
                    put(preset, "reqModification", Str(UNLOCK))
                    summary = preset.get_first("sum_weapons")
                    if summary is None:
                        summary = preset.add(Name.of("sum_weapons"), DictSection())
                    for key in list(summary.keys()):
                        summary.pop(key)
                    summary[Name.of(COMPONENT)] = [Int(counts["pl15"])]
                    if counts.get("pl8"):
                        if not pl8_component:
                            raise SystemExit("missing PL-8B component")
                        summary[Name.of(pl8_component)] = [Int(counts["pl8"])]
                    weapons.add(Name.of(f"{PREFIX}{suffix}"), preset)

                slots = weapons.get_first("custom_presets")["slot"]
                by_index = {int(s.get_first("index")): s for s in slots}
                for index, choice_name, count in CHOICES[unit]:
                    if index not in by_index:
                        raise SystemExit(f"{unit}: slot {index} missing")
                    choice = DictSection()
                    choice[Name.of(COMPONENT)] = [Int(count)]
                    by_index[index].add(Name.of(choice_name), choice)

                if unit == "j_16":
                    su_weapons = section.get_first("su_34").get_first("weapons")
                    kh_variants = {
                        "kh38ml": ("rocketguns_su_kh_38ml", "su_34_rocket_kh_38"),
                        "kh38mt": ("rocketguns_su_kh_38mt", "su_34_rocket_kh_38mt"),
                    }
                    for suffix, (component_name, donor_preset_name) in kh_variants.items():
                        component_donor = su_weapons.get_first(component_name)
                        preset_donor_kh = su_weapons.get_first(donor_preset_name)
                        if component_donor is None or preset_donor_kh is None:
                            raise SystemExit("su_34 Kh-38 wpcost donor missing")
                        component = deepcopy(component_donor)
                        component.pop(Name.of("reqModification"), None)
                        if weapons.get_first(component_name) is None:
                            weapons.add(Name.of(component_name), component)
                        preset_kh = deepcopy(preset_donor_kh)
                        preset_kh.pop(Name.of("reqModification"), None)
                        summary = preset_kh.get_first("sum_weapons")
                        if summary is None:
                            summary = preset_kh.add(Name.of("sum_weapons"), DictSection())
                        for key in list(summary.keys()):
                            summary.pop(key)
                        summary[Name.of(component_name)] = [Int(18)]
                        weapons.add(Name.of(f"{PREFIX}j16_{suffix}_18"), preset_kh)
                        for index in (2, 4, 9, 11):
                            choice = DictSection()
                            choice[Name.of(component_name)] = [Int(1)]
                            by_index[index].add(Name.of(f"{PREFIX}{suffix}_{index}"), choice)
                        for index in (1, 12):
                            choice = DictSection()
                            choice[Name.of(component_name)] = [Int(1)]
                            by_index[index].add(Name.of(f"{PREFIX}{suffix}_outer_{index}"), choice)
                        for index in (3, 5, 8, 10):
                            choice = DictSection()
                            choice[Name.of(component_name)] = [Int(2)]
                            by_index[index].add(Name.of(f"{PREFIX}{suffix}_heavy_{index}"), choice)
                        for index in (6, 7):
                            choice = DictSection()
                            choice[Name.of(component_name)] = [Int(2)]
                            by_index[index].add(Name.of(f"{PREFIX}{suffix}_belly_{index}"), choice)

            out = io.BytesIO()
            serialize_fat_zst(section, ZstdCompressor(), out)
            data = out.getvalue()
            (PKG / "char").mkdir(exist_ok=True)
            (PKG / "char" / "wpcost.blk").write_bytes(data)
            print("wpcost bytes", len(data), "type", data[0])

            back = compose_partial_fat_zst(io.BytesIO(data[1:]), archive.dctx)
            w = back.get_first("j_16").get_first("weapons")
            print("preset check", w.get_first(f"{PREFIX}j16_belly_18") is not None,
                  w.get_first(f"{PREFIX}j16_kh38ml_18") is not None,
                  w.get_first(f"{PREFIX}j16_kh38mt_18") is not None,
                  "component", w.get_first(COMPONENT) is not None)

    manifest_path = PKG / "mod.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["version"] = "2.1.0"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("manifest version", manifest["version"])


if __name__ == "__main__":
    main()
