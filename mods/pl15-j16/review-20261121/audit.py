"""Read-only package and deployed-resource comparison. Prints JSON to stdout."""
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pl15-port'))
import build_package as bp
from blk.binary import constructor as blk

GAME = ROOT / 'WarThunderOffline'
ZIP = ROOT / 'J16_20发pl15和kh38_v2.3.1.zip'
INSTALLED = GAME / 'Mod/pl15_flankers'
UNIT = 'gamedata/flightmodels/j_16.blk'
PREFIX = 'mod_pl15_flankers_'
WC = 'config/wpcost.blk'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(archive, name):
    return archive.unpack_into(Path(name)).getvalue()


def decode(raw, names, dctx):
    if raw[0] == 2:
        return blk.compose_partial_fat_zst(io.BytesIO(raw[1:]), dctx)
    if raw[0] == 4:
        return blk.compose_slim_zst(names, io.BytesIO(raw), dctx)
    if raw[0] == 5:
        return blk.compose_slim_zst_dict(names, io.BytesIO(raw), dctx)
    return blk.compose_fat(io.BytesIO(raw))


def stations(unit):
    return {int(s.get_first('index')): s for s in unit.get_first('WeaponSlots')['WeaponSlot']}


def stock_only(unit):
    unit = deepcopy(unit)
    for slot in stations(unit).values():
        choices = slot.get('WeaponPreset', [])
        choices[:] = [c for c in choices if not str(c.get_first('name')).startswith(PREFIX)]
    refs = unit.get_first('weapon_presets')['preset']
    refs[:] = [r for r in refs if not str(r.get_first('name')).startswith(PREFIX)]
    return unit


def main():
    with ExitStack() as stack:
        archive = lambda path: stack.enter_context(bp.VromfsFile(stack.enter_context(bp.BinFile(path))))
        base = archive(bp.BASE)
        basechar = archive(bp.BASE.with_name('char.vromfs.bin'))
        z = stack.enter_context(ZipFile(ZIP))
        manifest = json.loads(z.read('mod.json'))
        names = list(base.nm) + manifest['names']
        decoded = lambda raw: decode(raw, names, base.dctx)
        raw = z.read('native/j_16.blk')
        unit = decoded(raw)
        old = decode(read(base, UNIT), base.nm, base.dctx)
        installed = decoded((INSTALLED / 'native/j_16.blk').read_bytes())
        wpcost = decode(z.read('char/wpcost.blk'), None, basechar.dctx)
        stock_cost = decode(read(basechar, WC), basechar.nm, basechar.dctx)
        weapons = wpcost.get_first('j_16').get_first('weapons')
        slots = stations(unit)
        ui_slots = {int(s.get_first('index')): s for s in weapons.get_first('custom_presets')['slot']}
        lookup = {(i,str(p.get_first('name'))): p for i,s in slots.items()
                  for p in s.get('WeaponPreset', [])}
        errors, refs, presets, masses, icons = [], {}, {}, {}, {}
        for p in unit.get_first('weapon_presets')['preset']:
            refs[str(p.get_first('name'))] = str(p.get_first('blk')).lower()
        for (i,name),p in lookup.items():
            if not name.startswith(PREFIX):
                continue
            mounts = p['Weapon']
            expected = Counter()
            for w in mounts:
                path = str(w.get_first('blk')).lower()
                expected['rocketguns_' + Path(path).stem] += int(w.get_first('bullets') or 0)
                if path not in masses:
                    projectile = decode(read(base, path), base.nm, base.dctx).get_first('rocket')
                    masses[path] = float(projectile.get_first('mass'))
            ui = ui_slots[i].get_first(name)
            if ui is None or {str(k):int(ui.get_first(k)) for k in ui} != expected:
                errors.append([i,name,'custom count mismatch'])
            icons[name] = str(p.get_first('iconType'))
        for p in manifest['weaponPresets']:
            block = decoded(z.read(p['source']))
            name = Path(p['target']).stem
            total, emitters, counts = Counter(), [], {}
            mass = 0
            for m in block['Weapon']:
                i,choice = int(m.get_first('slot')),str(m.get_first('preset'))
                counts[i] = len(lookup[i,choice]['Weapon'])
                for w in lookup[i,choice]['Weapon']:
                    path = str(w.get_first('blk')).lower()
                    count = int(w.get_first('bullets') or 0)
                    total['rocketguns_' + Path(path).stem] += count
                    mass += masses[path] * count
                    emitters.append(str(w.get_first('emitter')))
            econ = weapons.get_first(name).get_first('sum_weapons')
            if refs.get(name) != p['target'] or dict(total) != {str(k):int(econ.get_first(k)) for k in econ}:
                errors.append([name,'preset or economy mismatch'])
            presets[name] = dict(ammo=dict(total), slots=counts, missileKg=mass,
                                 distinctEmitters=len(set(emitters)))
        stale_native_refs = [n for n in weapons if str(n).startswith(PREFIX) and str(n) not in refs]
        stale_choices = [(i,str(n)) for i,s in ui_slots.items() for n in s
                         if str(n).startswith(PREFIX) and (i,str(n)) not in lookup]
        limits = slots and unit.get_first('WeaponSlots')
        result = dict(
            packageSha=digest(ZIP.read_bytes()), installedVersion=json.loads((INSTALLED/'mod.json').read_bytes())['version'],
            baseJ16Preserved=stock_only(unit)==old, newChoiceCount=len(icons), presets=presets, errors=errors,
            installedIconDifferences=[
                [int(s.get_first('index')),str(c.get_first('name')),str(c.get_first('iconType')),icons[str(c.get_first('name'))]]
                for s in stations(installed).values() for c in s.get('WeaponPreset', [])
                if str(c.get_first('name')) in icons and str(c.get_first('iconType')) != icons[str(c.get_first('name'))]],
            staleWpcostPresets=[str(n) for n in stale_native_refs], staleWpcostChoices=stale_choices,
            changedWpcostUnits=[str(k) for k in wpcost if wpcost[k] != stock_cost.get(k)],
            economyUnlock={str(k):str(weapons.get_first(k).get_first('reqModification')) for k in ['rocketguns_cn_pl15',*presets]},
            observedLimits={str(k):float(limits.get_first(k)) for k in limits if str(k).lower().startswith(('maxload','maxdisbalance'))})
        air = GAME/'client/content/base/res/aircrafts/air.grp'
        with air.open('rb') as f:
            f.seek(34809600)
            result['clientModelChunkSha'] = digest(f.read(134800))
        result['toolChunkSha'] = {n:digest(z.read('机腹模型工具/'+n+'.bin')) for n in ('before','after')}
        build = json.loads((GAME/'data/client-build.json').read_text(encoding='utf-8-sig'))
        registry = json.loads((GAME/'work/mod-runtime/registry.json').read_text(encoding='utf-8-sig'))
        result['deployment'] = dict(
            clientVersion=build.get('clientVersion'),
            fingerprintMatches=registry.get('fingerprint')==build.get('modsFingerprint'),
            registered={row['id']:row['version'] for row in registry['report'] if not row.get('error')},
            packageNamesMatchRegisteredPrefix=registry['names'][:len(manifest['names'])]==manifest['names'])
        previous = stack.enter_context(ZipFile(ROOT/'J16_20发pl15_18发kh38_v2.3.0.zip'))
        result['installedNativeMatches230Zip'] = (INSTALLED/'native/j_16.blk').read_bytes()==previous.read('native/j_16.blk')
        result['packageDiffFromInstalled'] = [
            n for n in z.namelist() if not (INSTALLED/n).is_file() or (INSTALLED/n).read_bytes()!=z.read(n)]
        ai = json.loads((GAME/'data/ai-loadout-catalog.json').read_text(encoding='utf-8-sig'))['units']['j_16']
        sp = json.loads((GAME/'data/respawn-support-catalog.json').read_text(encoding='utf-8-sig'))['units']['j_16']
        result['backendCatalog'] = dict(
            modChoices=[o['preset'] for o in ai['options'] if o['preset'].startswith(PREFIX)],
            modPresets=[n for n in sp['weapons'] if n.startswith(PREFIX)])
        for kind, expected in [('aces',UNIT),('char',WC)]:
            try:
                path = GAME/f'client/{kind}.vromfs.bin'
                with path.open('rb') as f:
                    h = hashlib.file_digest(f,'sha256').hexdigest()
                deployed = read(archive(path), expected)
                packaged = raw if kind=='aces' else z.read('char/wpcost.blk')
                installed_file = INSTALLED/('native/j_16.blk' if kind=='aces' else 'char/wpcost.blk')
                result[kind] = dict(hashMatchesBuild=h.lower()==str(build.get(kind+'SHA256')).lower(),
                                    deployedMatchesZip=deployed==packaged,
                                    deployedMatchesInstalled=deployed==installed_file.read_bytes(),
                                    sha256=h)
            except OSError as exc:
                result[kind] = dict(error=str(exc))
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
