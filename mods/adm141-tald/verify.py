"""Read back the manager's rebuilt archives and compare them against the 2.61.0.11 baseline."""

from collections import Counter
import csv
import io
import json
from pathlib import Path, PurePosixPath
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import (  # noqa: E402
    ADM141A_MESH_DEPLOYED,
    ADM141A_MESH_FOLDED,
    ADM141C_MESH_DEPLOYED,
    ADM141C_MESH_FOLDED,
    BASE,
    BRU_141A,
    BRU_141C,
    BinFile,
    F14B,
    F14B_SLOTS,
    FA18C,
    FA18C_SLOTS,
    ID,
    LANG_PATH,
    LANG_SOURCE,
    NATIVE_WEAPONS,
    PRESET_SPECS,
    UI_LANG_PATH,
    UI_LANG_SOURCE,
    UNITS_LANG_PATH,
    UNITS_LANG_SOURCE,
    VromfsFile,
    WEAPON_141A,
    WEAPON_141C,
    WPCOST,
    choice,
    component,
    decode,
    member,
    menu_slots,
    preset_name,
    unit_slots,
    unit_target,
)


def rows(data):
    return {
        row[0]: row[1:]
        for row in csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";")
        if row
    }


def economics_key(path):
    path = PurePosixPath(str(path).lower())
    return f"{path.parent.name}_{path.stem}"


def verify(artifact: Path, root: Path, lang_base: Path):
    root_base = root / "data/client-base/2.61.0.11"
    with (
        ZipFile(artifact) as package,
        BinFile(root_base / "aces.vromfs.bin") as base_packed,
        VromfsFile(base_packed) as base,
        BinFile(root / "client/aces.vromfs.bin") as active_packed,
        VromfsFile(active_packed) as active,
        BinFile(root_base / "char.vromfs.bin") as base_char_packed,
        VromfsFile(base_char_packed) as base_char,
        BinFile(root / "client/char.vromfs.bin") as active_char_packed,
        VromfsFile(active_char_packed) as active_char,
    ):
        assert package.namelist()[0] == "mod.json" and package.testzip() is None
        manifest = json.loads(package.read("mod.json"))
        assert list(manifest["loadouts"]["units"]) == [FA18C, F14B]
        assert len(manifest["weaponPresets"]) == 8

        # 1. Verify native weapons & containers byte parity + key parameters
        for stem in (WEAPON_141A, WEAPON_141C, BRU_141A, BRU_141C):
            target = f"{NATIVE_WEAPONS}/{stem}.blk"
            raw = member(active, target)
            assert raw == package.read(f"weapons/{stem}.blk"), f"mismatch: {target}"

        w141a = decode(member(active, f"{NATIVE_WEAPONS}/{WEAPON_141A}.blk"), active)
        assert str(w141a.get_first("mesh")) == ADM141A_MESH_FOLDED
        assert str(w141a.get_first("mesh_deployed")) == ADM141A_MESH_DEPLOYED
        assert "shellAnimChar" not in w141a
        rocket_a = w141a.get_first("rocket")
        assert rocket_a is not None
        assert abs(float(rocket_a.get_first("mass")) - 180.0) < 1e-4
        assert abs(float(rocket_a.get_first("massEnd")) - 180.0) < 1e-4
        assert abs(float(rocket_a.get_first("caliber")) - 0.25) < 1e-4
        assert abs(float(rocket_a.get_first("CxK")) - 0.45) < 1e-4
        assert abs(float(rocket_a.get_first("timeFire")) - 0.05) < 1e-4
        assert abs(float(rocket_a.get_first("force")) - 1.0) < 1e-4
        assert abs(float(rocket_a.get_first("wingAreaMult")) - 5.0) < 1e-4
        assert abs(float(rocket_a.get_first("signature").get_first("radar").get_first("multiplier")) - 50.0) < 1e-4
        assert str(rocket_a.get_first("guidanceType")) == "radar"
        guidance_a = rocket_a.get_first("guidance")
        ap_a = guidance_a.get_first("guidanceAutopilot")
        assert bool(guidance_a.get_first("lockAfterLaunch")) is True
        assert bool(guidance_a.get_first("radarSeeker").get_first("mandatoryDesignationSources")) is False
        assert abs(float(guidance_a.get_first("radarSeeker").get_first("receiver").get_first("range")) - 50.0) < 1e-4
        assert bool(ap_a.get_first("altitudeHoldEnabled")) is True
        assert bool(ap_a.get_first("useAbsoluteAltitude")) is True
        assert ap_a.get_first("timeToHitToAltitude0") == (0.0, 10.0)
        assert "timeToHitToAltitude1" not in ap_a
        lim_a = ap_a.get_first("altitudeHoldAngleLimith")
        assert abs(lim_a[0] - (-0.5)) < 1e-4 and abs(lim_a[1] - 0.2) < 1e-4

        w141c = decode(member(active, f"{NATIVE_WEAPONS}/{WEAPON_141C}.blk"), active)
        assert str(w141c.get_first("mesh")) == ADM141C_MESH_FOLDED
        assert str(w141c.get_first("mesh_deployed")) == ADM141C_MESH_DEPLOYED
        assert "shellAnimChar" not in w141c
        rocket_c = w141c.get_first("rocket")
        assert rocket_c is not None
        assert abs(float(rocket_c.get_first("mass")) - 210.0) < 1e-4
        assert abs(float(rocket_c.get_first("caliber")) - 0.25) < 1e-4
        assert abs(float(rocket_c.get_first("CxK")) - 0.95) < 1e-4
        assert abs(float(rocket_c.get_first("timeFire")) - 300.0) < 1e-4
        assert abs(float(rocket_c.get_first("force")) - 1150.0) < 1e-4
        assert abs(float(rocket_c.get_first("machMax")) - 0.92) < 1e-4
        assert abs(float(rocket_c.get_first("wingAreaMult")) - 8.0) < 1e-4
        assert abs(float(rocket_c.get_first("signature").get_first("radar").get_first("multiplier")) - 80.0) < 1e-4
        assert int(rocket_c.get_first("signature").get_first("infraRed").get_first("rocketEngineBand")) == 1
        assert str(rocket_c.get_first("guidanceType")) == "radar"
        guidance_c = rocket_c.get_first("guidance")
        ap_c = guidance_c.get_first("guidanceAutopilot")
        assert bool(guidance_c.get_first("lockAfterLaunch")) is True
        assert bool(guidance_c.get_first("radarSeeker").get_first("mandatoryDesignationSources")) is False
        assert abs(float(guidance_c.get_first("radarSeeker").get_first("receiver").get_first("range")) - 50.0) < 1e-4
        assert bool(ap_c.get_first("altitudeHoldEnabled")) is True
        assert bool(ap_c.get_first("useAbsoluteAltitude")) is True
        assert ap_c.get_first("timeToHitToAltitude0") == (0.0, 10.0)
        assert "timeToHitToAltitude1" not in ap_c
        lim_c = ap_c.get_first("altitudeHoldAngleLimith")
        assert abs(lim_c[0] - (-0.2)) < 1e-4 and abs(lim_c[1] - 0.2) < 1e-4

        # 2. Verify wpcost parity except config/wpcost.blk
        assert member(active_char, WPCOST) == package.read(manifest["wpcost"])
        original_menu = decode(member(base_char, WPCOST), base_char)
        active_menu = decode(member(active_char, WPCOST), active_char)
        assert {p: v for p, v in active_char.digests_table().items() if p.as_posix() != WPCOST} == {
            p: v for p, v in base_char.digests_table().items() if p.as_posix() != WPCOST
        }

        # 3. Verify each unit's presets, custom slots, emitters, and round-trip removal equality
        evidence = {}
        for unit in (FA18C, F14B):
            target = unit_target(unit)
            raw_unit = member(active, target)
            assert raw_unit == package.read(manifest["loadouts"]["units"][unit]["nativeFile"])
            current = decode(raw_unit, active)
            original = decode(member(base, target), base)
            weapons = active_menu.get_first(unit).get_first("weapons")
            slots = unit_slots(current)
            economy = menu_slots(weapons)
            refs = current.get_first("weapon_presets")["preset"]
            evidence[unit] = {}

            for spec in PRESET_SPECS[unit]:
                name = preset_name(spec["stem"])
                ref = next(item for item in refs if item.get_first("name") == name)
                path = str(ref.get_first("blk"))
                raw_preset = member(active, path)
                assert raw_preset == package.read(f"presets/{name}.blk")
                preset = decode(raw_preset, active)
                mounts = {int(item.get_first("slot")): str(item.get_first("preset")) for item in preset["Weapon"]}
                assert mounts == spec["mounts"]

                native_counts, menu_counts = Counter(), Counter()
                for index, option in mounts.items():
                    for payload in choice(slots[index], option)["Weapon"]:
                        qty = int(payload.get_first("bullets")) if "bullets" in payload else 1
                        native_counts[economics_key(payload.get_first("blk"))] += qty
                    menu_counts.update(
                        {
                            str(k): int(n)
                            for k, (n,) in economy[index].get_first(option).items()
                            if str(k) != "BannedWeaponPreset"
                        }
                    )

                fixed = weapons.pop(name)[0]
                assert dict(menu_counts) == {str(k): int(n) for k, (n,) in fixed.get_first("sum_weapons").items()}
                assert native_counts == menu_counts
                assert ref.get("reqModification", []) == fixed.get("reqModification", [])
                evidence[unit][name] = {
                    "mounts": mounts,
                    "equipment": dict(menu_counts),
                    "unlock": [str(req) for req in fixed.get("reqModification", [])],
                }
                refs.remove(ref)

            if unit == FA18C:
                for index in FA18C_SLOTS:
                    added = {
                        f"adm_141a_slot{index}",
                        f"adm_141a_x2_slot{index}",
                        f"adm_141c_slot{index}",
                        f"adm_141c_x2_slot{index}",
                    }
                    presets_here = slots[index]["WeaponPreset"]
                    for entry in presets_here:
                        if entry.get_first("name") in added:
                            assert str(entry.get_first("iconType")) != "missile_air_to_uni_x2"
                    presets_here[:] = [e for e in presets_here if e.get_first("name") not in added]
                    for opt in added:
                        economy[index].pop(opt, None)
                for stem in (WEAPON_141A, WEAPON_141C, BRU_141A, BRU_141C):
                    weapons.pop(component(stem), None)
            else:
                for index in F14B_SLOTS:
                    added = {f"adm_141a_x2_slot{index}", f"adm_141c_x2_slot{index}"}
                    presets_here = slots[index]["WeaponPreset"]
                    for entry in presets_here:
                        if entry.get_first("name") in added:
                            assert str(entry.get_first("iconType")) != "missile_air_to_uni_x2"
                    presets_here[:] = [e for e in presets_here if e.get_first("name") not in added]
                    for opt in added:
                        economy[index].pop(opt, None)
                for stem in (WEAPON_141A, WEAPON_141C):
                    weapons.pop(component(stem), None)

            assert current == original, f"reverse-stripped unit != baseline: {unit}"

        assert active_menu == original_menu, "reverse-stripped wpcost != baseline"

        # 4. Verify all 3 localization CSVs parity
        total_loc_rows = 0
        with (
            BinFile(lang_base) as base_lang_packed,
            VromfsFile(base_lang_packed) as base_lang,
            BinFile(root / "client/lang.vromfs.bin") as active_lang_packed,
            VromfsFile(active_lang_packed) as active_lang,
        ):
            for lpath, lsrc in (
                (LANG_PATH, LANG_SOURCE),
                (UI_LANG_PATH, UI_LANG_SOURCE),
                (UNITS_LANG_PATH, UNITS_LANG_SOURCE),
            ):
                previous = rows(member(base_lang, lpath))
                current = rows(member(active_lang, lpath))
                additions = rows(package.read(lsrc))
                additions.pop("<ID|readonly|noverify>")
                assert previous.keys().isdisjoint(additions), f"overlap in {lpath}"
                assert current == previous | additions, f"mismatch in {lpath}"
                total_loc_rows += len(additions)

        # 5. Verify deployed native GRP2 + DxP2 model/texture assets and grp_hdr caches
        res_dir = root / "client/content/base/res"
        assert (res_dir / f"mod_{ID}_model.grp").read_bytes() == package.read("assets/adm141_tald.grp")
        assert (res_dir / f"mod_{ID}_texture.dxp.bin").read_bytes() == package.read("assets/adm141_tald.dxp.bin")
        with BinFile(res_dir / "grp_hdr.vromfs.bin") as hdr_packed, VromfsFile(hdr_packed) as hdr:
            assert member(hdr, f"mod_{ID}_model.grpcache.bin") == package.read("assets/adm141_tald.grpcache.bin")
            # wopmod_assets.py derives texture cache name via target[:-4] + ".dxp.bincache.bin"
            tex_cache_candidates = (
                f"mod_{ID}_texture.dxp.dxp.bincache.bin",
                f"mod_{ID}_texture.dxp.bincache.bin",
            )
            tex_cache_key = next(k for k in tex_cache_candidates if any(m.as_posix() == k for m in hdr.meta.names_data))
            assert member(hdr, tex_cache_key) == package.read("assets/adm141_tald.dxp.bincache.bin")

        return {
            "packageId": ID,
            "units": evidence,
            "localizationRows": total_loc_rows,
            "assetsVerified": [f"mod_{ID}_model.grp", f"mod_{ID}_texture.dxp.bin"],
            "weaponCheck": {
                "adm141a_mass": float(rocket_a.get_first("mass")),
                "adm141a_massEnd": float(rocket_a.get_first("massEnd")),
                "adm141a_caliber": float(rocket_a.get_first("caliber")),
                "adm141a_CxK": float(rocket_a.get_first("CxK")),
                "adm141a_guidanceType": str(rocket_a.get_first("guidanceType")),
                "adm141a_lockAfterLaunch": bool(guidance_a.get_first("lockAfterLaunch")),
                "adm141a_mandatoryDesignationSources": bool(guidance_a.get_first("radarSeeker").get_first("mandatoryDesignationSources")),
                "adm141a_receiverRange": float(guidance_a.get_first("radarSeeker").get_first("receiver").get_first("range")),
                "adm141a_altitudeHoldEnabled": bool(ap_a.get_first("altitudeHoldEnabled")),
                "adm141a_useAbsoluteAltitude": bool(ap_a.get_first("useAbsoluteAltitude")),
                "adm141a_targetAlt": float(ap_a.get_first("timeToHitToAltitude0")[1]),
                "adm141a_glideAngleMin": float(lim_a[0]),
                "adm141a_timeFire": float(rocket_a.get_first("timeFire")),
                "adm141a_force": float(rocket_a.get_first("force")),
                "adm141a_wingAreaMult": float(rocket_a.get_first("wingAreaMult")),
                "adm141a_radar_mult": float(rocket_a.get_first("signature").get_first("radar").get_first("multiplier")),
                "adm141c_mass": float(rocket_c.get_first("mass")),
                "adm141c_caliber": float(rocket_c.get_first("caliber")),
                "adm141c_CxK": float(rocket_c.get_first("CxK")),
                "adm141c_guidanceType": str(rocket_c.get_first("guidanceType")),
                "adm141c_lockAfterLaunch": bool(guidance_c.get_first("lockAfterLaunch")),
                "adm141c_mandatoryDesignationSources": bool(guidance_c.get_first("radarSeeker").get_first("mandatoryDesignationSources")),
                "adm141c_receiverRange": float(guidance_c.get_first("radarSeeker").get_first("receiver").get_first("range")),
                "adm141c_altitudeHoldEnabled": bool(ap_c.get_first("altitudeHoldEnabled")),
                "adm141c_useAbsoluteAltitude": bool(ap_c.get_first("useAbsoluteAltitude")),
                "adm141c_targetAlt": float(ap_c.get_first("timeToHitToAltitude0")[1]),
                "adm141c_glideAngleMin": float(lim_c[0]),
                "adm141c_timeFire": float(rocket_c.get_first("timeFire")),
                "adm141c_force": float(rocket_c.get_first("force")),
                "adm141c_machMax": float(rocket_c.get_first("machMax")),
                "adm141c_wingAreaMult": float(rocket_c.get_first("wingAreaMult")),
                "adm141c_radar_mult": float(rocket_c.get_first("signature").get_first("radar").get_first("multiplier")),
            },
        }


if __name__ == "__main__":
    print(json.dumps(verify(*(Path(argument) for argument in sys.argv[1:])), ensure_ascii=False, indent=2))
