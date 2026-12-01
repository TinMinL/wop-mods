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
from blk.binary.constructor import InvNames, compose_slim_zst_dict, serialize_slim_zst
from zstandard import ZstdCompressor

with BinFile(GAME / "client/aces.vromfs.bin") as packed:
    with VromfsFile(packed) as archive:
        base_len = len(archive.nm)
        for unit in ("j_16", "j_11b", "j_15t"):
            buf = io.BytesIO()
            archive.unpack_into(Path(f"gamedata/flightmodels/{unit}.blk"), buf)
            section = compose_slim_zst_dict(archive.nm, io.BytesIO(buf.getvalue()), archive.dctx)
            inv = InvNames(archive.nm)
            out = io.BytesIO()
            serialize_slim_zst(section, inv, ZstdCompressor(), out)
            added = [str(n) for n, i in inv.items() if i >= base_len]
            print(unit, "base", base_len, "added", len(added), added[:8])
