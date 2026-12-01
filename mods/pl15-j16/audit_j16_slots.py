import io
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

with BinFile(BASE) as packed:
    with VromfsFile(packed) as archive:
        buf = io.BytesIO()
        archive.unpack_into(Path("gamedata/flightmodels/j_16.blk"), buf)
        sec = compose_slim_zst_dict(archive.nm, io.BytesIO(buf.getvalue()), archive.dctx)
        for slot in sec.get_first("WeaponSlots")["WeaponSlot"]:
            index = int(slot.get_first("index"))
            if index not in (3, 10):
                continue
            print("slot", index)
            for preset in slot["WeaponPreset"]:
                name = str(preset.get_first("name"))
                if not name.startswith("pl12"):
                    continue
                weapons = preset.get("Weapon", [])
                print("  ", name, [str(w.get_first("emitter")) for w in weapons],
                      [str(w.get_first("blk")) for w in weapons])
                for key in ("ShowNodes", "HideNodes"):
                    block = preset.get_first(key)
                    if block is not None:
                        print("     ", key, [str(n) for n in block.get("node", [])])
