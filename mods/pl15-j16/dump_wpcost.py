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
from blk.binary.constructor import compose_fat, compose_partial_fat_zst, compose_slim_zst, compose_slim_zst_dict

with BinFile(GAME / "client/char.vromfs.bin") as packed:
    with VromfsFile(packed) as archive:
        buf = io.BytesIO()
        archive.unpack_into(Path("config/wpcost.blk"), buf)
        raw = buf.getvalue()
        print("wpcost type", raw[0], "bytes", len(raw), "nm", len(archive.nm))
        fn = {1: compose_fat, 2: lambda s: compose_partial_fat_zst(s, archive.dctx),
              3: lambda s: None, 4: compose_slim_zst, 5: compose_slim_zst_dict}[raw[0]]
        if raw[0] in (4, 5):
            section = fn(archive.nm, io.BytesIO(raw), archive.dctx) if raw[0] == 4 else fn(archive.nm, io.BytesIO(raw), archive.dctx)
        else:
            section = compose_fat(io.BytesIO(raw)) if raw[0] == 1 else compose_partial_fat_zst(io.BytesIO(raw), archive.dctx)
        print("units", len(section.keys()), "j_16", "j_16" in [str(k) for k in section.keys()])
