import io
import json
import sys
from copy import deepcopy
from pathlib import Path

GAME = Path(r"D:\WarThunderOffline\WarThunderOffline")
PKG = Path(r"D:\WarThunderOffline\pl15-port\package_twin\pl15_flankers")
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
COMPONENT = "rocketguns_cn_pl15"


def put(block, key, value):
    block[Name.of(key)] = [value]


def main():
    PKG.mkdir(parents=True, exist_ok=True)
    (PKG / "char").mkdir(exist_ok=True)
    # start from the 2.1 wpcost, then add twin entries
    raw = (SRC / "char" / "wpcost.blk").read_bytes()
    section = compose_partial_fat_zst(io.BytesIO(raw[1:]), ZstdDecompressor())

    unit = section.get_first("j_16")
    weapons = unit.get_first("weapons")
    donor = weapons.get_first(f"{PREFIX}j_16")
    if donor is None:
        raise SystemExit("j_16 10-round PL-15 preset missing")

    for suffix, count in (("j16_twin_20", 20),):
        preset = deepcopy(donor)
        put(preset, "reqModification", Str("cn_pl12"))
        summary = preset.get_first("sum_weapons")
        for key in list(summary.keys()):
            summary.pop(key)
        summary[Name.of(COMPONENT)] = [Int(count)]
        weapons.add(Name.of(f"{PREFIX}{suffix}"), preset)

    slots = weapons.get_first("custom_presets")["slot"]
    by_index = {int(s.get_first("index")): s for s in slots}
    for index in range(2, 12):
        choice = DictSection()
        choice[Name.of(COMPONENT)] = [Int(2)]
        by_index[index].add(Name.of(f"{PREFIX}twin_{index}"), choice)

    out = io.BytesIO()
    serialize_fat_zst(section, ZstdCompressor(), out)
    data = out.getvalue()
    (PKG / "char" / "wpcost.blk").write_bytes(data)
    print("wpcost bytes", len(data), "type", data[0])

    back = compose_partial_fat_zst(io.BytesIO(data[1:]), ZstdDecompressor())
    w = back.get_first("j_16").get_first("weapons")
    print("twin presets", w.get_first(f"{PREFIX}j16_twin_20") is not None,
          w.get_first(f"{PREFIX}j16_twin_24") is not None)


if __name__ == "__main__":
    main()
