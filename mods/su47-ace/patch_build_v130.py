"""Patch build_su47_mod.py: remap weapon slots for the Su-47 model (v1.3.0)."""
from pathlib import Path

p = Path(r'D:\WarThunderOffline\WarThunderOffline\work\avariv-su47\build_su47_mod.py')
s = p.read_text(encoding='utf8')

s = s.replace("VERSION = '1.2.0'", "VERSION = '1.3.0'")

if 'from hardpoints import remap_weapon_slots' not in s:
    s = s.replace(
        "import zipfile\nfrom pathlib import Path",
        "import zipfile\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).resolve().parent))\nfrom hardpoints import remap_weapon_slots",
        1)

old = "    (OUT / 'native' / 'su47.blk').write_text(''.join(lines), encoding='utf-8', newline='\\n')"
new = """    unit_text, hp_report = remap_weapon_slots(''.join(lines))
    (OUT / 'native' / 'su47.blk').write_text(unit_text, encoding='utf-8', newline='\\n')"""
if 'remap_weapon_slots(' not in s.split('def main')[1][:4000]:
    s = s.replace(old, new, 1)

# surface the report in the build output
s = s.replace("'unitBlk': (OUT / 'native/su47.blk').stat().st_size,",
              "'unitBlk': (OUT / 'native/su47.blk').stat().st_size, 'hardpoints': hp_report,")

p.write_text(s, encoding='utf8')
print('patched for v1.3.0')
print('VERSION:', [l for l in s.splitlines() if l.startswith('VERSION')])
print('import:', 'from hardpoints import remap_weapon_slots' in s)
print('call:', 'unit_text, hp_report = remap_weapon_slots' in s)
