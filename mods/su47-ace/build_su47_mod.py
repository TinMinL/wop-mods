"""Build the ZIP-only Su-47 gold vehicle mod for WOP 0.9.5.

The package relies only on manager capabilities:
  * vehicles[].nativeFile  -> unit BLK overlay into aces
  * vehicle.asset          -> model .grp + .dxp.bin (+ derived caches)
No client/content/pkg_local copy is needed.

Cache derivation (verified against six stock packs):
  cache length = little-endian u32 at offset 8 of the pack header + 16
"""
import json
import shutil
import struct
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hardpoints import remap_weapon_slots

ROOT = Path(r'D:\WarThunderOffline\WarThunderOffline')
SRC = Path(r'D:\WarThunderOffline\work\su47\refs\avariv\extracted\content\pkg_local')
OUT = ROOT / 'work/avariv-su47/build'
STOCK_UNIT = ROOT / 'work/avariv-su47/stock/su_27sm_unit.txt'
MOD_ID = 'su47_ace'
VERSION = '1.3.0'
VEHICLE_ID = 'mod_su47_ace_su_47'


def cache_for(pack: Path, out: Path, minimum: int = 0) -> int:
    with pack.open('rb') as fh:
        head = fh.read(16)
        if head[:4] not in (b'GRP2', b'GRP3', b'GRP4', b'DxP2'):
            raise SystemExit(f'not a pack: {pack} ({head[:4]!r})')
        offset = 12 if head[:4] == b'DxP2' else 8
        size = struct.unpack_from('<I', head, offset)[0] + 16
        size = max(size, minimum)
        fh.seek(0)
        body = fh.read(size)
    out.write_bytes(body)
    return size


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / 'native').mkdir(parents=True)
    (OUT / 'assets').mkdir(parents=True)

    # 1) unit BLK: stock Su-27SM text with only the model line swapped
    text = STOCK_UNIT.read_text(encoding='utf-8')
    lines = text.splitlines(keepends=True)
    if not lines[0].startswith('model:t='):
        raise SystemExit('unexpected unit layout: first line is not model:t=')
    lines[0] = 'model:t="su_47"\n'
    for index, line in enumerate(lines):
        if line.startswith('fmFile:t='):
            lines[index] = f'fmFile:t="fm/mod_{MOD_ID}_fm.blk"\n'
        elif line.startswith('gearSinkRangeLR:'):
            lines[index] = 'gearSinkRangeLR:r=0.333\n'
        elif line.startswith('gearSinkRangeC:'):
            lines[index] = 'gearSinkRangeC:r=0.182\n'
    unit_text, hp_report = remap_weapon_slots(''.join(lines))
    (OUT / 'native' / 'su47.blk').write_text(unit_text, encoding='utf-8', newline='\n')

    # 2) native model packs + derived caches
    grp = SRC / 'res/pkg_local_/su_47.grp'
    logic = SRC / 'res/pkg_local_/su_47_logic.grp'
    dxp = SRC / 'res/pkg_local_/su_47.dxp.bin'
    shutil.copy2(grp, OUT / 'assets/su_47.grp')
    shutil.copy2(logic, OUT / 'assets/su_47_logic.grp')
    shutil.copy2(dxp, OUT / 'assets/su_47.dxp.bin')
    fm_src = SRC / 'gameData/flightModels/ac_fm/ac_su_47.blk'
    if not fm_src.is_file():
        raise SystemExit('Avarik flight model missing: ' + str(fm_src))
    fm_out = OUT / 'native' / f'mod_{MOD_ID}_fm.blk'
    shutil.copy2(fm_src, fm_out)
    gsize = cache_for(grp, OUT / 'assets/su_47.grpcache.bin', minimum=4096)
    lsize = cache_for(logic, OUT / 'assets/su_47_logic.grpcache.bin')
    dsize = cache_for(dxp, OUT / 'assets/su_47.dxp.bincache.bin')

    # 3) manifests
    manifest = {
        'apiVersion': 1,
        'id': MOD_ID,
        'name': 'Su-47 Berkut（金币载具）',
        'version': VERSION,
        'description': ('Avarik 的 Su-47 Berkut 原生模型作为苏联空军 8 级金币载具。'
                        '只依赖管理器能力：模型走 vehicle.asset，单位 BLK 走 nativeFile，'
                        '飞行模型/挂载/损伤沿用原版 Su-27SM。'),
        'defaultEnabled': True,
        'capabilities': ['vehicle.asset'],
        'assets': [
            {'source': 'assets/su_47.grp', 'cache': 'assets/su_47.grpcache.bin',
             'target': f'mod_{MOD_ID}_model.grp', 'kind': 'model'},
            {'source': 'assets/su_47_logic.grp', 'cache': 'assets/su_47_logic.grpcache.bin',
             'target': f'mod_{MOD_ID}_logic.grp', 'kind': 'model'},
            {'source': 'assets/su_47.dxp.bin', 'cache': 'assets/su_47.dxp.bincache.bin',
             'target': f'mod_{MOD_ID}_texture.dxp.bin', 'kind': 'texture'},
        ],
        'vehicles': 'vehicles.json',
    }
    (OUT / 'mod.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    vehicles = [{
        'id': VEHICLE_ID,
        'base': 'su_27sm',
        'displayName': 'Su-47 Berkut',
        'gold': 10160,
        'silver': 0,
        'research': 0,
        'rank': 8,
        'battleRating': 13.0,
        'model': f'mod_{MOD_ID}_model',
        'nativeFile': 'native/su47.blk',
        'fm': f'native/mod_{MOD_ID}_fm.blk',
    }]
    (OUT / 'vehicles.json').write_text(json.dumps(vehicles, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    # 4) single ZIP, mod.json at the archive root
    zip_path = OUT / f'{MOD_ID}-{VERSION}.zip'
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(OUT.rglob('*')):
            if path.is_file() and path != zip_path:
                zf.write(path, path.relative_to(OUT).as_posix())
    print(json.dumps({
        'out': str(OUT),
        'zip': str(zip_path),
        'zipMB': round(zip_path.stat().st_size / 1e6, 2), 'logiccache': lsize,
        'grpcache': gsize,
        'dxpcache': dsize,
        'unitBlk': (OUT / 'native/su47.blk').stat().st_size, 'hardpoints': hp_report,
    }, ensure_ascii=False))


if __name__ == '__main__':
    main()
