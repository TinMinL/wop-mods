"""Inventory base J-11B / J-15T / J-16 BLKs for the pl15 v1.5 port (read-only)."""
import io
import sys
from pathlib import Path

ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
for relative in ("work/python-libs", "work/vromfs-tool/src", "work/blk-tool/src"):
    sys.path.insert(0, str(ROOT / relative))

import construct as ct

_read, _write, _seek, _tell = ct.stream_read, ct.stream_write, ct.stream_seek, ct.stream_tell
ct.stream_read = lambda s, l, path="(vromfs)": _read(s, l, path)
ct.stream_write = lambda s, d, length=None, path="(vromfs)": _write(s, d, len(d) if length is None else length, path)
ct.stream_seek = lambda s, o, whence=0, path="(vromfs)": _seek(s, o, whence, path)
ct.stream_tell = lambda s, path="(vromfs)": _tell(s, path)

from vromfs.bin import BinFile
from vromfs.vromfs import VromfsFile
from blk.binary.constructor import (compose_fat, compose_partial_fat_zst, compose_slim,
                                    compose_slim_zst, compose_slim_zst_dict)

ARCHIVE = ROOT / "client/aces.vromfs.bin"
PATCHES = ROOT / "work/patches/aces.vromfs.bin/gamedata/flightmodels"
UNITS = ["j_11b", "j_15t", "j_16"]


def decode(raw, names, dctx):
    kind = raw[0]
    stream = io.BytesIO(raw)
    if kind == 1:
        return compose_fat(stream)
    if kind == 2:
        return compose_partial_fat_zst(stream, dctx)
    if kind == 3:
        return compose_slim(names, stream)
    if kind == 4:
        return compose_slim_zst(names, stream, dctx)
    if kind == 5:
        return compose_slim_zst_dict(names, stream, dctx)
    raise ValueError(f"unknown blk type {kind}")


def dump_section(section, indent="    "):
    for key in section.keys():
        values = section[key]
        text = []
        for value in values:
            if hasattr(value, "keys"):
                text.append("{...}")
            else:
                text.append(repr(value))
        print(f"{indent}{key}: {', '.join(text)}")


with BinFile(ARCHIVE) as packed:
    with VromfsFile(packed) as archive:
        names, dctx = archive.nm, archive.dctx
        for unit in UNITS:
            raw = (PATCHES / f"{unit}.blk").read_bytes()
            section = decode(raw, names, dctx)
            slots = section.get_first("WeaponSlots")["WeaponSlot"]
            print(f"== {unit} type={raw[0]} bytes={len(raw)} slots={len(slots)}")
            for slot in slots:
                index = int(slot.get_first("index"))
                presets = [str(p.get_first("name")) for p in slot["WeaponPreset"]]
                pl12 = [p for p in presets if "pl12" in p.lower()]
                print(f"  slot {index:2d}: {len(presets):2d} presets; pl12={pl12}")
            wp = section.get_first("weapon_presets")
            entries = wp["preset"] if wp else []
            print(f"  weapon_presets: {len(entries)}")
            for entry in entries[:8]:
                print(f"    - {str(entry.get_first('name'))} -> {str(entry.get_first('blk'))}")
            if unit == "j_16":
                slot = slots[2]
                print("  j_16 slot index", int(slot.get_first("index")), "sample preset:")
                for preset in slot["WeaponPreset"][:2]:
                    dump_section(preset)
