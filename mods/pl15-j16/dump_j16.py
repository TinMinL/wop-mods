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
        raw = (ROOT / "work/patches/aces.vromfs.bin/gamedata/flightmodels/j_16.blk").read_bytes()
        section = compose_slim_zst_dict(archive.nm, io.BytesIO(raw), archive.dctx)
        wp = section.get_first("weapon_presets")
        print("type", type(wp))
        print("keys", [str(k) for k in wp.keys()][:10])
        presets = wp["preset"]
        print("presets count", len(presets))
        for entry in presets[:3]:
            print("  keys", [str(k) for k in entry.keys()])
            for k in entry.keys():
                print("   ", k, "=", [repr(v) for v in entry[k]][:3])
