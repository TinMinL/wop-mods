"""Compile a Blender-exported model folder into a GRP2/DxP2 package.

Input : work/su47/model/export/*.dag (LOD dags + _dm.dag) and textures (tga)
Output: work/su47/model/package/res/pkg_local_su47.grp + .dxp.bin

Uses the CDK daBuild toolchain already extracted under work/su47/tooling/cdk.
"""
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / 'work/su47/model'
SRC = MODEL / 'export'
ASSETS = MODEL / 'assets'
PROBE = MODEL / 'package'
APP = ROOT / 'work/su47/tooling/cdk/app'
NAME = 'su_47'
TEXTURE = ROOT / 'work/su47/model/tex/su_47_c.tga'


def prepare():
    if ASSETS.exists():
        shutil.rmtree(ASSETS)
    ASSETS.mkdir(parents=True)
    for dag in SRC.glob('*.dag'):
        shutil.copy2(dag, ASSETS / dag.name)
    if not (ASSETS / f'{NAME}_dm.dag').exists():
        shutil.copy2(ASSETS / f'{NAME}.lod00.dag', ASSETS / f'{NAME}_dm.dag')
    # Copy every texture the materials reference (body + canopy glass).
    for tga in (ROOT / 'work/su47/model/tex').glob('*.tga'):
        shutil.copy2(tga, ASSETS / tga.name)
    (ASSETS / '.folder.blk').write_text('''inherit_rules:b=no
export { package:t="pkg_local"; gameResPack:t="su47"; ddsxTexPack:t="su47"; }
virtual_res_blk {
  find:t="^(.*)\\.tga$"
  className:t="tex"
  contents { convert:b=yes; fmt:t="DXT1"; mipOrdRev:b=no; hqMip:i=0; mqMip:i=0; lqMip:i=0; }
}
virtual_res_blk {
  find:t="^(.*)_dm\\.dag$"
  className:t="collision"
  name:t="$1_collision"
}
virtual_res_blk {
  find:t="^(.*)\\.lod00\\.dag$"
  stopProcessing:b=false
  className:t="skeleton"
  name:t="$1_skeleton"
  reduceNodes:b=no
}
virtual_res_blk {
  find:t="^(.*)\\.lod00\\.dag$"
  className:t="dynModel"
  contents {
    lod { range:r=70; }
    lod { range:r=200; }
    lod { range:r=550; }
    lod { range:r=3000; }
    ref_skeleton:t="$1_skeleton"; all_animated:b=no;
  }
}
''', encoding='utf8')
    (PROBE / 'application.blk').parent.mkdir(parents=True, exist_ok=True)
    (PROBE / 'application.blk').write_text(f'''shaders:t="{(APP/'tools').as_posix()}"
assets {{
  types {{ type:t="tex"; type:t="dynModel"; type:t="skeleton"; type:t="collision"; }}
  base:t="{ASSETS.as_posix()}"
  build {{
    writeGameResPackVer:i=2
    writeDdsxTexPackVer:i=2
    preferZSTD:b=yes
    dynModel {{ enableMeshNodeCollapse:b=no; setBonePerVertex:i=4; useDirectBones:b=yes; }}
  }}
  export {{
    package:t="pkg_local"
    types {{ type:t="tex"; type:t="dynModel"; type:t="skeleton"; type:t="collision"; }}
    cache:t="/cache"
    destination {{
      PC:t="/output/res"
      additional {{ PC:t="output"; suffix:t="res/"; gluePackage:t="_"; }}
    }}
    packages {{ defaultOn:b=yes; "::main":b=no; dontScanOtherFolders:b=yes; pkg_local {{}} }}
    destGrpHdrCache {{ gameRelatedPath:t="."; PC:t="output/grp_hdr.vromfs.bin"; pkg_local:b=no; }}
    packlist:t="resPacks.blk"
    plugins {{ folder:t="*common"; }}
  }}
}}
''', encoding='utf8')


def compile_assets():
    command = [str(APP/'dagor_cdk/windows-x86_64/daBuild-dev.exe'), '-target:PC',
               '-nopbar', '-rebuild', str(PROBE/'application.blk')]
    result = subprocess.run(command, cwd=APP, capture_output=True, timeout=600)
    (MODEL/'build.log').write_bytes(result.stdout + result.stderr)
    tail = (result.stdout + result.stderr).decode('utf8', errors='replace')
    print(tail[-3000:])
    return result.returncode


def grp_names(path):
    sys.path.insert(0, str(ROOT / 'tools'))
    from audit_su47_resources import grp_names as read
    return read(path)[0]


def main():
    prepare()
    code = compile_assets()
    print('COMPILER_EXIT_CODE', code)
    if code:
        raise SystemExit(code)
    grp = PROBE/'output/pkg_local/res/pkg_local_su47.grp'
    dxp = PROBE/'output/pkg_local/res/pkg_local_su47.dxp.bin'
    for path in (grp, dxp):
        print(path.name, path.stat().st_size if path.exists() else 'MISSING')
    if grp.exists():
        print('RESOURCES', grp_names(grp))


if __name__ == '__main__':
    main()
