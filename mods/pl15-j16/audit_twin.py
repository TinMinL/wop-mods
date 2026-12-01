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


def load_unit(archive, unit):
    buf = io.BytesIO()
    archive.unpack_into(Path(f"gamedata/flightmodels/{unit}.blk"), buf)
    return compose_slim_zst_dict(archive.nm, io.BytesIO(buf.getvalue()), archive.dctx)


def nodes(section):
    return {int(s.get_first("index")): s for s in section.get_first("WeaponSlots")["WeaponSlot"]}


with BinFile(BASE) as packed:
    with VromfsFile(packed) as archive:
        for unit in ("j_15t", "j_16"):
            sec = load_unit(archive, unit)
            print(f"===== {unit}")
            for index, slot in nodes(sec).items():
                for preset in slot["WeaponPreset"]:
                    name = str(preset.get_first("name"))
                    if "x2" not in name.lower() and "twin" not in name.lower():
                        continue
                    weapons = preset.get("Weapon", [])
                    blks = [str(w.get_first("blk")) for w in weapons]
                    if not any("pl12" in b.lower() for b in blks):
                        continue
                    print(f"  slot {index} preset {name} icon={preset.get_first('iconType')} req={preset.get_first('reqModification')}")
                    for w in weapons:
                        print(f"    emitter={w.get_first('emitter')} blk={w.get_first('blk')} bullets={w.get_first('bullets')} order={w.get_first('order')}")
                    for key in ("ShowNodes", "HideNodes"):
                        block = preset.get_first(key)
                        if block is not None:
                            print(f"    {key}: {[str(n) for n in block.get('node', [])]}")
