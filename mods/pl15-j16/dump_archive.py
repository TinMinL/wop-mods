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
from blk.binary.constructor import compose_slim_zst_dict

with BinFile(ROOT / "client/aces.vromfs.bin") as packed:
    with VromfsFile(packed) as archive:
        for unit in ("j_16", "j_11b"):
            buf = io.BytesIO()
            archive.unpack_into(Path(f"gamedata/flightmodels/{unit}.blk"), buf)
            raw = buf.getvalue()
            section = compose_slim_zst_dict(archive.nm, io.BytesIO(raw), archive.dctx)
            wp = section.get_first("weapon_presets")
            presets = wp["preset"]
            print(unit, "archive bytes", len(raw), "presets", len(presets))
            for entry in presets[:5]:
                print("   ", str(entry.get_first("name")), "->", str(entry.get_first("blk")))
