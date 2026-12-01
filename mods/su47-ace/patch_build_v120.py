"""Patch build_su47_mod.py for v1.2.0: ship Avarik's flight model + gear sink ranges."""
from pathlib import Path

p = Path(r'D:\WarThunderOffline\WarThunderOffline\work\avariv-su47\build_su47_mod.py')
s = p.read_text(encoding='utf8')

s = s.replace("VERSION = '1.1.0'", "VERSION = '1.2.0'")

anchor = "    gsize = cache_for(grp, OUT / 'assets/su_47.grpcache.bin', minimum=4096)"
fm_block = """    fm_src = SRC / 'gameData/flightModels/ac_fm/ac_su_47.blk'
    if not fm_src.is_file():
        raise SystemExit('Avarik flight model missing: ' + str(fm_src))
    fm_out = OUT / 'native' / f'mod_{MOD_ID}_fm.blk'
    shutil.copy2(fm_src, fm_out)
"""
if 'Avarik flight model missing' not in s:
    s = s.replace(anchor, fm_block + anchor, 1)

old_unit = """    lines[0] = 'model:t="su_47"\\n'"""
new_unit = """    lines[0] = 'model:t="su_47"\\n'
    for index, line in enumerate(lines):
        if line.startswith('fmFile:t='):
            lines[index] = f'fmFile:t="fm/mod_{MOD_ID}_fm.blk"\\n'
        elif line.startswith('gearSinkRangeLR:'):
            lines[index] = 'gearSinkRangeLR:r=0.333\\n'
        elif line.startswith('gearSinkRangeC:'):
            lines[index] = 'gearSinkRangeC:r=0.182\\n'"""
if 'gearSinkRangeLR:r=0.333' not in s:
    s = s.replace(old_unit, new_unit, 1)

old_vehicle = "        'nativeFile': 'native/su47.blk',\n    }]"
new_vehicle = "        'nativeFile': 'native/su47.blk',\n        'fm': f'native/mod_{MOD_ID}_fm.blk',\n    }]"
if "'fm': f'native/mod_" not in s:
    s = s.replace(old_vehicle, new_vehicle, 1)

p.write_text(s, encoding='utf8')
print('patched for v1.2.0')
print('VERSION line:', [l for l in s.splitlines() if l.startswith('VERSION')])
print('fm block:', 'Avarik flight model missing' in s)
print('gear:', 'gearSinkRangeLR:r=0.333' in s)
print('vehicles fm:', "'fm': f'native/mod_" in s)
