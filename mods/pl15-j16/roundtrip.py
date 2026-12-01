"""Round-trip check: decode a stock 2.61 unit BLK and re-serialize with the base name table."""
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
from blk.binary.constructor import compose_slim_zst_dict, serialize_slim_zst_dict
from blk.binary.constructor import InvNames
from zstandard import ZstdCompressor

ARCHIVE = ROOT / "client/aces.vromfs.bin"
PATCHES = ROOT / "work/patches/aces.vromfs.bin/gamedata/flightmodels"

with BinFile(ARCHIVE) as packed:
    with VromfsFile(packed) as archive:
        inv = InvNames(archive.nm)
        dctx = archive.dctx
        cctx = ZstdCompressor()
        for unit in ("j_16", "j_11b", "j_15t"):
            raw = (PATCHES / f"{unit}.blk").read_bytes()
            section = compose_slim_zst_dict(archive.nm, io.BytesIO(raw), dctx)
            out = io.BytesIO()
            serialize_slim_zst_dict(section, inv, cctx, out)
            data = out.getvalue()
            print(unit, "type", raw[0], "->", data[0], "len", len(raw), "->", len(data), "identical", raw == data)
            back = compose_slim_zst_dict(archive.nm, io.BytesIO(data), dctx)
            print("  decode equal:", back == section)
