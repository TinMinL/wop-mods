import io
import json
import sys
from pathlib import Path

GAME = Path(r"D:\WarThunderOffline\WarThunderOffline")
BASE = GAME / "data/client-base/2.61.0.11/aces.vromfs.bin"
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
from blk.binary.constructor import compose_slim_zst_dict

catalog = json.loads((GAME / "data/unit-catalog.json").read_text(encoding="utf-8-sig"))["units"]
units = [k for k, v in catalog.items() if v.get("country") == "country_china" and v.get("shopGroup") == "aviation"]

with BinFile(BASE) as packed:
    with VromfsFile(packed) as archive:
        for unit in units:
            try:
                buf = io.BytesIO()
                archive.unpack_into(Path(f"gamedata/flightmodels/{unit}.blk"), buf)
                section = compose_slim_zst_dict(archive.nm, io.BytesIO(buf.getvalue()), archive.dctx)
            except Exception:
                continue
            slots_block = section.get_first("WeaponSlots")
            if slots_block is None:
                continue
            hits = []
            for slot in slots_block["WeaponSlot"]:
                index = int(slot.get_first("index"))
                for preset in slot.get("WeaponPreset", []):
                    name = str(preset.get_first("name"))
                    weapons = preset.get("Weapon", [])
                    emitters = [str(w.get_first("emitter")) for w in weapons]
                    blks = [str(w.get_first("blk")) for w in weapons]
                    if "pl15" in name.lower() or any("pl15" in b.lower() for b in blks) or any("pft15" in e.lower() for e in emitters):
                        hits.append((index, name, emitters, blks))
            if hits:
                print("==", unit)
                for item in hits[:6]:
                    print("  ", item)
