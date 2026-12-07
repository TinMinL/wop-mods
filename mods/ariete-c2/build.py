"""Build the C2 Ariete (公羊 C2) WOP 0.9.6 mod package.

Stage 1 (v0.1.0): Full C2 Ariete gameplay/BLK baseline reusing it_ariete_amv_pt1 3D model.
Stage 3 (v0.2.x): Blender+CDK compiled 3D model/collision/xray GRP & DXP assets.
Stage 4 (v0.3.0): Authentic War Thunder PBR tank shaders + crisp sharp-edge normals +
  dynModelDesc.bin delta, full composite armor (zero air armor) + spall liners,
  Iron Fist hard-kill APS, 4.5s bustle autoloader, 20mm Rh-202 RWS autocannon,
  Leonardo 120/45 main gun (DM53 / M322 / M339 HE-TF), IRST auto-tracker + LWS,
  ESS engine smoke, 12x smoke grenades, 1600 hp engine, and hydropneumatic suspension.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import csv
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

WORKSPACE = Path(__file__).resolve().parents[3]
GAME_096 = WORKSPACE / "WarThunderOffline_096"
BASE_096 = GAME_096 / "data/client-base/2.61.0.11"
WORK_DIR = WORKSPACE / "work/ariete-c2"

sys.path.insert(0, str(GAME_096 / "tools"))
import extract_resources  # noqa: F401
from blk.text import serialize as serialize_blk_text
from blk.types import Bool, DictSection, Float, Float2, Float3, Int, Int2, Name, Str
from build_dynamic_battle_ratings import read_blk
from vromfs.bin import BinFile
from vromfs.vromfs import VromfsFile

MOD_ID = "ariete_c2"
UNIT_ID = "mod_ariete_c2_c2"
BASE_UNIT = "it_ariete_amv_pt1"
DONOR_CENTAURO2 = "it_centauro_2"
DONOR_APS = "uk_challenger_2_bn"
DONOR_IRST = "il_merkava_mk_4m"
DONOR_HYDRO = "jp_type_10"

MAIN_GUN_BLK = "gamedata/weapons/groundModels_weapons/120mm_rheinmetall_l55_a1_user_cannon.blk"
RWS_25MM_BLK = "gamedata/weapons/groundModels_weapons/25mm_Oerlikon_KBA_Freccia_user_cannon.blk"
HERO120_BLK = "gamedata/weapons/mod_ariete_c2/120mm_hero_120_loitering_launcher.blk"

MODEL_RES_NAME = "mod_ariete_c2_model"
MODEL_GRP_NAME = "mod_ariete_c2_model.grp"
MODEL_GRPCACHE_NAME = "mod_ariete_c2_model.grpcache.bin"
MODEL_DXP_NAME = "mod_ariete_c2_tex.dxp.bin"
MODEL_DXPCACHE_NAME = "mod_ariete_c2_tex.dxp.bincache.bin"
MODEL_DESC_NAME = "mod_ariete_c2_desc.bin"

ZIP_DATE_TIME = (2026, 12, 4, 0, 0, 0)
STAGE1_VERSION = "0.1.0"
STAGE3_VERSION = "0.4.0"


def _set_scalar(section: DictSection, key: str, value) -> None:
    section[Name.of(key)] = [value]


def _walk_sections(section: DictSection):
    yield section
    for vals in section.values():
        for v in vals:
            if isinstance(v, DictSection):
                yield from _walk_sections(v)


def _build_hero120_weapon_dict() -> DictSection:
    """Build commonWeapons entry for the 4-cell Hero-120 loitering munition pod (gunner5)."""
    w = DictSection()
    _set_scalar(w, "trigger", Str("gunner5"))
    _set_scalar(w, "triggerGroup", Str("special"))
    _set_scalar(w, "blk", Str(HERO120_BLK))
    _set_scalar(w, "flash", Str("emtr_rocket_flame_01"))
    _set_scalar(w, "useEmitter", Bool(True))
    _set_scalar(w, "emitter", Str("bone_rocket_01"))
    _set_scalar(w, "emitterGenRange", Int2((1, 4)))
    _set_scalar(w, "emitterGenFmt", Str("bone_rocket_%02d"))
    _set_scalar(w, "skipAxisEmitterCheck", Bool(True))
    _set_scalar(w, "recoilMultiplier", Float(0.05))
    _set_scalar(w, "changeBulletTypeForSet", Bool(True))
    _set_scalar(w, "staticElevation", Float(28.0))
    _set_scalar(w, "maxAdditionalPitch", Float(0.0))
    _set_scalar(w, "barrelDP", Str("loiter_pod_01_dm"))
    _set_scalar(w, "brokenBarrelAllowShoot", Bool(False))
    _set_scalar(w, "createGunEffects", Bool(True))
    _set_scalar(w, "defaultYaw", Float(0.0))
    _set_scalar(w, "defaultPitch", Float(0.0))
    _set_scalar(w, "speedYaw", Float(25.0))
    _set_scalar(w, "speedPitch", Float(25.0))
    _set_scalar(w, "fireConeAngle", Float(1.0))
    _set_scalar(w, "bullets", Int(4))
    _set_scalar(w, "salvoAmount", Float(100.0))
    _set_scalar(w, "ChainfireTime", Float(0.0))
    _set_scalar(w, "DelayAfterShoot", Float(2.0))
    _set_scalar(w, "AttackMaxRadius", Float(12000.0))
    _set_scalar(w, "accuracyAir", Float(0.0))
    _set_scalar(w, "accuracyGnd", Float(1.5))
    _set_scalar(w, "errMeasureVel", Float(0.0))
    _set_scalar(w, "errMeasureVelFast", Float(0.0))
    _set_scalar(w, "errMeasureVelFwdShift", Float(0.0))
    _set_scalar(w, "errMeasureVelDir", Float(0.0))
    _set_scalar(w, "errTargettingOn100kmph", Float(0.0))
    _set_scalar(w, "errTargetting", Float(3.0))

    tur = DictSection()
    _set_scalar(tur, "head", Str("bone_loiter_pod"))
    _set_scalar(tur, "gun", Str("bone_loiter_pod"))
    _set_scalar(tur, "gunnerDm", Str("gunner_dm"))
    _set_scalar(tur, "secondGunnerDm", Str("commander_dm"))
    _set_scalar(tur, "rotatedTurret", Str("bone_turret"))
    tur[Name.of("verDriveDm")] = [Str("fire_control_system_dm"), Str("fire_control_system_01_dm")]
    tur[Name.of("horDriveDm")] = [Str("fire_control_system_dm"), Str("fire_control_system_01_dm")]
    tur[Name.of("shootingDmPart")] = [Str("fire_control_system_dm"), Str("fire_control_system_01_dm")]
    w[Name.of("turret")] = [tur]

    lim = DictSection()
    _set_scalar(lim, "yaw", Float2((0.0, 0.0)))
    _set_scalar(lim, "pitch", Float2((-5.0, 15.0)))
    w[Name.of("limits")] = [lim]
    return w


def build_loitering_weapon_blk(aces: VromfsFile) -> bytes:
    """Build Hero-120 MITL FPV + LOAL/LOBL loitering munition launcher BLK from Spike-Freccia & Spike-NLOS."""
    launcher = deepcopy(read_blk(aces, "gamedata/weapons/groundmodels_weapons/110mm_spike_freccia_rocket_launchr_user_cannon.blk"))
    spike_nlos = read_blk(aces, "gamedata/weapons/rocketguns/spike_nlos.blk")
    nlos_rocket = spike_nlos.get_first("rocket")
    nlos_fpv = nlos_rocket.get_first("fpvModeSettings")
    nlos_guid = nlos_rocket.get_first("guidance")

    _set_scalar(launcher, "aimMaxDist", Float(12000.0))
    _set_scalar(launcher, "bulletsCartridge", Int(4))
    _set_scalar(launcher, "reloadTime", Float(18.0))
    _set_scalar(launcher, "shotFreq", Float(0.5))

    for bullet_host in (launcher, launcher.get_first("110mm_spike_lr")):
        if not isinstance(bullet_host, DictSection):
            continue
        b = bullet_host.get_first("bullet")
        if not isinstance(b, DictSection):
            continue
        _set_scalar(b, "bulletName", Str("120mm_hero_120"))
        _set_scalar(b, "caliber", Float(0.12))
        r = b.get_first("rocket")
        if not isinstance(r, DictSection):
            continue

        guid = deepcopy(nlos_guid)
        ga = guid.get_first("guidanceAutopilot")
        if isinstance(ga, DictSection):
            _set_scalar(ga, "altitudeHoldEnabled", Bool(True))
            _set_scalar(ga, "timeToHitToAltitude0", Float2((1.0, 260.0)))
            _set_scalar(ga, "altitudeHoldTargetElevation", Float(-38.0))
            _set_scalar(ga, "altitudeHoldAngleLimith", Float2((-10.0, 22.0)))
        r[Name.of("fpvModeSettings")] = [deepcopy(nlos_fpv)]
        r[Name.of("guidance")] = [guid]

        _set_scalar(r, "bulletName", Str("120mm_hero_120"))
        _set_scalar(r, "caliber", Float(0.12))
        _set_scalar(r, "timeLife", Float(120.0))
        _set_scalar(r, "startSpeed", Float(28.0))
        _set_scalar(r, "maxSpeed", Float(145.0))
        _set_scalar(r, "endSpeed", Float(145.0))
        _set_scalar(r, "maxDistance", Float(12000.0))
        _set_scalar(r, "operatedDist", Float(12000.0))
        _set_scalar(r, "rangeMax", Float(12000.0))
        _set_scalar(r, "minDistance", Float(30.0))
        _set_scalar(r, "force", Float(1400.0))
        _set_scalar(r, "force1", Float(320.0))
        _set_scalar(r, "timeFire", Float(1.2))
        _set_scalar(r, "timeFire1", Float(85.0))
        _set_scalar(r, "explosiveType", Str("lx14"))
        _set_scalar(r, "explosiveMass", Float(2.2))

        cd = r.get_first("cumulativeDamage")
        if not isinstance(cd, DictSection):
            cd = deepcopy(nlos_rocket.get_first("cumulativeDamage"))
            r[Name.of("cumulativeDamage")] = [cd]
        _set_scalar(cd, "armorPower", Float(1000.0))

    out = io.StringIO()
    serialize_blk_text(launcher, out, check_cycle=True)
    text = out.getvalue()
    assert text.count("{") == text.count("}"), "Unbalanced Hero-120 BLK braces"
    assert '"hasFPVMode":b = true' in text, "Hero-120 BLK missing MITL FPV mode"
    return text.encode("utf-8")


def _upgrade_common_weapons(
    cw: DictSection,
    centauro2_hmg: DictSection,
    *,
    smoke_weapon: DictSection | None = None,
    stage: int,
) -> None:
    """Apply C2 120/55 L55A1 + 4.5s autoloader, 25mm Oerlikon RWS, always-on smoke, and Hero-120 pod."""
    weapons = cw.get(Name.of("Weapon"), [])
    has_rws = False
    has_smoke = False
    has_loiter = False
    for w in weapons:
        trig = str(w.get_first("trigger", ""))
        tgrp = str(w.get_first("triggerGroup", ""))
        if trig == "gunner0":
            if stage >= 3:
                _set_scalar(w, "blk", Str(MAIN_GUN_BLK))
                _set_scalar(w, "bullets", Int(30))
                _set_scalar(w, "autoLoader", Bool(True))
                _set_scalar(w, "shotFreq", Float(0.2222))  # 4.5s fixed autoloader cycle
                _set_scalar(w, "speedYaw", Float(50.0))
                _set_scalar(w, "speedPitch", Float(30.0))
            else:
                _set_scalar(w, "speedYaw", Float(45.0))
                _set_scalar(w, "speedPitch", Float(25.0))
        elif trig == "gunner2":
            has_rws = True
        elif tgrp == "smoke":
            has_smoke = True
            if stage >= 3:
                _set_scalar(w, "bullets", Int(12))
                _set_scalar(w, "salvo", Int(4))
        elif trig == "gunner5":
            has_loiter = True

    if stage >= 3 and not has_smoke and smoke_weapon is not None:
        smk = deepcopy(smoke_weapon)
        _set_scalar(smk, "bullets", Int(12))
        _set_scalar(smk, "salvo", Int(4))
        weapons.append(smk)

    if not has_rws:
        rws = deepcopy(centauro2_hmg)
        _set_scalar(rws, "trigger", Str("gunner2"))
        _set_scalar(rws, "triggerGroup", Str("machinegun"))
        if stage >= 3:
            _set_scalar(rws, "blk", Str(RWS_25MM_BLK))
            _set_scalar(rws, "bullets", Int(600))
            _set_scalar(rws, "isBulletBelt", Bool(True))
            _set_scalar(rws, "rearmCartridgeTime", Float(15.0))
            _set_scalar(rws, "recoilOffset", Float(0.015))
            _set_scalar(rws, "speedYaw", Float(90.0))
            _set_scalar(rws, "speedPitch", Float(65.0))
            _set_scalar(rws, "emitter", Str("emtr_mg_flame_01"))
            _set_scalar(rws, "flash", Str("emtr_mg_flame_01"))
            _set_scalar(rws, "barrelDP", Str("gun_barrel_01_dm"))
            lim = rws.get_first("limits")
            if isinstance(lim, DictSection):
                _set_scalar(lim, "yaw", Float2((-180.0, 180.0)))
                _set_scalar(lim, "pitch", Float2((-10.0, 65.0)))
            stab = rws.get_first("gunStabilizer")
            if not isinstance(stab, DictSection):
                stab = DictSection()
                rws[Name.of("gunStabilizer")] = [stab]
            _set_scalar(stab, "hasVerticalGunFreeMode", Bool(False))
            _set_scalar(stab, "hasHorizontal", Bool(True))
            _set_scalar(stab, "horizontalOmegaMult", Float(1.0))
            _set_scalar(stab, "horizontalSpeedLimitKPH", Float(75.0))
            _set_scalar(stab, "hasVertical", Bool(True))
            _set_scalar(stab, "verticalOmegaMult", Float(1.0))
            _set_scalar(stab, "verticalSpeedLimitKPH", Float(75.0))
        else:
            _set_scalar(rws, "bullets", Int(400))
            _set_scalar(rws, "speedYaw", Float(90.0))
            _set_scalar(rws, "speedPitch", Float(90.0))
            _set_scalar(rws, "emitter", Str("bone_mg_aa_v_01"))
            _set_scalar(rws, "flash", Str("bone_mg_aa_v_01"))
            _set_scalar(rws, "barrelDP", Str("gun_barrel_01_dm"))

        tur = rws.get_first("turret")
        if isinstance(tur, DictSection):
            _set_scalar(tur, "head", Str("bone_mg_aa_h_01"))
            _set_scalar(tur, "gun", Str("bone_mg_aa_v_01"))
            _set_scalar(tur, "gunnerDm", Str("gunner_dm"))
            _set_scalar(tur, "secondGunnerDm", Str("commander_dm"))
        weapons.append(rws)

    if stage >= 3 and not has_loiter:
        weapons.append(_build_hero120_weapon_dict())


def _upgrade_night_vision(nv: DictSection) -> None:
    """Upgrade gunner and commander thermals to 3rd-gen 1200x800."""
    for role in ("gunnerThermal", "commanderViewThermal"):
        sub = nv.get_first(role)
        if not isinstance(sub, DictSection):
            sub = DictSection()
            nv[Name.of(role)] = [sub]
        _set_scalar(sub, "resolution", Int2((1200, 800)))
        _set_scalar(sub, "noiseFactor", Float(0.04))


def _upgrade_damage_parts(dp: DictSection, *, stage: int) -> None:
    """Eliminate all spaced_armor_air, upgrade composite NERA + WAR/PSO + spall liners + APS/autoloader."""
    hull = dp.get_first("hull")
    if isinstance(hull, DictSection) and stage >= 3:
        for k, th in (
            ("superstructure_front_dm", 95.0),
            ("body_front_dm", 110.0),
            ("turret_04_front_dm", 60.0),
            ("superstructure_side_dm", 55.0),
            ("body_side_dm", 55.0),
            ("turret_02_front_dm", 45.0),
            ("turret_03_front_dm", 50.0),
        ):
            sub = hull.get_first(k)
            if isinstance(sub, DictSection):
                _set_scalar(sub, "armorThickness", Float(th))

    turret = dp.get_first("turret")
    if isinstance(turret, DictSection) and stage >= 3:
        for k, th in (
            ("turret_01_front_dm", 90.0),
            ("turret_05_front_dm", 65.0),
            ("turret_06_front_dm", 80.0),
            ("turret_07_front_dm", 65.0),
            ("turret_10_front_dm", 120.0),
            ("turret_06_side_dm", 80.0),
            ("turret_08_side_dm", 75.0),
        ):
            sub = turret.get_first(k)
            if isinstance(sub, DictSection):
                _set_scalar(sub, "armorThickness", Float(th))
                if k == "turret_10_front_dm":
                    _set_scalar(sub, "genericArmorQuality", Float(0.95))
                    _set_scalar(sub, "cumulativeArmorQuality", Float(1.6))

    mask = dp.get_first("mask")
    if isinstance(mask, DictSection) and stage >= 3:
        _set_scalar(mask, "gun_mask_dm", mask.get_first("gun_mask_dm"))
        gm = mask.get_first("gun_mask_dm")
        if isinstance(gm, DictSection):
            _set_scalar(gm, "armorThickness", Float(220.0))
        for i, th in ((1, 120.0), (2, 85.0), (3, 110.0), (4, 130.0), (5, 150.0), (6, 95.0)):
            sub = mask.get_first(f"gun_mask_{i:02d}_dm")
            if isinstance(sub, DictSection):
                _set_scalar(sub, "armorThickness", Float(th))

    cs = dp.get_first("composite_screen")
    if isinstance(cs, DictSection):
        _set_scalar(cs, "armorThickness", Float(75.0 if stage >= 3 else 55.0))
        _set_scalar(cs, "hp", Float(1200.0 if stage >= 3 else 900.0))
        if stage >= 3:
            _set_scalar(cs, "genericArmorQuality", Float(0.65))
            _set_scalar(cs, "cumulativeArmorQuality", Float(1.8))

    sl = dp.get_first("hull_spall_liner")
    if isinstance(sl, DictSection):
        _set_scalar(sl, "armorThickness", Float(40.0 if stage >= 3 else 30.0))
        _set_scalar(sl, "hp", Float(400.0 if stage >= 3 else 250.0))
        _set_scalar(sl, "createSecondaryShatters", Bool(False))

    # Replace ALL spaced_armor_air & zero-quality voids with true modern composite NERA
    ia = dp.get_first("inner_armor")
    if isinstance(ia, DictSection):
        inner_upgrades = {
            "composite_armor_hull_01_dm": ("leopard_2a5_turret_nera", 240.0, 0.85, 2.2),
            "composite_armor_hull_05_dm": ("leopard_2a5_turret_nera", 240.0, 0.85, 2.2),
            "composite_armor_hull_03_dm": ("RHAHH_tank", 25.0, 1.0, 1.0),
            "composite_armor_hull_04_dm": ("RHAHH_tank", 25.0, 1.0, 1.0),
            "composite_armor_hull_06_dm": ("RHAHH_tank", 25.0, 1.0, 1.0),
            "composite_armor_turret_01_dm": ("leopard_2a5_turret_nera", 320.0, 0.92, 2.4),
            "composite_armor_turret_02_dm": ("leopard_2a5_turret_nera", 280.0, 0.90, 2.4),
            "composite_armor_turret_03_dm": ("leopard_2a5_turret_nera", 280.0, 0.90, 2.4),
            "composite_armor_turret_04_dm": ("leopard_2a5_turret_nera", 180.0, 0.85, 2.2),
            "composite_armor_turret_06_dm": ("RHAHH_tank", 60.0, 1.0, 1.0),
        }
        for k, (acls, th, gen_q, cum_q) in inner_upgrades.items():
            sub = ia.get_first(k)
            if not isinstance(sub, DictSection):
                continue
            _set_scalar(sub, "armorClass", Str(acls))
            _set_scalar(sub, "armorThickness", Float(th if stage >= 3 else min(th, 160.0)))
            _set_scalar(sub, "createSecondaryShatters", Bool(False))
            sub.pop(Name.of("armorQuality"), None)
            if gen_q != 1.0 or cum_q != 1.0:
                _set_scalar(sub, "genericArmorQuality", Float(gen_q))
                _set_scalar(sub, "cumulativeArmorQuality", Float(cum_q))

    aa = dp.get_first("additional_armor")
    if isinstance(aa, DictSection):
        if stage >= 3:
            _set_scalar(aa, "genericArmorQuality", Float(0.75))
            _set_scalar(aa, "cumulativeArmorQuality", Float(2.0))
        for k, th in (
            ("ex_armor_turret_04_dm", 220.0 if stage >= 3 else 180.0),
            ("ex_armor_turret_05_dm", 200.0 if stage >= 3 else 150.0),
            ("ex_armor_turret_06_dm", 200.0 if stage >= 3 else 160.0),
            ("ex_armor_turret_07_dm", 200.0 if stage >= 3 else 150.0),
            ("ex_armor_turret_08_dm", 220.0 if stage >= 3 else 180.0),
            ("ex_armor_body_l_07_dm", 190.0 if stage >= 3 else 160.0),
            ("ex_armor_body_r_07_dm", 190.0 if stage >= 3 else 160.0),
        ):
            sub = aa.get_first(k)
            if isinstance(sub, DictSection):
                _set_scalar(sub, "armorThickness", Float(th))

        if stage >= 3:
            for side in ("l", "r"):
                for idx in range(1, 8):
                    name = f"ex_armor_{side}_{idx:02d}_dm"
                    if Name.of(name) not in aa:
                        blk = DictSection()
                        _set_scalar(blk, "armorThickness", Float(110.0))
                        aa[Name.of(name)] = [blk]
                for idx in range(1, 6):
                    name = f"ex_armor_turret_{side}_{idx:02d}_dm"
                    if Name.of(name) not in aa:
                        blk = DictSection()
                        _set_scalar(blk, "armorThickness", Float(125.0))
                        aa[Name.of(name)] = [blk]

    if stage >= 3:
        cb = dp.get_first("cannon_breech")
        if isinstance(cb, DictSection) and Name.of("autoloader_dm") not in cb:
            al = DictSection()
            _set_scalar(al, "armorThickness", Float(5.0))
            _set_scalar(al, "armorThrough", Float(1.0))
            _set_scalar(al, "ignoreSolidDimension", Bool(True))
            cb[Name.of("autoloader_dm")] = [al]

        aps_s = DictSection()
        _set_scalar(aps_s, "armorClass", Str("RHA_tank_modern"))
        _set_scalar(aps_s, "hp", Float(240.0))
        _set_scalar(aps_s, "armorThickness", Float(20.0))
        _set_scalar(aps_s, "restrainDamage", Float(0.5))
        _set_scalar(aps_s, "createSecondaryShatters", Bool(False))
        _set_scalar(aps_s, "hidableInViewer", Bool(True))
        aps_s[Name.of("aps_sensor_01_dm")] = [DictSection()]
        aps_s[Name.of("aps_sensor_02_dm")] = [DictSection()]
        dp[Name.of("aps_sensors")] = [aps_s]

        aps_l = DictSection()
        _set_scalar(aps_l, "armorClass", Str("RHA_tank_modern"))
        _set_scalar(aps_l, "hp", Float(240.0))
        _set_scalar(aps_l, "armorThickness", Float(20.0))
        _set_scalar(aps_l, "restrainDamage", Float(0.5))
        _set_scalar(aps_l, "createSecondaryShatters", Bool(False))
        aps_l[Name.of("aps_launcher_01_dm")] = [DictSection()]
        aps_l[Name.of("aps_launcher_02_dm")] = [DictSection()]
        dp[Name.of("aps_launchers")] = [aps_l]

        # Empty ALL hull ammo DM hitboxes (ammo_body_01..27_dm)
        ammo_dp = dp.get_first("ammo")
        if isinstance(ammo_dp, DictSection):
            for k in list(ammo_dp.keys()):
                if str(k).startswith("ammo_body_"):
                    del ammo_dp[k]

        # Add Hero-120 loitering pod DM armor block
        lpod = DictSection()
        _set_scalar(lpod, "armorClass", Str("RHA_tank_modern"))
        _set_scalar(lpod, "hp", Float(150.0))
        _set_scalar(lpod, "armorThickness", Float(12.0))
        _set_scalar(lpod, "restrainDamage", Float(0.5))
        _set_scalar(lpod, "createSecondaryShatters", Bool(False))
        lpod[Name.of("loiter_pod_01_dm")] = [DictSection()]
        dp[Name.of("loiter_pod")] = [lpod]


def _upgrade_xray_viewer(unit: DictSection) -> None:
    """Update xray_viewer_data labels from spaced_armor/air to composite NERA."""
    for sub in _walk_sections(unit):
        if Name.of("titleLoc") in sub and str(sub.get_first("titleLoc", "")) == "spaced_armor":
            _set_scalar(sub, "titleLoc", Str("composite_armor"))
        if Name.of("xrayArmorClass") in sub and str(sub.get_first("xrayArmorClass", "")) == "spaced_armor_air":
            _set_scalar(sub, "xrayArmorClass", Str("leopard_2a5_turret_nera"))
        if Name.of("dmPart") in sub and Name.of("xrayTextThickness") in sub:
            part = str(sub.get_first("dmPart", ""))
            if part == "composite_armor_hull_01_dm":
                _set_scalar(sub, "xrayTextThickness", Float(240.0))
            elif part == "composite_armor_turret_01_dm":
                _set_scalar(sub, "xrayTextThickness", Float2((220.0, 420.0)))


def _build_sensors_block() -> DictSection:
    """Build combined IRST auto-tracker + LaserBeamRiding + RALM-101 LWS sensors block."""
    s = DictSection()

    s_irst = DictSection()
    _set_scalar(s_irst, "blk", Str("gamedata/sensors/fr_leclerc_auto_target_tracker.blk"))
    _set_scalar(s_irst, "turretIndex", Int(0))
    _set_scalar(s_irst, "designationTurretIndex", Int(0))
    s_irst[Name.of("dmPart")] = [Str("optic_gun_dm"), Str("fire_control_system_dm")]

    s_beam = DictSection()
    _set_scalar(s_beam, "blk", Str("gamedata/sensors/LaserBeamRidingSensor.blk"))

    s_lws = DictSection()
    _set_scalar(s_lws, "blk", Str("gamedata/sensors/it_ralm-101.blk"))
    s_lws[Name.of("dmPart")] = [Str("fire_control_system_dm")]
    _set_scalar(s_lws, "turretWeaponIndex", Int(0))

    s[Name.of("sensor")] = [s_irst, s_beam, s_lws]
    return s


def _build_hydropneumatic(type10_vp: DictSection) -> DictSection:
    """Build Type-10-style movableSuspension adapted to Ariete's 7 roadwheels per side."""
    ms = deepcopy(type10_vp.get_first("movableSuspension"))
    for mode in ("clearance", "roll"):
        sec = DictSection()
        for side in ("l", "r"):
            for i in range(1, 8):
                sec[Name.of(f"wheel_{side}_{i:02d}")] = [DictSection()]
        ms[Name.of(mode)] = [sec]
    pitch = DictSection()
    for w in ("wheel_l_01", "wheel_r_01", "wheel_l_07", "wheel_r_07"):
        pitch[Name.of(w)] = [DictSection()]
    ms[Name.of("pitch")] = [pitch]
    return ms


def build_unit_blk(aces: VromfsFile, char_vromfs: VromfsFile | None, *, stage: int) -> bytes:
    unit = read_blk(aces, f"gamedata/units/tankmodels/{BASE_UNIT}.blk")
    centauro2 = read_blk(aces, f"gamedata/units/tankmodels/{DONOR_CENTAURO2}.blk")
    chally2bn = read_blk(aces, f"gamedata/units/tankmodels/{DONOR_APS}.blk")
    type10 = read_blk(aces, f"gamedata/units/tankmodels/{DONOR_HYDRO}.blk")

    cmods = None
    if char_vromfs is not None:
        cmods = read_blk(char_vromfs, "config/modifications.blk").get_first("modifications")

    c2_hmg = None
    for w in centauro2.get_first("commonWeapons").get(Name.of("Weapon"), []):
        if "12_7mm_M2_HB" in str(w.get_first("blk", "")):
            c2_hmg = w
            break
    if c2_hmg is None:
        raise RuntimeError("Centauro 2 12.7mm M2HB weapon block not found")

    if stage >= 3:
        _set_scalar(unit, "model", Str(MODEL_RES_NAME))

    # Combat mass (59,000 kg), 1600 hp engine, 0.61 m widened tracks, hydropneumatic suspension
    mass_kg = 59000.0 if stage >= 3 else 58000.0
    _set_scalar(unit, "mass", Float(mass_kg))
    vp = unit.get_first("VehiclePhys")
    if isinstance(vp, DictSection):
        mass_sec = vp.get_first("Mass")
        if isinstance(mass_sec, DictSection):
            _set_scalar(mass_sec, "Empty", Float(mass_kg - 1500.0))
            _set_scalar(mass_sec, "Fuel", Float(1500.0))
            _set_scalar(mass_sec, "TakeOff", Float(mass_kg))
        tracks_sec = vp.get_first("tracks")
        if isinstance(tracks_sec, DictSection):
            _set_scalar(tracks_sec, "width", Float(0.61))
        if stage >= 3:
            eng = vp.get_first("engine")
            if isinstance(eng, DictSection):
                _set_scalar(eng, "horsePowers", Float(2000.0))
                _set_scalar(eng, "maxRPM", Float(2600.0))
                _set_scalar(eng, "minRPM", Float(700.0))
            mech = vp.get_first("mechanics")
            if isinstance(mech, DictSection):
                _set_scalar(mech, "maxBrakeForce", Float(560000.0))
                _set_scalar(mech, "neutralGearRatio", Float(12.0))
                gr = mech.get_first("gearRatios")
                if isinstance(gr, DictSection):
                    gr[Name.of("ratio")] = [
                        Float(r) for r in (-1.25, -2.15, -4.1, -9.2, 0.0, 9.2, 4.4, 3.25, 2.4, 1.62, 1.32, 1.04, 0.88)
                    ]
            susp = vp.get_first("suspension")
            if isinstance(susp, DictSection):
                _set_scalar(susp, "suspensionOffsets", Float3((-0.25, -0.17, 0.25)))
            vp[Name.of("movableSuspension")] = [_build_hydropneumatic(type10.get_first("VehiclePhys"))]

    # Commander panoramic sight (Attila-D from Centauro II)
    cv = unit.get_first("commanderView")
    c2_cv = centauro2.get_first("commanderView")
    if isinstance(cv, DictSection) and isinstance(c2_cv, DictSection):
        for fld in ("optics", "zoomOutFov", "zoomInFov", "sightSize"):
            if Name.of(fld) in c2_cv:
                cv[Name.of(fld)] = deepcopy(c2_cv[Name.of(fld)])

    # 3rd-gen 1200x800 thermals
    nv_base = unit.get_first("nightVision")
    if isinstance(nv_base, DictSection):
        _upgrade_night_vision(nv_base)
    else:
        nv_base = DictSection()
        _set_scalar(nv_base, "nightVisionDmPart", Str("fire_control_system_dm"))
        unit[Name.of("nightVision")] = [nv_base]
        _upgrade_night_vision(nv_base)

    if stage >= 3:
        # 1. Iron Fist Hard-Kill APS
        aps = deepcopy(chally2bn.get_first("ActiveProtectionSystem"))
        _set_scalar(aps, "shotCount", Int(8))
        _set_scalar(aps, "reloadTime", Float(0.25))
        _set_scalar(aps, "reactionTime", Float(0.2))
        _set_scalar(aps, "rearmTime", Float(35.0))
        for mod_key in ("LeftModule", "RightModule"):
            msub = aps.get_first(mod_key)
            if isinstance(msub, DictSection):
                _set_scalar(msub, "shotCount", Int(4))
                _set_scalar(msub, "reloadTime", Float(0.25))
                _set_scalar(msub, "reactionTime", Float(0.2))
        unit[Name.of("ActiveProtectionSystem")] = [aps]

        # 2. IRST optical target tracking + LWS
        _set_scalar(unit, "radarCanLockTargetFromTPV", Bool(True))
        unit[Name.of("sensors")] = [_build_sensors_block()]

        # 3. ESS Engine Smoke Screen Emitters (AMV PT1 has emtr_exhaust_01, 02)
        ess = DictSection()
        ess[Name.of("emitter")] = [Str("emtr_exhaust_01"), Str("emtr_exhaust_02")]
        unit[Name.of("smokeScreenExhaustEmitters")] = [ess]

        # 4. Turret bustle autoloader + blowout safety (100% empty hull ammo!)
        st = unit.get_first("ammoStowages")
        if isinstance(st, DictSection):
            ammo1 = st.get_first("ammo1")
            if isinstance(ammo1, DictSection):
                _set_scalar(ammo1, "backupManualLoading", Bool(True))
                _set_scalar(ammo1, "fatalFire", Bool(False))
                _set_scalar(ammo1, "fatalExplosion", Bool(False))
                kept_shells = []
                for shells in ammo1.get(Name.of("shells"), []):
                    if not isinstance(shells, DictSection):
                        continue
                    has_body = any(str(k).startswith("ammo_body_") for k in shells.keys())
                    if has_body:
                        continue
                    _set_scalar(shells, "fireParamsPreset", Str("turret_bustle"))
                    _set_scalar(shells, "fatalFire", Bool(False))
                    _set_scalar(shells, "fatalExplosion", Bool(False))
                    _set_scalar(shells, "autoLoad", Bool(True))
                    shells[Name.of("autoloader")] = [Str("autoloader_dm"), Str("power_system_dm")]
                    for k in list(shells.keys()):
                        if str(k).startswith("ammo_turret_"):
                            rack_sec = shells.get_first(str(k))
                            if isinstance(rack_sec, DictSection):
                                _set_scalar(rack_sec, "count", Int(2))  # 15 * 2 = 30 rounds total in bustle
                    kept_shells.append(shells)
                ammo1[Name.of("shells")] = kept_shells

    # Extract stock smoke Weapon block from tank_smoke_screen_system_mod so base commonWeapons also has smoke
    smoke_weapon = None
    mods = unit.get_first("modifications")
    if isinstance(mods, DictSection):
        smk_mod = mods.get_first("tank_smoke_screen_system_mod")
        if isinstance(smk_mod, DictSection):
            eff = smk_mod.get_first("effects")
            if isinstance(eff, DictSection):
                scw = eff.get_first("commonWeapons")
                if isinstance(scw, DictSection):
                    for sw in scw.get(Name.of("Weapon"), []):
                        if str(sw.get_first("triggerGroup", "")) == "smoke":
                            smoke_weapon = deepcopy(sw)
                            break

    # Dual-path sync for all commonWeapons & nightVision & sensors across modifications
    _upgrade_common_weapons(unit.get_first("commonWeapons"), c2_hmg, smoke_weapon=smoke_weapon, stage=stage)
    if isinstance(mods, DictSection):
        for sub in _walk_sections(mods):
            if Name.of("commonWeapons") in sub:
                for cw_blk in sub[Name.of("commonWeapons")]:
                    if isinstance(cw_blk, DictSection):
                        _upgrade_common_weapons(cw_blk, c2_hmg, smoke_weapon=smoke_weapon, stage=stage)
            if Name.of("nightVision") in sub:
                for nv_blk in sub[Name.of("nightVision")]:
                    if isinstance(nv_blk, DictSection):
                        _upgrade_night_vision(nv_blk)

        if stage >= 3:
            # Ensure LWS mod keeps IRST tracker in its replacement sensors block
            if Name.of("laser_rangefinder_lws") in mods:
                lws_sec = deepcopy(cmods.get_first("laser_rangefinder_lws")) if (cmods and cmods.get_first("laser_rangefinder_lws")) else DictSection()
                eff = lws_sec.get_first("effects") if isinstance(lws_sec.get_first("effects"), DictSection) else DictSection()
                eff[Name.of("sensors")] = [_build_sensors_block()]
                lws_sec[Name.of("effects")] = [eff]
                mods[Name.of("laser_rangefinder_lws")] = [lws_sec]

            # Replace incompatible AMV L44/Rh202 ammo mods with L/55A1, 25mm Oerlikon KBA, and Hero-120 mods
            for old_mod in ("120mm_DM53_APDS_FS", "120mm_DM53_APDS_FS_ammo_pack", "120mm_NATO_HE_FS"):
                mods.pop(Name.of(old_mod), None)
            for k in list(mods.keys()):
                if str(k).startswith("20mm_rh202_"):
                    del mods[k]

            for extra_mod in (
                "tank_engine_smoke_screen_system",
                "120mm_NATO_APDS_FS",
                "120mm_NATO_APDS_FS_ammo_pack",
                "120mm_DM_HE_FS",
                "120mm_DM_HE_FS_ammo_pack",
                "120mm_DM_APDS_FS",
                "120mm_DM_APDS_FS_ammo_pack",
                "25mm_M242_HE",
                "25mm_M242_HE_ammo_pack",
                "25mm_M242_APDS",
                "25mm_M242_APDS_ammo_pack",
                "25mm_M242_APDS_FS",
                "25mm_M242_APDS_FS_ammo_pack",
                "110mm_spike_lr",
            ):
                if Name.of(extra_mod) not in mods:
                    mods[Name.of(extra_mod)] = [DictSection()]

    dp = unit.get_first("DamageParts")
    if isinstance(dp, DictSection):
        _upgrade_damage_parts(dp, stage=stage)

    if stage >= 3:
        _upgrade_xray_viewer(unit)

    out = io.StringIO()
    serialize_blk_text(unit, out, check_cycle=True)
    return out.getvalue().encode("utf-8")


def build_units_csv(lang: VromfsFile) -> bytes:
    buf = io.BytesIO()
    lang.unpack_into(PurePosixPath("lang/units.csv"), buf)
    base_rows = list(csv.reader(io.StringIO(buf.getvalue().decode("utf-8-sig"), newline=""), delimiter=";"))
    header = base_rows[0]
    col_en = header.index("<English>")
    col_zh = header.index("<Chinese>")
    col_tc = header.index("<TChinese>")
    ncols = len(header)

    entries = {
        f"{UNIT_ID}_shop": ("C2 Ariete", "公羊 C2", "公羊 C2"),
        f"{UNIT_ID}_0": ("C2 Ariete", "公羊 C2 主战坦克", "公羊 C2 主力戰車"),
        f"{UNIT_ID}_1": ("C2 Ariete", "公羊 C2", "公羊 C2"),
        f"{UNIT_ID}_2": ("MBT", "主战坦克", "主力戰車"),
    }

    rows = [header]
    for key, (en, zh, tc) in entries.items():
        row = [en] * ncols
        row[0] = key
        row[col_en] = en
        row[col_zh] = zh
        row[col_tc] = tc
        row[-2] = ""
        row[-1] = ""
        rows.append(row)

    out = io.StringIO(newline="")
    writer = csv.writer(out, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerows(rows)
    return ("\ufeff" + out.getvalue()).encode("utf-8")


def build_units_weaponry_csv(lang: VromfsFile) -> bytes:
    buf = io.BytesIO()
    lang.unpack_into(PurePosixPath("lang/units_weaponry.csv"), buf)
    base_rows = list(csv.reader(io.StringIO(buf.getvalue().decode("utf-8-sig"), newline=""), delimiter=";"))
    header = base_rows[0]
    col_en = header.index("<English>")
    col_zh = header.index("<Chinese>")
    col_tc = header.index("<TChinese>")
    ncols = len(header)

    entries = {
        "weapons/120mm_hero_120_loitering_launcher": ("Hero-120 loitering munition", "Hero-120 巡飞弹", "Hero-120 巡飛彈"),
        "weapons/120mm_hero_120_loitering_launcher/short": ("Hero-120", "Hero-120", "Hero-120"),
        "weapons/120mm_hero_120": ("Hero-120 loitering munition", "Hero-120 巡飞弹", "Hero-120 巡飛彈"),
        "weapons/120mm_hero_120/short": ("Hero-120", "Hero-120", "Hero-120"),
        "120mm_hero_120": ("Hero-120 loitering munition", "Hero-120 巡飞弹", "Hero-120 巡飛彈"),
        "120mm_hero_120/name": ("Hero-120 loitering munition", "Hero-120 巡飞弹", "Hero-120 巡飛彈"),
        "120mm_hero_120/name/short": ("Hero-120", "Hero-120", "Hero-120"),
    }

    rows = [header]
    for key, (en, zh, tc) in entries.items():
        row = [en] * ncols
        row[0] = key
        row[col_en] = en
        row[col_zh] = zh
        row[col_tc] = tc
        row[-2] = ""
        row[-1] = ""
        rows.append(row)

    out = io.StringIO(newline="")
    writer = csv.writer(out, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerows(rows)
    return ("\ufeff" + out.getvalue()).encode("utf-8")


def build_package(output_zip: Path, *, stage: int) -> dict:
    aces_path = BASE_096 / "aces.vromfs.bin"
    char_path = BASE_096 / "char.vromfs.bin"
    lang_path = GAME_096 / "client/lang.vromfs.bin"

    with BinFile(aces_path) as apack, VromfsFile(apack) as aces, \
         BinFile(char_path) as cpack, VromfsFile(cpack) as char_vromfs:
        unit_blk_bytes = build_unit_blk(aces, char_vromfs, stage=stage)
        hero120_blk_bytes = build_loitering_weapon_blk(aces) if stage >= 3 else b""

    with BinFile(lang_path) as lpack, VromfsFile(lpack) as lang:
        units_csv_bytes = build_units_csv(lang)
        weaponry_csv_bytes = build_units_weaponry_csv(lang)

    blk_str = unit_blk_bytes.decode("utf-8")
    assert blk_str.count("{") == blk_str.count("}") and blk_str.count("{") > 50, "Unbalanced BLK braces"

    version = STAGE1_VERSION if stage == 1 else STAGE3_VERSION
    vehicle_entry = {
        "id": UNIT_ID,
        "base": BASE_UNIT,
        "displayName": "C2 Ariete",
        "rank": 8,
        "battleRating": 12.7 if stage >= 3 else 12.3,
        "previousUnit": BASE_UNIT,
        "nativeFile": f"native/{UNIT_ID}.blk",
    }
    mod_manifest = {
        "specVersion": 1,
        "apiVersion": 1,
        "id": MOD_ID,
        "name": "C2 Ariete 公羊 C2 主战坦克",
        "version": version,
        "description": (
            "意大利 C2 Ariete 完全体 v0.4：原厂 PBR 着色器 + 实心复合装甲与全车防崩落内衬"
            " + 120mm Rh120 L/55A1 主炮（DM53/DM43/DM11 可编程高爆）& 4.5秒尾舱自动装弹机（车体全空弹药架）"
            " + 25mm Oerlikon KBA 遥控武器站 + 4联装 Hero-120 FPV 巡飞弹"
            " + Challenger 2 BN 铁拳 APS + 12发常驻烟雾弹 + 2000hp 高机动动力包。"
        ),
        "defaultEnabled": True,
        "requires": {
            "clientVersion": "2.61.0.11",
            "framework": ">=1.2 <2.0",
        },
        "capabilities": [
            "vehicle.variant",
            "vehicle.native",
            "localization",
        ],
        "vehicles": "vehicles.json",
        "localization": [
            {
                "source": "loc/units.csv",
                "path": "lang/units.csv",
            },
            {
                "source": "loc/units_weaponry.csv",
                "path": "lang/units_weaponry.csv",
            },
        ],
    }

    files: dict[str, bytes] = {
        "vehicles.json": json.dumps([vehicle_entry], ensure_ascii=False, indent=2).encode("utf-8"),
        f"native/{UNIT_ID}.blk": unit_blk_bytes,
        "loc/units.csv": units_csv_bytes,
        "loc/units_weaponry.csv": weaponry_csv_bytes,
    }

    if stage >= 3:
        assets_dir = WORK_DIR / "models/out"
        required = [MODEL_GRP_NAME, MODEL_GRPCACHE_NAME, MODEL_DXP_NAME, MODEL_DXPCACHE_NAME, MODEL_DESC_NAME]
        for fname in required:
            fpath = assets_dir / fname
            if not fpath.is_file():
                raise FileNotFoundError(f"Missing compiled Stage 3 asset: {fpath}")
            files[f"assets/{fname}"] = fpath.read_bytes()

        hero_rel = "native/weapons/120mm_hero_120_loitering_launcher.blk"
        files[hero_rel] = hero120_blk_bytes

        vehicle_entry["model"] = MODEL_RES_NAME
        files["vehicles.json"] = json.dumps([vehicle_entry], ensure_ascii=False, indent=2).encode("utf-8")
        mod_manifest["capabilities"].extend(["vehicle.asset", "weapon.native"])
        mod_manifest["nativeFiles"] = [
            {
                "source": hero_rel,
                "target": HERO120_BLK,
            }
        ]
        mod_manifest["descriptor"] = f"assets/{MODEL_DESC_NAME}"
        mod_manifest["assets"] = [
            {
                "source": f"assets/{MODEL_GRP_NAME}",
                "cache": f"assets/{MODEL_GRPCACHE_NAME}",
                "target": MODEL_GRP_NAME,
                "kind": "model",
            },
            {
                "source": f"assets/{MODEL_DXP_NAME}",
                "cache": f"assets/{MODEL_DXPCACHE_NAME}",
                "target": MODEL_DXP_NAME,
                "kind": "texture",
            },
        ]
        mod_manifest["names"] = [
            MODEL_RES_NAME,
            f"{MODEL_RES_NAME}_skeleton",
            f"{MODEL_RES_NAME}_char",
            f"{MODEL_RES_NAME}_fastphys",
            f"{MODEL_RES_NAME}_dm_skeleton",
            f"{MODEL_RES_NAME}_collision",
            f"{MODEL_RES_NAME}_dmg",
            f"{MODEL_RES_NAME}_dmg_skeleton",
            f"{MODEL_RES_NAME}_dmg_fastphys",
            f"{MODEL_RES_NAME}_xray",
            f"{MODEL_RES_NAME}_xray_skeleton",
            "emtr_mg_flame_01",
            "gun_barrel_01_dm",
            "bone_countermeasure_01_h",
            "bone_countermeasure_02_h",
            "emtr_mortar_flame_21",
            "emtr_mortar_flame_22",
            "emtr_mortar_flame_23",
            "emtr_mortar_flame_24",
            "aps_sensor_01_dm",
            "aps_sensor_02_dm",
            "aps_launcher_01_dm",
            "aps_launcher_02_dm",
            "autoloader_dm",
            "bone_loiter_pod",
            "bone_rocket_01",
            "bone_rocket_02",
            "bone_rocket_03",
            "bone_rocket_04",
            "emtr_rocket_flame_01",
            "loiter_pod_01_dm",
        ]

    files["mod.json"] = json.dumps(mod_manifest, ensure_ascii=False, indent=2).encode("utf-8")

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output_zip, "w", compression=ZIP_DEFLATED, compresslevel=6) as zf:
        for rel in sorted(files):
            zi = ZipInfo(rel, date_time=ZIP_DATE_TIME)
            zi.compress_type = ZIP_DEFLATED
            zf.writestr(zi, files[rel])

    sha256 = hashlib.sha256(output_zip.read_bytes()).hexdigest()
    total_uncompressed = sum(len(v) for v in files.values())
    return {
        "stage": stage,
        "version": version,
        "zip": str(output_zip),
        "zipBytes": output_zip.stat().st_size,
        "uncompressedBytes": total_uncompressed,
        "sha256": sha256,
        "entries": sorted(files),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=int, default=1, choices=(1, 3))
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    if args.output is None:
        if args.stage == 1:
            args.output = WORK_DIR / f"dist/ariete_c2_wop96_v{STAGE1_VERSION}.zip"
        else:
            args.output = WORKSPACE / f"release/latest/ariete_c2_wop96_v{STAGE3_VERSION}.zip"

    info = build_package(args.output, stage=args.stage)
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
