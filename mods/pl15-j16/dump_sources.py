import io
import sys
from pathlib import Path

GAME = Path(r"D:\WarThunderOffline\WarThunderOffline")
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


def dump(section, indent="    "):
    for key in section.keys():
        vals = []
        for v in section[key]:
            if hasattr(v, "keys"):
                vals.append("{...}")
            else:
                vals.append(repr(v))
        print(f"{indent}{key}: {', '.join(vals)}")


with BinFile(GAME / "data/client-base/2.61.0.11/aces.vromfs.bin") as packed:
    with VromfsFile(packed) as archive:
        buf = io.BytesIO()
        archive.unpack_into(Path("gamedata/flightmodels/j_16.blk"), buf)
        section = compose_slim_zst_dict(archive.nm, io.BytesIO(buf.getvalue()), archive.dctx)
        slots = {int(s.get_first("index")): s for s in section.get_first("WeaponSlots")["WeaponSlot"]}
        for index, source in ((3, "250_3_x2_slot3"), (6, "pl12_slot6"), (7, "pl12_slot7"), (1, "pl8b_default_slot1"), (12, "pl8b_default_slot12")):
            station = slots[index]
            names = [str(p.get_first("name")) for p in station["WeaponPreset"]]
            print("slot", index, "has", source, source in names)
            block = next((p for p in station["WeaponPreset"] if str(p.get_first("name")) == source), None)
            if block is not None:
                print("  block:")
                dump(block, "    ")
                for w in block.get("Weapon", []):
                    print("    weapon:")
                    dump(w, "      ")
