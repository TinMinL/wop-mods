from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath

PROJECT_DIR = Path(__file__).resolve().parents[1]
LOADER_DIR = PROJECT_DIR.parents[1]
PKG_DIR = PROJECT_DIR / "package" / "naval_ai_overhaul"

if str(LOADER_DIR) not in sys.path:
    sys.path.insert(0, str(LOADER_DIR))

import scriptmod  # noqa: E402

REAL_GAME_ROOT = Path(os.environ.get("WOP_NAVAL_GAME_ROOT", scriptmod.DEFAULT_GAME_ROOT))


NAVAL_TIER_BOAT = 1
NAVAL_TIER_DESTROYER = 2
NAVAL_TIER_CRUISER_AA = 3
NAVAL_TIER_CRUISER = 4
NAVAL_TIER_BATTLESHIP = 5

NAVAL_DC_NONE = -1
NAVAL_DC_REPAIR = 0
NAVAL_DC_EXTINGUISH = 1
NAVAL_DC_UNWATERING = 2
NAVAL_DC_DEFAULT_ORDER = 7

NAVAL_STUCK_NONE = 0
NAVAL_STUCK_TERRAIN = 1
NAVAL_STUCK_DEEP_STALL = 2

EXPECTED_BASE_HASHES = {
    "game": "1efc0f2d39964ded0dc31305ee17420dddbb6ee35978137aa56a32a941cde38e",
    "gui": "9167c9b2fd23d951c41051b8e259cbd1e94427341e2c59719ee4b23eafafb697",
    "base_aces": "991386fac0456acffce038b0e6132d80c6f64adf5f4ee0fb432ef4592fb870c9",
}


def sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().lower()


def classify_tier_py(unit_name: str, group: str, unit_class: str) -> int:
    if group == "boats":
        return NAVAL_TIER_BOAT
    if unit_class == "exp_destroyer":
        return NAVAL_TIER_DESTROYER
    lower = unit_name.lower()
    if "_battleship_" in lower or "_battlecruiser_" in lower:
        return NAVAL_TIER_BATTLESHIP
    if any(
        token in lower
        for token in ("atlanta", "dido", "scilla", "charybdis", "oakland", "juneau", "akizuki")
    ):
        return NAVAL_TIER_CRUISER_AA
    return NAVAL_TIER_CRUISER


def cruise_speed_kmh_py(tier: int) -> float:
    return {
        NAVAL_TIER_BOAT: 68.0,
        NAVAL_TIER_DESTROYER: 60.0,
        NAVAL_TIER_CRUISER_AA: 52.0,
        NAVAL_TIER_CRUISER: 52.0,
        NAVAL_TIER_BATTLESHIP: 42.0,
    }.get(tier, 52.0)


def parse_actor_slot_py(actor: object, fallback: int = 0) -> int:
    if not isinstance(actor, str) or not actor:
        return fallback
    raw = actor[6:] if actor.startswith("enemy_") else (actor[5:] if actor.startswith("ally_") else actor)
    digits = []
    for ch in raw:
        if "0" <= ch <= "9":
            digits.append(ch)
        else:
            break
    return int("".join(digits)) if digits else fallback


def encode_dc_order_py(order_list: object) -> int:
    mapping = {"repair": 0, "extinguish": 1, "unwatering": 2}
    if not isinstance(order_list, list) or len(order_list) != 3:
        return NAVAL_DC_DEFAULT_ORDER
    vals = [mapping.get(x, -1) for x in order_list]
    if any(v < 0 for v in vals) or len(set(vals)) != 3:
        return NAVAL_DC_DEFAULT_ORDER
    return ((vals[0] & 3) | ((vals[1] & 3) << 2) | ((vals[2] & 3) << 4)) + 1


def unpack_dc_slot_py(order_code: int, slot: int) -> int:
    effective = order_code - 1 if order_code > 0 else (NAVAL_DC_DEFAULT_ORDER - 1)
    p0 = effective & 3
    p1 = (effective >> 2) & 3
    p2 = (effective >> 4) & 3
    valid = p0 <= 2 and p1 <= 2 and p2 <= 2 and len({p0, p1, p2}) == 3
    if not valid:
        return (NAVAL_DC_UNWATERING, NAVAL_DC_EXTINGUISH, NAVAL_DC_REPAIR)[slot]
    return (p0, p1, p2)[slot]


def naval_dc_arbitrate_py(
    *,
    need_unwatering: bool = False,
    need_extinguish: bool = False,
    need_repair: bool = False,
    unwatering_active: bool = False,
    extinguish_active: bool = False,
    repair_active: bool = False,
    avoid_triple_penalty_overlap: bool = True,
    order_code: int = 0,
) -> dict[str, int | bool]:
    res: dict[str, int | bool] = {
        "chosenProcess": NAVAL_DC_NONE,
        "startUnwatering": False,
        "stopUnwatering": False,
        "startExtinguish": False,
        "stopExtinguish": False,
        "startRepair": False,
        "stopRepair": False,
    }
    needs = {
        NAVAL_DC_UNWATERING: need_unwatering,
        NAVAL_DC_EXTINGUISH: need_extinguish,
        NAVAL_DC_REPAIR: need_repair,
    }
    if not any(needs.values()):
        return res

    if not avoid_triple_penalty_overlap:
        res["startUnwatering"] = need_unwatering and not unwatering_active
        res["startExtinguish"] = need_extinguish and not extinguish_active
        res["startRepair"] = need_repair and not repair_active
        for slot in range(3):
            proc = unpack_dc_slot_py(order_code, slot)
            if needs[proc]:
                res["chosenProcess"] = proc
                break
        return res

    winner = NAVAL_DC_NONE
    for slot in range(3):
        proc = unpack_dc_slot_py(order_code, slot)
        if needs[proc]:
            winner = proc
            break
    res["chosenProcess"] = winner
    if winner == NAVAL_DC_UNWATERING:
        res["startUnwatering"] = not unwatering_active
        res["stopExtinguish"] = extinguish_active
        res["stopRepair"] = repair_active
    elif winner == NAVAL_DC_EXTINGUISH:
        res["startExtinguish"] = not extinguish_active
        res["stopUnwatering"] = unwatering_active
        res["stopRepair"] = repair_active
    elif winner == NAVAL_DC_REPAIR:
        res["startRepair"] = not repair_active
        res["stopUnwatering"] = unwatering_active
        res["stopExtinguish"] = extinguish_active
    return res


def naval_select_objective_index_py(
    *,
    tier: int,
    slot: int,
    team: int,
    ship_pos: tuple[float, float, float],
    cap_positions: list[tuple[float, float, float]],
    owners: list[int],
    assigned: list[int],
    boats_nearest: bool = True,
    destroyers_support: bool = True,
    capitals_flank: bool = True,
) -> int:
    if not cap_positions:
        return -1
    count = max(1, min(3, len(cap_positions)))
    safe_slot = max(0, slot)
    has_uncaptured = any(owners[i] != team for i in range(count))
    crowd_penalty = 600.0
    if tier <= NAVAL_TIER_BOAT and boats_nearest:
        crowd_penalty = 950.0
    elif tier == NAVAL_TIER_DESTROYER and destroyers_support:
        crowd_penalty = 1400.0
    elif tier >= NAVAL_TIER_CRUISER_AA and capitals_flank:
        crowd_penalty = 1800.0

    best_idx = 0
    best_score = float("inf")
    for i in range(count):
        if has_uncaptured and owners[i] == team:
            continue
        dx = cap_positions[i][0] - ship_pos[0]
        dz = cap_positions[i][2] - ship_pos[2]
        dist = math.sqrt(dx * dx + dz * dz)
        score = dist + float(assigned[i]) * crowd_penalty
        if tier == NAVAL_TIER_DESTROYER and destroyers_support and i == (safe_slot % count):
            score -= 250.0
        elif tier >= NAVAL_TIER_CRUISER_AA and capitals_flank and i == ((safe_slot + 1) % count):
            score -= 200.0
        if score < best_score:
            best_score = score
            best_idx = i
    return best_idx


def naval_stuck_evaluate_py(
    cur_pos: tuple[float, float, float],
    progress_origin: tuple[float, float, float],
    progress_time: float,
    dt: float,
    window_sec: float,
    min_move_meters: float,
) -> tuple[bool, bool, float]:
    window = max(5.0, window_sec)
    next_t = progress_time + max(0.0, dt)
    if next_t < window:
        return False, False, next_t
    dx = cur_pos[0] - progress_origin[0]
    dz = cur_pos[2] - progress_origin[2]
    min_move = max(1.0, min_move_meters)
    triggered = (dx * dx + dz * dz) < (min_move * min_move)
    return triggered, True, 0.0


def naval_choose_evade_direction_py(
    fwd: tuple[float, float, float],
    depth_center: float,
    depth_left: float,
    depth_right: float,
    min_safe_depth: float,
    preferred_side: float,
) -> tuple[bool, tuple[float, float, float]]:
    bx, bz = fwd[0], fwd[2]
    len_sq = bx * bx + bz * bz
    if len_sq < 0.0001:
        bx, bz = 1.0, 0.0
    else:
        inv = 1.0 / math.sqrt(len_sq)
        bx *= inv
        bz *= inv
    if depth_center >= min_safe_depth:
        return False, (bx, 0.0, bz)
    side_sign = 1.0 if preferred_side >= 0.0 else -1.0
    angle = 0.785398 * side_sign
    if depth_left < min_safe_depth and depth_right < min_safe_depth:
        deeper_sign = (
            1.0 if depth_left > depth_right + 0.5 else (-1.0 if depth_right > depth_left + 0.5 else side_sign)
        )
        angle = 2.356194 * deeper_sign
    elif depth_left > depth_right + 0.5:
        angle = 0.785398
    elif depth_right > depth_left + 0.5:
        angle = -0.785398
    c = math.cos(angle)
    s = math.sin(angle)
    return True, (bx * c - bz * s, 0.0, bz * c + bx * s)


def naval_arrival_radius_py(tier: int, capital_radius: float = 450.0, small_radius: float = 220.0) -> float:
    return max(150.0, capital_radius) if tier >= NAVAL_TIER_CRUISER_AA else max(80.0, small_radius)


def naval_evaluate_stall_py(
    *,
    cur_pos: tuple[float, float, float],
    progress_origin: tuple[float, float, float],
    progress_time: float,
    dt: float,
    terrain_window_sec: float = 20.0,
    deep_window_sec: float = 60.0,
    min_move_meters: float = 25.0,
    min_surrounding_depth: float = 50.0,
    deep_threshold: float = 20.0,
    has_active_goal: bool = True,
    dist_to_goal: float = -1.0,
    arrival_radius: float = 450.0,
    speed_mps: float = 0.0,
    terrain_blocked: bool = False,
    is_repairing: bool = False,
    in_deep_combat: bool = False,
    consecutive_stucks: int = 0,
) -> dict[str, int | float | bool]:
    near_shallow = min_surrounding_depth < max(6.0, deep_threshold)
    near_terrain = near_shallow or terrain_blocked
    if not near_terrain and not has_active_goal:
        return {"kind": NAVAL_STUCK_NONE, "resetOrigin": True, "nextTime": 0.0, "cooldownSec": 15.0}
    if not near_terrain and dist_to_goal >= 0.0 and dist_to_goal <= arrival_radius:
        return {"kind": NAVAL_STUCK_NONE, "resetOrigin": True, "nextTime": 0.0, "cooldownSec": 15.0}
    if not near_terrain and in_deep_combat:
        return {"kind": NAVAL_STUCK_NONE, "resetOrigin": True, "nextTime": 0.0, "cooldownSec": 15.0}
    if not near_terrain and is_repairing:
        return {"kind": NAVAL_STUCK_NONE, "resetOrigin": False, "nextTime": progress_time, "cooldownSec": 15.0}
    window = max(8.0, terrain_window_sec) if near_terrain else max(45.0, deep_window_sec)
    step_dt = max(0.0, dt) * 0.25 if (not near_terrain and speed_mps >= 0.8) else max(0.0, dt)
    next_t = progress_time + step_dt
    if next_t < window:
        return {"kind": NAVAL_STUCK_NONE, "resetOrigin": False, "nextTime": next_t, "cooldownSec": 15.0}
    dx = cur_pos[0] - progress_origin[0]
    dz = cur_pos[2] - progress_origin[2]
    min_move = max(1.0, min_move_meters)
    if (dx * dx + dz * dz) >= (min_move * min_move):
        return {"kind": NAVAL_STUCK_NONE, "resetOrigin": True, "nextTime": 0.0, "cooldownSec": 15.0}
    if not near_terrain and speed_mps >= 0.8:
        return {"kind": NAVAL_STUCK_NONE, "resetOrigin": True, "nextTime": 0.0, "cooldownSec": 15.0}
    streak = float(max(0, consecutive_stucks))
    if near_terrain:
        return {
            "kind": NAVAL_STUCK_TERRAIN,
            "resetOrigin": True,
            "nextTime": 0.0,
            "cooldownSec": max(15.0, min(60.0, 15.0 + streak * 13.0)),
            "evadeDist": 180.0,
        }
    return {
        "kind": NAVAL_STUCK_DEEP_STALL,
        "resetOrigin": True,
        "nextTime": 0.0,
        "cooldownSec": max(45.0, min(75.0, 45.0 + streak * 15.0)),
        "evadeDist": 220.0,
    }


def naval_choose_unstuck_direction_py(
    fwd: tuple[float, float, float],
    depth_l60: float,
    depth_r60: float,
    depth_l120: float,
    depth_r120: float,
    depth_back: float,
    preferred_side: float,
    is_deep_stall: bool,
) -> tuple[float, float, float]:
    bx, bz = fwd[0], fwd[2]
    len_sq = bx * bx + bz * bz
    if len_sq < 0.0001:
        bx, bz = 1.0, 0.0
    else:
        inv = 1.0 / math.sqrt(len_sq)
        bx *= inv
        bz *= inv
    side_sign = 1.0 if preferred_side >= 0.0 else -1.0
    angle = 1.047198 * side_sign
    if is_deep_stall:
        if depth_l60 > depth_r60 + 1.0:
            angle = 1.047198
        elif depth_r60 > depth_l60 + 1.0:
            angle = -1.047198
    else:
        best_angle = 2.094395 * side_sign
        best_score = depth_l120 if side_sign >= 0.0 else depth_r120
        for cand_score, cand_angle in (
            (depth_l120 + 0.5, 2.094395),
            (depth_r120 + 0.5, -2.094395),
            (depth_l60 - 0.5, 1.047198),
            (depth_r60 - 0.5, -1.047198),
            (depth_back - 0.25, 3.141593),
        ):
            if cand_score > best_score:
                best_score = cand_score
                best_angle = cand_angle
        angle = best_angle
    c = math.cos(angle)
    s = math.sin(angle)
    return (bx * c - bz * s, 0.0, bz * c + bx * s)


def compute_bucket_quotas_py(n_bots: int, active_buckets: list[str], ratios: dict[str, float]) -> list[str]:
    if n_bots <= 0 or not active_buckets:
        return []
    weights = [max(0.0, float(ratios.get(b, 0.25))) for b in active_buckets]
    total = sum(weights)
    if total <= 0.001:
        return [active_buckets[i % len(active_buckets)] for i in range(n_bots)]
    counts = []
    remainders = []
    for idx, w in enumerate(weights):
        exact = n_bots * (w / total)
        floored = int(exact)
        counts.append(floored)
        remainders.append((exact - floored, -idx, idx))
    remainders.sort(reverse=True)
    left = n_bots - sum(counts)
    for _, _, idx in remainders:
        if left <= 0:
            break
        counts[idx] += 1
        left -= 1
    out = []
    for idx, b in enumerate(active_buckets):
        out.extend([b] * counts[idx])
    return out


class TestNavalPolicyUnit(unittest.TestCase):
    def test_target_policy_and_dispatch_in_das_vm(self) -> None:
        compiler = os.environ.get("DASLANG") or shutil.which("daslang")
        if not compiler:
            self.skipTest("set DASLANG to the daScript SDK executable")
        policy = (PKG_DIR / "files/game/mod_naval_ai_policy_common.das").read_text("utf-8")
        runtime = (PKG_DIR / "files/game/mod_naval_ai.das").read_text("utf-8")
        # Standalone SDK supplies math directly. Preserve the function bodies and
        # adapt only the game ECS query bindings and entity identifier type.
        policy = policy[policy.index("let NAVAL_TIER_BOAT"):]
        combat = runtime[runtime.index("def wtoffline_naval_combat_es"):runtime.index("def private wtoffline_naval_send_move")]
        target = runtime[runtime.index("def wtoffline_naval_target_es"):runtime.index("def private wtoffline_naval_issue_evade")]
        systems = (combat + target).replace(" : EntityId", " : uint").replace("query() <| $ [es]", "candidates() <| $")
        systems = systems.replace("query(evt.offender.eid) <| $ [es]", "offender(evt.offender.eid) <| $")
        systems = re.sub(r"\b\w+ aka (\w+)", r"\1", systems).replace("!!evt.offender.eid", "evt.offender.eid != 0u")
        fixture = (PROJECT_DIR / "tests/naval_target_vm.das").read_text("utf-8")
        with tempfile.TemporaryDirectory() as td:
            script = Path(td) / "naval_target_vm.das"
            script.write_text(fixture.replace("// @policy", policy).replace("// @systems", systems), encoding="utf-8")
            result = subprocess.run([compiler, "-v1syntax", str(script)], cwd=td,
                                    capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("NAVAL_TARGET_VM_OK", result.stdout)

    def test_package_layout_and_api_boundaries(self) -> None:
        manifest = json.loads((PKG_DIR / "script_mod.json").read_text("utf-8"))
        defaults = json.loads((PKG_DIR / "config" / "defaults.json").read_text("utf-8"))
        common_das = (PKG_DIR / "files" / "game" / "mod_naval_ai_policy_common.das").read_text("utf-8")
        ai_das = (PKG_DIR / "files" / "game" / "mod_naval_ai.das").read_text("utf-8")
        ai_nut = (PKG_DIR / "files" / "gui" / "mod_naval_ai.nut").read_text("utf-8")
        bot_blk = (PKG_DIR / "files" / "aces" / "offline_ship_bot.blk").read_text("utf-8")

        self.assertEqual(manifest["id"], "naval_ai_overhaul")
        self.assertEqual(manifest["version"], "0.5.0-rc2")
        self.assertEqual(manifest["clientVersion"], ">=2.61.0.0 <3.0.0")
        self.assertEqual(len(manifest["textPatches"]), 21)
        self.assertFalse((PKG_DIR / "files" / "game" / "README.md").exists())
        self.assertFalse((PKG_DIR / "files" / "gui" / "README.md").exists())

        for idx, tp in enumerate(manifest["textPatches"]):
            self.assertIn(tp["mode"], ("insert_after", "insert_before", "replace_exact", "append"), f"patch {idx}")
            self.assertNotIn("anchor", tp, f"patch {idx} should use anchors list")
            self.assertIsInstance(tp.get("anchors"), list, f"patch {idx}")
            self.assertGreaterEqual(len(tp["anchors"]), 1 if tp["target"] == "scripts/offline/combat.nut" else 2, f"patch {idx}")
            self.assertIsInstance(tp.get("skipIfPresent"), str, f"patch {idx}")
            self.assertTrue(tp["skipIfPresent"], f"patch {idx}")
            if tp["target"] == "scripts/offline/profile.nut":
                # Avoid top-level circular require(): profile.nut patches must run only lazily inside functions
                self.assertTrue(tp["content"].startswith("  "), f"profile.nut patch {idx} must be indented")

        self.assertIn("require daslib/type_traits", ai_das)
        self.assertIn("wtoffline_naval_is_ship_unit(unit : Unit const?)", ai_das)
        self.assertIn("wtoffline_naval_is_human_unit(unit : Unit const?)", ai_das)
        self.assertIn("wtoffline_naval_is_delayed_unit(unit : Unit const?)", ai_das)
        self.assertIn("wtoffline_naval_horiz_speed(unit : Unit const?)", ai_das)
        self.assertIn("wtoffline_naval_unit_uid(unit : Unit const?", ai_das)
        self.assertIn("wtoffline_naval_ship_incapacitated(ship : WarShipModel const?)", ai_das)
        self.assertNotIn("wtoffline_naval_is_delayed_unit(unit : Unit?)", ai_das)
        self.assertIn("static_if typeinfo has_field<vel>(*unit)", ai_das)
        self.assertIn("static_if typeinfo has_field<isVeryFewCrew>(*ship)", ai_das)
        self.assertIn("safe_has_property<isVeryFewCrew>(*ship)", ai_das)
        self.assertIn("static_if typeinfo has_field<isCoverDestroyed>(*ship)", ai_das)
        self.assertIn("static_if typeinfo has_field<isShip>(*unit)", ai_das)
        self.assertIn("static_if typeinfo has_field<usefulTotalTime>(*app)", ai_das)
        self.assertIn("naval_evaluate_stall", ai_das)
        self.assertIn("naval_choose_unstuck_direction", ai_das)
        self.assertIn("naval_gunnery_hold_range", ai_das)
        self.assertIn("wtoffline_naval_combat_es", ai_das)
        self.assertIn("wtoffline_naval_terrain_blocked", ai_das)
        self.assertIn("wtoffline_naval_has_direct_gunnery_target", ai_das)
        self.assertIn("EventUnitDamage", ai_das)
        self.assertIn("wtoffline_naval_ai__repairing", ai_das)
        self.assertIn("wtoffline_naval_ai__shallowCount", ai_das)
        self.assertIn("wtoffline_naval_ai__lastCombatAt", ai_das)

        # Ensure firing properties and attack target squad are wired cleanly in both daScript & Squirrel
        for fire_sym in (
            '"attack_type", "fire_at_will"',
            '"useAuxWeapon", true',
            "set_unit_attack_type",
            "unitAttackTarget",
            "bot_air_targets_enemy",
            "bot_air_targets_ally",
        ):
            self.assertIn(fire_sym, ai_das)

        self.assertIn("profile?.getUnitGroup?", ai_nut)
        self.assertIn("active?.botPlan?.teams ?? []", ai_nut)
        self.assertIn("applyRespawnRequest", ai_nut)
        self.assertIn("request.props.uniqueName", ai_nut)
        self.assertIn('attack_type = "fire_at_will"', ai_nut)
        self.assertIn('addNewBlock("unitAttackTarget")', ai_nut)
        self.assertIn("diag?.inGameChatReport", ai_nut)
        self.assertIn("syncActiveBattle", ai_nut)
        self.assertIn("bucketForNavalCatalogUnit", ai_nut)
        self.assertIn("computeBucketQuotas", ai_nut)
        self.assertIn("applyNavalAmmo", ai_nut)
        self.assertIn("chooseNavalAmmo", ai_nut)
        self.assertIn("classifyBulletTypes", ai_nut)
        self.assertIn("scoreNavalShellCandidate", ai_nut)

        # Static Squirrel syntax hygiene guard (prevent Python/daScript slips like 'elif')
        clean_nut = re.sub(r"//.*", "", ai_nut)
        clean_nut = re.sub(r'\$?"(?:\\.|[^"\\])*"', '""', clean_nut)
        self.assertIsNone(re.search(r"\belif\b", ai_nut), "Squirrel requires 'else if', not 'elif'")
        self.assertIsNone(re.search(r"\b(?:True|False|None|def|pass|lambda)\b", clean_nut))
        for left_ch, right_ch in (("(", ")"), ("{", "}"), ("[", "]")):
            self.assertEqual(clean_nut.count(left_ch), clean_nut.count(right_ch), f"{left_ch}{right_ch} mismatch")

        self.assertEqual(defaults["behTreeName"], "offlineShipBot")
        self.assertEqual(defaults["damageControlPolicy"]["priorityOrder"], ["unwatering", "extinguish", "repair"])
        self.assertTrue(defaults["ammoPolicy"]["enabled"])
        self.assertEqual(defaults["ammoPolicy"]["battleshipPrimary"], "ap_first")
        self.assertEqual(defaults["ammoPolicy"]["cruiserPrimary"], "ap_or_sap")
        self.assertEqual(defaults["ammoPolicy"]["aaCruiserPrimary"], "sap_or_he_vt")
        self.assertEqual(defaults["ammoPolicy"]["destroyerPrimary"], "sap_or_he")
        self.assertEqual(defaults["ammoPolicy"]["boatPrimary"], "he_or_aphe")
        self.assertEqual(defaults["navigationSafety"]["stuckWindowSec"], 20.0)
        self.assertEqual(defaults["navigationSafety"]["deepWaterStuckWindowSec"], 60.0)
        self.assertEqual(defaults["navigationSafety"]["combatHoldSec"], 35.0)
        self.assertEqual(defaults["navigationSafety"]["deepWaterThresholdMeters"], 20.0)
        self.assertEqual(defaults["navigationSafety"]["capitalArrivalRadiusMeters"], 450.0)
        self.assertEqual(defaults["navigationSafety"]["smallArrivalRadiusMeters"], 220.0)
        self.assertEqual(defaults["navigationSafety"]["shallowProbeLookAheadMeters"], 250.0)
        self.assertTrue(defaults["mixedRoster"]["enabled"])
        self.assertTrue(defaults["mixedRoster"]["applyToRespawns"])
        self.assertTrue(defaults["mixedRoster"]["ignoreBattleRatingLimit"])
        self.assertFalse(defaults["mixedRoster"]["matchBattleRatingBand"])
        self.assertFalse(defaults["mixedRoster"]["respectBoatOnlySpawn"])
        self.assertAlmostEqual(sum(defaults["mixedRoster"]["ratios"].values()), 1.0, places=3)
        self.assertFalse(defaults["diagnostics"]["inGameChatReport"])
        self.assertEqual(defaults["diagnostics"]["minReportIntervalSec"], 6.0)
        self.assertTrue(defaults["diagnostics"]["reportRoster"])

        # Ensure WarShipModel API honesty: no invented fire-control or wt_init patching
        self.assertNotIn("add_unit_for_target", ai_das)
        self.assertNotIn("wt_init.das", json.dumps(manifest))
        for required_call in (
            "unitLoadBehTree",
            "unitMoveTo",
            "unitSetProperties",
            "set_destination_way_point",
            "tracedown_normalized",
            "get_water_level",
            "EventShipRequestRepairBreaches",
            "EventExtinguishSystemActivateExtinguisher",
            "EventExtinguishSystemTurnOffExtinguisher",
            "EventRepairSystemRequestRepair",
            "ship__waterMassVelMult",
        ):
            self.assertIn(required_call, ai_das)

        self.assertIn("naval_dc_arbitrate", common_das)
        self.assertIn("parseActorSlot", ai_nut)
        self.assertIn('name:t="offlineShipBot"', bot_blk)
        self.assertNotIn("findShipLeader", bot_blk)
        self.assertNotIn("followShipLeader", bot_blk)

    def test_naval_ammo_policy_selection_against_real_261_ships(self) -> None:
        # Mirror Squirrel classifyBulletTypes + scoreNavalShellCandidate directly against
        # real 2.61.0.11 naval weapon BLKs inside baseline/2.61.0.11/base-aces.vromfs.bin.
        bdir = scriptmod._baseline_dir(REAL_GAME_ROOT, "2.61.0.11")
        aces_arc = (bdir / "base-aces.vromfs.bin") if (bdir / "base-aces.vromfs.bin").is_file() else (REAL_GAME_ROOT / "data/client-base/2.61.0.11/aces.vromfs.bin")
        if not aces_arc.is_file():
            self.skipTest(f"missing base-aces archive: {aces_arc}")

        bin_file_cls, _, vrom_cls = scriptmod._load_codecs(REAL_GAME_ROOT)
        import blk.binary as bb
        import blk.text as bt
        import zstandard as zstd

        dctx_plain = zstd.ZstdDecompressor()
        with bin_file_cls(aces_arc) as packed:
            with vrom_cls(packed) as arc:
                nm_buf = io.BytesIO()
                arc.unpack_into(PurePosixPath("nm"), nm_buf)
                nm_file = bb.compose_names(io.BytesIO(nm_buf.getvalue()), dctx_plain)
                names = nm_file.names if hasattr(nm_file, "names") else nm_file
                dict_m = next((m for m in arc.meta.names_data if m.as_posix().endswith(".dict")), None)
                dctx = dctx_plain
                if dict_m is not None:
                    db = io.BytesIO()
                    arc.unpack_into(dict_m, db)
                    dctx = zstd.ZstdDecompressor(dict_data=zstd.ZstdCompressionDict(db.getvalue()))

                def load_blk_txt(rel: str) -> str:
                    buf = io.BytesIO()
                    arc.unpack_into(PurePosixPath(rel), buf)
                    raw = buf.getvalue()
                    sec = (
                        bb.compose_slim_zst_dict(names, io.BytesIO(raw), dctx)
                        if raw[0] == 5
                        else bb.compose_slim_zst(names, io.BytesIO(raw), dctx_plain)
                    )
                    out = io.StringIO()
                    bt.serialize(sec, out)
                    return out.getvalue()

                def classify_py(types: list[str]) -> tuple[str, float, float, bool]:
                    if not types:
                        return "skip", 0.0, 0.0, True
                    ap_c = sap_c = vt_c = he_c = n = 0
                    for raw_t in types:
                        t = raw_t.lower().split("@")[0]
                        if any(k in t for k in ("smoke", "torpedo", "depth_charge", "mine", "rocket", "flare", "chaff")) or t.startswith("atgm") or t in ("sam_tank", "aam"):
                            return "skip", 0.0, 0.0, True
                        n += 1
                        if "radio_fuse" in t or "dist_fuse" in t or "_vt" in t:
                            vt_c += 1
                            he_c += 1
                        elif "sap" in t or t in ("common_tank", "special_common_tank"):
                            sap_c += 1
                        elif t.startswith("ap"):
                            ap_c += 1
                        elif t.startswith("he_") or t == "he_tank" or "shrapnel" in t:
                            he_c += 1
                    he_r = he_c / n
                    ap_r = ap_c / n
                    cat = "sap" if (sap_c > 0 and sap_c >= ap_c and sap_c >= he_c) else (
                        "ap" if (ap_c > 0 and ap_c >= he_c) else (
                            "he_aa" if vt_c > 0 else ("he" if he_c > 0 else "other")
                        )
                    )
                    return cat, he_r, ap_r, False

                def score_py(mode: str, cat: str, he_r: float, ap_r: float, pen: float, filler: float, is_belt: bool) -> float:
                    eff = "he_or_universal" if (is_belt and mode != "he_or_universal") else mode
                    tb_pen = min(pen, 1000.0) * 0.05
                    tb_fil = min(filler, 500.0) * 0.05
                    if eff == "he_or_universal":
                        return he_r * 300.0 + (40.0 if (he_r > 0.25 and ap_r > 0.20) else 0.0) + min(filler, 50.0) * 5.0 + tb_pen
                    if eff == "ap_first":
                        rank = {"ap": 5000.0, "sap": 4000.0, "he": 2000.0, "he_aa": 1000.0}.get(cat, 500.0)
                        return rank + tb_pen * 2.0 + tb_fil * 0.5
                    if eff == "ap_or_sap":
                        rank = {"ap": 5000.0, "sap": 4900.0, "he": 2000.0, "he_aa": 1000.0}.get(cat, 500.0)
                        return rank + tb_pen * 1.5 + tb_fil
                    if eff == "sap_or_he_vt":
                        rank = {"sap": 5000.0, "he_aa": 4000.0, "he": 3000.0, "ap": 2000.0}.get(cat, 500.0)
                        return rank + tb_fil * 2.0 + tb_pen * 0.5
                    if eff == "sap_or_he":
                        rank = {"sap": 5000.0, "he": 4000.0, "he_aa": 2000.0, "ap": 1000.0}.get(cat, 500.0)
                        return rank + tb_fil * 2.0 + tb_pen * 0.5
                    if eff == "he_or_aphe":
                        rank = 5000.0 if cat == "he" else 4000.0 if cat == "sap" else 3000.0 if (cat == "ap" and filler > 0.01) else 2000.0 if cat == "ap" else 1000.0 if cat == "he_aa" else 500.0
                        return rank + tb_fil * 2.0 + tb_pen * 0.5
                    return 0.0

                def pick_gun_shell(weapon_rel: str, mode: str, is_belt: bool = False) -> tuple[str, list[str]]:
                    wtxt = load_blk_txt(weapon_rel)
                    top_blocks = list(re.finditer(r'^"([^"]+)" \{', wtxt, re.M))
                    grouped: dict[str, tuple[list[str], float]] = {}
                    for idx_b, mb in enumerate(top_blocks):
                        bname = mb.group(1)
                        end_b = top_blocks[idx_b + 1].start() if idx_b + 1 < len(top_blocks) else len(wtxt)
                        body = wtxt[mb.start():end_b]
                        bts = re.findall(r'"bulletType":t = "([^"]+)"', body)
                        if not bts:
                            continue
                        exp_m = re.search(r'"explosiveMass":r = ([0-9.]+)', body)
                        filler = float(exp_m.group(1)) if exp_m else 0.0
                        key = "" if bname == "bullet" else bname
                        prev_bts, prev_filler = grouped.get(key, ([], 0.0))
                        prev_bts.extend(bts)
                        grouped[key] = (prev_bts, max(prev_filler, filler))
                    best_name = ""
                    best_types: list[str] = []
                    best_sc = -1e12
                    for bname, (bts, filler) in grouped.items():
                        cat, he_r, ap_r, skip = classify_py(bts)
                        if skip:
                            continue
                        pen = 400.0 if cat == "ap" else 150.0 if cat == "sap" else 20.0
                        sc = score_py(mode, cat, he_r, ap_r, pen, filler, is_belt)
                        if sc > best_sc:
                            best_sc = sc
                            best_name = bname
                            best_types = bts
                    return best_name, best_types

                defaults = json.loads((PKG_DIR / "config/defaults.json").read_text("utf-8"))["ammoPolicy"]
                # Verify Yamato 460mm & Iowa 406mm switch away from stock he_frag_tank to APCBC
                ym_name, ym_bts = pick_gun_shell("gamedata/weapons/navalmodels_weapons/460mm_45_type_94_naval_user_cannon.blk", defaults["battleshipPrimary"])
                self.assertEqual(ym_name, "460mm_jp_type91_navy_apc")
                self.assertEqual(ym_bts, ["apcbc_tank"])

                iw_name, iw_bts = pick_gun_shell("gamedata/weapons/navalmodels_weapons/406mm_50_mk7_naval_user_cannon.blk", defaults["battleshipPrimary"])
                self.assertEqual(iw_name, "406mm_us_mk8_mod6_navy_apcbc")
                self.assertEqual(iw_bts, ["apcbc_tank"])

                # Verify Atlanta 127mm AA-cruiser prefers SAP over pure HE / VT
                at_name, at_bts = pick_gun_shell("gamedata/weapons/navalmodels_weapons/127mm_38_mk12_turret_mk28_twin_naval_user_cannon.blk", defaults["aaCruiserPrimary"])
                self.assertIn(at_bts[0], ("common_tank", "special_common_tank"))

                # Verify Shimakaze 127mm destroyer prefers contact HE over dist-fuse AA shell
                sh_name, sh_bts = pick_gun_shell("gamedata/weapons/navalmodels_weapons/127mm_5_50_type_3_naval_user_cannon.blk", defaults["destroyerPrimary"])
                self.assertEqual(sh_bts, ["he_frag_tank"])

                # Verify Pr.1124 boat 76mm selects HE over solid/aphe, and 25mm AA belt rejects pure AP belt
                bt_name, bt_bts = pick_gun_shell("gamedata/weapons/navalmodels_weapons/76mm_40_f34_naval_user_cannon.blk", defaults["boatPrimary"])
                self.assertEqual(bt_bts, ["he_frag_tank"])
                aa_name, aa_bts = pick_gun_shell("gamedata/weapons/navalmodels_weapons/25mm_60_type96_naval_user_cannon.blk", defaults["aaBeltMode"], is_belt=True)
                self.assertEqual(aa_name, "25mm_type96_naval_incendiary")
                self.assertTrue(all("he_" in t for t in aa_bts))

    def test_ship_tier_classification_against_real_catalog(self) -> None:
        catalog_path = REAL_GAME_ROOT / "data" / "unit-catalog.json"
        self.assertTrue(catalog_path.is_file(), f"missing catalog: {catalog_path}")
        catalog = json.loads(catalog_path.read_text("utf-8"))
        units = catalog["units"]

        naval_count = 0
        for name, info in units.items():
            grp = info.get("shopGroup", "")
            ucls = info.get("class", "")
            if grp in ("boats", "ships"):
                naval_count += 1
                tier = classify_tier_py(name, grp, ucls)
                self.assertIn(tier, (1, 2, 3, 4, 5))
                self.assertGreater(cruise_speed_kmh_py(tier), 35.0)
        self.assertGreater(naval_count, 100)

        self.assertEqual(classify_tier_py("ussr_1124_art", "boats", "exp_gun_boat"), NAVAL_TIER_BOAT)
        self.assertEqual(classify_tier_py("uk_destroyer_tribal", "ships", "exp_destroyer"), NAVAL_TIER_DESTROYER)
        self.assertEqual(
            classify_tier_py("us_cruiser_atlanta_class_atlanta", "ships", "exp_cruiser"),
            NAVAL_TIER_CRUISER_AA,
        )
        self.assertEqual(classify_tier_py("uk_cruiser_hawkins", "ships", "exp_cruiser"), NAVAL_TIER_CRUISER)
        self.assertEqual(classify_tier_py("ussr_battleship_poltava", "ships", "exp_cruiser"), NAVAL_TIER_BATTLESHIP)
        self.assertEqual(
            classify_tier_py("germ_battlecruiser_von_der_tann", "ships", "exp_cruiser"),
            NAVAL_TIER_BATTLESHIP,
        )

    def test_actor_slot_parsing_edge_cases(self) -> None:
        self.assertEqual(parse_actor_slot_py("ally_1"), 1)
        self.assertEqual(parse_actor_slot_py("enemy_12"), 12)
        self.assertEqual(parse_actor_slot_py("ally_4_0"), 4)
        self.assertEqual(parse_actor_slot_py("player", 0), 0)
        self.assertEqual(parse_actor_slot_py("unit7", 0), 0)
        self.assertEqual(parse_actor_slot_py("", 3), 3)

    def test_damage_control_priority_and_anti_overlap_arbitration(self) -> None:
        self.assertEqual(encode_dc_order_py(["unwatering", "extinguish", "repair"]), 7)
        self.assertEqual(encode_dc_order_py(["unwatering", "unwatering", "repair"]), 7)
        self.assertEqual(encode_dc_order_py(["bad"]), 7)

        # All 3 threats active simultaneously with avoidTriplePenaltyOverlap=True:
        # Must elect unwatering ONLY and explicitly stop active extinguish/repair.
        dec = naval_dc_arbitrate_py(
            need_unwatering=True,
            need_extinguish=True,
            need_repair=True,
            unwatering_active=False,
            extinguish_active=True,
            repair_active=True,
            avoid_triple_penalty_overlap=True,
            order_code=7,
        )
        self.assertEqual(dec["chosenProcess"], NAVAL_DC_UNWATERING)
        self.assertTrue(dec["startUnwatering"])
        self.assertTrue(dec["stopExtinguish"])
        self.assertTrue(dec["stopRepair"])

        # Custom order: extinguish -> repair -> unwatering
        custom_code = encode_dc_order_py(["extinguish", "repair", "unwatering"])
        dec2 = naval_dc_arbitrate_py(
            need_unwatering=True,
            need_extinguish=True,
            need_repair=True,
            unwatering_active=True,
            extinguish_active=False,
            repair_active=False,
            avoid_triple_penalty_overlap=True,
            order_code=custom_code,
        )
        self.assertEqual(dec2["chosenProcess"], NAVAL_DC_EXTINGUISH)
        self.assertTrue(dec2["startExtinguish"])
        self.assertTrue(dec2["stopUnwatering"])
        self.assertFalse(dec2["stopRepair"])

        # Triple penalty disabled: allow parallel start
        dec3 = naval_dc_arbitrate_py(
            need_unwatering=True,
            need_extinguish=True,
            need_repair=True,
            avoid_triple_penalty_overlap=False,
            order_code=0,
        )
        self.assertTrue(dec3["startUnwatering"])
        self.assertTrue(dec3["startExtinguish"])
        self.assertTrue(dec3["startRepair"])

        # Healthy ship emits zero actions
        idle = naval_dc_arbitrate_py()
        self.assertEqual(idle["chosenProcess"], NAVAL_DC_NONE)
        self.assertFalse(any(v for k, v in idle.items() if k != "chosenProcess"))

    def test_class_stratified_objective_selection(self) -> None:
        caps = [(-1500.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1500.0, 0.0, 0.0)]
        # Coastal boat near left cap takes cap 0 over crowded caps
        boat_idx = naval_select_objective_index_py(
            tier=NAVAL_TIER_BOAT,
            slot=1,
            team=1,
            ship_pos=(-1300.0, 0.0, -400.0),
            cap_positions=caps,
            owners=[0, 0, 0],
            assigned=[0, 0, 0],
        )
        self.assertEqual(boat_idx, 0)

        # Already-owned cap 0 is skipped while cap 1/2 remain uncaptured
        boat_idx2 = naval_select_objective_index_py(
            tier=NAVAL_TIER_BOAT,
            slot=1,
            team=1,
            ship_pos=(-1300.0, 0.0, -400.0),
            cap_positions=caps,
            owners=[1, 0, 0],
            assigned=[0, 0, 0],
        )
        self.assertEqual(boat_idx2, 1)

        # Destroyers & capitals spread when caps are already crowded, even with slot=-1
        dd_idx = naval_select_objective_index_py(
            tier=NAVAL_TIER_DESTROYER,
            slot=-1,
            team=1,
            ship_pos=(0.0, 0.0, -2500.0),
            cap_positions=caps,
            owners=[0, 0, 0],
            assigned=[3, 3, 0],
        )
        self.assertEqual(dd_idx, 2)

        # All caps owned: still picks a valid patrol target without returning -1
        patrol_idx = naval_select_objective_index_py(
            tier=NAVAL_TIER_BATTLESHIP,
            slot=4,
            team=1,
            ship_pos=(0.0, 0.0, -3000.0),
            cap_positions=caps,
            owners=[1, 1, 1],
            assigned=[1, 0, 1],
        )
        self.assertEqual(patrol_idx, 1)

    def test_stuck_window_and_shallow_evade_logic(self) -> None:
        # Accumulate 19s -> no trigger
        trig, reset, next_t = naval_stuck_evaluate_py((10.0, 0.0, 0.0), (0.0, 0.0, 0.0), 18.0, 1.0, 20.0, 25.0)
        self.assertFalse(trig)
        self.assertFalse(reset)
        self.assertEqual(next_t, 19.0)

        # Hit 20s with only 12m net displacement -> trigger unstuck + reset origin
        trig, reset, next_t = naval_stuck_evaluate_py((12.0, 0.0, 0.0), (0.0, 0.0, 0.0), 19.0, 1.0, 20.0, 25.0)
        self.assertTrue(trig)
        self.assertTrue(reset)
        self.assertEqual(next_t, 0.0)

        # Hit 20s with 40m net displacement -> no trigger, window resets
        trig, reset, next_t = naval_stuck_evaluate_py((40.0, 0.0, 0.0), (0.0, 0.0, 0.0), 19.0, 1.0, 20.0, 25.0)
        self.assertFalse(trig)
        self.assertTrue(reset)

        # Deep water ahead -> no evade
        need, d = naval_choose_evade_direction_py((0.0, 0.0, 1.0), 12.0, 8.0, 8.0, 5.0, 1.0)
        self.assertFalse(need)

        # Shallow ahead, deeper left -> turn ~45 deg left (rotate forward (0,0,1) -> (-0.707, 0, 0.707))
        need, d = naval_choose_evade_direction_py((0.0, 0.0, 1.0), 1.5, 10.0, 2.0, 5.0, 1.0)
        self.assertTrue(need)
        self.assertAlmostEqual(d[0], -math.sqrt(0.5), places=3)
        self.assertAlmostEqual(d[2], math.sqrt(0.5), places=3)

        # Cove ahead + both flanks shallow -> sharp 135 deg escape toward deeper side
        need, d = naval_choose_evade_direction_py((1.0, 0.0, 0.0), 1.0, 1.5, 3.8, 5.0, 1.0)
        self.assertTrue(need)
        self.assertLess(d[0], -0.5)  # Turned backward-right out of the cove

    def test_stall_distinguishes_shallow_vs_deep_arrival_and_repair(self) -> None:
        # 1. Battleship arrived within 450m of deep-water flank (depth 135m) -> reset, no unstuck!
        res = naval_evaluate_stall_py(
            cur_pos=(10.0, 0.0, 0.0),
            progress_origin=(0.0, 0.0, 0.0),
            progress_time=19.0,
            dt=1.0,
            min_surrounding_depth=135.0,
            dist_to_goal=280.0,
            arrival_radius=naval_arrival_radius_py(NAVAL_TIER_BATTLESHIP),
        )
        self.assertEqual(res["kind"], NAVAL_STUCK_NONE)
        self.assertTrue(res["resetOrigin"])

        # 2. Battleship actively repairing in deep water -> pause timer, no unstuck!
        res_rep = naval_evaluate_stall_py(
            cur_pos=(5.0, 0.0, 0.0),
            progress_origin=(0.0, 0.0, 0.0),
            progress_time=35.0,
            dt=1.0,
            min_surrounding_depth=150.0,
            dist_to_goal=1500.0,
            is_repairing=True,
        )
        self.assertEqual(res_rep["kind"], NAVAL_STUCK_NONE)
        self.assertFalse(res_rep["resetOrigin"])
        self.assertEqual(res_rep["nextTime"], 35.0)

        # 3. Shallow terrain obstruction -> triggers TERRAIN at 20s with progressive cooldown
        res_ter = naval_evaluate_stall_py(
            cur_pos=(8.0, 0.0, 0.0),
            progress_origin=(0.0, 0.0, 0.0),
            progress_time=19.0,
            dt=1.0,
            min_surrounding_depth=6.0,
            dist_to_goal=1500.0,
            consecutive_stucks=2,
        )
        self.assertEqual(res_ter["kind"], NAVAL_STUCK_TERRAIN)
        self.assertEqual(res_ter["cooldownSec"], 41.0)

        # 4. Deep-water far stall waits until 60s (does not trigger at 50s)
        res_wait = naval_evaluate_stall_py(
            cur_pos=(5.0, 0.0, 0.0),
            progress_origin=(0.0, 0.0, 0.0),
            progress_time=49.0,
            dt=1.0,
            min_surrounding_depth=120.0,
            dist_to_goal=2000.0,
        )
        self.assertEqual(res_wait["kind"], NAVAL_STUCK_NONE)
        res_deep = naval_evaluate_stall_py(
            cur_pos=(5.0, 0.0, 0.0),
            progress_origin=(0.0, 0.0, 0.0),
            progress_time=59.0,
            dt=1.0,
            min_surrounding_depth=120.0,
            dist_to_goal=2000.0,
            consecutive_stucks=1,
        )
        self.assertEqual(res_deep["kind"], NAVAL_STUCK_DEEP_STALL)
        self.assertEqual(res_deep["cooldownSec"], 60.0)

        # Gentler 60 deg turn in deep stall toward deeper L60 sector
        d_deep = naval_choose_unstuck_direction_py((1.0, 0.0, 0.0), 80.0, 40.0, 90.0, 90.0, 90.0, -1.0, True)
        self.assertGreater(d_deep[0], 0.4)
        self.assertGreater(d_deep[2], 0.8)

    def test_deep_water_gunnery_hold_vs_coastal_terrain_stuck_contrast(self) -> None:
        # Scenario A (Contrast Negative): Deep-water battleship holding broadside / stationary
        # in live gunnery duel (depth=185m, hasActiveGoal=True, distToGoal=1400m, speed=0).
        # Must trigger ZERO unstuck maneuvers over 120 seconds so main battery aim is uninterrupted.
        origin = (0.0, 0.0, 0.0)
        prog_t = 0.0
        triggers_a = 0
        for sec in range(120):
            dec = naval_evaluate_stall_py(
                cur_pos=(2.0 * math.sin(sec * 0.1), 0.0, 1.5 * math.cos(sec * 0.1)),
                progress_origin=origin,
                progress_time=prog_t,
                dt=1.0,
                min_surrounding_depth=185.0,
                has_active_goal=True,
                dist_to_goal=1400.0,
                arrival_radius=naval_arrival_radius_py(NAVAL_TIER_BATTLESHIP),
                speed_mps=0.0,
                terrain_blocked=False,
                is_repairing=False,
                in_deep_combat=True,
                consecutive_stucks=0,
            )
            if dec["resetOrigin"]:
                origin = (2.0 * math.sin(sec * 0.1), 0.0, 1.5 * math.cos(sec * 0.1))
            prog_t = float(dec["nextTime"])
            if dec["kind"] != NAVAL_STUCK_NONE:
                triggers_a += 1
        self.assertEqual(triggers_a, 0)

        # Scenario A2: Open water with no active navigation goal & no terrain block -> 0 triggers
        dec_no_goal = naval_evaluate_stall_py(
            cur_pos=(0.0, 0.0, 0.0),
            progress_origin=(0.0, 0.0, 0.0),
            progress_time=59.0,
            dt=1.0,
            min_surrounding_depth=140.0,
            has_active_goal=False,
            dist_to_goal=-1.0,
            terrain_blocked=False,
            in_deep_combat=False,
        )
        self.assertEqual(dec_no_goal["kind"], NAVAL_STUCK_NONE)

        # Scenario A3: Open water slow-steaming during gunnery (1.5 m/s >= 0.8 m/s) -> 0 triggers at 60s
        dec_slow = naval_evaluate_stall_py(
            cur_pos=(10.0, 0.0, 0.0),
            progress_origin=(0.0, 0.0, 0.0),
            progress_time=59.5,
            dt=1.0,
            min_surrounding_depth=140.0,
            has_active_goal=True,
            dist_to_goal=2000.0,
            speed_mps=1.5,
            terrain_blocked=False,
            in_deep_combat=False,
        )
        self.assertEqual(dec_slow["kind"], NAVAL_STUCK_NONE)

        # Scenario B1 (Contrast Positive - Coastal Shallows): Cruiser grounded near island (depth=7.5m)
        # while sailing to an active capture point (1600m away). Triggers TERRAIN unstuck at t=20s
        # with progressive cooldown backoff, then resets streak once moving >= 25m in open water.
        origin_b = (0.0, 0.0, 0.0)
        prog_b = 0.0
        consec_b = 0
        trigger_times: list[tuple[int, float]] = []
        cooldown_until = 0
        for sec in range(1, 55):
            dec = naval_evaluate_stall_py(
                cur_pos=(3.0, 0.0, 2.0),
                progress_origin=origin_b,
                progress_time=prog_b,
                dt=1.0,
                min_surrounding_depth=7.5,
                has_active_goal=True,
                dist_to_goal=1600.0,
                arrival_radius=naval_arrival_radius_py(NAVAL_TIER_CRUISER),
                speed_mps=0.2,
                terrain_blocked=False,
                in_deep_combat=True,  # Even under fire, shallow terrain obstruction MUST recover!
                consecutive_stucks=consec_b,
            )
            if dec["resetOrigin"]:
                origin_b = (3.0, 0.0, 2.0)
            prog_b = float(dec["nextTime"])
            if dec["kind"] == NAVAL_STUCK_TERRAIN and sec >= cooldown_until:
                trigger_times.append((sec, float(dec["cooldownSec"])))
                cooldown_until = sec + int(dec["cooldownSec"])
                consec_b += 1
        self.assertEqual(trigger_times, [(20, 15.0), (40, 28.0)])
        esc = naval_choose_unstuck_direction_py((0.0, 0.0, 1.0), 4.0, 6.0, 5.0, 38.0, 18.0, 1.0, False)
        self.assertGreater(esc[0], 0.7)  # Turns -120 deg toward deepest R120 water (38m)

        # Once freed and moving 47m cleanly in deep water (60s window) -> resets consecutive_stucks
        dec_freed = naval_evaluate_stall_py(
            cur_pos=(50.0, 0.0, 2.0),
            progress_origin=(3.0, 0.0, 2.0),
            progress_time=59.0,
            dt=1.0,
            min_surrounding_depth=45.0,
            has_active_goal=True,
            dist_to_goal=1500.0,
        )
        self.assertEqual(dec_freed["kind"], NAVAL_STUCK_NONE)
        self.assertTrue(dec_freed["resetOrigin"])

        # Scenario B2 (Contrast Positive - Steep Cliff): Vertical water depth 40m but forward ray blocked
        dec_cliff = naval_evaluate_stall_py(
            cur_pos=(2.0, 0.0, 0.0),
            progress_origin=(0.0, 0.0, 0.0),
            progress_time=19.0,
            dt=1.0,
            min_surrounding_depth=40.0,
            has_active_goal=True,
            dist_to_goal=1200.0,
            terrain_blocked=True,
            in_deep_combat=True,
        )
        self.assertEqual(dec_cliff["kind"], NAVAL_STUCK_TERRAIN)
        self.assertEqual(dec_cliff["cooldownSec"], 15.0)

    def test_mixed_roster_executes_in_quirrel(self) -> None:
        runner = os.environ.get("QUIRREL_WASM_RUNNER")
        node = shutil.which("node")
        if not runner or not node:
            self.skipTest("set QUIRREL_WASM_RUNNER to the Quirrel WASM runner's quirrel.js and install Node")
        result = subprocess.run(
            [node, str(PROJECT_DIR / "tests/naval_roster_vm.cjs"), runner, str(REAL_GAME_ROOT / "data")],
            capture_output=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("NAVAL_ROSTER_OK", result.stdout)
        self.assertIn("NAVAL_DIFFICULTY_OK", result.stdout)

    def test_player_spawn_boost_threshold_and_one_command_per_life(self) -> None:
        common = (PKG_DIR / "files/game/mod_naval_ai_policy_common.das").read_text("utf-8")
        source = (PKG_DIR / "files/game/mod_naval_ai.das").read_text("utf-8")
        start = source.index("def wtoffline_naval_player_spawn_es")
        end = source.index("def private wtoffline_naval_ship_incapacitated", start)
        system = source[start:end]
        expression = re.search(r"def naval_player_spawn_should_boost[^\n]+\n +return ([^\n]+)", common)
        self.assertIsNotNone(expression)
        self.assertEqual(expression[1], "speedMps >= 0.0 && speedMps < 1.5")
        threshold = float(expression[1].rsplit(" ", 1)[1])
        for speed, eligible in ((0, True), (1.49, True), (1.5, False), (2, False), (-1, False)):
            self.assertEqual(0 <= speed < threshold, eligible)

        self.assertIn("static_if typeinfo has_field<vel>", system)
        self.assertIn("wtoffline_naval_is_human_unit(unit)", system)
        self.assertIn("wtoffline_naval_is_delayed_unit(unit)", system)
        self.assertIn("controlled.eid != eid", system)
        self.assertIn("wtoffline_naval_player__spawnIndex < 0", system)
        first_ready = system.index("g_naval_spawn_life = life")
        gate = "if g_naval_spawn_battle == battle && life <= g_naval_spawn_life"
        self.assertLess(system.index(gate), first_ready)
        self.assertLess(system.index("g_naval_spawn_battle = battle"), first_ready)
        consumed = (0, -1)
        accepted = []
        for battle, life, eid, ready, controlled, speed in (
            (11, 0, 40, False, True, 0),   # placeholder
            (11, 0, 40, True, False, 0),   # stale entity
            (11, 0, 41, True, True, 0),    # confirmed native replacement
            (11, 0, 42, True, True, 0),    # same life now on another ECS entity
            (11, 1, 42, True, True, 2),    # new life has already started moving
            (11, 1, 43, True, True, 0),    # stopping does not rearm it
            (11, 2, 43, True, True, 0),    # next life may boost
            (12, 0, 43, True, True, 0),    # first life of next battle
        ):
            if ready and controlled and (battle != consumed[0] or life > consumed[1]):
                consumed = battle, life
                if 0 <= speed < threshold:
                    accepted.append((battle, life, eid))
        self.assertEqual(accepted, [(11, 0, 41), (11, 2, 43), (12, 0, 43)])
        self.assertLess(first_ready, system.index("if !naval_player_spawn_should_boost"))
        self.assertEqual(system.count('call_mission_action("unitSetProperties", properties)'), 1)
        self.assertNotIn('"aiEnabled"', system)
        self.assertNotIn("set_destination_way_point", system)
        self.assertIn("sampledMps={speedMps}", system)

    def test_backend_roster_and_option_boundaries_on_both_releases(self) -> None:
        # Fresh interpreters isolate baseline-specific Python modules. ProfileStore receives
        # a new temp profile for each run. No official Save directory is opened.
        probe = """
import copy, json, sys, tempfile
from pathlib import Path
game = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(game / "backend"))
import bots, service
active = {"id": "fleet-test", "modeRules": {"id": "offline_fleet_arcade", "group": "fleet"},
          "botPlan": {"teams": [{"army": 1, "players": [{"id": "registered", "lifeIndex": 0}]}]}}
old = copy.deepcopy(active)
bots.advance({"activeBattle": active}, {"battleId": "fleet-test", "botId": "client-only", "lifeIndex": 0}, {})
assert active == old
with tempfile.TemporaryDirectory(prefix="naval-profile-") as temp:
    catalog = json.loads((game / "data/unit-catalog.json").read_bytes())["units"]
    store = service.ProfileStore(Path(temp), catalog)
    try:
        revision = store.read()["revision"]
        try:
            store.apply({"action": "set_options", "operationId": "test-naval-options", "revision": revision,
                         "payload": {"navalAiDifficulty": {"enemy": {"preset": "expert"}}}})
        except ValueError as error:
            assert "Unsupported offline option" in str(error)
        else:
            raise AssertionError("set_options accepted an unregistered field")
        assert store.read()["revision"] == revision
    finally:
        store.db.close()
"""
        for game_name in ("WarThunderOffline", "WarThunderOffline_095+"):
            with self.subTest(game=game_name):
                game = scriptmod.DEFAULT_GAME_ROOT.parent / game_name
                result = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", probe, str(game)],
                                        capture_output=True, encoding="utf-8", timeout=45)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_all_naval_maps_stress(self) -> None:
        runner = os.environ.get("QUIRREL_WASM_RUNNER")
        if not runner or not shutil.which("node"):
            self.skipTest("requires Node and QUIRREL_WASM_RUNNER")
        result = subprocess.run(["node", str(PROJECT_DIR / "tests/naval_maps_vm.cjs"),
                                 runner, str(REAL_GAME_ROOT / "data")],
                                capture_output=True, encoding="utf-8", timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("MAPS_OK maps=152 teamPlans=1216 overCapacityRejected=304", result.stdout)

    def test_mixed_roster_eligibility_and_quotas_against_real_catalog(self) -> None:
        cat = json.loads((REAL_GAME_ROOT / "data/unit-catalog.json").read_text("utf-8"))["units"]
        hid_path = REAL_GAME_ROOT / "data/hidden-vehicle-pool.json"
        crate_set = set(json.loads(hid_path.read_text("utf-8")).get("crateExclusiveUnits", [])) if hid_path.is_file() else set()
        defaults = json.loads((PKG_DIR / "config/defaults.json").read_text("utf-8"))
        ratios = defaults["mixedRoster"]["ratios"]

        quotas16 = compute_bucket_quotas_py(16, ["boat", "destroyer", "cruiser", "battleship"], ratios)
        self.assertEqual(len(quotas16), 16)
        self.assertEqual(
            {b: quotas16.count(b) for b in ("boat", "destroyer", "cruiser", "battleship")},
            {"boat": 5, "destroyer": 2, "cruiser": 3, "battleship": 6},
        )

        quotas15 = compute_bucket_quotas_py(15, ["boat", "destroyer", "cruiser", "battleship"], ratios)
        self.assertEqual(len(quotas15), 15)

        by_country_bucket: dict[tuple[str, str], list[str]] = {}
        for name, info in cat.items():
            grp = info.get("shopGroup")
            if grp not in ("boats", "ships"):
                continue
            if not info.get("inShop") or info.get("masterUnit") or info.get("slaveUnits") or name in crate_set:
                continue
            cls = info.get("class", "")
            if cls == "exp_naval_ferry_barge":
                continue
            if grp == "boats":
                b = "boat"
            elif cls == "exp_destroyer":
                b = "destroyer"
            elif "_battleship_" in name.lower() or "_battlecruiser_" in name.lower():
                b = "battleship"
            else:
                b = "cruiser"
            by_country_bucket.setdefault((info["country"], b), []).append(name)

        self.assertEqual(len({c for c, _ in by_country_bucket}), 7)
        for country in ("country_usa", "country_germany", "country_ussr", "country_britain", "country_japan", "country_italy", "country_france"):
            for bucket in ("boat", "destroyer", "cruiser", "battleship"):
                self.assertGreater(len(by_country_bucket[(country, bucket)]), 5, f"{country}:{bucket}")


class TestRealArchiveOverlayE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp_dir = tempfile.TemporaryDirectory(prefix="naval-ai-real-e2e-")
        cls.base_copy_root = Path(cls._tmp_dir.name) / "game_snapshot"
        bdir = scriptmod._baseline_dir(REAL_GAME_ROOT, "2.61.0.11")
        baseline_map = {
            "client/game.vromfs.bin": (bdir / "game.vromfs.bin") if (bdir / "game.vromfs.bin").is_file() else (REAL_GAME_ROOT / "client/game.vromfs.bin"),
            "client/gui.vromfs.bin": (bdir / "gui.vromfs.bin") if (bdir / "gui.vromfs.bin").is_file() else (REAL_GAME_ROOT / "client/gui.vromfs.bin"),
            "data/client-base/2.61.0.11/aces.vromfs.bin": (bdir / "base-aces.vromfs.bin") if (bdir / "base-aces.vromfs.bin").is_file() else (REAL_GAME_ROOT / "data/client-base/2.61.0.11/aces.vromfs.bin"),
            "data/client-build.json": REAL_GAME_ROOT / "data/client-build.json",
            "tools/free_notice_policy.py": REAL_GAME_ROOT / "tools/free_notice_policy.py",
        }
        for rel, src in baseline_map.items():
            if not src.is_file():
                raise unittest.SkipTest(f"missing real archive baseline file: {src}")
            dst = cls.base_copy_root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

        # Model a complete client in the fixture, including the live archive verified by the manager.
        base = cls.base_copy_root / "data/client-base/2.61.0.11/aces.vromfs.bin"
        shutil.copyfile(base, cls.base_copy_root / "client/aces.vromfs.bin")
        cb_path = cls.base_copy_root / "data/client-build.json"
        cb = json.loads(cb_path.read_text("utf-8"))
        cb["gameSHA256"] = sha256_path(cls.base_copy_root / "client/game.vromfs.bin")
        cb["guiSHA256"] = sha256_path(cls.base_copy_root / "client/gui.vromfs.bin")
        cb["acesSHA256"] = cb["resourceBuild"]["baseAcesSHA256"] = sha256_path(base)
        cb_path.write_text(json.dumps(cb, indent=2), encoding="utf-8")

        cls.BinFile, cls.PlatformType, cls.VromfsFile = scriptmod._load_codecs(REAL_GAME_ROOT)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp_dir.cleanup()

    def _clone_game_root(self) -> Path:
        td = tempfile.TemporaryDirectory(prefix="naval-ai-root-")
        self.addCleanup(td.cleanup)
        root = Path(td.name) / "game"
        shutil.copytree(self.base_copy_root, root)
        return root

    def _pack_subset_from_real(
        self,
        src_arc: Path,
        dst_arc: Path,
        members: list[str],
        overrides: dict[str, bytes] | None = None,
    ) -> str:
        dst_arc.parent.mkdir(parents=True, exist_ok=True)
        trailer = src_arc.read_bytes()[-256:]
        with tempfile.TemporaryDirectory(prefix="naval-lean-arc-") as td:
            src_dir = Path(td)
            for member in members:
                out_path = src_dir / member
                out_path.parent.mkdir(parents=True, exist_ok=True)
                data = overrides[member] if overrides and member in overrides else self._unpack_member(src_arc, member)
                out_path.write_bytes(data)
            raw = io.BytesIO()
            self.VromfsFile.pack_into(src_dir, raw)
            size = raw.tell()
            raw.seek(0)
            with dst_arc.open("wb") as stream:
                self.BinFile.pack_into(raw, stream, self.PlatformType.PC, (2, 61, 0, 11), True, True, size)
                stream.write(trailer)
        return sha256_path(dst_arc)

    def _clone_lean_real_game_root(
        self,
        *,
        client_version_override: str | None = None,
        gui_overrides: dict[str, bytes] | None = None,
        aces_overrides: dict[str, bytes] | None = None,
    ) -> tuple[Path, dict[str, str]]:
        td = tempfile.TemporaryDirectory(prefix="naval-ai-lean-root-")
        self.addCleanup(td.cleanup)
        root = Path(td.name) / "game"
        root.mkdir(parents=True, exist_ok=True)
        (root / "tools").mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.base_copy_root / "tools/free_notice_policy.py", root / "tools/free_notice_policy.py")
        (root / "data").mkdir(parents=True, exist_ok=True)

        game_sha = self._pack_subset_from_real(
            self.base_copy_root / "client/game.vromfs.bin",
            root / "client/game.vromfs.bin",
            ["game/main.das", "game/wt_init.das", "game/es/unit_spawn_and_route.das"],
        )
        gui_sha = self._pack_subset_from_real(
            self.base_copy_root / "client/gui.vromfs.bin",
            root / "client/gui.vromfs.bin",
            [
                "gui/offline/free_notice.tpl",
                "scripts/offline/settings.nut",
                "scripts/offline/combat.nut",
                "scripts/offline/battle.nut",
                "gui/offline/settings.tpl",
                "scripts/offline/optionswindow.nut",
                "scripts/offline/profile.nut",
                "scripts/offline/missionbuilder.nut",
                "scripts/offline/aidirector.nut",
                "scripts/offline/worldbuilder.nut",
            ],
            overrides=gui_overrides,
        )
        aces_sha = self._pack_subset_from_real(
            self.base_copy_root / "data/client-base/2.61.0.11/aces.vromfs.bin",
            root / "data/client-base/2.61.0.11/aces.vromfs.bin",
            ["wtlibs/templates/units.blk", "gamedata/ai/ailist.blk"],
            overrides=aces_overrides,
        )
        cb = json.loads((self.base_copy_root / "data/client-build.json").read_text("utf-8"))
        if client_version_override:
            cb["clientVersion"] = client_version_override
        cb["gameSHA256"] = game_sha
        cb["guiSHA256"] = gui_sha
        shutil.copyfile(root / "data/client-base/2.61.0.11/aces.vromfs.bin", root / "client/aces.vromfs.bin")
        cb["acesSHA256"] = cb["resourceBuild"]["baseAcesSHA256"] = aces_sha
        (root / "data/client-build.json").write_text(json.dumps(cb, indent=2), encoding="utf-8")
        return root, {"game": game_sha, "gui": gui_sha, "base_aces": aces_sha}

    def _unpack_member(self, archive_path: Path, member_path: str) -> bytes:
        with self.BinFile(archive_path) as packed:
            with self.VromfsFile(packed) as arc:
                buf = io.BytesIO()
                arc.unpack_into(PurePosixPath(member_path), buf)
                return buf.getvalue()

    def _has_member(self, archive_path: Path, member_path: str) -> bool:
        with self.BinFile(archive_path) as packed:
            with self.VromfsFile(packed) as arc:
                return any(m.as_posix() == member_path for m in arc.meta.names_data)

    def _collect_block_types(self, node: scriptmod.OrderedNode) -> list[str]:
        out = [node.block_type] if node.block_type else []
        for child in node.children:
            out.extend(self._collect_block_types(child))
        return out

    def test_offline_settings_save_and_reopen(self) -> None:
        runner = os.environ.get("QUIRREL_WASM_RUNNER")
        if not runner or not shutil.which("node"):
            self.skipTest("requires Node and QUIRREL_WASM_RUNNER")
        with tempfile.TemporaryDirectory(prefix="naval-json-module-") as directory:
            module = Path(directory) / "json.nut"
            module.write_bytes(self._unpack_member(self.base_copy_root / "client/gui.vromfs.bin", "std/json.nut"))
            result = subprocess.run(["node", str(PROJECT_DIR / "tests/naval_settings_vm.cjs"), runner, str(module)],
                                    capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("SETTINGS_OK", result.stdout)

    def test_hud_messages_keep_native_score_and_action_on_both_versions(self):
        runner = os.environ.get("QUIRREL_WASM_RUNNER")
        if not runner or not shutil.which("node"):
            self.skipTest("requires Quirrel WASM runner and Node")
        member = "scripts/offline/combat.nut"
        patches = json.loads((PKG_DIR / "script_mod.json").read_bytes())["textPatches"]
        for root_name in ("WarThunderOffline", "WarThunderOffline_095+"):
            root = REAL_GAME_ROOT.parent / root_name
            arc = scriptmod._baseline_dir(root, "2.61.0.11") / "gui.vromfs.bin"
            if not arc.is_file():
                arc = root / "client/gui.vromfs.bin"
            source = self._unpack_member(arc, member).decode("utf-8")
            for patch in patches:
                if patch["target"] == member:
                    source = scriptmod._apply_text_patch(source, patch, "naval_ai_overhaul")
            function = source.split("function addScore(", 1)[1].split("\nfunction ", 1)[0]
            with self.subTest(root=root_name), tempfile.TemporaryDirectory() as td:
                fixture = Path(td) / "addScore.nut"
                fixture.write_text("function addScore(" + function, encoding="utf-8")
                result = subprocess.run(["node", str(PROJECT_DIR / "tests/naval_hud_vm.cjs"), runner, str(fixture)],
                                        capture_output=True, encoding="utf-8", timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_validate_command_on_naval_package(self) -> None:
        res = scriptmod.validate_command(PKG_DIR)
        self.assertTrue(res["valid"])
        self.assertEqual(res["id"], "naval_ai_overhaul")
        self.assertEqual(res["version"], "0.5.0-rc2")
        self.assertEqual(res["clientVersion"], ">=2.61.0.0 <3.0.0")
        self.assertEqual(res["textPatches"], 21)

    def test_cross_version_check_compat_fallback_anchors_and_idempotency(self) -> None:
        self.assertTrue(scriptmod.version_matches(">=2.61.0.0 <3.0.0", "2.61.0.11"))
        self.assertTrue(scriptmod.version_matches(">=2.61.0.0 <3.0.0", "2.63.1.0"))
        self.assertFalse(scriptmod.version_matches(">=2.61.0.0 <3.0.0", "2.60.9.9"))
        self.assertFalse(scriptmod.version_matches(">=2.61.0.0 <3.0.0", "3.0.0.0"))

        compat = scriptmod.check_compat(REAL_GAME_ROOT, PKG_DIR)
        self.assertTrue(compat["compatible"])
        self.assertTrue(compat["versionCompatible"])
        self.assertEqual(len(compat["textPatches"]), 21)
        for patch_res in compat["textPatches"]:
            self.assertTrue(patch_res["ok"])
            self.assertEqual(patch_res.get("matchedAnchorIndex"), 0)
        for add_res in compat["addFiles"]:
            self.assertTrue(add_res["ok"])
        for blk_res in compat["blkAppendBlocks"]:
            self.assertTrue(blk_res["ok"])

        # Mutated 2.63.0.1 archive: break primary anchors on missionbuilder, profile, aidirector, and units.blk
        mb_raw = self._unpack_member(self.base_copy_root / "client/gui.vromfs.bin", "scripts/offline/missionbuilder.nut").decode("utf-8")
        mb_mut = mb_raw.replace("\r\n", "\n").replace(
            'from "unitCalculcation" import get_aircraft_fuel_consumption, get_aircraft_max_fuel',
            'from "unitCalculcation" import get_aircraft_fuel_consumption, get_aircraft_max_fuel, get_future_stat',
            1,
        ).replace(
            '        // The native air participant system owns all subsequent flight orders.\n',
            '',
            1,
        )
        prof_raw = self._unpack_member(self.base_copy_root / "client/gui.vromfs.bin", "scripts/offline/profile.nut").decode("utf-8")
        prof_mut = prof_raw.replace("\r\n", "\n").replace(
            "  runtime = nextRuntime\n  snapshot = nextSnapshot\n  nativeMods.sync(snapshot.profile)",
            "  runtime = nextRuntime\n  // runtime updated\n  snapshot = nextSnapshot\n  nativeMods.sync(snapshot.profile)",
            1,
        )
        ad_raw = self._unpack_member(self.base_copy_root / "client/gui.vromfs.bin", "scripts/offline/aidirector.nut").decode("utf-8")
        ad_mut = ad_raw.replace(
            'let nuclearCinematic = require("%scripts/offline/nuclearcinematic.nut")',
            '// nuclearcinematic moved in 2.63',
            1,
        ).replace(
            '      request.props.avoidObstacles = true',
            '      request.props.avoidObstacles = false',
            1,
        )
        units_raw = self._unpack_member(self.base_copy_root / "data/client-base/2.61.0.11/aces.vromfs.bin", "wtlibs/templates/units.blk").decode("utf-8")
        units_mut = units_raw.replace("  wtoffline_ai__enabled:b=no", "  wtoffline_ai__enabled_v2:b=no", 1)
        world_raw = self._unpack_member(self.base_copy_root / "client/gui.vromfs.bin", "scripts/offline/worldbuilder.nut").decode("utf-8")
        world_mut = world_raw.replace("function botSpawnTarget(bot, group) {", "function botSpawnTarget(bot, group)\n{", 1)

        mutated_root, _ = self._clone_lean_real_game_root(
            client_version_override="2.63.0.1",
            gui_overrides={
                "scripts/offline/missionbuilder.nut": mb_mut.encode("utf-8"),
                "scripts/offline/profile.nut": prof_mut.encode("utf-8"),
                "scripts/offline/aidirector.nut": ad_mut.encode("utf-8"),
                "scripts/offline/worldbuilder.nut": world_mut.encode("utf-8"),
            },
            aces_overrides={"wtlibs/templates/units.blk": units_mut.encode("utf-8")},
        )
        mut_compat = scriptmod.check_compat(mutated_root, PKG_DIR)
        self.assertTrue(mut_compat["compatible"])
        self.assertTrue(mut_compat["versionCompatible"])
        self.assertEqual(mut_compat["actualClientVersion"], "2.63.0.1")
        for idx in (0, 3, 5, 8, 9, 13, 14):
            self.assertTrue(mut_compat["textPatches"][idx]["ok"], f"mutated patch {idx}")
            self.assertGreaterEqual(mut_compat["textPatches"][idx].get("matchedAnchorIndex", 0), 1, f"mutated patch {idx}")

        # Verify skipIfPresent idempotency against real unpacked files
        manifest = json.loads((PKG_DIR / "script_mod.json").read_text("utf-8"))
        texts = {
            ("gui", "scripts/offline/missionbuilder.nut"): mb_raw,
            ("gui", "scripts/offline/profile.nut"): prof_raw,
            ("gui", "scripts/offline/aidirector.nut"): ad_raw,
            ("gui", "scripts/offline/worldbuilder.nut"): world_raw,
            ("aces", "wtlibs/templates/units.blk"): units_raw,
        }
        for tp in manifest["textPatches"]:
            key = (tp["archive"], tp["target"])
            if key not in texts:
                texts[key] = self._unpack_member(self.base_copy_root / "client/gui.vromfs.bin", tp["target"]).decode("utf-8")
            once, info1 = scriptmod._apply_text_patch(texts[key], tp, manifest["id"], return_info=True)
            self.assertEqual(info1["status"], "applied")
            twice, info2 = scriptmod._apply_text_patch(once, tp, manifest["id"], return_info=True)
            self.assertEqual(info2["status"], "skipped_if_present")
            self.assertEqual(twice, once)
            texts[key] = once

    def test_full_real_261_overlay_install_enable_disable_restore(self) -> None:
        game_root = self._clone_game_root()
        game_arc = game_root / "client/game.vromfs.bin"
        gui_arc = game_root / "client/gui.vromfs.bin"
        aces_arc = game_root / "data/client-base/2.61.0.11/aces.vromfs.bin"

        self.assertEqual(sha256_path(game_arc), EXPECTED_BASE_HASHES["game"])
        self.assertEqual(sha256_path(gui_arc), EXPECTED_BASE_HASHES["gui"])
        self.assertEqual(sha256_path(aces_arc), EXPECTED_BASE_HASHES["base_aces"])

        baseline_ailist_fmt, baseline_ailist_root = scriptmod.parse_ordered_blk(
            self._unpack_member(aces_arc, "gamedata/ai/ailist.blk"),
            game_root,
        )
        baseline_ai_labels = [child.label() for child in baseline_ailist_root.children]
        self.assertEqual(baseline_ailist_fmt, 0x01)
        self.assertEqual(len(baseline_ai_labels), 54)
        self.assertIn("parallel:shipBot", baseline_ai_labels)

        scriptmod.init_baseline(game_root)
        scriptmod.install_mod(game_root, PKG_DIR)
        enable_res = scriptmod.enable_mod(
            game_root,
            "naval_ai_overhaul",
            no_process_check=True,
            skip_v16_rebuild=True,
        )
        self.assertIn("naval_ai_overhaul", enable_res["enabled"])

        verify_res = scriptmod.verify_installation(game_root)
        self.assertTrue(verify_res["verified"])
        self.assertTrue(verify_res["baselineOk"])
        self.assertEqual(verify_res["enabled"], ["naval_ai_overhaul"])

        # Runtime config deployed
        runtime_cfg = game_root / "work/mod-runtime/script-mods/naval_ai_overhaul.json"
        self.assertTrue(runtime_cfg.is_file())
        self.assertEqual(
            json.loads(runtime_cfg.read_text("utf-8")),
            json.loads((PKG_DIR / "config/defaults.json").read_text("utf-8")),
        )

        # Game archive members
        self.assertEqual(
            self._unpack_member(game_arc, "game/es/mod_naval_ai_policy_common.das"),
            (PKG_DIR / "files/game/mod_naval_ai_policy_common.das").read_bytes(),
        )
        self.assertEqual(
            self._unpack_member(game_arc, "game/es/mod_naval_ai.das"),
            (PKG_DIR / "files/game/mod_naval_ai.das").read_bytes(),
        )

        # GUI archive members & textPatches
        self.assertEqual(
            self._unpack_member(gui_arc, "scripts/offline/mod_naval_ai.nut"),
            (PKG_DIR / "files/gui/mod_naval_ai.nut").read_bytes(),
        )
        mb_text = self._unpack_member(gui_arc, "scripts/offline/missionbuilder.nut").decode("utf-8").replace("\r\n", "\n")
        self.assertIn('let modNavalAi = require("%scripts/offline/mod_naval_ai.nut")', mb_text)
        self.assertIn("modNavalAi.syncActiveBattle(active)", mb_text)
        self.assertIn("modNavalAi.applyNavalAmmo(actor, bot.unit, bot.actor, bot.army)", mb_text)
        self.assertIn("modNavalAi.applyStartProperties(properties, actor, bot, mode)", mb_text)
        self.assertIn("modNavalAi.addStartOrders(actions, full, active, bot, index, team)", mb_text)
        battle_text = self._unpack_member(gui_arc, "scripts/offline/battle.nut").decode("utf-8")
        self.assertEqual(battle_text.count(".confirmPlayerSpawn(navalActive, data.unit)"), 1)
        self.assertLess(battle_text.index("doRespawnPlayer()"), battle_text.index("// modNavalAiConfirmPlayerSpawn"))

        prof_text = self._unpack_member(gui_arc, "scripts/offline/profile.nut").decode("utf-8").replace("\r\n", "\n")
        for marker in ("modNavalAiBindSync", "modNavalAiSuccessSync", "modNavalAiFallbackSync"):
            self.assertIn(marker, prof_text)
        self.assertEqual(prof_text.count('require("%scripts/offline/mod_naval_ai.nut").syncActiveBattle('), 3)

        ad_text = self._unpack_member(gui_arc, "scripts/offline/aidirector.nut").decode("utf-8").replace("\r\n", "\n")
        self.assertIn('let modNavalAi = require("%scripts/offline/mod_naval_ai.nut")', ad_text)
        self.assertIn("modNavalAi.applyRespawnRequest(request, next, current)", ad_text)
        self.assertIn("modNavalAi.applyNavalAmmo(request, next.unit, next.actor, next.army)", ad_text)
        self.assertIn('flightPayload == "" && greatWar == null && !air && ["ships", "boats"].contains(group) && modNavalAi.isEnabled(current)', ad_text)
        self.assertIn('modNavalAi.buildRespawnActions(next, current).saveToTextFile(navalPayload)', ad_text)
        self.assertIn('if (active.modeRules.group == "fleet") {\n    modNavalAi.tick(active)', ad_text)
        world_text = self._unpack_member(gui_arc, "scripts/offline/worldbuilder.nut").decode("utf-8").replace("\r\n", "\n")
        self.assertIn('if (["ships", "boats"].contains(group)) {\n    let navalTarget', world_text)
        self.assertIn('.resolveBotRespawnTarget(bot, group)', world_text)

        # Explicit free_notice_policy verification
        spec = importlib.util.spec_from_file_location("wop_free_notice", game_root / "tools/free_notice_policy.py")
        self.assertIsNotNone(spec)
        policy_mod = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(policy_mod)
        policy_mod.verify_archive(gui_arc)

        # Aces archive units.blk + ailist.blk blkAppendBlocks
        units_text = self._unpack_member(aces_arc, "wtlibs/templates/units.blk").decode("utf-8").replace("\r\n", "\n")
        self.assertEqual(units_text.count("wtoffline_ai__enabled:b=no"), 1)
        self.assertEqual(units_text.count("wtoffline_naval_ai__enabled:b=no"), 1)
        self.assertIn('wtoffline_naval_ai__treeName:t="offlineShipBot"', units_text)
        self.assertIn("wtoffline_naval_ai__dcOrder:i=0", units_text)
        self.assertIn("wtoffline_naval_ai__deepStuckWindow:r=60.0", units_text)
        self.assertIn("wtoffline_naval_ai__combatHoldSec:r=35.0", units_text)
        self.assertIn("wtoffline_naval_ai__lastCombatAt:r=-1000.0", units_text)
        self.assertIn("wtoffline_naval_ai__repairing:b=no", units_text)
        self.assertIn("wtoffline_naval_ai__shallowCount:i=0", units_text)

        fmt, ailist_root = scriptmod.parse_ordered_blk(
            self._unpack_member(aces_arc, "gamedata/ai/ailist.blk"),
            game_root,
        )
        self.assertEqual(fmt, 0x01)
        self.assertEqual(len(ailist_root.children), len(baseline_ai_labels) + 1)
        self.assertEqual([c.label() for c in ailist_root.children[:-1]], baseline_ai_labels)
        appended = ailist_root.children[-1]
        self.assertEqual(appended.block_type, "parallel")
        self.assertEqual(appended.label(), "parallel:offlineShipBot")
        tree_nodes = self._collect_block_types(appended)
        self.assertNotIn("findShipLeader", tree_nodes)
        self.assertNotIn("followShipLeader", tree_nodes)
        for expected_leaf in ("findNextShipWaypoint", "findCapturePointToSail", "shipSail", "stopShipEngine", "sendSupportAircraft"):
            self.assertIn(expected_leaf, tree_nodes)

        # Disable and verify cleanup + hashes
        scriptmod.disable_mod(game_root, "naval_ai_overhaul", no_process_check=True, skip_v16_rebuild=True)
        self.assertFalse(self._has_member(game_arc, "game/es/mod_naval_ai.das"))
        self.assertFalse(self._has_member(gui_arc, "scripts/offline/mod_naval_ai.nut"))
        self.assertEqual(sha256_path(game_arc), EXPECTED_BASE_HASHES["game"])
        self.assertEqual(sha256_path(gui_arc), EXPECTED_BASE_HASHES["gui"])
        self.assertEqual(sha256_path(aces_arc), EXPECTED_BASE_HASHES["base_aces"])

    def test_coexistence_with_concurrent_air_shaped_mod(self) -> None:
        game_root, expected_lean_hashes = self._clone_lean_real_game_root()
        aces_arc = game_root / "data/client-base/2.61.0.11/aces.vromfs.bin"
        game_arc = game_root / "client/game.vromfs.bin"
        gui_arc = game_root / "client/gui.vromfs.bin"

        with tempfile.TemporaryDirectory(prefix="synthetic-air-comod-") as td:
            comod_dir = Path(td) / "synthetic_air_comod"
            (comod_dir / "files/game").mkdir(parents=True)
            (comod_dir / "files/aces").mkdir(parents=True)
            (comod_dir / "files/game/mod_air_synthetic.das").write_text(
                "require ecs\n// synthetic air coexistence stub\n",
                encoding="utf-8",
            )
            (comod_dir / "files/aces/synthetic_air_tree.blk").write_text(
                'selector{\n  name:t="syntheticAirTestTree"\n}\n',
                encoding="utf-8",
            )
            (comod_dir / "script_mod.json").write_text(
                json.dumps(
                    {
                        "schemaVersion": 1,
                        "id": "synthetic_air_comod",
                        "name": "Synthetic Air Co-Mod",
                        "version": "0.1.0",
                        "clientVersion": "2.61.0.11",
                        "priority": 100,
                        "addFiles": [
                            {
                                "archive": "game",
                                "source": "files/game/mod_air_synthetic.das",
                                "target": "game/es/mod_air_synthetic.das",
                            }
                        ],
                        "textPatches": [
                            {
                                "archive": "aces",
                                "target": "wtlibs/templates/units.blk",
                                "mode": "insert_after",
                                "anchor": "  wtoffline_ai__enabled:b=no\n",
                                "content": "  wtoffline_air_synthetic__enabled:b=no\n",
                            }
                        ],
                        "blkAppendBlocks": [
                            {
                                "archive": "aces",
                                "target": "gamedata/ai/ailist.blk",
                                "source": "files/aces/synthetic_air_tree.blk",
                            }
                        ],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            scriptmod.init_baseline(game_root)
            scriptmod.install_mod(game_root, comod_dir)
            scriptmod.install_mod(game_root, PKG_DIR)
            scriptmod.enable_mod(game_root, "synthetic_air_comod", no_process_check=True, skip_v16_rebuild=True)
            res = scriptmod.enable_mod(game_root, "naval_ai_overhaul", no_process_check=True, skip_v16_rebuild=True)
            self.assertEqual(res["enabled"], ["synthetic_air_comod", "naval_ai_overhaul"])

            verify_res = scriptmod.verify_installation(game_root)
            self.assertTrue(verify_res["verified"])

            units_text = self._unpack_member(aces_arc, "wtlibs/templates/units.blk").decode("utf-8")
            self.assertIn("wtoffline_air_synthetic__enabled:b=no", units_text)
            self.assertIn("wtoffline_naval_ai__enabled:b=no", units_text)

            _, ailist_root = scriptmod.parse_ordered_blk(
                self._unpack_member(aces_arc, "gamedata/ai/ailist.blk"),
                game_root,
            )
            tail_labels = [node.label() for node in ailist_root.children[-2:]]
            self.assertEqual(tail_labels, ["selector:syntheticAirTestTree", "parallel:offlineShipBot"])

            # Selective disable leaves synthetic_air_comod fully intact
            scriptmod.disable_mod(game_root, "naval_ai_overhaul", no_process_check=True, skip_v16_rebuild=True)
            units_after = self._unpack_member(aces_arc, "wtlibs/templates/units.blk").decode("utf-8")
            self.assertIn("wtoffline_air_synthetic__enabled:b=no", units_after)
            self.assertNotIn("wtoffline_naval_ai__enabled:b=no", units_after)
            self.assertTrue(self._has_member(game_arc, "game/es/mod_air_synthetic.das"))
            self.assertFalse(self._has_member(game_arc, "game/es/mod_naval_ai.das"))

            scriptmod.restore_all(game_root, no_process_check=True, skip_v16_rebuild=True)
            self.assertEqual(sha256_path(game_arc), expected_lean_hashes["game"])
            self.assertEqual(sha256_path(gui_arc), expected_lean_hashes["gui"])
            self.assertEqual(sha256_path(aces_arc), expected_lean_hashes["base_aces"])


if __name__ == "__main__":
    unittest.main()
