import io
import json
import sys
from copy import deepcopy
from pathlib import Path

GAME = Path(r"D:\WarThunderOffline\WarThunderOffline")
PKG = Path(r"D:\WarThunderOffline\pl15-port\package_v23\pl15_flankers")
SRC = Path(r"D:\WarThunderOffline\pl15-port\package\pl15_flankers")
for relative in ("work/python-libs", "work/vromfs-tool/src", "work/blk-tool/src"):
    sys.path.insert(0, str(GAME / relative))

import construct as ct

_read, _write, _seek, _tell = ct.stream_read, ct.stream_write, ct.stream_seek, ct.stream_tell
ct.stream_read = lambda s, l, path="(vromfs)": _read(s, l, path)
ct.stream_write = lambda s, d, length=None, path="(vromfs)": _write(s, d, len(d) if length is None else length, path)
ct.stream_seek = lambda s, o, whence=0, path="(vromfs)": _seek(s, o, whence, path)
ct.stream_tell = lambda s, path="(vromfs)": _tell(s, path)

from blk.binary.constructor import compose_partial_fat_zst, serialize_fat_zst
from blk.types import DictSection, Int, Name, Str
from zstandard import ZstdCompressor, ZstdDecompressor

PREFIX = "mod_pl15_flankers_"
VARIANTS = {
    "pl15": ("rocketguns_cn_pl15", None),
    "kh38ml": ("rocketguns_su_kh_38ml", None),
    "kh38mt": ("rocketguns_su_kh_38mt", None),
    "pl12": ("rocketguns_cn_pl12", "cn_pl12"),
    "pl12a": ("rocketguns_cn_pl12a", "cn_pl12a"),
}
PRESETS = {
    "pl15": (("10", 10), ("18", 18), ("20", 20)),
    "kh38ml": (("10", 10), ("18", 18), ("20", 20)),
    "kh38mt": (("10", 10), ("18", 18), ("20", 20)),
}


def put(block, key, value):
    block[Name.of(key)] = [value]


def main():
    (PKG / "char").mkdir(parents=True, exist_ok=True)
    raw = (SRC / "char" / "wpcost.blk").read_bytes()
    section = compose_partial_fat_zst(io.BytesIO(raw[1:]), ZstdDecompressor())
    weapons = section.get_first("j_16").get_first("weapons")
    donor = weapons.get_first(f"{PREFIX}j_16")
    if donor is None:
        raise SystemExit("PL-15 10 preset missing")
    for variant, (component, unlock) in VARIANTS.items():
        if weapons.get_first(component) is None:
            base = weapons.get_first("rocketguns_cn_pl12")
            if base is None:
                raise SystemExit("PL-12 component missing")
            weapons.add(Name.of(component), deepcopy(base))
        for suffix, count in PRESETS.get(variant, ()):
            preset = deepcopy(donor)
            if unlock:
                put(preset, "reqModification", Str(unlock))
            else:
                preset.pop(Name.of("reqModification"), None)
            summary = preset.get_first("sum_weapons")
            for key in list(summary.keys()):
                summary.pop(key)
            summary[Name.of(component)] = [Int(count)]
            weapons.add(Name.of(f"{PREFIX}j16_{variant}_{suffix}"), preset)
    slots = weapons.get_first("custom_presets")["slot"]
    by_index = {int(s.get_first("index")): s for s in slots}
    for variant, (component, _) in VARIANTS.items():
        for index in range(2, 12):
            choice = DictSection(); choice[Name.of(component)] = [Int(1)]
            by_index[index].add(Name.of(f"{PREFIX}{variant}_{index}"), choice)
        for index in (5, 8, 6, 7):
            choice = DictSection(); choice[Name.of(component)] = [Int(2)]
            name = f"{PREFIX}{variant}_twin_{index}" if index in (5, 8) else f"{PREFIX}{variant}_belly_{index}"
            by_index[index].add(Name.of(name), choice)
        for index in (3, 10):
            choice = DictSection(); choice[Name.of(component)] = [Int(3)]
            by_index[index].add(Name.of(f"{PREFIX}{variant}_triple_{index}"), choice)
        for index in (1, 12):
            choice = DictSection(); choice[Name.of(component)] = [Int(1)]
            by_index[index].add(Name.of(f"{PREFIX}{variant}_outer_{index}"), choice)
    out = io.BytesIO()
    serialize_fat_zst(section, ZstdCompressor(), out)
    data = out.getvalue()
    (PKG / "char" / "wpcost.blk").write_bytes(data)
    print("wpcost", len(data), "type", data[0])


if __name__ == "__main__":
    main()
