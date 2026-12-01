"""Read back the actual WOP-installed candidate, including its separate model copy."""
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from build import ADDED, AAM, AIR, HERE, ORIGINAL, OUT, SOURCE_HASH, UNIT, WC, bp
from build import compose_partial_fat_zst, decode_slim, get_choice, presets
from model import BELLY, nodes, read_model, relocate, require, sha


def read(archive,path):
    return archive.unpack_into(Path(path)).getvalue()


def file_sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    lab=HERE/'manager-lab'
    reg=json.loads((lab/'work/mod-runtime/registry.json').read_text(encoding='utf-8-sig'))
    build=json.loads((lab/'data/client-build.json').read_text(encoding='utf-8-sig'))
    aces=lab/'client/aces.vromfs.bin'
    char=lab/'client/char.vromfs.bin'
    require(reg['fingerprint']==build['modsFingerprint'],'Installation fingerprint mismatch')
    require(build['acesSHA256'].lower()==file_sha(aces) and build['charSHA256'].lower()==file_sha(char),
            'Installation archive hash mismatch')
    require(reg['loaded']==['pl15_flankers'],'Unexpected lab packages')
    require(file_sha(ORIGINAL)==SOURCE_HASH,'Original ZIP has changed')
    _,source,lods=read_model(AIR)
    with ZipFile(ORIGINAL) as orig:
        belly=orig.read('机腹模型工具/after.bin')
        stock=orig.read('机腹模型工具/before.bin')
    model=lab/'client/content/base/res/aircrafts/air.grp'
    _,modified,modified_lods=read_model(model)
    expected,geometry=relocate(belly,lods)
    require(sha(belly)==BELLY and modified==expected and lods==modified_lods,'Model read-back mismatch')
    old=nodes(stock)
    for name in ('twin_pylon_1','twin_pylon_8','pl_12_missile_001','pl_12_missile_002',
                 'pl_12_missile_015','pl_12_missile_016'):
        start=8+160*old[name].index
        require(modified[start:start+160]==belly[start:start+160],'Belly pose/record changed')
    with ZipFile(OUT) as package,bp.BinFile(aces) as packed,bp.VromfsFile(packed) as archive:
        manifest=json.loads(package.read('mod.json'))
        native=read(archive,'gamedata/flightmodels/j_16.blk')
        require(native==package.read(UNIT),'Installed unit differs from ZIP')
        unit=decode_slim(native,archive.nm,archive)
        native_slots=presets(unit)
        hidden={str(n) for n in unit.get_first('WeaponSlots').get_first('HideNodes')['node']}
        require(all(set(r['renderNodes']) <= hidden for r in geometry.values()),
                'A relocated rail can be visible without selecting the experiment')
        refs={str(p.get_first('name')):str(p.get_first('blk')) for p in unit.get_first('weapon_presets')['preset']}
        for spec in manifest['weaponPresets']:
            require(read(archive,spec['target'])==package.read(spec['source']),'Installed preset differs from ZIP')
        with bp.BinFile(char) as packed_char,bp.VromfsFile(packed_char) as economy:
            raw=read(economy,'config/wpcost.blk')
            require(raw==package.read(WC),'Installed wpcost differs from ZIP')
            menu=compose_partial_fat_zst(io.BytesIO(raw[1:]),economy.dctx)
        options=menu.get_first('j_16').get_first('weapons')
        custom={int(s.get_first('index')):s for s in options.get_first('custom_presets')['slot']}
        summaries={}
        for count,name in ADDED.items():
            full=decode_slim(read(archive,refs[name]),archive.nm,archive)
            ammo=Counter()
            emitters=set()
            attached={}
            for mount in full['Weapon']:
                slot=int(mount.get_first('slot'))
                choice=get_choice(native_slots[slot],str(mount.get_first('preset')))
                for weapon in choice['Weapon']:
                    ammo[str(weapon.get_first('blk')).lower()] += int(weapon.get_first('bullets'))
                    emitters.add(str(weapon.get_first('emitter')))
                if slot in (5,8):
                    rack=geometry[str(slot)]
                    shown={str(n) for n in choice.get_first('ShowNodes')['node']}
                    require(set(rack['renderNodes'])<=shown,'Missing rail components')
                    require([str(w.get_first('emitter')) for w in choice['Weapon']]==rack['emitters'],
                            'Incorrect wing pair emitters')
                    entry=custom[slot].get_first(str(choice.get_first('name')))
                    require(entry.get_first('rocketguns_cn_pl15')==2,'Wrong custom slot menu count')
                    attached[slot]=len(choice['Weapon'])
                if slot in (6,7):
                    attached[slot]=len(choice['Weapon'])
            require(ammo=={AAM:count} and len(emitters)==count,'Wrong full loadout counts or emitters')
            belly_count=2 if count==20 else 1
            require(attached=={5:2,8:2,6:belly_count,7:belly_count},'Wrong station counts')
            summary=options.get_first(name).get_first('sum_weapons')
            require(summary.get_first('rocketguns_cn_pl15')==count,'Wrong menu count')
            summaries[name]={'ammo':count,'uniqueEmitters':len(emitters),'wingAndBellyStations':attached}
    print(json.dumps({'originalZipUnchanged':True,'installedVersion':'2.4.0','zipSha256':file_sha(OUT),
                      'fingerprintMatches':True,'charAndAcesMatchPackage':True,
                      'sourceSkeletonUnchangedAfterBuild':sha(source)==BELLY,
                      'labSkeleton':sha(modified),'distinctBellyRecordsUnchanged':True,
                      'presets':summaries,'gameplayVerified':False},ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
