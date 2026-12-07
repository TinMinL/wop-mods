"""Automated unit and real-archive overlay tests for air_wingman_ac8 (Phase 1 MVP)."""
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

PROJECT_DIR = Path(__file__).resolve().parents[1]
LOADER_DIR = PROJECT_DIR.parents[1]
PKG_DIR = PROJECT_DIR / "package/air_wingman_ac8"
POLICY_DAS = PKG_DIR / "files/game/mod_air_wingman_policy_common.das"
REAL_GAME_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
REAL_095P_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline_095+")
REAL_096_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline_096")
REAL_096B_ROOT = Path(r"E:\WOP0.9.6")

sys.path.insert(0, str(LOADER_DIR))
import scriptmod  # noqa: E402


# ---------------------------------------------------------------------------
# Reference Python mirrors of pure-logic formulas in mod_air_wingman_policy_common.das
# (verified against the exact .das definitions during tests)
# ---------------------------------------------------------------------------

SAFETY_NONE = 0
SAFETY_BOUNDARY = 1
SAFETY_AIRPORT = 2
SAFETY_TERRAIN = 3
SAFETY_DEFENSE = 4

CMD_DISPERSE = 0
CMD_FORM_UP = 1
CMD_ATTACK_TARGET = 2
CMD_COVER_ME = 3
CMD_HOLD_FIRE = 4
CMD_RTB = 5


def wingman_safety_owner(
    defending,
    avoiding,
    airport_avoid,
    boundary_return,
    defense_overrides=True,
    terrain_overrides=True,
    airport_overrides=True,
    boundary_overrides=True,
):
    if defending and defense_overrides:
        return SAFETY_DEFENSE
    if avoiding and terrain_overrides:
        return SAFETY_TERRAIN
    if airport_avoid and airport_overrides:
        return SAFETY_AIRPORT
    if boundary_return and boundary_overrides:
        return SAFETY_BOUNDARY
    return SAFETY_NONE


def wingman_step_order(
    command,
    *,
    hold_fire=False,
    allow_sp=True,
    attack_missing_sec=0.0,
    returning=False,
    airborne=True,
    dt=0.5,
    target_valid=False,
    target_alive=False,
    pursuer_valid=False,
    safety_owner=SAFETY_NONE,
    target_timeout=10.0,
):
    if safety_owner != SAFETY_NONE:
        return {
            "next_command": command,
            "phase": 1,
            "formation_active": False,
            "hold_fire": True,
            "allow_sp": False,
            "attack_missing_sec": attack_missing_sec,
            "auto_fallback": False,
            "rtb_completed": False,
            "safety_owner": safety_owner,
        }
    if command == CMD_RTB:
        if not returning and airborne:
            return {
                "next_command": CMD_COVER_ME,
                "phase": 2 if pursuer_valid else 9,
                "formation_active": not pursuer_valid,
                "hold_fire": hold_fire,
                "allow_sp": (not hold_fire) and allow_sp,
                "attack_missing_sec": attack_missing_sec,
                "auto_fallback": False,
                "rtb_completed": True,
                "safety_owner": SAFETY_NONE,
            }
        return {
            "next_command": CMD_RTB,
            "phase": 8,
            "formation_active": False,
            "hold_fire": True,
            "allow_sp": False,
            "attack_missing_sec": attack_missing_sec,
            "auto_fallback": False,
            "rtb_completed": False,
            "safety_owner": SAFETY_NONE,
        }
    if not airborne:
        return {
            "next_command": command,
            "phase": 6,
            "formation_active": False,
            "hold_fire": hold_fire,
            "allow_sp": (not hold_fire) and allow_sp,
            "attack_missing_sec": attack_missing_sec,
            "auto_fallback": False,
            "rtb_completed": False,
            "safety_owner": SAFETY_NONE,
        }
    if command == CMD_FORM_UP:
        return {
            "next_command": CMD_FORM_UP,
            "phase": 9,
            "formation_active": True,
            "hold_fire": True,
            "allow_sp": False,
            "attack_missing_sec": attack_missing_sec,
            "auto_fallback": False,
            "rtb_completed": False,
            "safety_owner": SAFETY_NONE,
        }
    if command == CMD_ATTACK_TARGET:
        if target_valid and target_alive:
            return {
                "next_command": CMD_ATTACK_TARGET,
                "phase": 2,
                "formation_active": False,
                "hold_fire": hold_fire,
                "allow_sp": (not hold_fire) and allow_sp,
                "attack_missing_sec": 0.0,
                "auto_fallback": False,
                "rtb_completed": False,
                "safety_owner": SAFETY_NONE,
            }
        nxt = attack_missing_sec + max(0.0, dt)
        if nxt >= target_timeout:
            return {
                "next_command": CMD_COVER_ME,
                "phase": 2 if pursuer_valid else 9,
                "formation_active": not pursuer_valid,
                "hold_fire": hold_fire,
                "allow_sp": (not hold_fire) and allow_sp,
                "attack_missing_sec": 0.0,
                "auto_fallback": True,
                "rtb_completed": False,
                "safety_owner": SAFETY_NONE,
            }
        return {
            "next_command": CMD_ATTACK_TARGET,
            "phase": 9,
            "formation_active": True,
            "hold_fire": hold_fire,
            "allow_sp": (not hold_fire) and allow_sp,
            "attack_missing_sec": nxt,
            "auto_fallback": False,
            "rtb_completed": False,
            "safety_owner": SAFETY_NONE,
        }
    if command == CMD_COVER_ME:
        return {
            "next_command": CMD_COVER_ME,
            "phase": 2 if pursuer_valid else 9,
            "formation_active": not pursuer_valid,
            "hold_fire": hold_fire,
            "allow_sp": (not hold_fire) and allow_sp,
            "attack_missing_sec": attack_missing_sec,
            "auto_fallback": False,
            "rtb_completed": False,
            "safety_owner": SAFETY_NONE,
        }
    return {
        "next_command": command,
        "phase": 1,
        "formation_active": False,
        "hold_fire": hold_fire,
        "allow_sp": (not hold_fire) and allow_sp,
        "attack_missing_sec": attack_missing_sec,
        "auto_fallback": False,
        "rtb_completed": False,
        "safety_owner": SAFETY_NONE,
    }


def _unpack_vromfs_member(root: Path, archive_path: Path, member_posix: str) -> bytes | None:
    BinFile, _, VromfsFile = scriptmod._load_codecs(root)
    with BinFile(archive_path) as packed:
        with VromfsFile(packed) as arc:
            for m in arc.meta.names_data:
                if m.as_posix() == member_posix:
                    buf = io.BytesIO()
                    arc.unpack_into(m, buf)
                    return buf.getvalue()
    return None


class AirWingmanPolicyTests(unittest.TestCase):

    def test_policy_files_and_defaults_consistency(self):
        defaults = json.loads((PKG_DIR / "config/defaults.json").read_text(encoding="utf-8"))
        policy = POLICY_DAS.read_text(encoding="utf-8")
        orders = (PKG_DIR / "files/gui/mod_air_wingman_orders.nut").read_text(encoding="utf-8")
        manifest = json.loads((PKG_DIR / "script_mod.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], "0.6.4-mvp")
        self.assertIn("isMyself, isSquadMember = true", orders)
        for forbidden in ("require ecs", "require Unit", "require Mission", "require Plane", "[es("):
            self.assertNotIn(forbidden, policy)
        self.assertEqual(defaults["formations"]["echelon_right"]["offsets"], [
            [-90.0, 18.0, -85.0], [-165.0, 36.0, -165.0], [-240.0, 54.0, -245.0],
        ])
        self.assertEqual(defaults["diagnostics"], {"enabled": True, "intervalSec": 1.0})
        self.assertTrue(defaults["rally"]["enableSafeTeleport"])
        for key, value in {
            "useFollowTarget": True, "enableLeaderSafety": False, "fmImpulseAssist": False,
            "enableEmergencyStallImpulse": True, "controlIntervalSec": 0.05,
            "followAggressiveness": 1.0, "leaderSafetyRadiusM": 18.0,
            "wingmanSeparationM": 20.0, "alignVelocityOnTeleport": True,
        }.items():
            self.assertEqual(defaults["formationFlight"][key], value)
            self.assertIn(f"{key} = {str(value).lower()}", orders)

        cfg_source = policy.split("struct WingmanControlConfig\n", 1)[1].split("\nstruct ", 1)[0]
        for key, value in re.findall(r"(\w+) : float = ([\d.]+)", cfg_source):
            if key == "farCatchupCapMps":
                self.assertEqual(defaults["rally"]["farCatchupBoostMps"], float(value))
            else:
                self.assertEqual(defaults["speedMatching"][key], float(value), key)
                self.assertIn(f"{key} = {value}", orders)
        for token in ("isWingmanOwned", "cachedPlayerReady", "state.returning", "rtbInProgressActors",
                      "SUBTABLE_MERGE_KEYS", "syncSquadGreenMarkers", "LEGACY_FORMATION_OFFSETS",
                      "voice_message_follow_me", "voice_message_attack_target", "voice_message_cover_me",
                      "voice_message_return_to_base"):
            self.assertIn(token, orders)
        self.assertNotRegex(orders, r"wtoffline_wingman__useFollowTarget\s*=\s*false")

        blk = (PKG_DIR / "files/aces/offline_air_wingman.blk").read_text(encoding="utf-8")
        trees = dict(re.findall(r'^selector\{\n  name:t="([^"]+)"\n(.*?)^\}', blk, re.S | re.M))
        self.assertEqual(len(trees), 18)
        passive = trees.pop("offlineAirWingmanSoftLock")
        self.assertIn("parallel{", passive)
        self.assertEqual(passive.count("setControls{"), 4)
        for controls in ("ailerons", "elevator", "rudder", "flaps"):
            self.assertIn(f'controls:t="{controls}"\n      setTo:r=0.0\n      timeTo:r=100000.0', passive)
        for token in ("followTarget", "follow_steer", "flyToPos", "turnToEvasiveDir", "groundAhead",
                      "collisionAhead", "outsideBattleField", "power", "airbrake"):
            self.assertNotIn(token, passive)
        fallback = trees.pop("offlineAirWingmanFlyToPos")
        self.assertIn("flyToPos{", fallback)
        main = trees.pop("offlineAirWingmanFormation")
        self.assertNotIn("offset:p3", main)
        for tree in (main, *trees.values()):
            for required in ("sequencer{", "repeat:b=yes", "findLeader{}", "followTarget{",
                             "useTarget:b=no", "cheatSpeed:b=no", "offsetFromBot:b=no", "aggressiveness:r=1.0"):
                self.assertEqual(tree.count(required), 1, required)
            for forbidden in ("findUnit", "flyToPos", "reaction", "useTarget:b=yes", "cheatSpeed:b=yes",
                              "outsideBattleField", "aggressiveness:r=4.0"):
                self.assertNotIn(forbidden, tree)

        order = ("finger_four", "wedge", "echelon_right", "trail", "spread")
        nut_defaults = orders.split("let DEFAULT_FORMATIONS = {", 1)[1].split("\n}", 1)[0]
        for idx, name in enumerate(order):
            offsets = defaults["formations"][name]["offsets"]
            self.assertIn(json.dumps(offsets), nut_defaults)
            for slot, coords in enumerate(offsets):
                text = ", ".join(f"{v:.1f}" for v in coords)
                self.assertIn(f"float3({text})", policy)
                self.assertIn(f"offset:p3={text}", trees[f"offlineAirWingman_f{idx}_s{slot}"])

    def test_3d_configuration_defaults_and_ecs_wiring(self):
        defaults = json.loads((PKG_DIR / "config/defaults.json").read_text(encoding="utf-8"))
        manifest = json.loads((PKG_DIR / "script_mod.json").read_text(encoding="utf-8"))
        template = next(p["content"] for p in manifest["textPatches"] if p["target"] == "wtlibs/templates/units.blk")
        orders = (PKG_DIR / "files/gui/mod_air_wingman_orders.nut").read_text(encoding="utf-8")
        runtime = (PKG_DIR / "files/game/mod_air_wingman.das").read_text(encoding="utf-8")
        policy = POLICY_DAS.read_text(encoding="utf-8")
        for group, prefix, struct in (("softLock", "softLock", "WingmanSoftLockConfig"),
                                       ("strongRejoin", "strong", "WingmanRejoinConfig"),
                                       ("rally", "rally", "WingmanRallyConfig")):
            fields = policy.split(f"struct {struct}\n", 1)[1].split("\nstruct ", 1)[0]
            picked = set(re.findall(r"^  (\w+) : ", fields, re.M))
            self.assertEqual(picked, defaults[group].keys() - {"farCatchupBoostMps"})
            for key in picked:
                val = defaults[group][key]
                component = key if key in {"omegaAxisSign", "guidedRejoinEnabled"} else prefix + key[0].upper() + key[1:]
                name = f"wtoffline_wingman__{component}"
                if isinstance(val, list):
                    tag, ecs, v = "p3", "POINT3", ", ".join(map(str, val))
                    self.assertEqual(val, [1.0, 1.0, 1.0])
                    self.assertIn("omegaAxisSign : float3 = float3(1.0)", fields)
                elif isinstance(val, bool):
                    tag, ecs, v = "b", "BOOL", "yes" if val else "no"
                    self.assertIn(f"{key} : bool = {str(val).lower()}", fields)
                else:
                    tag, ecs, v = "r", "FLOAT", str(val)
                    self.assertIn(f"{key} : float = {v}", fields)
                self.assertIn(f"{name}:{tag}={v}\n", template)
                self.assertIn(f'["{name}", ecs.TYPE_{ecs}]', orders)
                self.assertIn(f"comp.{name} =", orders)
                self.assertIn(f"{key} = {name}", runtime)
        for name in ("softLockState", "softLockAge", "softLockHoldSec", "softLockAbortCd", "softLockAttErrAge",
                     "smoothedOffset", "smoothLeadUp", "smoothLeadOmega", "rejoinElapsedSec", "rejoinProgressDist", "rallyCdLeft",
                     "rallyTpCount", "lastAttErrDeg", "lastAbortReason", "lastDvMag", "lastDOmMag"):
            self.assertIn(f"wtoffline_wingman__{name}:", template)
            self.assertIn(f"var wtoffline_wingman__{name} :", runtime)

    def test_cas_reads_native_selection_before_the_air_only_contact_filter(self):
        package = Path(__file__).resolve().parents[1] / "package" / "air_wingman_ac8"
        runtime = (package / "files/game/mod_air_wingman.das").read_text(encoding="utf-8")
        leader = runtime.split("def wtoffline_wingman_leader_flight_es", 1)[1].split("[es(", 1)[0]
        self.assertIn("get_unit_target(unit__ref.unit)", leader)
        self.assertIn("wtoffline_wingman__leaderSelectedTarget = selected.eid", leader)
        self.assertNotIn("as_fmw(selected)", leader)
        gui = (package / "files/gui/mod_air_wingman_orders.nut").read_text(encoding="utf-8")
        self.assertIn("return surfaceById(selected)", gui)
        self.assertNotIn("surfaceById(readPlayerContact())", gui)

    def test_native_unit_pointer_contracts(self):
        runtime = (PKG_DIR / "files/game/mod_air_wingman.das").read_text(encoding="utf-8")
        archive = REAL_095P_ROOT / "client/game.vromfs.bin"
        modules = {
            "%game.utils.utils_common": "gamecommon/utils/utils_common.das",
            "%appGame.es.offline_air_inventory_common": "game/es/offline_air_inventory_common.das",
        }
        declarations = [runtime]
        for module, member in modules.items():
            self.assertIn(f"require {module}\n", runtime)
            raw = _unpack_vromfs_member(REAL_095P_ROOT, archive, member)
            self.assertIsNotNone(raw, member)
            declarations.append(raw.decode("utf-8-sig"))
        self.assertRegex(declarations[1], r"def get_unit_target\(unit : Unit\?\) : Unit\?")
        self.assertRegex(declarations[2], r"def wtoffline_air_group_ammo\(unit : Unit const\?; group : WeaponTriggerGroups\) : int")

        # Derive the mutable first-argument APIs from the shipped wrappers, including future helpers.
        signatures = "\n".join(declarations)
        def first_unit_arg(qualifier):
            pattern = rf"^def (?:private |public )?(\w+)\(\s*\w+\s*:\s*Unit{qualifier}\?\s*[;)]"
            return set(re.findall(pattern, signatures, re.M))

        mutable_only = first_unit_arg("") - first_unit_arg(r"\s+const")
        self.assertIn("get_unit_target", mutable_only)
        # A query callback can shadow the parent system's component binding.
        scopes = list(re.finditer(
            r"^( *)(?:def [^\n(]+|[^\n]*?<\| \$ \[es\] *)\((.*?)\)(?: *: *[^\n]+)? *$",
            runtime, re.M | re.S,
        ))
        for api in mutable_only:
            for call in re.finditer(rf"\b{api}\s*\(\s*(\w+)\.unit\s*[,)]", runtime):
                ref = call[1]
                for scope in reversed(scopes):
                    if scope.end() > call.start() or not re.search(rf"\b{ref}\s*:\s*UnitRef\b", scope[2]):
                        continue
                    between = runtime[scope.end():call.start()]
                    if re.search(rf"^ {{0,{len(scope[1])}}}\S", between, re.M):
                        continue  # Already dedented out of this callback or function.
                    with self.subTest(api=api, line=runtime.count("\n", 0, call.start()) + 1):
                        self.assertRegex(scope[2], rf"\bvar\s+{ref}\s*:\s*UnitRef\s*&")
                    break
                else:
                    self.fail(f"Could not resolve {ref}.unit at {api} call")
        inventory = runtime.split("def wtoffline_wingman_cas_inventory_es(", 1)[1].split(")\n", 1)[0]
        self.assertRegex(inventory, r";\s*unit__ref\s*:\s*UnitRef\s*;")

    def test_formation_ecs_queries_fit_the_engine_component_budget(self):
        runtime = (PKG_DIR / "files/game/mod_air_wingman.das").read_text(encoding="utf-8")
        main_signature, main_body = runtime.split("def wtoffline_air_wingman_es(", 1)[1].split(")\n", 1)
        reader = runtime.split("def private wtoffline_wingman_read_guidance_config(", 1)[1].split("\ndef ", 1)[0]
        config_signatures = re.findall(r"query\(eid\) <\| \$ \[es\] \((.*?)\)\n", reader, re.S)
        argument_pattern = r"(?:^|;)\s*(?:var\s+)?(\w+)\s*:"
        stage, *main_components = re.findall(argument_pattern, main_signature)
        self.assertEqual(stage, "act")
        self.assertEqual(len(main_components), 117)
        self.assertFalse(any("aero" in name.lower() or "cobra" in name.lower() for name in main_components))
        config_queries = [re.findall(argument_pattern, signature) for signature in config_signatures]
        self.assertEqual(len(config_queries), 2)
        self.assertTrue(main_components and all(config_queries))
        for components in [main_components, *config_queries]:
            self.assertLess(len(components), 128)
        config_components = set().union(*config_queries)
        self.assertEqual(len(config_components), sum(map(len, config_queries)))
        self.assertTrue(set(main_components).isdisjoint(config_components))
        self.assertTrue(all("var " not in signature for signature in config_signatures))
        self.assertEqual(config_components, set(re.findall(r"=\s*(wtoffline_wingman__\w+)", reader)))
        self.assertIn("if leader == null || !wtoffline_wingman_read_guidance_config(unit.eid, softLock, strongRejoin, rally)", main_body)

    def test_phase9_forbidden_calls_and_telemetry(self):
        runtime = (PKG_DIR / "files/game/mod_air_wingman.das").read_text(encoding="utf-8")
        phase9 = runtime.split("// Formation flight ownership (phase == 9)", 1)[1]
        # Check helpers as well as the body, so a forbidden call cannot hide in a helper.
        for forbidden in ("set_destination_way_point", "flyToPos", "FlyToPos", "unitAttackTarget", "findUnit",
                          "teleportToPos", '"ailerons"', '"rudder"', '"elevator"', "has_field<phys>(type<PlaneActor>)"):
            self.assertNotIn(forbidden, runtime)
        policy = POLICY_DAS.read_text(encoding="utf-8")
        self.assertNotRegex(runtime + policy, r"0x[0-9a-fA-F]{4,}")
        self.assertIn("let aheadOfSlot = kin.eFwd < -cfg.brakeOvershootM && kin.angDeg < 40.0 && kin.distSlot < 600.0", policy)
        rally = runtime.split("def private wtoffline_wingman_rally", 1)[1].split("\n// GUI", 1)[0]
        for call in ("setTm(false, rallyTm)", "flight_model_setVelocityRough(speed)"):
            self.assertEqual(runtime.count(call.split("(")[0] + "("), 1)
            self.assertIn(call, rally)
        self.assertLess(rally.index("if !clear"), rally.index("setTm(false, rallyTm)"))
        self.assertLess(rally.index("setTm(false, rallyTm)"), rally.index("flight_model_setVelocityRough(speed)"))
        self.assertEqual(runtime.count('call_mission_action("unitMoveTo"'), 1)
        self.assertEqual(runtime.count("flight_model_addImpulseImmediately"), 1)
        self.assertIn('add(move, "follow_target", true)', runtime)
        self.assertIn('add(move, "follow_offset", offset)', runtime)
        self.assertIn('add(move, "altRange", float2(-100000.0, 100000.0))', runtime)
        self.assertIn('if wingman_should_bind_approach(passive, treeChanged, leaderChanged, wtoffline_wingman__bindSentCount > 0,', phase9)
        self.assertNotIn('wingman_guidance_offset', phase9)
        self.assertIn('if !rallied && (passive || recovery > 0.0)', phase9)
        self.assertIn('let passive = trajectory || guided || locked', phase9)
        self.assertIn('if controlDue', phase9)
        self.assertIn('if diagDue', phase9)
        self.assertIn('wm.ias < 125.0 && ctrl.emergencyImpulseDv > 0.0', phase9)
        self.assertIn("fmw.fm != null && sample.power >= 1.009\n", runtime)
        for control, output in (("airbrake", "airbrakeCmd"), ("power", "throttleCmd")):
            self.assertIn(f'wtoffline_wingman_control(unit__missionName, "{control}", ctrl.{output}, true)', phase9)
        fields = ("actor slot form tree state stallTier bindSent selLeaderMatch distSlot closingMps eFwd eLat slotVRelLat "
                  "vRelFwd angDeg leadSpd leadIas leadPwr leadAb leadBrk wmSpd wmIas tgtTas aoa nG upY "
                  "cmdPwr actPwr actAb cmdBrk actBrk impDv leadLeft "
                  "mode trajectory trimOvershoot overshootPower cueOn cueBankDeg cuePitchDeg leadBankDeg wmBankDeg bankCmdDeg bankCapDeg "
                  "pitchCmdDeg turnReqMps2 turnCapMps2 turnCmdMps2 turnAuthority "
                  "rejoinSec stopSink lockBlend attErr rollErr goalUpY leadUpY rollOmega rollDvCmd dvMag dOmMag abort rallyTp").split()
        log_line = next(line for line in phase9.splitlines() if "WTOFFLINE wingman formation" in line)
        for field in fields:
            self.assertIn(f" {field}=", log_line)
        self.assertIn("selLeaderSource={leaderSource}", log_line)
        self.assertLess(phase9.index(log_line), phase9.index('ctrl.airbrakeCmd, true'))

    def test_native_rows_table_and_phase9_skip_reasons_in_quirrel(self):
        runner = os.environ.get("QUIRREL_WASM_RUNNER")
        node = shutil.which("node")
        if not runner or not node:
            self.skipTest("Set QUIRREL_WASM_RUNNER to quirrel.js and install Node")
        result = subprocess.run(
            [node, str(PROJECT_DIR / "tests/wingman_formation_vm.cjs"), runner],
            capture_output=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WINGMAN_FORMATION_OK", result.stdout)

    def test_2_safety_priority_strict_order(self):
        # defending > avoiding > airportAvoid > boundaryReturn > order
        self.assertEqual(wingman_safety_owner(True, True, True, True), SAFETY_DEFENSE)
        self.assertEqual(wingman_safety_owner(False, True, True, True), SAFETY_TERRAIN)
        self.assertEqual(wingman_safety_owner(False, False, True, True), SAFETY_AIRPORT)
        self.assertEqual(wingman_safety_owner(False, False, False, True), SAFETY_BOUNDARY)
        self.assertEqual(wingman_safety_owner(False, False, False, False), SAFETY_NONE)

    def test_4_command_state_machine_and_fallbacks(self):
        # FORM_UP forces phase=9 and hold_fire
        f = wingman_step_order(CMD_FORM_UP, hold_fire=False, allow_sp=True)
        self.assertEqual(f["phase"], 9)
        self.assertTrue(f["formation_active"])
        self.assertTrue(f["hold_fire"])
        self.assertFalse(f["allow_sp"])

        # ATTACK_TARGET -> missing target accumulates up to 10s then falls back to COVER_ME
        a = wingman_step_order(CMD_ATTACK_TARGET, attack_missing_sec=9.6, dt=0.5, target_valid=False, target_alive=False)
        self.assertTrue(a["auto_fallback"])
        self.assertEqual(a["next_command"], CMD_COVER_ME)
        self.assertEqual(a["phase"], 9)

        # COVER_ME intercepts when pursuer active, else flies escort formation (phase=9)
        c_threat = wingman_step_order(CMD_COVER_ME, pursuer_valid=True, allow_sp=False)
        self.assertEqual(c_threat["phase"], 2)
        self.assertFalse(c_threat["formation_active"])
        self.assertFalse(c_threat["allow_sp"])

        c_clear = wingman_step_order(CMD_COVER_ME, pursuer_valid=False, hold_fire=True)
        self.assertEqual(c_clear["phase"], 9)
        self.assertTrue(c_clear["formation_active"])
        self.assertTrue(c_clear["hold_fire"])

        # RTB completes after returning=False & airborne=True -> returns to COVER_ME
        r_done = wingman_step_order(CMD_RTB, returning=False, airborne=True)
        self.assertTrue(r_done["rtb_completed"])
        self.assertEqual(r_done["next_command"], CMD_COVER_ME)

        # Safety overrides formation
        s_def = wingman_step_order(CMD_FORM_UP, safety_owner=SAFETY_DEFENSE)
        self.assertEqual(s_def["phase"], 1)
        self.assertFalse(s_def["formation_active"])

    def test_6_per_wingman_rtb_staggered_completion(self):
        # Mirror exact per-wingman RTB state machine in mod_air_wingman_orders.nut:preAirUpdate
        def step_rtb(active_cmd, seq, req_actors, prog_actors, wingman_states):
            if active_cmd != CMD_RTB:
                return active_cmd, seq
            live = set(wingman_states.keys())
            req_actors.intersection_update(live)
            prog_actors.intersection_update(live)
            for actor, st in wingman_states.items():
                returning = bool(st.get("returning", False))
                airborne = bool(st.get("airborne", False))
                if actor in req_actors:
                    if not returning and airborne:
                        st["returning"] = True
                        st["returnReason"] = "wingman_rtb"
                        req_actors.remove(actor)
                        prog_actors.add(actor)
                    elif returning:
                        req_actors.remove(actor)
                        prog_actors.add(actor)
                elif actor in prog_actors:
                    if not returning and airborne:
                        prog_actors.remove(actor)
            if not req_actors and not prog_actors:
                return CMD_COVER_ME, seq + 1
            return active_cmd, seq

        # Staggered completion across two wingmen: ally_0 finishes first while ally_1 is still landing/servicing
        cmd = CMD_RTB
        seq = 5
        req = {"ally_0", "ally_1"}
        prog = set()
        states = {
            "ally_0": {"returning": False, "airborne": True, "returnReason": ""},
            "ally_1": {"returning": False, "airborne": True, "returnReason": ""},
        }
        cmd, seq = step_rtb(cmd, seq, req, prog, states)
        self.assertEqual(cmd, CMD_RTB)
        self.assertEqual(req, set())
        self.assertEqual(prog, {"ally_0", "ally_1"})
        self.assertTrue(states["ally_0"]["returning"])
        self.assertTrue(states["ally_1"]["returning"])

        # ally_0 completes RTB & takes off again; ally_1 is on the runway servicing (returning=True, airborne=False)
        states["ally_0"] = {"returning": False, "airborne": True, "returnReason": ""}
        states["ally_1"] = {"returning": True, "airborne": False, "returnReason": "wingman_rtb"}
        cmd, seq = step_rtb(cmd, seq, req, prog, states)
        self.assertEqual(cmd, CMD_RTB, "Global CMD_RTB must stay active until ally_1 also finishes")
        self.assertEqual(seq, 5)
        self.assertEqual(prog, {"ally_1"})

        # Next tick: ally_1 is still returning -> still CMD_RTB
        cmd, seq = step_rtb(cmd, seq, req, prog, states)
        self.assertEqual(cmd, CMD_RTB)

        # Finally ally_1 finishes servicing and gets airborne -> now global command returns to CMD_COVER_ME
        states["ally_1"] = {"returning": False, "airborne": True, "returnReason": ""}
        cmd, seq = step_rtb(cmd, seq, req, prog, states)
        self.assertEqual(cmd, CMD_COVER_ME)
        self.assertEqual(seq, 6)
        self.assertEqual(prog, set())

        # Vanished/dead wingman must not deadlock CMD_RTB when survivor completes
        cmd2, seq2 = CMD_RTB, 10
        req2, prog2 = {"ally_0"}, {"ally_1"}
        states2 = {"ally_0": {"returning": False, "airborne": True}}
        cmd2, seq2 = step_rtb(cmd2, seq2, req2, prog2, states2)  # ally_1 pruned, ally_0 initiates
        self.assertEqual(cmd2, CMD_RTB)
        self.assertEqual(prog2, {"ally_0"})
        states2["ally_0"] = {"returning": False, "airborne": True}
        cmd2, seq2 = step_rtb(cmd2, seq2, req2, prog2, states2)  # ally_0 completes -> COVER_ME
        self.assertEqual(cmd2, CMD_COVER_ME)
        self.assertEqual(seq2, 11)



class AirWingmanDasNumericsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        requested = os.environ.get("WOP_DASLANG_EXE")
        cls.compiler = requested or shutil.which("daslang")
        if not cls.compiler:
            raise unittest.SkipTest("Set WOP_DASLANG_EXE to run the actual daScript policy offline")

    def run_policy(self, program, declarations=""):
        # Standalone SDK lacks the game's project-wide two-space indentation setting.
        with tempfile.TemporaryDirectory(prefix="wingman-das-cases-") as work:
            module = Path(work) / POLICY_DAS.name
            module.write_text("options indenting = 2\n" + POLICY_DAS.read_text(encoding="utf-8"), encoding="utf-8")
            path = Path(work) / "policy_case.das"
            path.write_text(
                f"options indenting = 2\nrequire math\nrequire ./{module.stem}\n{declarations}\n[export]\ndef main()\n" + program,
                encoding="utf-8",
            )
            result = subprocess.run(
                [self.compiler, "-v1syntax", "-v2makeSyntax", "-no-module-cache", str(path)],
                cwd=work, capture_output=True, text=True, timeout=30,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("policy case passed", result.stdout)
        return result.stdout

    def test_combat_diagnostics_samples_target_and_ammo_without_taking_control(self):
        runtime = (PKG_DIR / "files/game/mod_air_wingman.das").read_text(encoding="utf-8")
        self.assertIn("require %game.utils.utils_common\n", runtime)
        start = runtime.index("def private wtoffline_wingman_contact_actor(")
        # Exercise all three callers against the game's const-sensitive UnitRef.unit getter.
        leader = runtime.index("def wtoffline_wingman_leader_flight_es(")
        end = runtime.index("struct WingmanAeroRequest", leader)
        systems = runtime[leader:end] + runtime[start:]
        telemetry = re.sub(r"^\[es\(.*?\)\]\n", "", systems, flags=re.M)
        telemetry = telemetry.replace("$ [es] (", "$(").replace("EntityId", "int")
        output = self.run_policy("""
  var target = Unit(pos = float3(5000.0, 0.0, 0.0), eid = 42, army = 2)
  var aircraft = Unit(guns = 150, missiles = 4)
  unsafe
    aircraft.acquired = addr(target)
    var ref = UnitRef(ptr = addr(aircraft))
    var selected = 0
    var forward = float3()
    var airborne = false
    wtoffline_wingman_leader_flight_es(UpdateStageInfoAct(), ref, 0, forward, airborne, selected)
    assert(selected == 42)
    target.isAlive = false
    wtoffline_wingman_leader_flight_es(UpdateStageInfoAct(), ref, 0, forward, airborne, selected)
    assert(selected == INVALID_ENTITY_ID)
    target.isAlive = true
    var clock = 0.0
    var stores = -1
    wtoffline_wingman_cas_inventory_es(UpdateStageInfoAct(), ref, true, true, clock, stores)
    assert(stores == 6)
    var age = 0.0
    var seq = -1
    var guns = -1
    var missiles = -1
    wtoffline_wingman_combat_diagnostics_es(UpdateStageInfoAct(dt = 0.1), ref, "ally_0_0", "enemy_0", 2,
      true, true, true, 1.0, WINGMAN_CMD_ATTACK_TARGET, 8, false, true, age, seq, guns, missiles)
    aircraft.guns = 145
    aircraft.missiles = 3
    wtoffline_wingman_combat_diagnostics_es(UpdateStageInfoAct(dt = 0.1), ref, "ally_0_0", "enemy_0", 2,
      true, true, true, 1.0, WINGMAN_CMD_ATTACK_TARGET, 8, false, true, age, seq, guns, missiles)
    assert(missiles == 4)
    wtoffline_wingman_combat_diagnostics_es(UpdateStageInfoAct(dt = 1.0), ref, "ally_0_0", "enemy_0", 2,
      true, true, true, 1.0, WINGMAN_CMD_ATTACK_TARGET, 8, false, true, age, seq, guns, missiles)
    assert(missiles == 3)
  print("policy case passed\n")
""", declarations="""
struct UpdateStageInfoAct
  dt : float
struct Unit
  pos : float3
  eid : int
  isAlive : bool = true
  isDelayed : bool = false
  isLoading : bool = false
  guns : int
  missiles : int
  acquired : Unit?
  army : int = 1
  unitTm : float3x4
struct UnitRef
  ptr : Unit?
def operator . unit(var ref : UnitRef&) : Unit?
  return ref.ptr
def operator . unit(ref : UnitRef const&) : Unit const?
  return ref.ptr
let INVALID_ENTITY_ID = 0
struct MPlayer
  dummy : bool
struct FlightModelWrap
  isOnGround : bool
def player_get_local() : MPlayer?
  return null
def getOwnedUnit(_player : MPlayer const&) : Unit const?
  return null
def wtoffline_wingman_is_human_unit(unit : Unit const?) : bool
  return unit != null
def as_fmw(_unit : Unit const?) : FlightModelWrap const?
  return null
enum WeaponTriggerGroups
  TRIGGER_GROUP_BOMBS
  TRIGGER_GROUP_ROCKETS
  TRIGGER_GROUP_ROCKETS_TERTIARY
  TRIGGER_GROUP_PRIMARY
  TRIGGER_GROUP_SECONDARY
  TRIGGER_GROUP_MACHINE_GUN
  TRIGGER_GROUP_ROCKETS_SECONDARY
def query(eid : int; callback)
  if eid == 42
    invoke(callback, "enemy_0_0")
def get_unit_target(unit : Unit?) : Unit?
  unsafe
    return reinterpret<Unit?>(unit.acquired)
def wtoffline_wingman_unit_ready(unit : Unit const?) : bool
  return unit != null
def wtoffline_air_group_ammo(unit : Unit const?; group : WeaponTriggerGroups) : int
  if group == WeaponTriggerGroups.TRIGGER_GROUP_BOMBS || group == WeaponTriggerGroups.TRIGGER_GROUP_ROCKETS || group == WeaponTriggerGroups.TRIGGER_GROUP_ROCKETS_TERTIARY
    return 2
  if group == WeaponTriggerGroups.TRIGGER_GROUP_ROCKETS_SECONDARY
    return unit.missiles
  return group == WeaponTriggerGroups.TRIGGER_GROUP_PRIMARY ? unit.guns : 0
""" + telemetry)
        self.assertEqual(output.count("wingman combat actor="), 2)
        self.assertIn("taskTarget=enemy_0 acquiredActor=enemy_0_0 sensor=unknown acquiredRangeM=5000", output)
        self.assertIn("gunRounds=150 gunDrop=0 airMissiles=4 missileDrop=0", output)
        self.assertIn("gunRounds=145 gunDrop=5 airMissiles=3 missileDrop=1", output)

    def test_impulse_call_accepts_engine_reference_parameters(self):
        runtime = (PKG_DIR / "files/game/mod_air_wingman.das").read_text(encoding="utf-8")
        dispatch = runtime.split("  if !rallied && (passive || recovery > 0.0)\n", 1)[1]
        values = [line.strip() for line in dispatch.splitlines() if line.strip().startswith(("let dv ", "let dOmega "))]
        call = next(line.strip() for line in runtime.splitlines() if "flight_model_addImpulseImmediately(" in line)
        self.run_policy(
            """
  var plane_net_phys = PlaneActorFixture()
  let suspendGuidance = false
  let recovery = 0.0
  let wmBody = WingmanSlotFrame()
  let impulse = WingmanImpulse(deltaVel = float3(0.4, 0.0, 0.0), deltaOmega = float3(0.0, 0.0, 0.1))
""" + "\n".join(f"  {line}" for line in (*values, call)) + """
  assert(plane_net_phys.phys.dv == impulse.deltaVel && plane_net_phys.phys.dOmega == impulse.deltaOmega)
  print("policy case passed\\n")
""",
            declarations="""
struct FlightModelFixture
  dv : float3
  dOmega : float3

struct PlaneActorFixture
  phys : FlightModelFixture

def flight_model_addImpulseImmediately(var fm : FlightModelFixture; dv, dOmega : float3&)
  fm.dv = dv
  fm.dOmega = dOmega
""",
        )

    def test_aerobatic_entry_and_hard_exits(self):
        self.run_policy("""
  var wm = WingmanMotion(vel = float3(200.0, 0.0, 0.0))
  wm.flight.ias = 200.0
  assert(wingman_aero_clearance(float3(130,0,0), float3(-200,0,0)) < 11.0)
  for mode in fixed_array(AEROBATIC_FOLLOW, COBRA_ENTRY, COBRA_PREP, COBRA_PULL_UP, COBRA_RECOVER, COBRA_REJOIN)
    assert(wingman_aero_step(mode,0.,1800.,150.,90.,35.,125.,80.,wm,true,14.,38.).reason == "terrain")
    assert(wingman_aero_step(mode,0.,1800.,33.,200.,35.,125.,80.,wm,false,14.,38.).reason == "spacing")
    assert(wingman_aero_step(mode,0.,1800.,150.,30.,35.,125.,80.,wm,false,14.,38.).reason == "spacing")
    wm.flight.criticallySlow = true
    wm.flight.ias = 95.0
    assert(wingman_aero_step(mode,0.,1800.,150.,200.,35.,125.,80.,wm,false,14.,38.).reason == "")
    wm.flight.ias = 69.0
    assert(wingman_aero_step(mode,0.,1800.,150.,200.,35.,125.,80.,wm,false,14.,38.).reason == "stall")
    wm.flight.criticallySlow = false
    wm.flight.ias = 200.0
  for h in fixed_array(-1.0,1199.0)
    assert(wingman_aero_step(COBRA_ENTRY,0.,h,150.,100.,35.,125.,80.,wm,false,14.,38.).reason == "height")
  assert(wingman_aero_step(COBRA_PREP,0.,1099.,150.,100.,35.,125.,80.,wm,false,14.,38.).reason == "height")
  wm.flight.ias = 172.0
  assert(wingman_aero_step(COBRA_ENTRY,0.,1800.,150.,100.,35.,125.,80.,wm,false,14.,38.).stage == COBRA_PULL_UP)
  for v in fixed_array(105.0, 290.0)
    wm.flight.ias = v
    assert(wingman_aero_step(COBRA_ENTRY,0.,1800.,150.,100.,35.,125.,80.,wm,false,14.,38.).stage == COBRA_PREP)
    assert(wingman_aero_step(COBRA_PREP,8.0,1800.,150.,100.,35.,125.,80.,wm,false,14.,38.).reason == "speed")
  wm.flight.ias = 200.0
  wm.flight.omega.x = 0.7
  assert(wingman_aero_step(COBRA_ENTRY,0.,1800.,150.,100.,35.,125.,80.,wm,false,14.,38.).stage == COBRA_PREP)
  assert(wingman_aero_step(COBRA_PREP,8.0,1800.,150.,100.,35.,125.,80.,wm,false,14.,38.).reason == "attitude")
  wm.flight.omega.x = 0.0
  wm.frame.up = float3(0.0, 0.2, 0.98)
  assert(wingman_aero_step(COBRA_ENTRY,0.,1800.,150.,100.,35.,125.,80.,wm,false,14.,38.).reason == "attitude")
  wm.frame.up = float3(0.0, 1.0, 0.0)
  assert(wingman_aero_step(COBRA_ENTRY,0.,1200.,150.,89.,35.,125.,80.,wm,false,14.,38.).reason == "spacing")
  wm.flight.aoa = 32.0
  wm.flight.overload = 12.0
  assert(wingman_aero_step(AEROBATIC_FOLLOW,1.,1800.,150.,100.,35.,125.,80.,wm,false,14.,38.).stage == AEROBATIC_FOLLOW)
  wm.flight.aoa = 39.0
  assert(wingman_aero_step(AEROBATIC_FOLLOW,1.,1800.,150.,100.,35.,125.,80.,wm,false,14.,38.).reason == "envelope")
  assert(wingman_aero_step(COBRA_PULL_UP,1.81,1800.,150.,100.,35.,125.,80.,wm,false,14.,38.).stage == COBRA_RECOVER)
  assert(wingman_aero_step(COBRA_RECOVER,7.,1800.,150.,100.,35.,125.,80.,wm,false,14.,38.).reason == "timeout")
  print("policy case passed\\n")
""")

    def test_cobra_prep_decelerates_overspeed_and_accelerates_slow_into_pull(self):
        self.run_policy("""
  let dt = 0.02
  let cfg = WingmanSoftLockConfig()
  // Overspeed entry: cuts throttle and extends airbrake in COBRA_PREP until inside [125, 225]
  var fast = WingmanMotion(vel = float3(285.0, 0.0, 0.0))
  fast.flight.ias = 285.0
  fast.flight.hasAirbrake = true
  var stage = COBRA_ENTRY
  var age = 0.0
  var pulled = false
  for _ in range(300)
    let step = wingman_aero_step(stage, age, 1800.0, 150.0, 100.0, 35.0, 125.0, 80.0, fast, false, 14.0, 38.0)
    stage = step.stage
    age = step.stage != stage ? 0.0 : age + dt
    if stage == COBRA_PULL_UP
      pulled = true
      break
    assert(stage == COBRA_PREP)
    var pwr = 0.0
    var brk = 0.0
    let imp = wingman_aero_impulse(stage, fast, fast, float3(), 80.0, dt, cfg, pwr, brk)
    assert(pwr == 0.0 && brk == 1.0 && imp.deltaVel.x < 0.0)
    fast.vel += imp.deltaVel + float3(-18.0 * dt, 0.0, 0.0)
    fast.flight.ias = length(fast.vel)
  assert(pulled && fast.flight.ias <= 225.0 && fast.flight.ias >= 125.0)

  // Slow entry: pushes throttle + afterburner in COBRA_PREP until >= 125 m/s
  var slow = WingmanMotion(vel = float3(105.0, 0.0, 0.0))
  slow.flight.ias = 105.0
  slow.flight.hasAirbrake = true
  stage = COBRA_ENTRY
  age = 0.0
  pulled = false
  for _ in range(300)
    let step = wingman_aero_step(stage, age, 1800.0, 150.0, 100.0, 35.0, 125.0, 80.0, slow, false, 14.0, 38.0)
    stage = step.stage
    if stage == COBRA_PULL_UP
      pulled = true
      break
    assert(stage == COBRA_PREP)
    var pwr = 0.0
    var brk = 0.0
    let imp = wingman_aero_impulse(stage, slow, slow, float3(), 80.0, dt, cfg, pwr, brk)
    assert(pwr >= 1.05 && brk == 0.0 && imp.deltaVel.x > 0.0)
    slow.vel += imp.deltaVel + float3(16.0 * dt, 0.0, 0.0)
    slow.flight.ias = length(slow.vel)
  assert(pulled && slow.flight.ias >= 125.0)
  print("policy case passed\\n")
""")

    def test_aerobatic_follow_low_speed_and_overshoot_brakes_without_passing_leader(self):
        self.run_policy("""
  let dt = 0.02
  let cfg = WingmanSoftLockConfig()
  let frame = WingmanSlotFrame()
  let offset = float3(-95.0, 15.0, 105.0)
  var leader = WingmanMotion(pos = float3(0.0, 1500.0, 0.0), vel = float3(105.0, 0.0, 0.0), frame = frame)
  leader.flight.ias = 105.0
  leader.flight.power = 0.05
  leader.flight.airbrake = 1.0
  leader.flight.accel = float3(-12.0, 0.0, 0.0)
  var wm = WingmanMotion(pos = float3(-50.0, 1515.0, 105.0), vel = float3(145.0, 0.0, 0.0), frame = frame)
  wm.flight.ias = 145.0
  wm.flight.hasAirbrake = true
  wm.flight.criticallySlow = true
  assert(wingman_aero_step(AEROBATIC_FOLLOW, 1.0, 1500.0, 150.0, 150.0, 35.0, 125.0, 80.0, wm, false, 24.0, 80.0).stage == AEROBATIC_FOLLOW)
  var pwr = 1.0
  var brk = 0.0
  let imp = wingman_aero_impulse(AEROBATIC_FOLLOW, leader, wm, offset, 80.0, dt, cfg, pwr, brk)
  assert(pwr == 0.0 && brk > 0.5 && imp.deltaVel.x < -0.5)
  // Low-speed flight (95 m/s) stays in AEROBATIC_FOLLOW when leader slows further
  wm.vel = float3(95.0, 0.0, 0.0)
  wm.flight.ias = 95.0
  assert(wingman_aero_step(AEROBATIC_FOLLOW, 2.0, 1500.0, 150.0, 150.0, 35.0, 125.0, 80.0, wm, false, 24.0, 80.0).stage == AEROBATIC_FOLLOW)
  print("policy case passed\\n")
""")

    def test_follow_tracks_leader_attitude_and_terrain_exit_levels(self):
        self.run_policy("""
  var leader = WingmanMotion(vel = float3(230,0,0))
  var wm = leader
  let bank = 1.9
  let pitch = 0.72
  leader.frame.fwd = float3(cos(pitch),sin(pitch),0.0)
  leader.frame.up = float3(-sin(pitch)*cos(bank),cos(pitch)*cos(bank),sin(bank))
  leader.frame.left = cross(leader.frame.fwd,leader.frame.up)
  var power = 0.0
  var brake = 0.0
  let cfg = WingmanSoftLockConfig()
  let out = wingman_aero_impulse(AEROBATIC_FOLLOW,leader,wm,float3(-90,15,90),80.,0.02,cfg,power,brake)
  assert(out.targetPitchDeg > 40.0 && out.targetBankDeg > 100.0)
  assert(length(out.deltaOmega) <= 16.0*0.02001 && length(out.deltaVel) <= 1.301)
  wm.vel = float3(190,-50,0)
  wm.frame = leader.frame
  let level = wingman_aero_level_out(wm,float3(1.),0.02)
  assert(abs(level.targetBankDeg) < 1.0 && level.targetPitchDeg > 0.0 && level.targetPitchDeg < 15.0)
  assert(length(level.deltaOmega) > 0.0 && length(level.deltaOmega) <= cfg.maxAngAccelRadS2*0.02001)
  wm = WingmanMotion(vel=float3(230,0,0))
  leader = wm
  leader.flight.omega = float3(-1.3,0.0,-0.9)
  let ff = wingman_aero_impulse(AEROBATIC_FOLLOW,leader,wm,float3(-90,15,90),80.,0.02,cfg,power,brake)
  assert(ff.deltaOmega.x < -0.05 && ff.deltaOmega.z < -0.05)
  wm.flight.ias = 210.0
  wm.flight.aoa = 50.0
  wm.flight.overload = 17.0
  assert(wingman_aero_step(AEROBATIC_FOLLOW,1.,1800.,150.,90.,120.,125.,80.,wm,false,24.,80.,45.).stage==AEROBATIC_FOLLOW)
  assert(wingman_aero_step(AEROBATIC_FOLLOW,1.,1800.,150.,44.,120.,125.,80.,wm,false,24.,80.,45.).reason=="spacing")
  print("policy case passed\\n")
""")

    def test_cobra_pitch_plant_pulls_recovers_and_rejoins(self):
        self.run_policy("""
  let dt = 0.02
  for target in fixed_array(65.0,80.0,85.0)
    var wm = WingmanMotion(vel = float3(225,0,0))
    wm.flight.ias = 225.0
    wm.flight.hasAirbrake = true
    var stage = COBRA_ENTRY
    var age = 0.0
    var pitch = 0.0
    var peak = 0.0
    var changes = 0
    let transitions = fixed_array(COBRA_PULL_UP, COBRA_HOLD, COBRA_RECOVER, COBRA_LEVEL, COBRA_REJOIN, AERO_OFF)
    var lowestAfterPull = 100.0
    for tick in range(600)
      wm.frame.fwd = float3(cos(pitch),sin(pitch),0.0)
      wm.frame.up = float3(-sin(pitch),cos(pitch),0.0)
      let step = wingman_aero_step(stage,age,1800.,155.,110.,35.,125.,target,wm,false,14.,38.)
      if step.stage != stage
        assert(changes < 6 && step.stage == transitions[changes])
        changes++
        age = 0.0
      stage = step.stage
      if stage == AERO_OFF
        break
      var power = 0.0
      var brake = 0.0
      let cmd = wingman_aero_impulse(stage,wm,wm,float3(),target,dt,WingmanSoftLockConfig(),power,brake)
      if stage == COBRA_PULL_UP || stage == COBRA_HOLD
        if tick == 0
          assert(cmd.deltaOmega.z < 0.0)
        assert(power < 0.5 && brake > 0.0 && abs(cmd.deltaOmega.z) <= 13.01 * dt)
      else
        assert(power >= 1.0 && brake == 0.0)
      if stage == COBRA_LEVEL
        assert(pitch < 0.14)
      if stage == COBRA_RECOVER || stage == COBRA_LEVEL
        lowestAfterPull = min(lowestAfterPull, pitch * 57.29578)
      // A restoring moment opposes nose-up at positive AoA in the native sign convention.
      wm.flight.omega.z += sin(pitch) * 1.0 * dt
      wm.flight.omega += cmd.deltaOmega
      pitch -= wm.flight.omega.z * dt  // Game telemetry: negative native Z raises the nose.
      peak = max(peak,pitch * 57.29578)
      age += dt
    print("cobra target={target} peak={peak} finalPitch={pitch * 57.29578} transitions={changes}\\n")
    assert(stage == AERO_OFF && changes == 6 && lowestAfterPull > -1.0 && peak >= target - 2.0 && peak < 89.0 && abs(pitch) < 0.33)
  print("policy case passed\\n")
""")

    def test_horizontal_slots_and_turn_differential(self):
        self.run_policy("""
  let origin = float3(100.0, 1000.0, 200.0)
  let nose = float3(3.0, 4.0, 4.0)
  let left = float3(-0.8, 0.0, 0.6)
  for slot in range(3)
    let offset = wingman_slot_offset(WINGMAN_FORM_ECHELON_RIGHT, slot)
    let pos = wingman_slot_world_horizontal(origin, nose, offset)
    assert(abs(dot(pos - origin, left) - offset.z) < 0.001)
    assert(dot(pos - origin, left) < -60.0)
    assert(abs((pos.y - origin.y) - offset.y) < 0.001)
  let fwd = float3(1.0, 0.0, 0.0)
  let vel = fwd * 280.0
  let omega = float3(0.0, 0.2, 0.0)
  let leftSlot = wingman_compute_slot_kinematics(origin, vel, fwd, omega, origin, vel, fwd, float3(0.0, 0.0, 100.0))
  let rightSlot = wingman_compute_slot_kinematics(origin, vel, fwd, omega, origin, vel, fwd, float3(0.0, 0.0, -100.0))
  assert(abs(leftSlot.slotVel.x - 300.0) < 0.001 && abs(rightSlot.slotVel.x - 260.0) < 0.001)
  assert(leftSlot.vRelFwd > 0.0 && rightSlot.vRelFwd < 0.0)
  let capped = wingman_compute_slot_kinematics(origin, vel, fwd, omega * 100.0, origin, vel, fwd, float3(-200.0, 0.0, 100.0))
  assert(abs(length(capped.slotVel - vel) - 80.0) < 0.001)
  print("policy case passed\\n")
""")

    def test_rally_uses_a_writable_unit_flight_model(self):
        runtime = (PKG_DIR / "files/game/mod_air_wingman.das").read_text(encoding="utf-8")
        start = runtime.index("def private wtoffline_wingman_surface_y(")
        end = runtime.index("\ndef private wtoffline_wingman_force_status(", start)
        rally = runtime[start:end].replace("$ [es] (", "$(")
        self.run_policy(
            """
  var wrap = FlightModelWrap()
  unsafe
    var aircraft = Unit(army = 1, wrap = addr(wrap))
    var ref = UnitRef(unit = addr(aircraft))
    var lead = Unit(pos = float3(0.0, 1100.0, 0.0), vel = float3(250.0, 0.0, 0.0))
    var pos = float3()
    let applied = wtoffline_wingman_rally(ref, addr(lead), float3(1.0, 0.0, 0.0), float3(0.0, 15.0, -105.0),
      WingmanRallyConfig(), pos)
    assert(applied)
    assert(wrap.teleported && wrap.pos == pos && pos == float3(-650.0, 1115.0, -105.0))
    let overWater = wtoffline_wingman_rally(ref, addr(lead), float3(1.0, 0.0, 0.0), float3(0.0, 15.0, 105.0),
      WingmanRallyConfig(), pos)
    assert(overWater && wrap.pos == pos && pos == float3(-650.0, 1300.0, 105.0))
    lead.vel = float3(250.0, 10.0, 0.0)
    let manualFrame = wingman_build_3d_slot_frame(lead.vel, float3(1.0, 0.0, 0.0), WINGMAN_WORLD_UP, float3())
    let velocity = lead.vel
    let forced = wtoffline_wingman_rally(ref, addr(lead), manualFrame.fwd, float3(0.0, 15.0, -105.0),
      WingmanRallyConfig(), pos, manualFrame, velocity)
    assert(forced && wrap.nose == manualFrame.fwd && wrap.up == manualFrame.up)
    let savedPos = pos
    let unsafePath = wtoffline_wingman_rally(ref, addr(lead), manualFrame.fwd, float3(0.0, 15.0, -250.0),
      WingmanRallyConfig(), pos, manualFrame, velocity)
    assert(!unsafePath && pos == savedPos && wrap.pos == savedPos)
  print("policy case passed\\n")
""",
            declarations="""
let ETF_LMESH = 1
let ETF_HEIGHTMAP = 2
let ETF_RI = 4
let ETF_RI_PHYS = 8
let ETF_STRUCTURES = 16
struct FlightModelWrap
  teleported : bool = false
  pos : float3
  nose : float3
  up : float3
struct Unit
  eid : int
  army : int
  isAlive : bool = true
  isDelayed : bool = false
  pos : float3
  vel : float3
  wrap : FlightModelWrap?
struct UnitRef
  unit : Unit?
struct FlightModel
  vel : float3
struct PlaneActor
  phys : FlightModel = FlightModel()
def as_fmw(var unit : Unit?) : FlightModelWrap?
  return unit.wrap
def as_fmw(unit : Unit const?) : FlightModelWrap const?
  return unit.wrap
def setTm(var fmw : FlightModelWrap&; preserve : bool; tm : float3x4)
  assert(!preserve)
  fmw.pos = tm[3]
  fmw.nose = tm[0]
  fmw.up = tm[1]
  fmw.teleported = true
def flight_model_setVelocityRough(var fm : FlightModel&; speed : float3&)
  assert(speed == float3(305.0, 0.0, 0.0) || speed == float3(250.0, 10.0, 0.0))
  fm.vel = speed
def tracedown_normalized(origin : float3; var depth : float&; mask : int) : bool
  if origin.z > 0.0 || mask != (ETF_LMESH | ETF_HEIGHTMAP)
    return false
  depth = origin.y - (origin.z == -250.0 && origin.x > -500.0 ? 1000.0 : 0.0)
  return true
def traceht_water(pos : float3; var water : float&) : bool
  water = 1000.0
  return pos.z > 0.0
def query(_body)
  pass
def query(_eid : int; body)
  var actor = PlaneActor()
  invoke(body, actor)
  assert(actor.phys.vel.x > 0.0)

""" + rally,
        )

    def test_rejoin_enter_exit_hysteresis(self):
        self.run_policy("""
  let cfg = WingmanControlConfig()
  assert(!wingman_update_rejoin_state(false, 300.0, 180.0, 55.0, cfg))
  assert(wingman_update_rejoin_state(false, 301.0, 0.0, 0.0, cfg))
  assert(wingman_update_rejoin_state(false, 200.0, 181.0, 0.0, cfg))
  assert(wingman_update_rejoin_state(false, 0.0, 0.0, 56.0, cfg))
  assert(wingman_update_rejoin_state(true, 200.0, 0.0, 0.0, cfg))
  assert(wingman_update_rejoin_state(true, 190.0, -110.0, 0.0, cfg))
  assert(wingman_update_rejoin_state(true, 190.0, 100.0, 35.0, cfg))
  assert(!wingman_update_rejoin_state(true, 199.0, -109.0, 34.0, cfg))
  assert(!wingman_update_rejoin_state(false, 250.0, 170.0, 45.0, cfg))
  print("policy case passed\\n")
""")

    def test_feedforward_pd_and_brake_gates(self):
        self.run_policy("""
  let cfg = WingmanControlConfig()
  var kin = WingmanSlotKinematics(slotVel = float3(340.0, 0.0, 0.0), leadSpeed = 340.0, wmSpeed = 340.0)
  var lead = WingmanFlightSample(ias = 340.0, power = 0.6)
  var wm = WingmanFlightSample(ias = 340.0, hasAirbrake = true)
  let basic = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.0, false, 0.05)
  assert(abs(basic.throttleCmd - 0.6) < 0.001)
  lead.accel = float3(10.0, 0.0, 0.0)
  let accelerated = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.0, false, 0.05)
  assert(abs(accelerated.throttleCmd - 0.78) < 0.001)
  lead.accel = float3()
  lead.airbrake = 1.0
  let braked = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.0, false, 0.05)
  assert(braked.airbrakeCmd > 0.2 && braked.airbrakeCmd < 0.9)
  wm.aoa = 12.0
  let highAoa = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.0, false, 0.05)
  assert(highAoa.stallTier == 0 && highAoa.airbrakeCmd == 0.0)
  wm.aoa = 0.0
  wm.overload = 3.6
  let highG = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.0, false, 0.05)
  assert(highG.stallTier == 0 && highG.airbrakeCmd == 0.0)
  wm.overload = 1.0
  wm.hasAirbrake = false
  let noHardware = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.9, false, 0.05)
  assert(noHardware.airbrakeCmd == 0.0)
  wm.hasAirbrake = true
  lead.airbrake = 0.0
  lead.afterburner = true
  let wep = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, braked.airbrakeCmd, false, 0.05)
  assert(abs(wep.throttleCmd - 1.10) < 0.001 && wep.airbrakeCmd == 0.0)
  lead.afterburner = false
  kin.eFwd = 30.0
  kin.vRelFwd = 10.0
  let pd = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.0, false, 0.05)
  assert(abs(pd.tgtTas - (340.0 + 0.28 * 30.0 + 0.65 * 10.0)) < 0.001)
  kin.distSlot = 1500.0
  kin.eFwd = 1500.0
  let rejoin = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.8, false, 0.05)
  assert(rejoin.rejoinState && rejoin.airbrakeCmd == 0.0 && abs(rejoin.throttleCmd - 1.10) < 0.001)
  print("policy case passed\\n")
""")

    def test_stall_tiers_and_forward_impulse_limits(self):
        self.run_policy("""
  var cfg = WingmanControlConfig()
  let kin = WingmanSlotKinematics(slotVel = float3(230.0, 0.0, 0.0), leadSpeed = 230.0, wmSpeed = 250.0)
  let lead = WingmanFlightSample(ias = 230.0, power = 0.6, airbrake = 1.0)
  var wm = WingmanFlightSample(ias = 164.0, hasAirbrake = true)
  let tier1 = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.8, false, 0.05)
  assert(tier1.stallTier == 1 && tier1.airbrakeCmd == 0.0 && tier1.emergencyImpulseDv == 0.0)
  assert(abs(tier1.throttleCmd - 1.10) < 0.001)
  wm.ias = 179.0
  assert(wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 1, false, 0.0, false, 0.05).stallTier == 1)
  wm.ias = 180.0
  assert(wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 1, false, 0.0, false, 0.05).stallTier == 0)
  wm.ias = 110.0
  let tier2 = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 1, false, 0.0, false, 0.05)
  assert(tier2.stallTier == 2 && abs(tier2.emergencyImpulseDv - 0.5) < 0.001)
  wm.ias = 125.0
  let latched = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 2, false, 0.0, false, 0.05)
  assert(latched.stallTier == 2 && latched.emergencyImpulseDv == 0.0)
  wm.ias = 160.0
  assert(wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 2, false, 0.0, false, 0.05).stallTier == 1)
  wm.ias = 140.0
  cfg.critStallIasMps = 150.0
  assert(wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.0, true, 0.05).emergencyImpulseDv == 0.0)
  cfg.enableEmergencyStallImpulse = false
  wm.ias = 110.0
  assert(wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.0, false, 0.05).emergencyImpulseDv == 0.0)
  wm.ias = -1.0
  wm.criticallySlow = true
  cfg.enableEmergencyStallImpulse = true
  assert(wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.0, true, 0.05).emergencyImpulseDv == 0.0)
  print("policy case passed\\n")
""")

    def test_5g_does_not_force_tier1_at_safe_ias(self):
        self.run_policy("""
  let cfg = WingmanControlConfig()
  let speed = 247.7
  let kin = WingmanSlotKinematics(slotVel = float3(speed, 0.0, 0.0), leadSpeed = speed, wmSpeed = speed)
  let lead = WingmanFlightSample(ias = speed, power = 0.7)
  var wm = WingmanFlightSample(ias = speed, overload = 5.0, hasAirbrake = true)
  let normal = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.8, false, 0.05)
  assert(normal.stallTier == 0 && abs(normal.throttleCmd - 0.7) < 0.001)
  assert(normal.airbrakeCmd == 0.0)
  wm.ias = 228.0
  let nearStall = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.0, false, 0.05)
  assert(nearStall.stallTier == 1 && abs(nearStall.throttleCmd - 1.10) < 0.001)
  wm.overload = 9.0
  wm.ias = 261.0
  let capped = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.0, false, 0.05)
  assert(capped.stallTier == 0)
  print("policy case passed\\n")
""")

    def test_rejoin_overshoot_can_cut_throttle_and_brake(self):
        self.run_policy("""
  let cfg = WingmanControlConfig()
  var kin = WingmanSlotKinematics(slotVel = float3(250.0, 0.0, 0.0), distSlot = 350.0,
    eFwd = -350.0, vRelFwd = -30.0, angDeg = 10.0, leadSpeed = 250.0, wmSpeed = 280.0)
  let lead = WingmanFlightSample(ias = 250.0, power = 0.8)
  var wm = WingmanFlightSample(ias = 280.0, hasAirbrake = true)
  let overshoot = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.0, false, 0.05)
  assert(overshoot.rejoinState && overshoot.airbrakeCmd > 0.0)
  assert(abs(overshoot.throttleCmd - 0.08) < 0.001)
  kin.angDeg = 35.0
  let misaligned = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, true, 0, false, 0.8, false, 0.05)
  assert(misaligned.airbrakeCmd == 0.0)
  kin.angDeg = 10.0
  wm.aoa = 12.0
  let highAoa = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, true, 0, false, 0.0, false, 0.05)
  assert(highAoa.airbrakeCmd == 0.0)
  wm.aoa = 0.0
  wm.ias = 160.0
  let belowFloor = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, true, 0, false, 0.8, false, 0.05)
  assert(belowFloor.airbrakeCmd == 0.0 && belowFloor.stallTier == 1)
  print("policy case passed\\n")
""")


    def test_maneuver_cue_moves_attitude_before_a_velocity_change_and_fades_out(self):
        self.run_policy("""
  let vel = float3(250.0, 0.0, 0.0)
  let frame = WingmanSlotFrame()
  let leader = WingmanMotion(vel = vel)
  var wm = WingmanMotion(vel = vel, flight = WingmanFlightSample(ias = 250.0))
  var kin = WingmanSlotKinematics(slotVel = vel, leadSpeed = 250.0, wmSpeed = 250.0)
  let soft = WingmanSoftLockConfig()
  let enabled = WingmanRejoinConfig()
  let disabled = WingmanRejoinConfig(maneuverCueEnabled = false)
  let rate = float3(1.0, 0.0, 0.8)
  let base = wingman_compute_trajectory_impulse(leader, wm, frame, kin, soft, disabled, 0.05, false, rate)
  let leftUp = wingman_compute_trajectory_impulse(leader, wm, frame, kin, soft, enabled, 0.05, false, rate)
  let rightDown = wingman_compute_trajectory_impulse(leader, wm, frame, kin, soft, enabled, 0.05, false, -rate)
  assert(leftUp.targetBankDeg > 10.0 && rightDown.targetBankDeg < -10.0)
  assert(leftUp.targetPitchDeg > base.targetPitchDeg + 3.5 && rightDown.targetPitchDeg < base.targetPitchDeg - 3.5)
  assert(leftUp.deltaOmega.x < 0.0 && rightDown.deltaOmega.x > 0.0)
  assert(length(leftUp.deltaVel - base.deltaVel) < 0.001 && length(rightDown.deltaVel - base.deltaVel) < 0.001)
  let avoiding = wingman_compute_trajectory_impulse(leader, wm, frame, kin, soft, enabled, 0.05, true, rate)
  assert(avoiding.cueBankDeg == 0.0 && avoiding.cuePitchDeg == 0.0)
  kin.distSlot = 200.0
  let farCmd = wingman_compute_trajectory_impulse(leader, wm, frame, kin, soft, enabled, 0.05, false, rate)
  assert(farCmd.cueBankDeg == 0.0 && farCmd.cuePitchDeg == 0.0)
  kin.distSlot = 0.0
  kin.angDeg = 50.0
  let crossing = wingman_compute_trajectory_impulse(leader, wm, frame, kin, soft, enabled, 0.05, false, rate)
  assert(crossing.cueBankDeg == 0.0 && crossing.cuePitchDeg == 0.0)
  kin.angDeg = 0.0
  wm.flight.ias = 145.0
  let slow = wingman_compute_trajectory_impulse(leader, wm, frame, kin, soft, enabled, 0.05, false, rate)
  assert(slow.cueBankDeg == 0.0 && slow.cuePitchDeg == 0.0)
  wm.flight.ias = 250.0
  wm.vel.y = -85.0
  let sinking = wingman_compute_trajectory_impulse(leader, wm, frame, kin, soft, enabled, 0.05, false, rate)
  assert(sinking.stopSink && sinking.cueBankDeg == 0.0 && sinking.cuePitchDeg == 0.0)
  print("policy case passed\\n")
""")

    def test_trajectory_turn_caps_and_measured_overload_are_separate(self):
        self.run_policy("""
  let dt = 0.05
  let frame = WingmanSlotFrame()
  let leader = WingmanMotion(vel = float3(250.0, 0.0, 0.0), flight = WingmanFlightSample(accel = float3(0.0, 0.0, 75.0)))
  var wm = WingmanMotion(vel = leader.vel, flight = WingmanFlightSample(ias = 250.0))
  let kin = WingmanSlotKinematics(slotVel = leader.vel, leadSpeed = 250.0, wmSpeed = 250.0)
  let rate = float3(1.0, 0.0, 0.0)
  let base = wingman_compute_trajectory_impulse(leader, wm, frame, kin,
    WingmanSoftLockConfig(), WingmanRejoinConfig(), dt, false, rate)
  let moreG = wingman_compute_trajectory_impulse(leader, wm, frame, kin,
    WingmanSoftLockConfig(), WingmanRejoinConfig(maxTurnG = 7.0), dt, false, rate)
  let moreAccel = wingman_compute_trajectory_impulse(leader, wm, frame, kin,
    WingmanSoftLockConfig(maxAccelMps2 = 70.0), WingmanRejoinConfig(maxTurnG = 7.0, maxBankDeg = 80.0), dt, false, rate)
  assert(abs(base.turnCapMps2 - 44.1299) < 0.01 && abs(base.turnCmdMps2 - base.turnCapMps2) < 0.01)
  assert(base.turnReqMps2 >= 75.0 && abs(base.targetBankDeg) <= 72.0 && abs(base.targetBankDeg) > 71.0)
  assert(moreG.turnCapMps2 == 45.0 && moreAccel.turnCapMps2 > 68.0 && abs(moreAccel.targetBankDeg) > 78.0)
  wm.flight.overload = 10.0
  let loaded = wingman_compute_trajectory_impulse(leader, wm, frame, kin,
    WingmanSoftLockConfig(), WingmanRejoinConfig(), dt, false, rate)
  assert(wm.flight.overload == 10.0 && loaded.turnAuthority < 0.5 && loaded.turnCmdMps2 < 22.0)
  print("policy case passed\\n")
""")

    def test_trajectory_slot_position_and_velocity_have_the_same_turn_geometry(self):
        self.run_policy("""
  let offset = float3(-240.0, 54.0, -245.0)
  let vel = float3(250.0, 35.0, 0.0)
  let accel = float3(0.0, 0.0, 20.0)
  let dt = 0.01
  let frame = wingman_trajectory_frame(vel, float3(0.0, 0.0, -1.0))
  let omega = wingman_trajectory_omega(vel, accel)
  let wm = WingmanMotion()
  let a = wingman_3d_kinematics(WingmanMotion(vel = vel), wm, frame, offset, omega)
  let newVel = vel + accel * dt
  let newFrame = wingman_trajectory_frame(newVel, float3(0.0, 0.0, 1.0))
  let b = wingman_3d_kinematics(WingmanMotion(pos = vel * dt, vel = newVel), wm, newFrame, offset, omega)
  let other = wingman_3d_kinematics(WingmanMotion(vel = vel), wm, frame, float3(-240.0, 54.0, 245.0), omega)
  assert(abs(a.slotPos.y - 54.0) < 0.01 && a.slotPos.z < 0.0)
  assert(length((b.slotPos - a.slotPos) / dt - a.slotVel) < 0.05)
  assert(a.slotVel.x > 250.0 && other.slotVel.x < 250.0)
  print("policy case passed\\n")
""")

    def test_trajectory_control_holds_a_continuing_turn_in_velocity_plant(self):
        self.run_policy("""
  let dt = 0.05
  let omega = 0.075
  let offset = float3(-165.0, 36.0, -165.0)
  let soft = WingmanSoftLockConfig()
  let rejoin = WingmanRejoinConfig()
  var leader = WingmanMotion(vel = float3(255.0, 9.0, 0.0))
  var wm = WingmanMotion(pos = offset + float3(-35.0, -20.0, 105.0),
    vel = float3(254.0, 9.0, 0.0), flight = WingmanFlightSample(ias = 245.0))
  var peak = 0.0
  var finalError = 0.0
  for i in range(600)
    let yaw = float(i) * dt * omega
    leader.vel = float3(255.0 * cos(yaw), 9.0, 255.0 * sin(yaw))
    leader.flight.accel = float3(-255.0 * sin(yaw), 0.0, 255.0 * cos(yaw)) * omega
    let frame = wingman_trajectory_frame(leader.vel, float3(1.0, 0.0, 0.0))
    wm.frame = wingman_trajectory_frame(wm.vel, frame.fwd)
    let kin = wingman_3d_kinematics(leader, wm, frame, offset, wingman_trajectory_omega(leader.vel, leader.flight.accel))
    let cmd = wingman_compute_trajectory_impulse(leader, wm, frame, kin, soft, rejoin, dt, false)
    assert(length(cmd.deltaVel) <= 2.4 && cmd.targetUp.y > 0.29)
    if i >= 200
      peak = max(peak, kin.distSlot)
    finalError = kin.distSlot
    wm.vel += cmd.deltaVel
    wm.pos += wm.vel * dt
    leader.pos += leader.vel * dt
  print("turn peak={peak} final={finalError}\\n")
  assert(finalError < 15.0 && peak < 25.0)
  print("policy case passed\\n")
""")

    def test_trajectory_rejoins_after_a_large_heading_split_in_velocity_plant(self):
        self.run_policy("""
  let dt = 0.05
  let offset = float3(-165.0, 36.0, -165.0)
  let soft = WingmanSoftLockConfig()
  let rejoin = WingmanRejoinConfig()
  let frame = WingmanSlotFrame()
  var leader = WingmanMotion(vel = float3(250.0, 0.0, 0.0))
  var wm = WingmanMotion(pos = float3(-500.0, 36.0, -550.0), vel = float3(0.0, 0.0, 250.0),
    flight = WingmanFlightSample(ias = 250.0))
  var peak = 0.0
  var finalError = 0.0
  for i in range(1200)
    wm.frame = wingman_trajectory_frame(wm.vel, frame.fwd)
    wm.flight.ias = length(wm.vel)
    let kin = wingman_3d_kinematics(leader, wm, frame, offset, float3())
    let cmd = wingman_compute_trajectory_impulse(leader, wm, frame, kin, soft, rejoin, dt, false)
    peak = max(peak, kin.distSlot)
    finalError = kin.distSlot
    wm.vel += cmd.deltaVel
    wm.pos += wm.vel * dt
    leader.pos += leader.vel * dt
  print("rejoin peak={peak} final={finalError}\\n")
  assert(peak < 3500.0 && finalError < 50.0)
  print("policy case passed\\n")
""")

    def test_trajectory_overspeed_and_head_on_take_different_paths(self):
        self.run_policy("""
  let frame = WingmanSlotFrame()
  let leader = WingmanMotion(vel = float3(250.0, 0.0, 0.0),
    flight = WingmanFlightSample(ias = 250.0, power = 0.82))
  var wm = WingmanMotion(pos = float3(1100.0, 18.0, -85.0), vel = float3(320.0, 0.0, 0.0),
    flight = WingmanFlightSample(ias = 320.0, hasAirbrake = true))
  let offset = float3(-90.0, 18.0, -85.0)
  let turn = WingmanRejoinConfig()
  let soft = WingmanSoftLockConfig()
  let cfg = WingmanControlConfig()
  let ahead = wingman_3d_kinematics(leader, wm, frame, offset, float3())
  let coast = wingman_compute_trajectory_impulse(leader, wm, frame, ahead, soft, turn, 0.05, false)
  let slow = wingman_compute_longitudinal_controls(ahead, leader.flight, wm.flight, cfg, true, 0, false, 0.0,
    false, 0.05, coast.targetSpeed, coast.trimOvershoot)
  let old = wingman_compute_guided_rejoin_impulse(leader, wm, frame, offset, ahead, soft, turn, 0.05)
  assert(wingman_guided_power(0.82, old.targetSpeed, ahead.wmSpeed, 0) >= 1.0)
  assert(slow.throttleCmd < 0.2 && slow.airbrakeCmd > 0.10 && slow.airbrakeCmd < 0.13 && slow.stallTier == 0)
  assert(coast.deltaVel.x < 0.0 && abs(coast.deltaVel.z) < 0.01)
  wm.pos.x = -1300.0
  wm.vel = float3(-300.0, 0.0, 0.0)
  wm.frame = wingman_trajectory_frame(wm.vel, frame.fwd)
  let opposed = wingman_3d_kinematics(leader, wm, frame, offset, float3())
  let turnBack = wingman_compute_trajectory_impulse(leader, wm, frame, opposed, soft, turn, 0.05, false)
  let power = wingman_compute_longitudinal_controls(opposed, leader.flight, wm.flight, cfg, true, 0, false, 0.0,
    false, 0.05, turnBack.targetSpeed)
  assert(abs(turnBack.deltaVel.z) > 0.25 && power.throttleCmd >= 0.82 && power.airbrakeCmd == 0.0)
  print("policy case passed\\n")
""")

    def test_growing_overshoot_holds_safe_ias_and_releases_for_maneuvers(self):
        self.run_policy("""
  let frame = WingmanSlotFrame()
  var lead = WingmanMotion(vel = float3(174.0, 0.0, 0.0),
    flight = WingmanFlightSample(ias = 127.0, power = 1.10, afterburner = true, accel = float3(4.0, 0.0, 0.0)))
  var wm = WingmanMotion(pos = float3(690.0, 18.0, -85.0), vel = float3(230.0, 0.0, 0.0),
    flight = WingmanFlightSample(ias = 168.5, overload = 0.62, hasAirbrake = true))
  let offset = float3(-90.0, 18.0, -85.0)
  let soft = WingmanSoftLockConfig()
  let rejoin = WingmanRejoinConfig()
  let cfg = WingmanControlConfig()
  let kin = wingman_3d_kinematics(lead, wm, frame, offset, float3())
  let align = wingman_compute_trajectory_impulse(lead, wm, frame, kin, soft, rejoin, 0.05, false)
  let hold = wingman_compute_longitudinal_controls(kin, lead.flight, wm.flight, cfg, true, 0, false, 0.0,
    false, 0.05, align.targetSpeed, align.trimOvershoot)
  assert(align.trimOvershoot && hold.stallTier == 0 && hold.throttleCmd <= 0.92 && !hold.wepLatched)
  assert(hold.airbrakeCmd == 0.0 && abs(align.deltaVel.x) < 0.001)
  wm.flight.ias = 240.0
  let fast = wingman_compute_trajectory_impulse(lead, wm, frame, kin, soft, rejoin, 0.05, false)
  let slow = wingman_compute_longitudinal_controls(kin, lead.flight, wm.flight, cfg, true, 0, false, 0.0,
    false, 0.05, fast.targetSpeed, fast.trimOvershoot)
  assert(fast.trimOvershoot && slow.throttleCmd < 0.2 && slow.airbrakeCmd > 0.10 && fast.deltaVel.x < 0.0)

  wm.pos.x = -12.0
  let nearSlot = wingman_3d_kinematics(lead, wm, frame, offset, float3())
  let rolling = wingman_compute_trajectory_impulse(lead, wm, frame, nearSlot, soft, rejoin, 0.05, false,
    float3(0.5, 0.0, 0.3))
  let follow = wingman_compute_longitudinal_controls(nearSlot, lead.flight, wm.flight, cfg, true, 0, false, 0.35,
    false, 0.05, rolling.targetSpeed, rolling.trimOvershoot)
  assert(!rolling.trimOvershoot && rolling.cueBankDeg > 1.0 && follow.airbrakeCmd == 0.0)
  lead.vel.y = 45.0
  let climb = wingman_compute_trajectory_impulse(lead, wm, frame, nearSlot, soft, rejoin, 0.05, false)
  assert(!climb.trimOvershoot)
  wm.flight.ias = 120.0
  let stall = wingman_compute_longitudinal_controls(kin, lead.flight, wm.flight, cfg, true, 0, false, 0.0,
    false, 0.05, 175.0, true)
  assert(stall.stallTier == 2 && stall.throttleCmd == 1.10 && stall.airbrakeCmd == 0.0 && stall.emergencyImpulseDv > 0.0)
  print("policy case passed\\n")
""")

    def test_overshoot_releases_tier1_at_safe_ias_and_keeps_climb_guidance(self):
        self.run_policy("""
  let frame = WingmanSlotFrame()
  let offset = float3(-90.0, 18.0, -85.0)
  let cfg = WingmanControlConfig()
  let soft = WingmanSoftLockConfig(maxAccelMps2 = 150.0)
  let rejoin = WingmanRejoinConfig(maxTurnG = 15.0, maxBankDeg = 89.0)
  var lead = WingmanMotion(vel = float3(112.0, -3.4, 0.0),
    flight = WingmanFlightSample(ias = 89.0, overload = 0.82, power = 1.10, afterburner = true))
  var wm = WingmanMotion(pos = float3(907.0, 31.0, -85.0), vel = float3(221.0, -27.3, 0.0),
    flight = WingmanFlightSample(ias = 176.9, aoa = -0.06, overload = 0.51, hasAirbrake = true))
  let first = wingman_3d_kinematics(lead, wm, frame, offset, float3())
  let flat = wingman_compute_trajectory_impulse(lead, wm, frame, first, soft, rejoin, 0.05, false)
  let recovering = wingman_compute_longitudinal_controls(first, lead.flight, wm.flight, cfg, true, 1, true,
    0.0, false, 0.05, flat.targetSpeed, flat.trimOvershoot, flat.overshootPower)
  assert(flat.trimOvershoot && recovering.stallTier == 0 && recovering.throttleCmd < 0.7)
  assert(recovering.airbrakeCmd > 0.0 && !recovering.wepLatched)
  wm.flight.ias = 166.0
  let stillLow = wingman_compute_longitudinal_controls(first, lead.flight, wm.flight, cfg, true, 1, false,
    0.0, false, 0.05, flat.targetSpeed, flat.trimOvershoot, flat.overshootPower)
  assert(stillLow.stallTier == 1 && stillLow.throttleCmd == 1.10 && stillLow.airbrakeCmd == 0.0)

  lead.vel = float3(178.0, 31.7, 0.0)
  wm.pos = float3(1557.0, 110.0, -70.0)
  wm.vel = float3(205.0, 38.9, 0.0)
  wm.flight.ias = 169.0
  let second = wingman_3d_kinematics(lead, wm, frame, offset, float3())
  let rising = wingman_compute_trajectory_impulse(lead, wm, frame, second, soft, rejoin, 0.05, false)
  let independent = wingman_compute_longitudinal_controls(second, lead.flight, wm.flight, cfg, true, 1, true,
    0.7, false, 0.05, rising.targetSpeed, rising.trimOvershoot, rising.overshootPower)
  assert(rising.overshootPower && !rising.trimOvershoot)
  assert(independent.stallTier == 0 && independent.throttleCmd <= 0.92 && independent.airbrakeCmd == 0.0)
  assert(abs(dot(normalize(wm.vel), rising.deltaVel)) < 0.001)
  let hardRoll = wingman_compute_trajectory_impulse(lead, wm, frame, second, soft, rejoin, 0.05, false, float3(0.8, 0.0, 0.0))
  assert(!hardRoll.overshootPower && !hardRoll.trimOvershoot)
  print("policy case passed\\n")
""")

    def test_overshoot_throttle_and_airbrake_targets_scale_with_ias_margin(self):
        self.run_policy("""
  let cfg = WingmanControlConfig()
  let lead = WingmanFlightSample(ias = 110.0, afterburner = true, power = 1.10, overload = 0.9)
  var wm = WingmanFlightSample(ias = 178.07, overload = 0.6, hasAirbrake = true)
  let kin = WingmanSlotKinematics(eFwd = -1633.5, vRelFwd = -84.55, distSlot = 1656.55,
    angDeg = 0.35, leadSpeed = 130.97, wmSpeed = 215.83, slotVel = float3(130.97, 0.0, 0.0))
  var brake = 0.0
  for _ in range(16)
    let cmd = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, true, 0, false, brake,
      false, 0.05, 200.0, true, true)
    assert(abs(cmd.throttleCmd - 0.40) < 0.001 && cmd.stallTier == 0)
    brake = cmd.airbrakeCmd
  assert(brake > 0.39 && brake <= 0.401)
  let tuning = WingmanControlConfig(overshootThrottleLimit = 0.55, overshootAirbrakeLimit = 0.25)
  let tuned = wingman_compute_longitudinal_controls(kin, lead, wm, tuning, true, 0, false, 0.25,
    false, 0.05, 200.0, true, true)
  assert(abs(tuned.throttleCmd - 0.55) < 0.001 && abs(tuned.airbrakeCmd - 0.25) < 0.001)
  wm.ias = 172.0
  let reserve = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, true, 0, false, brake,
    false, 0.05, 200.0, true, true)
  assert(reserve.throttleCmd > 0.8 && reserve.airbrakeCmd == 0.0)
  wm.ias = 178.07
  let climb = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, true, 0, false, brake,
    false, 0.05, 200.0, false, true)
  assert(climb.throttleCmd > 0.59 && climb.airbrakeCmd == 0.0)
  wm.hasAirbrake = false
  let noBrake = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, true, 0, false, brake,
    false, 0.05, 200.0, true, true)
  assert(abs(noBrake.throttleCmd - 0.40) < 0.001 && noBrake.airbrakeCmd == 0.0)
  wm.ias = 120.0
  let recovery = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, true, 0, false, brake,
    false, 0.05, 200.0, true, true)
  assert(recovery.stallTier == 2 && recovery.throttleCmd == 1.10 && recovery.airbrakeCmd == 0.0)
  print("policy case passed\\n")
""")

    def test_trajectory_rejoin_progress_resets_stall_rally_timer(self):
        self.run_policy("""
  let rally = WingmanRallyConfig()
  var checkpoint = -1.0
  var idle = 0.0
  var distance = 2600.0
  for i in range(31)
    distance = 2600.0 - float(i) * 20.0
    wingman_update_rejoin_progress(distance, 1.0, true, checkpoint, idle)
    assert(!wingman_rally_due(rally, distance, idle, 0.0))
  assert(wingman_rally_due(rally, distance, 30.0, 0.0))
  for i in range(25)
    wingman_update_rejoin_progress(distance + float(i % 2) * 20.0, 1.0, true, checkpoint, idle)
  assert(wingman_rally_due(rally, distance, idle, 0.0))
  assert(wingman_rally_due(rally, 3600.0, 0.0, 0.0))
  wingman_update_rejoin_progress(1100.0, 1.0, false, checkpoint, idle)
  assert(checkpoint < 0.0 && idle == 0.0)
  print("policy case passed\\n")
""")

    def test_3d_frame_right_negative_and_vertical_fallback(self):
        self.run_policy("""
  let fwd = normalize(float3(4.0, 3.0, 0.0))
  let frame = wingman_build_3d_slot_frame(fwd * 280.0, float3(1.0, 0.0, 0.0), WINGMAN_WORLD_UP, float3())
  assert(abs(length(frame.fwd) - 1.0) < 0.001 && abs(length(frame.up) - 1.0) < 0.001)
  assert(abs(dot(frame.fwd, frame.up)) < 0.001 && abs(dot(frame.up, frame.left)) < 0.001 &&
    abs(dot(frame.fwd, frame.left)) < 0.001)
  assert(frame.left.z > 0.99 && abs(frame.fwd.y - 0.6) < 0.001)
  let right = wingman_frame_vector(frame, wingman_slot_offset(WINGMAN_FORM_ECHELON_RIGHT, 2))
  assert(dot(right, frame.left) < -244.9)
  let vertical = wingman_build_3d_slot_frame(float3(0.0, 220.0, 0.0), fwd, WINGMAN_WORLD_UP, frame.left)
  assert(dot(vertical.left, frame.left) > 0.999 && abs(dot(vertical.up, vertical.fwd)) < 0.001)
  let slow = wingman_build_3d_slot_frame(float3(10.0, 0.0, 0.0), fwd, WINGMAN_WORLD_UP, frame.left)
  assert(dot(slow.fwd, fwd) > 0.999)
  print("policy case passed\\n")
""")

    def test_head_on_rejoin_does_not_cut_power_or_brake(self):
        self.run_policy("""
  let cfg = WingmanControlConfig()
  let leader = WingmanFlightSample(power = 0.3, airbrake = 1.0)
  let wm = WingmanFlightSample(ias = 370.0, hasAirbrake = true)
  var kin = WingmanSlotKinematics(slotVel = float3(240.0, 0.0, 0.0), distSlot = 4500.0,
    eFwd = -3800.0, vRelFwd = 300.0, angDeg = 160.0, leadSpeed = 240.0, wmSpeed = 370.0)
  let headOn = wingman_compute_longitudinal_controls(kin, leader, wm, cfg, true, 0, false, 0.7, false, 0.05)
  assert(headOn.throttleCmd >= 0.95 && headOn.airbrakeCmd == 0.0 && headOn.stallTier == 0)
  kin.angDeg = 0.0
  kin.distSlot = 600.0
  kin.eFwd = -590.0
  let far = wingman_compute_longitudinal_controls(kin, leader, wm, cfg, true, 0, false, 0.7, false, 0.05)
  assert(far.throttleCmd >= 0.95 && far.airbrakeCmd == 0.0)
  kin.angDeg = 40.0
  kin.distSlot = 350.0
  kin.eFwd = -350.0
  let angled = wingman_compute_longitudinal_controls(kin, leader, wm, cfg, true, 0, false, 0.0, false, 0.05)
  assert(angled.throttleCmd > 0.08 && angled.airbrakeCmd == 0.0)
  print("policy case passed\\n")
""")

    def test_3d_mode_hold_overshoot_hysteresis_and_abort(self):
        self.run_policy("""
  let lock = WingmanSoftLockConfig()
  let join = WingmanRejoinConfig()
  var kin = WingmanSlotKinematics(distSlot = 60.0, angDeg = 10.0, leadSpeed = 265.0, wmSpeed = 264.0)
  var wm = WingmanFlightSample(ias = 235.0)
  var state = wingman_step_3d_mode(WingmanModeState(), kin, wm, lock, join, 0.05, 1.0, 0.0, false, true)
  assert(state.mode == WINGMAN_MODE_GUIDED_REJOIN)
  state = wingman_step_3d_mode(state, kin, wm, lock, join, 0.05, 1.0, 0.0, false, true)
  assert(state.mode == WINGMAN_MODE_APPROACH && state.hold == 0.0)
  for frame in range(19)
    state = wingman_step_3d_mode(state, kin, wm, lock, join, 0.05, 1.0, 0.0, false, true)
  assert(state.mode == WINGMAN_MODE_APPROACH && state.hold > 0.94)
  state = wingman_step_3d_mode(state, kin, wm, lock, join, 0.05, 1.0, 0.0, false, true)
  assert(state.mode == WINGMAN_MODE_SOFT_LOCK && state.age == 0.0)
  let locked = state
  for frame in range(7)
    state = wingman_step_3d_mode(state, kin, wm, lock, join, 0.05, 1.0, 46.0 + float(frame), false, true)
    assert(state.mode == WINGMAN_MODE_SOFT_LOCK)
  state = wingman_step_3d_mode(state, kin, wm, lock, join, 0.05, 1.0, 54.0, false, true)
  assert(state.mode == WINGMAN_MODE_GUIDED_REJOIN && state.abort == "att" && state.cooldown == 3.0)
  for frame in range(50)
    state = wingman_step_3d_mode(state, kin, wm, lock, join, 0.05, 1.0, 0.0, false, true)
  assert(state.mode == WINGMAN_MODE_APPROACH && state.hold == 0.0 && state.cooldown > 0.0)
  wm.overload = -9.6
  assert(wingman_step_3d_mode(locked, kin, wm, lock, join, 0.05, 1.0, 0.0, false, true).abort == "g")
  wm.overload = 1.0
  wm.aoa = -18.1
  assert(wingman_step_3d_mode(locked, kin, wm, lock, join, 0.05, 1.0, 0.0, false, true).abort == "aoa")
  wm.aoa = 0.0
  wm.ias = 129.0
  assert(wingman_step_3d_mode(locked, kin, wm, lock, join, 0.05, 1.0, 0.0, false, true).abort == "ias")
  wm.ias = 235.0
  assert(wingman_step_3d_mode(locked, kin, wm, lock, join, 0.05, 1.0, 0.0, true, true).abort == "near")
  assert(wingman_step_3d_mode(locked, kin, wm, lock, join, 0.05, 1.0, 0.0, false, false).mode == WINGMAN_MODE_OFF)
  kin.distSlot = 100.0
  kin.eFwd = -85.0
  state = wingman_step_3d_mode(WingmanModeState(mode = WINGMAN_MODE_APPROACH), kin, wm,
    lock, join, 0.05, 1.0, 0.0, false, true)
  assert(state.mode == WINGMAN_MODE_GUIDED_REJOIN)
  kin.eFwd = -36.0
  state = wingman_step_3d_mode(state, kin, wm, lock, join, 0.05, 1.0, 0.0, false, true)
  assert(state.mode == WINGMAN_MODE_GUIDED_REJOIN)
  kin.eFwd = -34.0
  assert(wingman_step_3d_mode(state, kin, wm, lock, join, 0.05, 1.0, 0.0, false, true).mode == WINGMAN_MODE_APPROACH)
  print("policy case passed\\n")
""")

    def test_soft_lock_climbing_5g_blend_and_upright(self):
        self.run_policy("""
  let cfg = WingmanSoftLockConfig()
  let direction = normalize(float3(1.0, 1.0, 0.0))
  let vel = direction * 275.0
  let frame = wingman_build_3d_slot_frame(vel, direction, float3(0.0, 0.5, 0.866), float3())
  let leader = WingmanMotion(pos = float3(500.0, 1200.0, 0.0), vel = vel, frame = frame)
  let offset = wingman_slot_offset(WINGMAN_FORM_ECHELON_RIGHT, 0)
  let target = leader.pos + wingman_frame_vector(frame, offset)
  let wm = WingmanMotion(pos = target - frame.up * 10.0, vel = vel + frame.left * 10.0, frame = frame,
    flight = WingmanFlightSample(ias = 240.0, overload = 5.0, aoa = 7.0))
  let omega = float3(0.0, 0.14, 0.08)
  let zero = wingman_compute_soft_lock_impulse(leader, wm, frame, offset, omega, cfg, 0, 0.0, 0.02)
  let full = wingman_compute_soft_lock_impulse(leader, wm, frame, offset, omega, cfg, 0, 0.8, 0.02)
  let half = wingman_compute_soft_lock_impulse(leader, wm, frame, offset, omega, cfg, 0, 0.4, 0.02)
  assert(length(zero.deltaVel) == 0.0 && length(zero.deltaOmega) == 0.0)
  assert(abs(wingman_lock_blend(0.4, cfg) - 0.5) < 0.001)
  assert(half.targetUp.y >= 0.15 && full.targetUp.y >= 0.15 && full.attErrDeg < 45.0)
  assert(length(full.deltaVel) <= 0.901 && length(full.deltaOmega) <= 0.161)
  assert(length(full.targetPos - target) <= 1.51 && length(full.deltaVel) > 0.05)
  var stress = wm
  stress.flight.overload = 9.5
  let protected = wingman_compute_soft_lock_impulse(leader, stress, frame, offset, omega, cfg, 0, 0.8, 0.02)
  assert(length(protected.deltaVel) == 0.0 && length(protected.deltaOmega) == 0.0)
  print("policy case passed\\n")
""")

    def test_roll_feedback_includes_bank_and_recovers_native_sign(self):
        self.run_policy("""
  let fwd = float3(1.0, 0.0, 0.0)
  let cfg = WingmanSoftLockConfig(trimAoaDeg = 0.0)
  let exact = WingmanMotion(frame = WingmanSlotFrame(fwd = fwd, up = -WINGMAN_WORLD_UP, left = float3(0.0, 0.0, -1.0)))
  var impulse = WingmanImpulse()
  wingman_attitude_impulse(exact, fwd, WINGMAN_WORLD_UP, cfg, 0.01, 1.0, impulse)
  assert(impulse.attErrDeg > 179.9 && abs(impulse.rollErrDeg) > 179.9 && abs(impulse.deltaOmega.x) > 0.01)
  assert(wingman_omega_axes(cfg.omegaAxisSign) == float3(-1.0, 1.0, 1.0))
  assert(wingman_omega_axes(float3(-1.0, 1.0, 1.0)) == float3(1.0))
  for initial in fixed_array(0.35, -0.35, 3.05, -3.05)
    var bank = initial
    var omega = 0.0
    for tick in range(320)
      let wm = WingmanMotion(frame = WingmanSlotFrame(fwd = fwd,
        up = float3(0.0, cos(bank), sin(bank)), left = float3(0.0, -sin(bank), cos(bank))),
        flight = WingmanFlightSample(omega = float3(omega, 0.0, 0.0)))
      wingman_attitude_impulse(wm, fwd, WINGMAN_WORLD_UP, cfg, 0.01, 1.0, impulse)
      if tick == 0
        assert(impulse.deltaOmega.x * initial > 0.0)
      omega += impulse.deltaOmega.x
      // The fixture models a native positive X rate as negative geometric roll.
      bank -= omega * 0.01
    assert(abs(bank) < 0.02 && cos(bank) > 0.999)
  print("policy case passed\\n")
""")

    def test_inverted_wingman_returns_to_upright_guidance_before_handoff(self):
        self.run_policy("""
  let soft = WingmanSoftLockConfig()
  let cfg = WingmanRejoinConfig()
  let kin = WingmanSlotKinematics(distSlot = 20.0, angDeg = 2.5, leadSpeed = 245.0, wmSpeed = 245.0)
  let flight = WingmanFlightSample(ias = 235.0)
  let locked = WingmanModeState(mode = WINGMAN_MODE_SOFT_LOCK)
  let approach = WingmanModeState(mode = WINGMAN_MODE_APPROACH)
  let aborted = wingman_step_3d_mode(locked, kin, flight, soft, cfg, 0.02, -0.399, 2.47, false, true)
  assert(aborted.mode == WINGMAN_MODE_GUIDED_REJOIN && aborted.abort == "roll" && aborted.cooldown == 3.0)
  assert(wingman_step_3d_mode(approach, kin, flight, soft, cfg, 0.02, 0.249, 0.0, false, true).mode ==
    WINGMAN_MODE_GUIDED_REJOIN)
  assert(wingman_step_3d_mode(aborted, kin, flight, soft, cfg, 0.02, 0.35, 0.0, false, true).mode ==
    WINGMAN_MODE_GUIDED_REJOIN)
  assert(wingman_step_3d_mode(aborted, kin, flight, soft, cfg, 0.02, 0.36, 0.0, false, true).mode ==
    WINGMAN_MODE_APPROACH)
  let frame = WingmanSlotFrame()
  let leader = WingmanMotion(pos = float3(600.0, 1000.0, 600.0), vel = frame.fwd * 245.0, frame = frame)
  let wm = WingmanMotion(pos = float3(0.0, 1000.0, 0.0), vel = frame.fwd * 245.0,
    frame = WingmanSlotFrame(fwd = frame.fwd, up = -frame.up, left = -frame.left), flight = flight)
  let offset = float3(-100.0, 18.0, -105.0)
  let guided = wingman_compute_guided_rejoin_impulse(leader, wm, frame, offset,
    wingman_3d_kinematics(leader, wm, frame, offset, float3()), soft, cfg, 0.02)
  assert(guided.targetUp.y > 0.99 && guided.attErrDeg > 175.0 && abs(guided.deltaOmega.x) > 0.01)
  assert(abs(guided.deltaVel.y) < 0.001 && abs(guided.deltaVel.z) < 0.001)
  print("policy case passed\\n")
""")

    def test_guided_rejoin_funnel_limits_and_safe_rally(self):
        self.run_policy("""
  let soft = WingmanSoftLockConfig()
  let cfg = WingmanRejoinConfig()
  let rally = WingmanRallyConfig()
  let frame = WingmanSlotFrame()
  let leader = WingmanMotion(pos = float3(0.0, 100.0, 0.0), vel = frame.fwd * 250.0, frame = frame)
  let nose = normalize(float3(-0.9397, 0.0, 0.3420))
  let wmFrame = wingman_build_3d_slot_frame(float3(), nose, WINGMAN_WORLD_UP, float3())
  let wm = WingmanMotion(pos = float3(1850.0, 130.0, 2000.0), vel = nose * 320.0, frame = wmFrame)
  let offset = float3(-100.0, 18.0, -105.0)
  let kin = wingman_3d_kinematics(leader, wm, frame, offset, float3())
  assert(kin.angDeg > 159.0 && kin.angDeg < 161.0)
  let dt = 0.02
  let turn = wingman_compute_guided_rejoin_impulse(leader, wm, frame, offset, kin, soft, cfg, dt)
  assert(length(turn.targetPos - float3(-300.0, 118.0, -105.0)) < 0.001)
  let lateral = turn.deltaVel - nose * dot(nose, turn.deltaVel)
  assert(length(lateral) > 0.05 && length(lateral) <= 4.5 * WINGMAN_GRAVITY * dt + 0.0001)
  assert(turn.targetUp.y >= 0.309 && turn.targetSpeed >= 220.0 && turn.targetSpeed <= 390.0)
  var banked = wm
  let bank = 72.0 * 0.017453293
  banked.frame.up = wmFrame.up * cos(bank) + wmFrame.left * sin(bank)
  banked.frame.left = cross(nose, banked.frame.up)
  let bankedTurn = wingman_compute_guided_rejoin_impulse(leader, banked, frame, offset, kin, soft, cfg, dt)
  let bankedLateral = bankedTurn.deltaVel - nose * dot(nose, bankedTurn.deltaVel)
  assert(length(bankedLateral) >= length(lateral) * 0.99)
  let spawn = wingman_compute_rally_spawn_tm(leader.pos, frame.fwd, offset, 250.0, 725.0, rally)
  assert(spawn.spawnPos == float3(-650.0, 1025.0, -105.0) && spawn.spawnSpeed == 305.0)
  assert(length(spawn.spawnPos - leader.pos) >= 500.0 && dot(spawn.spawnFwd, spawn.spawnUp) == 0.0)
  assert(!wingman_rally_due(rally, 3500.0, 0.0, 0.0) && wingman_rally_due(rally, 3500.1, 0.0, 0.0))
  assert(!wingman_rally_due(rally, 1250.0, 24.99, 0.0) && wingman_rally_due(rally, 1250.0, 25.0, 0.0))
  assert(!wingman_rally_due(rally, 4000.0, 30.0, 0.1))
  let sample = WingmanSlotKinematics(slotPos = float3(100.0, 0.0, 0.0),
    slotVel = float3(220.0, 0.0, 0.0), distSlot = 100.0)
  assert(wingman_slot_closing_speed(sample, float3(), float3(250.0, 0.0, 0.0)) == 30.0)
  assert(wingman_slot_closing_speed(sample, float3(), float3(210.0, 0.0, 0.0)) == -10.0)
  assert(wingman_slot_closing_speed(WingmanSlotKinematics(), float3(), float3()) == 0.0)
  assert(wingman_ammo_drop(-1, 4) == 0 && wingman_ammo_drop(4, 3) == 1 && wingman_ammo_drop(3, 4) == 0)
  print("policy case passed\\n")
""")

    def test_dive_recovery_levels_wings_and_prioritizes_stopping_sink(self):
        runtime = (PKG_DIR / "files/game/mod_air_wingman.das").read_text(encoding="utf-8")
        self.assertNotRegex(runtime, r"\bstep\s*=\s*WingmanModeState\(")
        self.run_policy("""
  let soft = WingmanSoftLockConfig()
  let cfg = WingmanRejoinConfig()
  let frame = WingmanSlotFrame()
  let leader = WingmanMotion(pos = float3(1400.0, 2000.0, 2300.0),
    vel = float3(223.0, -11.0, 0.0), frame = frame)
  let velocity = float3(260.0, -272.0, 0.0)
  let upright = wingman_build_3d_slot_frame(velocity, frame.fwd, WINGMAN_WORLD_UP, frame.left)
  let bank = 67.0 * 0.017453293
  let bankedUp = upright.up * cos(bank) + upright.left * sin(bank)
  let wm = WingmanMotion(vel = velocity,
    frame = WingmanSlotFrame(fwd = upright.fwd, up = bankedUp, left = cross(upright.fwd, bankedUp)))
  let offset = float3(-105.0, 32.0, -105.0)
  let kin = wingman_3d_kinematics(leader, wm, frame, offset, float3())
  let impulse = wingman_compute_guided_rejoin_impulse(leader, wm, frame, offset, kin, soft, cfg, 0.02)
  assert(wm.frame.up.y > 0.25 && wm.frame.up.y < 0.30)
  assert(impulse.stopSink && impulse.deltaVel.y > 0.75 && abs(impulse.deltaVel.z) < 0.001)
  assert(impulse.targetUp.y > 0.64 && dot(impulse.deltaVel, upright.fwd) < 0.0)
  assert(!wingman_rejoin_needs_pullup(-68.0, -60.0) && wingman_rejoin_needs_pullup(-68.0, -11.0))
  let levelKin = WingmanSlotKinematics(distSlot = 20.0, leadSpeed = 250.0, wmSpeed = 250.0)
  let healthy = WingmanFlightSample(ias = 235.0)
  let locked = WingmanModeState(mode = WINGMAN_MODE_SOFT_LOCK)
  let sinkStep = wingman_step_3d_mode(locked, levelKin, healthy, soft, cfg, 0.02, 0.9, 12.0, false, true, true)
  assert(sinkStep.mode == WINGMAN_MODE_GUIDED_REJOIN && sinkStep.abort == "sink")
  assert(sinkStep.lastAtt == 12.0 && sinkStep.cooldown == soft.abortCooldownSec)
  let near = wingman_step_3d_mode(locked, levelKin, healthy, soft, cfg, 0.02, 0.9, 12.0, true, true, true)
  assert(near.mode == WINGMAN_MODE_GUIDED_REJOIN && near.abort == "near")
  let guided = WingmanModeState(mode = WINGMAN_MODE_GUIDED_REJOIN)
  let approaching = wingman_step_3d_mode(guided, levelKin, healthy, soft, cfg, 0.02, 0.9, 0.0, false, true, true)
  assert(approaching.mode == WINGMAN_MODE_GUIDED_REJOIN && approaching.abort == "sink")
  let disabled = WingmanRejoinConfig(guidedRejoinEnabled = false)
  let unassisted = wingman_step_3d_mode(guided, levelKin, healthy, soft, disabled, 0.02, 0.9, 0.0, false, true, true)
  assert(unassisted.mode == WINGMAN_MODE_APPROACH && unassisted.abort == "none")
  assert(wingman_force_rejoin_pending(4, 3) && !wingman_force_rejoin_pending(4, 4))
  assert(!wingman_force_rejoin_pending(0, 4))
  assert(wingman_force_rejoin_leader_ready(float3(250.0, 12.0, 0.0), 0.90, 200.0))
  assert(!wingman_force_rejoin_leader_ready(float3(250.0, -50.0, 0.0), 0.90, 200.0))
  assert(!wingman_force_rejoin_leader_ready(float3(250.0, 12.0, 0.0), 0.60, 200.0))
  assert(!wingman_force_rejoin_leader_ready(float3(250.0, 12.0, 0.0), 0.90, 100.0))
  print("policy case passed\n")
""")

    def test_lateral_slip_delays_approach_and_guidance_brakes_the_drift(self):
        self.run_policy("""
  let frame = WingmanSlotFrame()
  let offset = float3()
  var leader = WingmanMotion(pos = float3(135.0, 1127.0, -6.0), vel = float3(317.0, 0.0, 0.0), frame = frame)
  var wm = WingmanMotion(pos = float3(0.0, 1000.0, 0.0), vel = float3(347.0, 0.0, 76.0), frame = frame)
  let health = WingmanFlightSample(ias = 300.0)
  let soft = WingmanSoftLockConfig()
  let cfg = WingmanRejoinConfig()
  let guided = WingmanModeState(mode = WINGMAN_MODE_GUIDED_REJOIN)
  let approach = WingmanModeState(mode = WINGMAN_MODE_APPROACH)
  let kinematics = wingman_3d_kinematics(leader, wm, frame, offset, float3())
  assert(kinematics.distSlot < 190.0 && kinematics.angDeg < 10.0 && kinematics.vRelLat == -76.0)
  assert(wingman_step_3d_mode(guided, kinematics, health, soft, cfg, 0.02, 1.0, 0.0, false, true).mode == WINGMAN_MODE_GUIDED_REJOIN)
  assert(wingman_step_3d_mode(approach, kinematics, health, soft, cfg, 0.02, 1.0, 0.0, false, true).mode == WINGMAN_MODE_GUIDED_REJOIN)
  let impulse = wingman_compute_guided_rejoin_impulse(leader, wm, frame, offset, kinematics, soft, cfg, 0.02)
  assert(impulse.deltaVel.z < -0.5 && !impulse.stopSink)
  for tick in range(150)
    let kin = wingman_3d_kinematics(leader, wm, frame, offset, float3())
    let correction = wingman_compute_guided_rejoin_impulse(leader, wm, frame, offset, kin, soft, cfg, 0.02)
    wm.vel += correction.deltaVel
    wm.pos += wm.vel * 0.02
    leader.pos += leader.vel * 0.02
  let damped = wingman_3d_kinematics(leader, wm, frame, offset, float3())
  assert(abs(damped.vRelLat) < 20.0 && abs(damped.eLat) < 110.0)
  assert(wingman_step_3d_mode(guided, damped, health, soft, cfg, 0.02, 1.0, 0.0, false, true).mode == WINGMAN_MODE_APPROACH)
  var nearlyInSlot = WingmanSlotKinematics(distSlot = 39.0, leadSpeed = 315.0, wmSpeed = 315.0, vRelLat = 17.0)
  let ready = WingmanModeState(mode = WINGMAN_MODE_APPROACH, hold = 0.99)
  let held = wingman_step_3d_mode(ready, nearlyInSlot, health, soft, cfg, 0.02, 1.0, 0.0, false, true)
  assert(held.mode == WINGMAN_MODE_APPROACH && held.hold == 0.0)
  nearlyInSlot.vRelLat = 10.0
  assert(wingman_step_3d_mode(ready, nearlyInSlot, health, soft, cfg, 0.02, 1.0, 0.0, false, true).mode == WINGMAN_MODE_SOFT_LOCK)
  let rotatingOffset = float3(-100.0, 0.0, 0.0)
  let omega = float3(0.0, 0.3, 0.0)
  wm.pos = leader.pos + rotatingOffset
  wm.vel = leader.vel + cross(omega, rotatingOffset)
  let turning = wingman_3d_kinematics(leader, wm, frame, rotatingOffset, omega)
  assert(wm.vel.z > 25.0 && abs(turning.vRelLat) < 0.01)
  print("policy case passed\n")
""")

    def test_terrain_predictor_warns_before_water_and_holds_recovery(self):
        runtime = (PKG_DIR / "files/game/mod_air_wingman.das").read_text(encoding="utf-8")
        start = runtime.index("def private wtoffline_wingman_low_clearance(")
        end = runtime.index("\ndef private wtoffline_wingman_surface_y(", start)
        self.run_policy(
            """
  var aircraft = Unit(pos = float3(0.0, 250.0, 0.0), vel = float3(360.0, -63.0, 0.0))
  unsafe
    let overWater = wtoffline_wingman_terrain_imminent(addr(aircraft), false)
    assert(overWater)
    aircraft.pos.y = 120.0
    aircraft.vel.y = 0.0
    let start = wtoffline_wingman_terrain_imminent(addr(aircraft), false)
    let resume = wtoffline_wingman_terrain_imminent(addr(aircraft), true)
    assert(!start && resume)
    aircraft.pos.y = 151.0
    let cleared = wtoffline_wingman_terrain_imminent(addr(aircraft), true)
    assert(!cleared)
    aircraft.pos = float3(0.0, 700.0, 1000.0)
    let risingTerrain = wtoffline_wingman_terrain_imminent(addr(aircraft), false)
    assert(risingTerrain)
  print("policy case passed\\n")
""",
            declarations="""
let ETF_LMESH = 1
let ETF_HEIGHTMAP = 2
let ETF_RI = 4
let ETF_RI_PHYS = 8
let ETF_STRUCTURES = 16
struct Unit
  pos : float3
  vel : float3
def traceht_water(pos : float3; var height : float&) : bool
  height = 0.0
  return pos.z == 0.0
def tracedown_normalized(origin : float3; var depth : float&; _mask : int) : bool
  return origin.x > 850.0 && origin.z > 0.0 && origin.y - depth <= 675.0

""" + runtime[start:end],
        )

    def test_approach_rebinds_once_when_the_selected_slot_changes(self):
        self.run_policy("""
  let oldSlot = float3(-105.0, 32.0, -105.0)
  let newSlot = float3(-165.0, 36.0, -165.0)
  assert(wingman_should_bind_approach(false, false, false, true, newSlot, oldSlot))
  assert(!wingman_should_bind_approach(false, false, false, true, newSlot, newSlot))
  assert(!wingman_should_bind_approach(true, false, false, true, newSlot, oldSlot))
  assert(wingman_should_bind_approach(false, true, false, true, newSlot, newSlot))
  print("policy case passed\\n")
""")

    def test_rejoin_off_axis_overshoot_still_turns_and_overspeed_lifts_power(self):
        self.run_policy("""
  let frame = WingmanSlotFrame()
  let soft = WingmanSoftLockConfig()
  let cfg = WingmanRejoinConfig()
  let leader = WingmanMotion(pos = float3(0.0, 900.0, 0.0), vel = frame.fwd * 240.0, frame = frame)
  let offset = float3(-95.0, 15.0, 105.0)
  var wm = WingmanMotion(pos = float3(50.0, 915.0, 605.0), vel = frame.fwd * 310.0, frame = frame)
  let sideKin = wingman_3d_kinematics(leader, wm, frame, offset, float3())
  assert(sideKin.eFwd < -80.0 && sideKin.distSlot < 600.0 && !wingman_overshoot_corridor(sideKin))
  let crossTrack = wingman_compute_guided_rejoin_impulse(leader, wm, frame, offset, sideKin, soft, cfg, 0.02)
  assert(crossTrack.deltaVel.z < -0.10)
  wm.pos.z = 105.0
  let inlineKin = wingman_3d_kinematics(leader, wm, frame, offset, float3())
  let inline = wingman_compute_guided_rejoin_impulse(leader, wm, frame, offset, inlineKin, soft, cfg, 0.02)
  assert(wingman_overshoot_corridor(inlineKin) && inline.deltaVel.z == 0.0 && inline.deltaVel.x < 0.0)
  assert(abs(wingman_guided_power(1.10, 390.0, 544.0, 0) - 0.08) < 0.001)
  assert(wingman_guided_power(0.50, 350.0, 325.0, 0) >= 1.0)
  assert(wingman_guided_power(1.10, 350.0, 544.0, 1) == 1.10)
  print("policy case passed\\n")
""")

    def test_soft_lock_leads_climb_and_descent_before_slot_error(self):
        self.run_policy("""
  let frame = WingmanSlotFrame()
  let offset = float3(-105.0, 15.0, 105.0)
  let speed = float3(265.0, 0.0, 0.0)
  var leader = WingmanMotion(pos = float3(0.0, 1900.0, 0.0), vel = speed, frame = frame)
  let wm = WingmanMotion(pos = leader.pos + wingman_frame_vector(frame, offset), vel = speed, frame = frame)
  let cfg = WingmanSoftLockConfig(naturalSwayAmpM = 0.0)
  let flat = wingman_compute_soft_lock_impulse(leader, wm, frame, offset, float3(), cfg, 0, 1.0, 0.02)
  assert(length(flat.deltaVel) < 0.001)
  leader.flight.accel = float3(0.0, 48.0, 0.0)
  let up = wingman_compute_soft_lock_impulse(leader, wm, frame, offset, float3(), cfg, 0, 1.0, 0.02)
  assert(up.deltaVel.y > 0.85 && up.deltaVel.y < 0.901)
  leader.flight.accel.y = -48.0
  let down = wingman_compute_soft_lock_impulse(leader, wm, frame, offset, float3(), cfg, 0, 1.0, 0.02)
  assert(down.deltaVel.y < -0.85 && down.deltaVel.y > -0.901)
  print("policy case passed\\n")
""")

    def test_high_energy_overshoot_does_not_latch_tier1_or_dump_brake(self):
        self.run_policy("""
  let cfg = WingmanControlConfig()
  var kin = WingmanSlotKinematics(slotVel = float3(224.3, 0.0, 0.0), distSlot = 175.7,
    eFwd = -161.1, vRelFwd = -114.7, angDeg = 8.3, leadSpeed = 224.3, wmSpeed = 363.8)
  let lead = WingmanFlightSample(power = 1.0, airbrake = 1.0)
  var wm = WingmanFlightSample(ias = 297.9, aoa = 19.0, overload = 8.0, hasAirbrake = true)
  let spike = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 1, true, 0.6, false, 0.05)
  assert(!spike.rejoinState && spike.stallTier == 0 && abs(spike.throttleCmd - 0.08) < 0.001)
  assert(abs(spike.airbrakeCmd - 0.6) < 0.001)
  let shut = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, true, 0, false, 0.0, false, 0.05)
  assert(shut.airbrakeCmd == 0.0)
  wm.ias = 215.0
  let fastAhead = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, true, 0, false, 0.6, false, 0.05)
  assert(fastAhead.stallTier == 0 && fastAhead.airbrakeCmd > 0.0)
  kin.eFwd = 0.0
  wm.overload = 1.0
  wm.ias = 200.0
  let lowEnergy = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.6, false, 0.05)
  assert(lowEnergy.stallTier == 1 && lowEnergy.airbrakeCmd == 0.0)
  wm.ias = 110.0
  let stall = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, false, 0, false, 0.6, false, 0.05)
  assert(stall.stallTier == 2 && stall.emergencyImpulseDv > 0.0)
  print("policy case passed\\n")
""")

    def test_longitudinal_closed_loop_converges_in_test_plant(self):
        self.run_policy("""
  let cfg = WingmanControlConfig()
  let dt = 0.05
  let nose = float3(1.0, 0.0, 0.0)
  let slot = float3(-150.0, 0.0, 0.0)
  let leadVel = nose * 280.0
  let lead = WingmanFlightSample(ias = 280.0, power = 0.6)
  var leadPos = float3()
  var wmPos = float3(-1650.0, 0.0, 0.0)
  var speed = 225.0
  var rejoin = true
  var brake = 0.0
  var wep = false
  var tier = 0
  for tick in range(3000)
    let wm = WingmanFlightSample(ias = speed, hasAirbrake = true)
    let kin = wingman_compute_slot_kinematics(leadPos, leadVel, nose, float3(), wmPos, nose * speed, nose, slot)
    let result = wingman_compute_longitudinal_controls(kin, lead, wm, cfg, rejoin, tier, wep, brake, false, dt)
    rejoin = result.rejoinState
    brake = result.airbrakeCmd
    wep = result.wepLatched
    tier = result.stallTier
    assert(!rejoin || brake == 0.0)
    assert(result.emergencyImpulseDv == 0.0)
    // Simple test plant: throttle above cruise accelerates, brake adds drag.
    speed += (22.0 * (result.throttleCmd - 0.6) - 20.0 * brake) * dt
    wmPos += nose * speed * dt
    leadPos += leadVel * dt
  assert(!rejoin && abs((leadPos + slot - wmPos).x) < 60.0)
  assert(abs(speed - 280.0) < 5.0)
  print("policy case passed\\n")
""")


def make_archive_copy(source, dest):
    """Copy four plain files. The manager will only receive the isolated root for mutations."""
    version = "2.61.0.11"
    baseline = source / "work/script-mod-runtime/baseline" / version
    base = Path("data/client-base") / version / "aces.vromfs.bin"
    for target, name, fallback in (
        (Path("client/game.vromfs.bin"), "game.vromfs.bin", Path("client/game.vromfs.bin")),
        (Path("client/gui.vromfs.bin"), "gui.vromfs.bin", Path("client/gui.vromfs.bin")),
        (base, "base-aces.vromfs.bin", base),
        (Path("client/aces.vromfs.bin"), "base-aces.vromfs.bin", base),
    ):
        origin = baseline / name
        if not origin.is_file():
            origin = source / fallback
        if not origin.is_file():
            raise unittest.SkipTest(f"Missing baseline archive {origin}")
        (dest / target).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origin, dest / target)
    (dest / "tools").mkdir()
    shutil.copyfile(source / "tools/free_notice_policy.py", dest / "tools/free_notice_policy.py")
    archives = (dest / "client/game.vromfs.bin", dest / "client/gui.vromfs.bin", dest / base)
    game, gui, aces = (scriptmod.sha256_file(path) for path in archives)
    scriptmod.atomic_write_json(dest / "data/client-build.json", {
        "clientVersion": version, "gameSHA256": game, "guiSHA256": gui, "acesSHA256": aces,
        "modsFingerprint": "clean-air-wingman-test",
        "resourceBuild": {"schemaVersion": 1, "clientVersion": version,
                          "baseAcesArchive": base.as_posix(), "baseAcesSHA256": aces},
    })
    return archives


class Real261ArchiveOverlayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="wop_air_wingman_e2e_")))
        self.game_root = self.tmp / "game_root"
        archives = make_archive_copy(REAL_GAME_ROOT, self.game_root)
        self.orig_game_sha, self.orig_gui_sha, self.orig_aces_sha = map(scriptmod.sha256_file, archives)
        # Some checks also need an immutable archive after the sandbox has been enabled.
        bdir = REAL_GAME_ROOT / "work/script-mod-runtime/baseline/2.61.0.11"
        self.src_game, self.src_gui, self.src_aces = (
            bdir / name if (bdir / name).is_file() else REAL_GAME_ROOT / path.relative_to(self.game_root)
            for path, name in zip(archives, ("game.vromfs.bin", "gui.vromfs.bin", "base-aces.vromfs.bin"))
        )

    def test_1_manifest_validation_and_exact_anchors_on_real_261(self):
        val = scriptmod.validate_command(PKG_DIR)
        self.assertTrue(val["valid"])
        self.assertEqual(val["id"], "air_wingman_ac8")
        self.assertEqual(val["addFiles"], 7)
        self.assertEqual(val["textPatches"], 34)
        self.assertEqual(val["blkAppendBlocks"], 1)

        manifest = json.loads((PKG_DIR / "script_mod.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(manifest["clientVersion"], ">=2.61.0.0 <3.0.0")
        for ver in ("2.61.0.0", "2.61.0.11", "2.62.0.0", "2.99.0.1"):
            self.assertTrue(scriptmod.version_matches(manifest["clientVersion"], ver), ver)
        for ver in ("2.60.9.9", "3.0.0.0"):
            self.assertFalse(scriptmod.version_matches(manifest["clientVersion"], ver), ver)

        archive_map = {
            "game": self.game_root / "client/game.vromfs.bin",
            "gui": self.game_root / "client/gui.vromfs.bin",
            "aces": self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin",
        }
        cache: dict[tuple[str, str], str] = {}
        for idx, patch in enumerate(manifest["textPatches"]):
            key = (patch["archive"], patch["target"])
            if key not in cache:
                raw = _unpack_vromfs_member(REAL_GAME_ROOT, archive_map[patch["archive"]], patch["target"])
                if raw is None and patch.get("optional"):
                    continue
                self.assertIsNotNone(raw, f"Missing target {key} in 2.61.0.11 archive")
                cache[key] = raw.decode("utf-8-sig").replace("\r\n", "\n")
            if patch["mode"] != "append":
                has_anchor = "anchor" in patch
                has_anchors = "anchors" in patch
                self.assertTrue(has_anchor != has_anchors, f"textPatches[{idx}] must have anchor XOR anchors")
                self.assertTrue(has_anchors and len(patch["anchors"]) >= 2, f"textPatches[{idx}] needs >=2 anchors")
                self.assertTrue(bool(patch.get("skipIfPresent")), f"textPatches[{idx}] missing skipIfPresent")
                expected_idx = 1 if patch.get("skipIfPresent") == "wtoffline_wingman_combat_cruise" else 0
                primary_anchor = patch["anchors"][expected_idx].replace("\r\n", "\n")
                cnt = cache[key].count(primary_anchor)
                self.assertEqual(cnt, 1, f"textPatches[{idx}] anchor count={cnt} on {key}: {primary_anchor!r}")
            new_text, info = scriptmod._apply_text_patch(cache[key], patch, manifest["id"], return_info=True)
            self.assertEqual(info["status"], "applied", f"textPatches[{idx}] status={info}")
            if patch["mode"] != "append":
                self.assertEqual(info["matchedAnchorIndex"], expected_idx, f"textPatches[{idx}] matched idx={info}")
            reapplied_text, skip_info = scriptmod._apply_text_patch(new_text, patch, manifest["id"], return_info=True)
            self.assertEqual(skip_info["status"], "skipped_if_present", f"textPatches[{idx}] not idempotent")
            self.assertEqual(reapplied_text, new_text)
            cache[key] = new_text.replace("\r\n", "\n")

    def test_2_e2e_install_enable_verify_and_restore_all_on_real_261_copy(self):
        scriptmod.install_mod(self.game_root, PKG_DIR)
        applied = scriptmod.enable_mod(
            self.game_root, "air_wingman_ac8", no_process_check=True, skip_v16_rebuild=True
        )
        self.assertEqual(applied["enabled"], ["air_wingman_ac8"])
        self.assertIn("air_wingman_ac8.json", applied["configs"])

        # Runtime config deployed
        cfg_file = self.game_root / "work/mod-runtime/script-mods/air_wingman_ac8.json"
        self.assertTrue(cfg_file.is_file())
        self.assertEqual(json.loads(cfg_file.read_text("utf-8"))["enabled"], True)

        # verify_installation checks gameSHA256, guiSHA256, baseAcesSHA256, and free_notice_policy
        verified = scriptmod.verify_installation(self.game_root)
        self.assertTrue(verified["verified"])
        self.assertEqual(verified["enabled"], ["air_wingman_ac8"])

        # Unpack patched game.vromfs.bin & verify added .das files
        for das_member in (
            "game/es/mod_air_wingman_policy_common.das",
            "game/es/mod_air_wingman.das",
        ):
            raw = _unpack_vromfs_member(REAL_GAME_ROOT, self.game_root / "client/game.vromfs.bin", das_member)
            self.assertIsNotNone(raw, f"Missing {das_member} in patched game.vromfs.bin")

        # Unpack patched gui.vromfs.bin & verify .nut module + hooks + untouched free_notice
        orders_nut = _unpack_vromfs_member(
            REAL_GAME_ROOT, self.game_root / "client/gui.vromfs.bin", "scripts/offline/mod_air_wingman_orders.nut"
        )
        self.assertIsNotNone(orders_nut)
        for member in ("scripts/offline/mod_air_wingman_settings.nut", "gui/offline/mod_air_wingman_settings.tpl"):
            self.assertIsNotNone(_unpack_vromfs_member(REAL_GAME_ROOT, self.game_root / "client/gui.vromfs.bin", member), member)
        for member, hook in (
            ("missionbuilder", ".prepareSquadRoster(active, player.data.tm, botWeapon)"),
            ("profile", ".syncSquadRoster(snapshot.profile.activeBattle)"),
        ):
            script = _unpack_vromfs_member(
                REAL_GAME_ROOT, self.game_root / "client/gui.vromfs.bin", f"scripts/offline/{member}.nut"
            ).decode("utf-8-sig")
            self.assertIn(hook, script)
        vm_txt = _unpack_vromfs_member(
            REAL_GAME_ROOT, self.game_root / "client/gui.vromfs.bin", "scripts/wheelmenu/voicemessages.nut"
        ).decode("utf-8-sig")
        self.assertIn("AC8 编队指令", vm_txt)
        self.assertIn('"集合与归队"', vm_txt)
        self.assertIn("showVoiceMessageList(true, item.offlineCategory, squad, targetName)", vm_txt)
        self.assertIn("wingmanOrders?.issueOrder?(", vm_txt)
        self.assertIn("request_voice_message_list(squad)", vm_txt)
        self.assertNotIn("request_voice_message_list(squad, function(", vm_txt)
        runner = os.environ.get("QUIRREL_WASM_RUNNER")
        node = shutil.which("node")
        if runner and node:
            vm_file = self.tmp / "patched_voicemessages.nut"
            vm_file.write_text(vm_txt, encoding="utf-8", newline="\n")
            result = subprocess.run(
                [node, str(PROJECT_DIR / "tests/wingman_formation_vm.cjs"), runner, str(vm_file)],
                capture_output=True, encoding="utf-8", timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("WINGMAN_RADIO_OK", result.stdout)
        chat_txt = _unpack_vromfs_member(
            REAL_GAME_ROOT, self.game_root / "client/gui.vromfs.bin", "scripts/offline/chat.nut"
        ).decode("utf-8-sig")
        self.assertIn("wingmanOrders?.onNativeQuickMessage?(", chat_txt)
        self.assertIn("wingmanOrders?.tryHandleChatCommand?(", chat_txt)
        airp_txt = _unpack_vromfs_member(
            REAL_GAME_ROOT, self.game_root / "client/gui.vromfs.bin", "scripts/offline/airparticipants.nut"
        ).decode("utf-8-sig")
        self.assertIn("wingmanOrders?.preAirUpdate?(", airp_txt)
        self.assertIn("wingmanOrders?.postAirUpdate?(", airp_txt)
        self.assertIn(", pursued}", airp_txt)

        guard = "if (wingmanOrders.isWingmanOwned(eid, comp, state, boundary))"
        self.assertLess(airp_txt.index(guard), airp_txt.index("comp.wtoffline_air_ai__phase = phase"))
        self.assertRegex(airp_txt, re.escape(guard) + r"\s+return")
        for member, guards in (
            ("offline_air_participants", ("participant", "countermeasures")),
            ("unit_spawn_and_route", ("terrain", "cas")),
        ):
            game_text = _unpack_vromfs_member(
                REAL_GAME_ROOT, self.game_root / "client/game.vromfs.bin", f"game/es/{member}.das"
            ).decode("utf-8-sig")
            if member == "offline_air_participants":
                self.assertIn("let cruise = (phase == 1 && !wtoffline_wingman__isPlayerWingman) || phase == 4 || (phase != 2 && wtoffline_air_ai__keepCruise)", game_text)
                self.assertIn("if (searching && cruise) || (phase == 2 && wtoffline_air_ai__keepCruise)", game_text)
                self.assertIn("if !airportAvoid && !defending && !avoiding && !altitudeRecovery && (searching", game_text)
                self.assertIn("// wtoffline_wingman_player_attracted", game_text)
                self.assertIn('add(attack, "playerAttracted", wtoffline_wingman__focusPlayer)', game_text)
                self.assertIn("wtoffline_wingman__focusPlayer : bool = false", game_text)
            for name in guards:
                expected = (
                    f"// wtoffline_ai_phase9_{name}\\s+"
                    "if wtoffline_wingman__isPlayerWingman && wtoffline_air_ai__phase == 9\\s+return"
                )
                self.assertRegex(game_text, expected)
                self.assertEqual(game_text.count(f"// wtoffline_ai_phase9_{name}"), 1)

        # Unpack patched aces.vromfs.bin -> units.blk & ailist.blk
        base_aces = self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin"
        units_txt = _unpack_vromfs_member(REAL_GAME_ROOT, base_aces, "wtlibs/templates/units.blk").decode("utf-8-sig")
        for comp in (
            "wtoffline_wingman__modEnabled:b=yes",
            "wtoffline_wingman__isPlayerWingman:b=no",
            "wtoffline_wingman__slot:i=-1",
            'wtoffline_wingman__leaderActor:t="player"',
            "wtoffline_wingman__command:i=3",
            "wtoffline_wingman__formation:i=0",
            'wtoffline_wingman__targetActor:t=""',
            "wtoffline_wingman__holdFire:b=no",
            "wtoffline_wingman__allowSpWeapon:b=yes",
            "wtoffline_wingman__commandSeq:i=0",
            "wtoffline_wingman__brakeOvershoot:r=35.0",
            "wtoffline_wingman__overshootThrottleLimit:r=0.40",
            "wtoffline_wingman__overshootAirbrakeLimit:r=0.40",
            "wtoffline_wingman__jetMinSpeed:r=165.0",
            "wtoffline_wingman__stall1gIasMps:r=105.0",
            "wtoffline_wingman__brakeMaxDist:r=450.0",
            "wtoffline_wingman__useFollowTarget:b=yes",
            "wtoffline_wingman__ctrlInterval:r=0.05",
            "wtoffline_wingman__diagInterval:r=1.0",
            "wtoffline_wingman__rejoinEnterDistM:r=300.0",
            "wtoffline_wingman__rejoinExitDistM:r=200.0",
            "wtoffline_wingman__enableLeaderSafety:b=no",
            "wtoffline_wingman__leaderSafetyM:r=18.0",
            "wtoffline_wingman__wingmanSepM:r=20.0",
            "wtoffline_wingman__enableEmergencyStallImpulse:b=yes",
            "wtoffline_wingman__boundOffset:p3=0.0, 0.0, 0.0",
            "wtoffline_wingman__bindSentCount:i=0",
            "wtoffline_wingman__rejoinActive:b=yes",
            "wtoffline_wingman__ctrlAccumSec:r=0.0",
            "wtoffline_wingman__diagAccumSec:r=0.0",
            "wtoffline_wingman__abLatch:b=no",
            "wtoffline_wingman__focusPlayer:b=no",
        ):
            self.assertIn(comp, units_txt)

        ailist_raw = _unpack_vromfs_member(REAL_GAME_ROOT, base_aces, "gamedata/ai/ailist.blk")
        kind, tree = scriptmod.parse_ordered_blk(ailist_raw, REAL_GAME_ROOT)
        self.assertEqual(kind, 1)
        self.assertEqual(tree.children[-1].label(), "selector:offlineAirWingmanSoftLock")
        orig_ailist_raw = _unpack_vromfs_member(
            REAL_GAME_ROOT, self.src_aces, "gamedata/ai/ailist.blk"
        )
        _, orig_tree = scriptmod.parse_ordered_blk(orig_ailist_raw, REAL_GAME_ROOT)
        self.assertEqual(len(tree.children), len(orig_tree.children) + 18)
        self.assertEqual(tree.children[:-18], orig_tree.children)
        appended_labels = [c.label() for c in tree.children[-18:]]
        self.assertEqual(appended_labels[-3:], ["selector:offlineAirWingmanFlyToPos",
                                               "selector:offlineAirWingmanFormation",
                                               "selector:offlineAirWingmanSoftLock"])
        for f_idx in range(5):
            for s_idx in range(3):
                self.assertIn(f"selector:offlineAirWingman_f{f_idx}_s{s_idx}", appended_labels)

        # Repeat installation and enable from the ZIP; archive output stays byte-identical.
        archives = (self.game_root / "client/game.vromfs.bin", self.game_root / "client/gui.vromfs.bin", base_aces)
        enabled_hashes = tuple(scriptmod.sha256_file(path) for path in archives)
        distributable = self.tmp / "air_wingman_ac8.zip"
        scriptmod.pack_mod(PKG_DIR, distributable)
        self.assertEqual(scriptmod.install_mod(self.game_root, distributable)["version"], "0.6.4-mvp")
        repeated = scriptmod.enable_mod(
            self.game_root, "air_wingman_ac8", no_process_check=True, skip_v16_rebuild=True
        )
        self.assertEqual(repeated["enabled"], ["air_wingman_ac8"])
        self.assertEqual(tuple(scriptmod.sha256_file(path) for path in archives), enabled_hashes)

        cfg_file.write_text(json.dumps({"enabled": False}), encoding="utf-8")
        self.assertEqual(json.loads(cfg_file.read_text("utf-8"))["enabled"], False)
        original_hashes = (self.orig_game_sha, self.orig_gui_sha, self.orig_aces_sha)
        for _ in range(2):
            self.assertEqual(scriptmod.disable_mod(
                self.game_root, "air_wingman_ac8", no_process_check=True, skip_v16_rebuild=True
            )["enabled"], [])
            self.assertEqual(tuple(scriptmod.sha256_file(path) for path in archives), original_hashes)
            self.assertTrue(scriptmod.verify_installation(self.game_root)["verified"])
        for _ in range(2):
            scriptmod.remove_mod(self.game_root, "air_wingman_ac8", no_process_check=True)
        scriptmod.restore_all(self.game_root, no_process_check=True, skip_v16_rebuild=True)
        self.assertFalse(cfg_file.exists())
        self.assertEqual(tuple(scriptmod.sha256_file(path) for path in archives), original_hashes)
        self.assertTrue(scriptmod.verify_installation(self.game_root)["verified"])

    def test_3_cross_version_resilience_and_check_compat(self):
        # 1. Simulate future client changes where primary anchor changes -> fallback anchor index 1 matches cleanly
        manifest = json.loads((PKG_DIR / "script_mod.json").read_text(encoding="utf-8-sig"))
        chat_import_patch = next(
            p for p in manifest["textPatches"] if p["target"] == "scripts/offline/chat.nut" and p["mode"] == "insert_after"
        )
        future_chat = (
            'let profile = require("%scripts/offline/profile.nut")\n'
            'let radioAudio = require("%scripts/offline/radioaudio_v2.nut")\n'
            'local battleId = null\n'
        )
        patched_chat, info = scriptmod._apply_text_patch(future_chat, chat_import_patch, manifest["id"], return_info=True)
        self.assertEqual(info["status"], "applied")
        self.assertEqual(info["matchedAnchorIndex"], 1)
        self.assertIn("let wingmanOrders =", patched_chat)

        units_patch = next(p for p in manifest["textPatches"] if p["target"] == "wtlibs/templates/units.blk")
        future_units = "  wtoffline_air_ai__orderAge:r=0.0\r\n  wtoffline_air_ai__diagnosticAge:r=0.0\r\n"
        # Alter primary multi-line anchor so only fallback diagnosticAge matches
        future_units_shifted = "  wtoffline_air_ai__orderAge:r=1.0\r\n  wtoffline_air_ai__diagnosticAge:r=0.0\r\n"
        patched_units, u_info = scriptmod._apply_text_patch(
            future_units_shifted, units_patch, manifest["id"], return_info=True
        )
        self.assertEqual(u_info["status"], "applied")
        self.assertEqual(u_info["matchedAnchorIndex"], 1)
        self.assertIn("wtoffline_wingman__modEnabled:b=yes", patched_units)

        # 2. Static resilience audit on .das & .nut source files
        wingman_das = (PKG_DIR / "files/game/mod_air_wingman.das").read_text(encoding="utf-8")
        self.assertNotIn("reinterpret", wingman_das)
        self.assertIn("query(unit.eid) <| $ [es] (var plane_net_phys : PlaneActor&)", wingman_das)
        for field in ("aoa", "overload", "omega", "airBrake", "bHasAirBrakeControl"):
            self.assertIn(f"static_if typeinfo has_field<{field}>", wingman_das)
        sampler = wingman_das.split("def private safe_read_fm_sample", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("assume fm = plane_net_phys.phys", sampler)
        self.assertLess(sampler.index("fm.cache.indSpeed"), sampler.index("fmw.ias"))
        self.assertNotIn("assume fm = fmw.fm", sampler)
        self.assertNotRegex(wingman_das, r"safe_has_property<\w+>\(fmw\.fm")
        self.assertIn("propulsion_isAfterburnerEffective(fmw.fm)", sampler)

        orders_nut = (PKG_DIR / "files/gui/mod_air_wingman_orders.nut").read_text(encoding="utf-8")
        for guard in (
            "function safeRequire(path)",
            "active?.modeRules?.group",
            "cfg?.inputs?.radioWheelEnabled",
            "cfg?.inputs?.quickHotkeysEnabled",
            "info.bot?.airAi?.role",
            "boundaryTracks?[key]?.returning",
            "loadJson(path",
            '["wtoffline_air_ai__phase", ecs.TYPE_INT]',
            '["wtoffline_air_ai__target", ecs.TYPE_STRING]',
            '["wtoffline_air_ai__keepCruise", ecs.TYPE_BOOL]',
        ):
            self.assertIn(guard, orders_nut)
        self.assertNotIn("?.findvalue?(", orders_nut)
        self.assertNotIn("?.tostring?(", orders_nut)
        self.assertIn("catch (err)", orders_nut)

        # Verify request_voice_message_list fix skips cleanly if future client already uses 1-arg call
        vm_fix_patch = next(
            p for p in manifest["textPatches"]
            if p["target"] == "scripts/wheelmenu/voicemessages.nut"
            and p.get("skipIfPresent") == "request_voice_message_list(squad)"
        )
        already_fixed_vm = "function requestLocalVoiceMenu(squad) {\n  request_voice_message_list(squad)\n}\n"
        skipped_vm, skip_info = scriptmod._apply_text_patch(
            already_fixed_vm, vm_fix_patch, manifest["id"], return_info=True
        )
        self.assertEqual(skip_info["status"], "skipped_if_present")
        self.assertEqual(skipped_vm, already_fixed_vm)

        # 3. Read-only scriptmod.check_compat against real baseline archives
        compat = scriptmod.check_compat(REAL_GAME_ROOT, PKG_DIR)
        self.assertTrue(compat["compatible"])
        self.assertTrue(compat["versionCompatible"])
        self.assertTrue(all(x["ok"] for x in compat["addFiles"]))
        self.assertTrue(all(x["ok"] for x in compat["textPatches"]))
        self.assertTrue(all(x["ok"] for x in compat["blkAppendBlocks"]))

    def test_4_pack_single_layer_zip_and_validate(self):
        out_zip = self.tmp / "air_wingman_ac8_test.zip"
        res = scriptmod.pack_mod(PKG_DIR, out_zip)
        self.assertTrue(out_zip.is_file())
        self.assertGreaterEqual(res["files"], 7)
        with zipfile.ZipFile(out_zip, "r") as zf:
            names = set(zf.namelist())
            self.assertIn("script_mod.json", names)
            self.assertIn("config/defaults.json", names)
            self.assertIn("files/game/mod_air_wingman_policy_common.das", names)
            self.assertIn("files/game/mod_air_wingman.das", names)
            self.assertIn("files/gui/mod_air_wingman_orders.nut", names)
            self.assertIn("files/gui/mod_air_wingman_settings.nut", names)
            self.assertIn("files/gui/mod_air_wingman_settings.tpl", names)
            self.assertIn("files/aces/offline_air_wingman.blk", names)
        self.assertTrue(scriptmod.validate_command(out_zip)["valid"])

    def test_5_real_095plus_compat_and_isolated_overlay(self):
        if not REAL_095P_ROOT.is_dir():
            self.skipTest(f"Missing WOP 0.9.5+ root: {REAL_095P_ROOT}")

        compat = scriptmod.check_compat(REAL_095P_ROOT, PKG_DIR)
        self.assertTrue(compat["compatible"], compat)
        self.assertTrue(compat["versionCompatible"])
        self.assertTrue(all(x["ok"] for x in compat["addFiles"]))
        self.assertTrue(all(x["ok"] for x in compat["textPatches"]))
        self.assertTrue(all(x["ok"] for x in compat["blkAppendBlocks"]))

        cruise_res = [
            x for x in compat["textPatches"]
            if x["target"] == "game/es/offline_air_participants.das" and x.get("status") == "applied"
        ]
        self.assertEqual(cruise_res[1]["matchedAnchorIndex"], 0)
        cas_new = [x for x in compat["textPatches"] if x["target"] == "game/es/offline_ground_cas.das"][0]
        self.assertEqual(cas_new["status"], "applied")
        self.assertEqual(cas_new["matchedAnchorIndex"], 0)

        g_root = self.tmp / "plus"
        archives = make_archive_copy(REAL_095P_ROOT, g_root)
        orig_game, orig_gui, orig_aces = map(scriptmod.sha256_file, archives)
        scriptmod.install_mod(g_root, PKG_DIR)
        applied = scriptmod.enable_mod(
            g_root, "air_wingman_ac8", no_process_check=True, skip_v16_rebuild=True
        )
        self.assertEqual(applied["enabled"], ["air_wingman_ac8"])
        self.assertTrue(scriptmod.verify_installation(g_root)["verified"])

        part_txt = _unpack_vromfs_member(
            REAL_095P_ROOT, g_root / "client/game.vromfs.bin", "game/es/offline_air_participants.das"
        ).decode("utf-8-sig")
        self.assertIn("// wtoffline_wingman_combat_cruise", part_txt)
        self.assertIn("// wtoffline_ai_phase9_participant", part_txt)
        self.assertIn("// wtoffline_ai_phase9_countermeasures", part_txt)

        cas_txt = _unpack_vromfs_member(
            REAL_095P_ROOT, g_root / "client/game.vromfs.bin", "game/es/offline_ground_cas.das"
        ).decode("utf-8-sig")
        self.assertIn("// wtoffline_ai_phase9_cas", cas_txt)

        route_txt = _unpack_vromfs_member(
            REAL_095P_ROOT, g_root / "client/game.vromfs.bin", "game/es/unit_spawn_and_route.das"
        ).decode("utf-8-sig")
        self.assertIn("// wtoffline_ai_phase9_terrain", route_txt)

        scriptmod.restore_all(g_root, no_process_check=True, skip_v16_rebuild=True)
        self.assertEqual(scriptmod.sha256_file(g_root / "client/game.vromfs.bin"), orig_game)
        self.assertEqual(scriptmod.sha256_file(g_root / "client/gui.vromfs.bin"), orig_gui)
        self.assertEqual(
            scriptmod.sha256_file(g_root / "data/client-base/2.61.0.11/aces.vromfs.bin"),
            orig_aces,
        )
        self.assertTrue(scriptmod.verify_installation(g_root)["verified"])

    def test_6_release_zip_two_clean_cycles_per_baseline(self):
        # CI can pack a current test ZIP. Release verification points this at the actual dist ZIP.
        source = os.environ.get("WOP_AIR_TEST_ZIP")
        archive = Path(source) if source else self.tmp / "candidate.zip"
        if not source:
            scriptmod.pack_mod(PKG_DIR, archive)
        manifest = json.loads((PKG_DIR / "script_mod.json").read_text(encoding="utf-8"))
        with zipfile.ZipFile(archive) as z:
            names = set(z.namelist())
            self.assertEqual(names, {f.relative_to(PKG_DIR).as_posix() for f in PKG_DIR.rglob("*") if f.is_file()})
            for name in names:
                self.assertEqual(z.read(name), (PKG_DIR / name).read_bytes(), name)
        for baseline, root in (("0.9.5", REAL_GAME_ROOT), ("0.9.5+", REAL_095P_ROOT)):
            with self.subTest(baseline=baseline):
                dest = self.tmp / baseline
                paths = (*make_archive_copy(root, dest), dest / "client/aces.vromfs.bin")
                def hashes():
                    return tuple(map(scriptmod.sha256_file, paths))
                clean = hashes()
                enabled = None
                for cycle in (1, 2):
                    mod = manifest["id"]
                    self.assertEqual(scriptmod.install_mod(dest, archive)["version"], manifest["version"])
                    options = dict(no_process_check=True, skip_v16_rebuild=True)
                    self.assertEqual(scriptmod.enable_mod(dest, mod, **options)["enabled"], [mod])
                    self.assertTrue(scriptmod.verify_installation(dest)["verified"])
                    current = hashes()
                    self.assertTrue(all(a != b for a, b in zip(current[:3], clean[:3])))
                    if enabled is not None:
                        self.assertEqual(current, enabled)
                    enabled = current
                    for entry in manifest["addFiles"]:
                        target = paths[{"game": 0, "gui": 1, "aces": 2}[entry["archive"]]]
                        self.assertEqual(_unpack_vromfs_member(root, target, entry["target"]), (PKG_DIR / entry["source"]).read_bytes())
                    if cycle == 1 and os.environ.get("QUIRREL_WASM_RUNNER"):
                        radio = self.tmp / "patched_radio.nut"
                        radio.write_bytes(_unpack_vromfs_member(root, paths[1], "scripts/wheelmenu/voicemessages.nut"))
                        vm = subprocess.run([shutil.which("node"), str(PROJECT_DIR / "tests/wingman_formation_vm.cjs"),
                                             os.environ["QUIRREL_WASM_RUNNER"], str(radio)], capture_output=True, encoding="utf-8", timeout=30)
                        self.assertEqual(vm.returncode, 0, vm.stdout + vm.stderr)
                        self.assertIn("WINGMAN_RADIO_OK", vm.stdout)
                    self.assertEqual(scriptmod.disable_mod(dest, mod, **options)["enabled"], [])
                    self.assertEqual(hashes(), clean)
                    scriptmod.remove_mod(dest, mod, no_process_check=True)
                    self.assertFalse((dest / "work/mod-runtime/script-mods" / f"{mod}.json").exists())
                    self.assertTrue(scriptmod.verify_installation(dest)["verified"])
                    self.assertEqual(hashes(), clean)
                    print(f"cycle={cycle} baseline={baseline} enabled={','.join(enabled)} restored={','.join(clean)}")

    def test_7_coinstall_with_naval_ai_overhaul_on_095plus(self):
        naval_pkg = PROJECT_DIR.parent / "naval-ai-overhaul-mod/package/naval_ai_overhaul"
        if not REAL_095P_ROOT.is_dir() or not naval_pkg.is_dir():
            self.skipTest("Missing 0.9.5+ root or naval_ai_overhaul package")
        g_root = self.tmp / "coinstall"
        make_archive_copy(REAL_095P_ROOT, g_root)
        scriptmod.install_mod(g_root, PKG_DIR)
        scriptmod.install_mod(g_root, naval_pkg)
        scriptmod.enable_mod(g_root, "air_wingman_ac8", no_process_check=True, skip_v16_rebuild=True)
        enabled = scriptmod.enable_mod(g_root, "naval_ai_overhaul", no_process_check=True, skip_v16_rebuild=True)
        self.assertEqual(set(enabled["enabled"]), {"air_wingman_ac8", "naval_ai_overhaul"})
        self.assertTrue(scriptmod.verify_installation(g_root)["verified"])
        settings_tpl = _unpack_vromfs_member(
            REAL_095P_ROOT, g_root / "client/gui.vromfs.bin", "gui/offline/settings.tpl"
        ).decode("utf-8-sig")
        self.assertIn("offline_wingman_settings", settings_tpl)
        self.assertIn("offline_naval_settings", settings_tpl)
        options_nut = _unpack_vromfs_member(
            REAL_095P_ROOT, g_root / "client/gui.vromfs.bin", "scripts/offline/optionswindow.nut"
        ).decode("utf-8-sig")
        for target, button, save in (
            ("mod_air_wingman_settings_window", "onOfflineOpenWingmanSettings", "onOfflineSaveWingmanSettings"),
            ("mod_naval_settings_window", "onOfflineOpenNavalDifficulty", "onOfflineSaveNavalDifficulty"),
        ):
            self.assertIn(f'{button} = @() require("%scripts/offline/{target}.nut").open()', options_nut)
            dialog = _unpack_vromfs_member(
                REAL_095P_ROOT, g_root / "client/gui.vromfs.bin", f"scripts/offline/{target}.nut"
            ).decode("utf-8-sig")
            frame = _unpack_vromfs_member(
                REAL_095P_ROOT, g_root / "client/gui.vromfs.bin", f"gui/offline/{target}.tpl"
            ).decode("utf-8-sig")
            self.assertIn("handlerType.MODAL", dialog)
            self.assertIn(f"{save} = @() settings.save(this)", dialog)
            self.assertIn("Button_close", frame)
            self.assertNotIn(f"this.{button}()", options_nut)

    def test_8_real_096_and_096b_compat_and_isolated_overlay(self):
        for label, root in (("0.9.6", REAL_096_ROOT), ("0.9.6b", REAL_096B_ROOT)):
            if not root.is_dir():
                continue
            with self.subTest(version=label):
                compat = scriptmod.check_compat(root, PKG_DIR)
                self.assertTrue(compat["compatible"], compat)
                self.assertTrue(compat["versionCompatible"], compat)
                g_root = self.tmp / f"isolated_{label}"
                archives = make_archive_copy(root, g_root)
                orig_game, orig_gui, orig_aces = map(scriptmod.sha256_file, archives)
                scriptmod.install_mod(g_root, PKG_DIR)
                applied = scriptmod.enable_mod(
                    g_root, "air_wingman_ac8", no_process_check=True, skip_v16_rebuild=True
                )
                self.assertEqual(applied["enabled"], ["air_wingman_ac8"])
                self.assertTrue(scriptmod.verify_installation(g_root)["verified"])
                scriptmod.restore_all(g_root, no_process_check=True, skip_v16_rebuild=True)
                self.assertEqual(scriptmod.sha256_file(g_root / "client/game.vromfs.bin"), orig_game)
                self.assertEqual(scriptmod.sha256_file(g_root / "client/gui.vromfs.bin"), orig_gui)
                self.assertEqual(
                    scriptmod.sha256_file(g_root / "data/client-base/2.61.0.11/aces.vromfs.bin"),
                    orig_aces,
                )
                self.assertTrue(scriptmod.verify_installation(g_root)["verified"])


if __name__ == "__main__":
    unittest.main()
