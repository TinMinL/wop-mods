"""Prepare the 2.4.0 experimental ZIP without installing it or touching the client."""
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path[:0]=[str(HERE),str(HERE.parent)]
from model import BELLY, read_model, relocate, require, sha
import build_package as bp
from blk.binary.constructor import compose_partial_fat_zst, compose_slim_zst, serialize_fat_zst
from blk.types import DictSection, Int, Name, Str
from zstandard import ZstdDecompressor

ORIGINAL=ROOT/'J16_20发pl15和kh38_v2.3.1.zip'
SOURCE_HASH='45872febcef293bf9d03cbd87075be2ba2b91de5a07860629aa236dafbe226f1'
OUT=ROOT/'J16_PL15可见翼下双联架_实验版_v2.4.0.zip'
AIR=bp.GAME/'client/content/base/res/aircrafts/air.grp'
PREFIX='mod_pl15_flankers_'
ADDED={18:f'{PREFIX}j16_pl15_visible_twin_18',20:f'{PREFIX}j16_pl15_visible_twin_20'}
UNIT='native/j_16.blk'
WC='char/wpcost.blk'
AAM='gamedata/weapons/rocketguns/cn_pl15.blk'


def put(section,key,value):
    section[Name.of(key)]=[value]


def presets(block):
    return {int(s.get_first('index')):s for s in block.get_first('WeaponSlots')['WeaponSlot']}


def get_choice(slot,name):
    return next(p for p in slot['WeaponPreset'] if p.get_first('name')==name)


def decode_slim(raw,nm,archive):
    f={4:compose_slim_zst,5:bp.compose_slim_zst_dict}[raw[0]]
    return f(nm,io.BytesIO(raw),archive.dctx)


def write_slim(block,names):
    stream=io.BytesIO()
    bp.serialize_slim_zst(block,names,bp.ZstdCompressor(),stream)
    return stream.getvalue()


def difference(actual, expected, path=''):
    """Locate the first changed BLK field, including missing repeated entries."""
    if isinstance(actual, DictSection) and isinstance(expected, DictSection):
        for key in dict.fromkeys([*actual,*expected]):
            a,b=actual.get(key,[]),expected.get(key,[])
            field=f'{path}/{key}'
            if len(a)!=len(b):
                return f'{field}: sizes {len(a)} != {len(b)}'
            for i,(x,y) in enumerate(zip(a,b)):
                if x!=y:
                    found=difference(x,y,f'{field}[{i}]')
                    if found:
                        return found
        return None
    return f'{path}: {actual!r} != {expected!r}' if actual!=expected else None

def archive_contents():
    require(sha(ORIGINAL.read_bytes())==SOURCE_HASH,'Original release is not the audited 2.3.1 ZIP')
    with ZipFile(ORIGINAL) as z:
        files={n:z.read(n) for n in z.namelist() if n=='mod.json' or n.endswith('.blk')}
        belly_chunk=z.read('机腹模型工具/after.bin')
    require(sha(belly_chunk)==BELLY,'Wrong v2.3.1 belly payload')
    _,_,lods=read_model(AIR)
    _,geometry=relocate(belly_chunk,lods)
    document=json.loads(files['mod.json'])
    old_names=list(document['names'])
    declared=document['loadouts']['units']['j_16']['presets']
    old_native=files[UNIT]
    old_wpcost=files[WC]
    old_presets={p['source']:files[p['source']] for p in document['weaponPresets']}
    with bp.BinFile(bp.BASE) as packed,bp.VromfsFile(packed) as archive:
        old_nm=list(archive.nm)+old_names
        native=decode_slim(old_native,old_nm,archive)
        previous=deepcopy(native)
        slots=presets(native)
        old_geometry_references={str(n) for s in slots.values() for p in s.get('WeaponPreset',[])
                                 for n in p.get_first('ShowNodes',{}).get('node',[])}
        old_emitters={str(w.get_first('emitter')) for s in slots.values() for p in s.get('WeaponPreset',[])
                      for w in p.get('Weapon',[])}
        economy=compose_partial_fat_zst(io.BytesIO(old_wpcost[1:]),ZstdDecompressor())
        primary= economy.get_first('j_16').get_first('weapons')
        custom={int(s.get_first('index')):s for s in primary.get_first('custom_presets')['slot']}
        wing_options={}
        for slot, rack in geometry.items():
            i=int(slot)
            old=f'{PREFIX}pl15_twin_{i}'
            name=f'{PREFIX}pl15_visible_twin_{i}'
            new=deepcopy(get_choice(slots[i],old))
            put(new,'name',Str(name))
            require(not old_geometry_references.intersection(rack['renderNodes']),
                    'An original choice already shows one of the relocated rails')
            require(not old_emitters.intersection(rack['emitters']),
                    'An original choice already fires through one of the relocated nodes')
            for w,emitter,order in zip(new['Weapon'],rack['emitters'],(15 if i==5 else 16,17 if i==5 else 18),strict=True):
                put(w,'emitter',Str(emitter))
                put(w,'order',Int(order))
                require(str(w.get_first('blk')).lower()==AAM and w.get_first('bullets')==1
                        and 'machLimit' not in w,'Original PL-15 pair template changed')
            show=new.get_first('ShowNodes')
            # Retain the original inboard adapter as a bridge under the local
            # aircraft's pylon, then use the actual two PL-15 rail assemblies.
            visible=[*map(str,show.get('node',[])),*rack['renderNodes']]
            show[Name.of('node')]=[Str(n) for n in dict.fromkeys(visible)]
            slots[i].add(Name.of('WeaponPreset'),new)
            custom[i].add(Name.of(name),deepcopy(custom[i].get_first(old)))
            wing_options[i]=name
        extra={}
        for count,name in ADDED.items():
            old_name=f'{PREFIX}j16_pl15_{count}'
            block=decode_slim(old_presets[f'presets/{old_name}.blk'],old_nm,archive)
            for mount in block['Weapon']:
                i=int(mount.get_first('slot'))
                if i in wing_options:
                    put(mount,'preset',Str(wing_options[i]))
            new_asset=f'presets/{name}.blk'
            target=f'gamedata/flightmodels/weaponpresets/{name}.blk'
            ref=DictSection()
            ref.add(Name.of('name'),Str(name))
            ref.add(Name.of('blk'),Str(target))
            native.get_first('weapon_presets').add(Name.of('preset'),ref)
            document['weaponPresets'].append({'source':new_asset,'target':target})
            declared.append(name)
            primary.add(Name.of(name),deepcopy(primary.get_first(old_name)))
            extra[new_asset]=block
        names=bp.InvNames(old_nm)
        files[UNIT]=write_slim(native,names)
        for name,block in extra.items():
            files[name]=write_slim(block,names)
        nm=sorted(names,key=names.get)
        require(list(map(str,nm[:len(old_nm)]))==list(map(str,old_nm)),'Old name indices changed')
        document['names']=[str(n) for n in nm[len(archive.nm):]]
        require(len(document['names'])<=512,'WOP name limit exceeded')
        check=decode_slim(files[UNIT],nm,archive)
        require((changed:=difference(check,native)) is None,f'Native unit read-back mismatch: {changed}')
        for i in wing_options:
            presets(check)[i]['WeaponPreset'].pop()
        del check.get_first('weapon_presets')['preset'][-len(ADDED):]
        require((changed:=difference(check,previous)) is None,f'Existing unit entry changed: {changed}')
        for p,expected in extra.items():
            require(decode_slim(files[p],nm,archive)==expected,'New preset read-back mismatch')
    buffer=io.BytesIO()
    serialize_fat_zst(economy,bp.ZstdCompressor(),buffer)
    files[WC]=buffer.getvalue()
    restored=compose_partial_fat_zst(io.BytesIO(files[WC][1:]),ZstdDecompressor())
    require(restored==economy,'Wpcost read-back mismatch')
    restore_weapons=restored.get_first('j_16').get_first('weapons')
    for name in ADDED.values():
        del restore_weapons[Name.of(name)]
    for s in restore_weapons.get_first('custom_presets')['slot']:
        i=int(s.get_first('index'))
        if i in wing_options:
            del s[Name.of(wing_options[i])]
    require(restored==compose_partial_fat_zst(io.BytesIO(old_wpcost[1:]),ZstdDecompressor()),
            'Model experiment changed an existing menu entry')
    require(all(files[n]==data for n,data in old_presets.items()),'Original preset bytes changed')
    document.update(version='2.4.0',defaultEnabled=False,
                    name='J-16 可见翼下双联架（实验版）',
                    description='新增翼下可见双联 PL-15 的 18/20 发两套实验预设。选用前需生成并安装配套模型副本。')
    files['mod.json']=(json.dumps(document,ensure_ascii=False,indent=2)+'\n').encode()
    files['README.md']=(HERE/'package-readme.md').read_bytes()
    files['wing-model.py']=(HERE/'model.py').read_bytes()
    return files


def main():
    files=archive_contents()
    output=io.BytesIO()
    with ZipFile(output,'w',compression=ZIP_DEFLATED) as bundle:
        for name in ['mod.json']+sorted(set(files)-{'mod.json'}):
            bundle.writestr(ZipInfo(name,(2026,11,22,0,0,0)),files[name],compress_type=ZIP_DEFLATED)
    payload=output.getvalue()
    if OUT.exists() and OUT.read_bytes()!=payload:
        raise FileExistsError(f'{OUT} exists with different contents; bump the version before replacing')
    if not OUT.exists():
        OUT.write_bytes(payload)
    print(json.dumps({'zip':str(OUT),'sha256':sha(payload),'originalSha256':SOURCE_HASH,
                      'files':len(files)},ensure_ascii=False))


if __name__=='__main__':
    main()
