"""Inspect grp_hdr.vromfs.bin and compare a cache member with its .grp header."""
import io
import sys
from pathlib import Path

ROOT = Path(r'D:\WarThunderOffline\WarThunderOffline')
sys.path.insert(0, str(ROOT / 'tools'))
import extract_resources  # noqa: F401
from vromfs.bin import BinFile
from vromfs.vromfs import VromfsFile

HDR = ROOT / 'client/content/base/res/grp_hdr.vromfs.bin'
RES = ROOT / 'client/content/base/res'

out_dir = ROOT / 'work/avariv-su47/cache-samples'
out_dir.mkdir(parents=True, exist_ok=True)

with BinFile(HDR) as packed:
    print('version', packed.version)
    with VromfsFile(packed) as archive:
        names = [m.as_posix() for m in archive.meta.names_data]
        print('members', len(names))
        for n in names[:15]:
            print(' ', n)
        want = None
        for m in archive.meta.names_data:
            p = m.as_posix()
            if p.endswith('aircrafts.grpcache.bin') or p.endswith('aircrafts.grp.cache') or 'aircrafts' in p:
                want = m
                break
        if want is None:
            want = archive.meta.names_data[0]
        path = out_dir / want.as_posix().replace('/', '_')
        with path.open('wb') as fh:
            archive.unpack_into(want, fh)
        print('extracted', want.as_posix(), path.stat().st_size)
