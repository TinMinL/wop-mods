"""Minimal additive compatibility patcher for WOP 0.9.5 / 0.9.5+ / 0.9.6 (2.61.0.11).

Touches ONLY the core files needed by author mods:
  1. backend/mod_loader.py
  2. tools/rebuild_mod_resources.py
  3. backend/service.py
  4. backend/weapon_entitlements.py (0.9.5+ only; skipped on 0.9.5 where absent)

  5. backend/bots.py (opt-in naval fleet size; shares the service.py hook)
  6. backend/rewards.py (battle-scoped opt-in naval economy)

Never modifies air_bots.py, modes.py, modifications.py,
crew_qualifications.py, profile_progression.py, ai_runtime.py, or mod_runtime.py.
Keeps earliest stock originals pinned under work/unified-manager/stock-backups/.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import script_session_patch
from common import (
    WORKSHOP_REL,
    WorkshopError,
    atomic_write_bytes,
    atomic_write_json,
    atomic_write_text,
    detect_game_build,
    sha256_bytes,
    sha256_file,
)

MOD_LOADER_MARKER = "# [wop-unified-compat-modloader-v2]"
LEGACY_MOD_LOADER_MARKERS = ("# [wop-unified-compat-modloader-v1]",)
REBUILD_MARKER = "# [wop-unified-compat-rebuild-v1]"
SERVICE_MARKER_COMMENT = "# [wop-unified-compat-service-v1]"
NAVAL_MARKER = "# [wop-unified-compat-naval-fleet-v1]"
NAVAL_REWARD_MARKER = "# [wop-unified-compat-naval-rewards-v1]"
# Verified rewards.py for the two supported 2.61.0.11 installations (LF-normalized).
_NAVAL_REWARD_STOCK = {
    "ae417e705808f540c4c2d7deaebea4ddaae3467678198394e0e82835a1d24dc8",
    "c3e0c7c95a012926430418e5c99b55cbc9423497a0f338ff56b2d596205d6748",
}
FLEET_ENABLE_GUARD = "        if not isinstance(size, dict) or size.get('enabled', True) is not True:"
ENTITLEMENTS_MARKER = "# [wop-unified-compat-entitlements-v1]"

FILES = {
    "mod_loader": "backend/mod_loader.py",
    "rebuild": "tools/rebuild_mod_resources.py",
    "service": "backend/service.py",
    "weapon_entitlements": "backend/weapon_entitlements.py",
    "naval_fleet": "backend/bots.py",
    "naval_rewards": "backend/rewards.py",
}
OPTIONAL_KEYS = {"weapon_entitlements"}


def _backup_dir(game_root: Path, client_version: str) -> Path:
    return Path(game_root) / WORKSHOP_REL / "stock-backups" / (client_version or "unknown")


def _detect_newline(raw: bytes) -> str:
    return "\r\n" if b"\r\n" in raw else "\n"


def _syntax_check(source_text: str, filename: str) -> None:
    try:
        compile(source_text, filename, "exec")
    except SyntaxError as exc:
        raise WorkshopError(f"补丁语法校验失败 ({filename})：{exc}") from exc


# ---------------------------------------------------------------------------
# File 1: backend/mod_loader.py
# ---------------------------------------------------------------------------

def is_mod_loader_patched(text: str) -> bool:
    return MOD_LOADER_MARKER in text


def is_mod_loader_native_compatible(text: str) -> bool:
    # The 0.9.5 branch already ships these additions with its own validation
    # and fingerprint format. Keep its original implementation and bytes.
    return all(anchor in text for anchor in (
        'for key in ("silver", "research", "gold"):',
        'if "fm" in variant:',
        'base_path = f"gamedata/flightmodels/{base}.blk"',
        'for asset in doc.get("weaponPresets", []):',
        'loadouts = doc.get("loadouts", {})',
        'for value in doc.get("names", []):',
        'len(assets) > 2048',
        '"names": names}',
    ))


def apply_mod_loader_patch_text(text: str) -> str:
    if is_mod_loader_patched(text) or is_mod_loader_native_compatible(text):
        return text

    norm = text.replace("\r\n", "\n")

    # 1. Add names = [] alongside units, mechanics, files, loaded
    old_init = "    units, mechanics, files, loaded = {}, {}, {}, []\n"
    new_init = (
        f"    {MOD_LOADER_MARKER}\n"
        "    units, mechanics, files, loaded = {}, {}, {}, []\n"
        "    names = []\n"
    )
    if norm.count(old_init) != 1:
        raise WorkshopError("backend/mod_loader.py 锚点 #1 (compile_packages init) 未能唯一匹配。")
    norm = norm.replace(old_init, new_init, 1)

    # 2. Expand allowed vehicle keys to include gold, model, fm
    old_allowed = (
        '                allowed = {"id", "base", "displayName", "silver", "research", "battleRating", "rank", "nativeFile",\n'
        '                           "extraModules", "removeModules", "moduleEconomy", "techTreeBeside",\n'
        '                           "techTreeFolderWith", "exclusiveText", "previousUnit", "newReleaseBadge",\n'
        '                           "addModifications", "bulletsIconParams", "economySource"}\n'
    )
    new_allowed = (
        '                allowed = {"id", "base", "displayName", "silver", "research", "gold", "battleRating", "rank",\n'
        '                           "nativeFile", "model", "fm", "extraModules", "removeModules", "moduleEconomy",\n'
        '                           "techTreeBeside", "techTreeFolderWith", "exclusiveText", "previousUnit",\n'
        '                           "newReleaseBadge", "addModifications", "bulletsIconParams", "economySource"}\n'
    )
    if norm.count(old_allowed) == 1:
        norm = norm.replace(old_allowed, new_allowed, 1)
    else:
        old_allowed_096 = (
            '                allowed = {"id", "base", "displayName", "silver", "research", "battleRating", "rank", "nativeFile",\n'
            '                           "extraModules", "removeModules", "moduleEconomy", "techTreeBeside",\n'
            '                           "techTreeFolderWith", "exclusiveText", "previousUnit", "newReleaseBadge",\n'
            '                           "addModifications", "bulletsIconParams", "economySource", "shopOrder"}\n'
        )
        new_allowed_096 = (
            '                allowed = {"id", "base", "displayName", "silver", "research", "gold", "battleRating", "rank",\n'
            '                           "nativeFile", "model", "fm", "extraModules", "removeModules", "moduleEconomy",\n'
            '                           "techTreeBeside", "techTreeFolderWith", "exclusiveText", "previousUnit",\n'
            '                           "newReleaseBadge", "addModifications", "bulletsIconParams", "economySource",\n'
            '                           "shopOrder"}\n'
        )
        old_allowed_095 = (
            '                allowed = {"id", "base", "displayName", "silver", "research", "battleRating", "rank", "nativeFile"}\n'
        )
        new_allowed_095 = (
            '                allowed = {"id", "base", "displayName", "silver", "research", "gold", "battleRating",\n'
            '                           "rank", "nativeFile", "model", "fm"}\n'
        )
        if norm.count(old_allowed_096) == 1:
            norm = norm.replace(old_allowed_096, new_allowed_096, 1)
        elif norm.count(old_allowed_095) == 1:
            norm = norm.replace(old_allowed_095, new_allowed_095, 1)
        else:
            raise WorkshopError("backend/mod_loader.py 锚点 #2 (allowed keys) 未能唯一匹配。")

    # 3. Validate gold & model in vehicle numeric loop
    old_num_loop = (
        '                for key in ("silver", "research", "rank"):\n'
        '                    value = variant.get(key, item[key])\n'
        '                    if type(value) is not int or not 0 <= value <= (9 if key == "rank" else 100000000) or key == "rank" and value == 0:\n'
        '                        raise ValueError("载具数值越界：" + key)\n'
        '                    item[key] = value\n'
    )
    new_num_loop = (
        '                for key in ("silver", "research", "gold", "rank"):\n'
        '                    value = variant.get(key, item[key])\n'
        '                    if type(value) is not int or not 0 <= value <= (9 if key == "rank" else 100000000) or key == "rank" and value == 0:\n'
        '                        raise ValueError("载具数值越界：" + key)\n'
        '                    item[key] = value\n'
        '                if "model" in variant:\n'
        '                    model_name = variant["model"]\n'
        '                    if not isinstance(model_name, str) or not model_name.startswith("mod_" + row["id"] + "_"):\n'
        '                        raise ValueError("model 必须以 mod_模组id_ 开头")\n'
    )
    if norm.count(old_num_loop) != 1:
        raise WorkshopError("backend/mod_loader.py 锚点 #3 (numeric loop) 未能唯一匹配。")
    norm = norm.replace(old_num_loop, new_num_loop, 1)

    # 4. Fix aircraft/helicopter unit BLK path (gamedata/flightmodels/<name>.blk) + support fm
    old_veh_native = (
        '                target = f"gamedata/units/{family}/{name}.blk"\n'
        '                if "nativeFile" in variant:\n'
        '                    next_files[target] = package.read(variant["nativeFile"], MAX_PACKAGE)\n'
        '                else:\n'
        '                    next_files[target] = read_base_unit(project,\n'
        '                        f"gamedata/units/{family}/{base}.blk")\n'
    )
    new_veh_native = (
        '                if family == "flightmodels":\n'
        '                    target = f"gamedata/flightmodels/{name}.blk"\n'
        '                    base_path = f"gamedata/flightmodels/{base}.blk"\n'
        '                else:\n'
        '                    target = f"gamedata/units/{family}/{name}.blk"\n'
        '                    base_path = f"gamedata/units/{family}/{base}.blk"\n'
        '                if "nativeFile" in variant:\n'
        '                    next_files[target] = package.read(variant["nativeFile"], MAX_PACKAGE)\n'
        '                else:\n'
        '                    next_files[target] = read_base_unit(project, base_path)\n'
        '                if "fm" in variant:\n'
        '                    fm_src = safe_relative(variant["fm"])\n'
        '                    fm_base = PurePosixPath(fm_src).name\n'
        '                    if not fm_base.startswith(f"mod_{row[\'id\']}_") or not fm_base.endswith(".blk"):\n'
        '                        raise ValueError("fm 文件名必须位于本模组命名空间")\n'
        '                    fm_target = f"gamedata/flightmodels/fm/{fm_base}"\n'
        '                    if fm_target in next_files or fm_target in files:\n'
        '                        raise ValueError("fm 路径冲突：" + fm_target)\n'
        '                    next_files[fm_target] = package.read(fm_src, MAX_PACKAGE)\n'
    )
    if norm.count(old_veh_native) != 1:
        raise WorkshopError("backend/mod_loader.py 锚点 #4 (unit BLK path / fm) 未能唯一匹配。")
    norm = norm.replace(old_veh_native, new_veh_native, 1)

    # 5. Insert weaponPresets, loadouts, names before mechanics rules loop
    old_rules_loop = '            for key, value in rules.items():\n'
    new_presets_and_rules = (
        '            for asset in doc.get("weaponPresets", []):\n'
        '                if not isinstance(asset, dict) or set(asset) != {"source", "target"}:\n'
        '                    raise ValueError("weaponPresets 条目必须只有 source/target")\n'
        '                src = safe_relative(asset["source"])\n'
        '                tgt = safe_relative(asset["target"])\n'
        '                wp_prefix = f"gamedata/flightmodels/weaponpresets/mod_{row[\'id\']}_"\n'
        '                if not tgt.startswith(wp_prefix) or tgt != tgt.lower() or not tgt.endswith(".blk"):\n'
        '                    raise ValueError("weaponPresets 目标必须位于本模组的小写 .blk 命名空间")\n'
        '                if tgt in next_files or tgt in files:\n'
        '                    raise ValueError("weaponPresets 路径冲突")\n'
        '                next_files[tgt] = package.read(src, MAX_PACKAGE)\n'
        '            loadouts = doc.get("loadouts", {})\n'
        '            if loadouts:\n'
        '                if not isinstance(loadouts, dict) or not isinstance(loadouts.get("units"), dict):\n'
        '                    raise ValueError("loadouts 必须是 {units: {...}}")\n'
        '                for unit_name, spec in loadouts["units"].items():\n'
        '                    definition = catalog.get(unit_name)\n'
        '                    if not isinstance(definition, dict) or definition.get("shopGroup") not in ("aviation", "helicopters"):\n'
        '                        raise ValueError("loadouts 只能指向现有飞机/直升机：" + str(unit_name))\n'
        '                    if definition.get("masterUnit") or definition.get("slaveUnits"):\n'
        '                        raise ValueError("loadouts 不支持分体载具：" + str(unit_name))\n'
        '                    if not isinstance(spec, dict) or not isinstance(spec.get("nativeFile"), str):\n'
        '                        raise ValueError("loadouts 条目缺少 nativeFile")\n'
        '                    tgt = f"gamedata/flightmodels/{unit_name}.blk"\n'
        '                    if tgt in next_files or tgt in files:\n'
        '                        raise ValueError("loadouts 载具文件冲突：" + tgt)\n'
        '                    next_files[tgt] = package.read(spec["nativeFile"], MAX_PACKAGE)\n'
        '            for value in doc.get("names", []):\n'
        '                if not isinstance(value, str) or not value or len(value) > 256:\n'
        '                    raise ValueError("names 必须是非空字符串（≤256 字）")\n'
        '                if value not in names:\n'
        '                    names.append(value)\n'
        '            for key, value in rules.items():\n'
    )
    if norm.count(old_rules_loop) != 1:
        raise WorkshopError("backend/mod_loader.py 锚点 #5 (weaponPresets/loadouts/names) 未能唯一匹配。")
    norm = norm.replace(old_rules_loop, new_presets_and_rules, 1)

    # 6. Raise nativeFiles limit 256 -> 2048
    old_native_limit = '            if not isinstance(assets, list) or len(assets) > 256:\n'
    new_native_limit = '            if not isinstance(assets, list) or len(assets) > 2048:\n'
    if norm.count(old_native_limit) != 1:
        raise WorkshopError("backend/mod_loader.py 锚点 #6 (nativeFiles limit) 未能唯一匹配。")
    norm = norm.replace(old_native_limit, new_native_limit, 1)

    # 7. Attach document["names"] ONLY when non-empty (preserves stock fingerprint 100%)
    old_doc = (
        '    document = {"apiVersion": API, "loaded": loaded, "units": units, "mechanics": mechanics,\n'
        '                "aiDoctrine": doctrine}\n'
    )
    new_doc = (
        '    document = {"apiVersion": API, "loaded": loaded, "units": units, "mechanics": mechanics,\n'
        '                "aiDoctrine": doctrine}\n'
        '    if names:\n'
        '        document["names"] = names\n'
    )
    if norm.count(old_doc) != 1:
        old_doc_095 = '    document = {"apiVersion": API, "loaded": loaded, "units": units, "mechanics": mechanics}\n'
        new_doc_095 = (
            '    document = {"apiVersion": API, "loaded": loaded, "units": units, "mechanics": mechanics}\n'
            '    if names:\n'
            '        document["names"] = names\n'
        )
        if norm.count(old_doc_095) != 1:
            raise WorkshopError("backend/mod_loader.py 锚点 #7 (document output) 未能唯一匹配。")
        norm = norm.replace(old_doc_095, new_doc_095, 1)
    else:
        norm = norm.replace(old_doc, new_doc, 1)

    _syntax_check(norm, "backend/mod_loader.py")
    return norm


# ---------------------------------------------------------------------------
# File 2: tools/rebuild_mod_resources.py
# ---------------------------------------------------------------------------

def is_rebuild_native_overlay(text: str) -> bool:
    return "from mod_resource_overlay import load_overlay" in text


def is_rebuild_patched(text: str) -> bool:
    return (
        REBUILD_MARKER in text
        or "extra_names = document.get('names', [])" in text
        or is_rebuild_native_overlay(text)
    )


def apply_rebuild_patch_text(text: str) -> str:
    if is_rebuild_patched(text):
        return text

    norm = text.replace("\r\n", "\n")
    old_unpack = (
        "                            with destination.open('wb') as stream:\n"
        "                                archive.unpack_into(member, stream)\n"
    )
    new_unpack = (
        "                            with destination.open('wb') as stream:\n"
        "                                archive.unpack_into(member, stream)\n"
        f"                        {REBUILD_MARKER}\n"
        "                        extra_names = document.get('names', [])\n"
        "                        if extra_names:\n"
        "                            from blk.binary import compose_names, serialize_names\n"
        "                            from blk.binary.constructor import InvNames\n"
        "                            from blk.types import Name\n"
        "                            from zstandard import ZstdCompressor\n"
        "                            raw_names = (source/'nm').read_bytes()\n"
        "                            names_file = compose_names(io.BytesIO(raw_names), archive.dctx)\n"
        "                            inv_names = InvNames(names_file.names)\n"
        "                            for value in extra_names:\n"
        "                                name = Name.of(value)\n"
        "                                if name not in inv_names:\n"
        "                                    inv_names[name] = len(inv_names)\n"
        "                            out = io.BytesIO()\n"
        "                            serialize_names(inv_names, names_file.dict_digest, ZstdCompressor(), out)\n"
        "                            (source/'nm').write_bytes(out.getvalue())\n"
    )
    if norm.count(old_unpack) != 1:
        raise WorkshopError("tools/rebuild_mod_resources.py 锚点未能唯一匹配。")
    norm = norm.replace(old_unpack, new_unpack, 1)
    _syntax_check(norm, "tools/rebuild_mod_resources.py")
    return norm


# ---------------------------------------------------------------------------
# File 3: backend/service.py
# ---------------------------------------------------------------------------

_SERVICE_PATCH_PAIRS = (
    (
        "master=self.catalog[unit].get('masterUnit')",
        "master=self.catalog.get(unit, {}).get('masterUnit')",
    ),
    (
        "for slave in self.catalog[name].get('slaveUnits',[]):",
        "for slave in self.catalog.get(name, {}).get('slaveUnits',[]):",
    ),
    (
        "if (candidate := self.catalog[name]).get('country') == definition.get('country')",
        "if (candidate := self.catalog.get(name)) and candidate.get('country') == definition.get('country')",
    ),
)


def is_service_patched(text: str) -> bool:
    norm = text.replace("\r\n", "\n")
    return all(new in norm and old not in norm for old, new in _SERVICE_PATCH_PAIRS)


def is_service_stock(text: str) -> bool:
    norm = text.replace("\r\n", "\n")
    return all(old in norm and new not in norm for old, new in _SERVICE_PATCH_PAIRS)


def apply_service_patch_text(text: str) -> str:
    if is_service_patched(text):
        return text
    norm = text.replace("\r\n", "\n")
    for idx, (old, new) in enumerate(_SERVICE_PATCH_PAIRS, 1):
        if new in norm and old not in norm:
            continue
        if norm.count(old) != 1:
            raise WorkshopError(f"backend/service.py 缺失载具保护锚点 #{idx} 未能唯一匹配。")
        norm = norm.replace(old, new, 1)
    _syntax_check(norm, "backend/service.py")
    return norm


def revert_service_patch_text(text: str) -> str:
    norm = text.replace("\r\n", "\n")
    for idx, (old, new) in enumerate(_SERVICE_PATCH_PAIRS, 1):
        if old in norm and new not in norm:
            continue
        if norm.count(new) != 1:
            raise WorkshopError(f"backend/service.py 无法精准回退缺失载具保护锚点 #{idx}。")
        norm = norm.replace(new, old, 1)
    _syntax_check(norm, "backend/service.py")
    return norm


# ---------------------------------------------------------------------------
# File 4: backend/weapon_entitlements.py (0.9.5+ only)
# ---------------------------------------------------------------------------

def is_entitlements_patched(text: str) -> bool:
    return ENTITLEMENTS_MARKER in text


def apply_entitlements_patch_text(text: str) -> str:
    if is_entitlements_patched(text):
        return text

    norm = text.replace("\r\n", "\n")

    old_sel = "        selected = set()\n"
    new_sel = f"        selected = set()\n        has_mod_slot = False  {ENTITLEMENTS_MARKER}\n"
    if norm.count(old_sel) != 1:
        raise WorkshopError("backend/weapon_entitlements.py 锚点 #1 (selected) 未能唯一匹配。")
    norm = norm.replace(old_sel, new_sel, 1)

    old_slot = (
        "            index = mount['slot']\n"
        "            choice = slot_presets.get(str(index), {}).get(mount['preset'])\n"
    )
    new_slot = (
        "            index = mount['slot']\n"
        "            if mount['preset'].startswith('mod_'):\n"
        "                if index in selected:\n"
        "                    raise ValueError('无效的自定义挂载位置。')\n"
        "                selected.add(index)\n"
        "                has_mod_slot = True\n"
        "                continue\n"
        "            choice = slot_presets.get(str(index), {}).get(mount['preset'])\n"
    )
    if norm.count(old_slot) != 1:
        raise WorkshopError("backend/weapon_entitlements.py 锚点 #2 (custom slot) 未能唯一匹配。")
    norm = norm.replace(old_slot, new_slot, 1)

    old_cmp = "        if any(type(count) not in (int, float) or count <= 0 for count in components.values()) or components != expected:\n"
    new_cmp = "        if any(type(count) not in (int, float) or count <= 0 for count in components.values()) or (not has_mod_slot and components != expected):\n"
    if norm.count(old_cmp) != 1:
        raise WorkshopError("backend/weapon_entitlements.py 锚点 #3 (custom components) 未能唯一匹配。")
    norm = norm.replace(old_cmp, new_cmp, 1)

    old_req = (
        "        if required is None:\n"
        "            raise ValueError('无效的载具挂载预设。')\n"
    )
    new_req = (
        "        if required is None and weapon.startswith('mod_'):\n"
        "            return\n"
        "        if required is None:\n"
        "            raise ValueError('无效的载具挂载预设。')\n"
    )
    if norm.count(old_req) != 1:
        raise WorkshopError("backend/weapon_entitlements.py 锚点 #4 (mod preset allow) 未能唯一匹配。")
    norm = norm.replace(old_req, new_req, 1)

    _syntax_check(norm, "backend/weapon_entitlements.py")
    return norm


def _replace_once(text: str, old: str, new: str, label: str) -> str:
    if text.count(old) != 1:
        raise WorkshopError(f"海战编制补丁定位失败：{label}")
    return text.replace(old, new, 1)


_NAVAL_PLAN = """def naval_fleet_layout(catalog, match):
    if not match or match.get('group') != 'fleet' or not match.get('map'):
        return None
    root = Path(__file__).resolve().parents[1]
    runtime = root / 'work'
    try:
        enabled = json.loads((runtime / 'script-mod-runtime/state.json').read_text('utf-8-sig'))['enabled']
        if not isinstance(enabled, list) or 'naval_ai_overhaul' not in enabled:
            return None
        cfg = json.loads((runtime / 'mod-runtime/script-mods/naval_ai_overhaul.json').read_text('utf-8-sig'))
        if not isinstance(cfg, dict) or cfg.get('enabled', True) is not True:
            return None
        size = cfg.get('fleetSize', {})
        if not isinstance(size, dict) or size.get('enabled', True) is not True:
            return None
        requested = size.get('perTeam')
        if type(requested) is not int or requested < 2:
            return None
        layout = spawn_layouts.SpawnLayout(match, catalog)
    except (OSError, KeyError, TypeError, ValueError, StopIteration):
        return None

    # Count only legal AI surface groups. The stock planner cannot fill boats-only
    # berths when the match's ratings and nations offer only ships, or vice versa.
    import math
    reserved = {spawn_layouts.position_key(p) for points in layout.player.values() for p in points}
    limits = []
    per_side = {}
    for army in ('1', '2'):
        groups = {v['shopGroup'] for name, v in catalog.items()
                  if v.get('shopGroup') in ('boats', 'ships') and v.get('inShop')
                  and not v.get('masterUnit') and not v.get('slaveUnits')
                  and v.get('country') in match['countries'][army]
                  and bot_vehicle_allowed(match, v)
                  and match['minBattleRating']-.01 <= vehicle_rating(name, v, match['difficulty'], 'fleet')
                      <= match['maxBattleRating']+.01}
        points = {group: [p for p in rows if math.hypot(p['tm'][0][0], p['tm'][0][2]) >= 1e-6]
                  for group, rows in layout.points[army].items()}
        per_side[army] = points
        keys = {spawn_layouts.position_key(p) for group in groups for p in points.get(group, ())}
        limits.append(len(keys - reserved) + 1 if army == '1' else len(keys))
    layout.points = per_side
    n = min(requested, 28, *limits)
    return (n, layout) if n >= 2 else None


"""


def apply_naval_fleet_patch_text(text: str) -> str:
    if NAVAL_MARKER in text:
        if FLEET_ENABLE_GUARD in text:
            return text
        # Upgrade installed 0.4.1 without replacing other backend changes.
        begin = _NAVAL_PLAN.index("        size = cfg.get")
        end = _NAVAL_PLAN.index("        if type(requested)", begin)
        return _replace_once(text.replace("\r\n", "\n"), "        requested = cfg['fleetSize']['perTeam']\n",
                             _NAVAL_PLAN[begin:end], "0.4.1 fleetSize.enabled")
    norm = text.replace("\r\n", "\n")
    signature = "def plan(profile, catalog, bot_count=None, match=None):"
    signature_096 = "def plan(profile, catalog, bot_count=None, match=None, *, reserved_names=()):"
    naval_plan = _NAVAL_PLAN
    if "from modes import rating, primary_groups" in norm:
        naval_plan = naval_plan.replace("                  and bot_vehicle_allowed(match, v)\n", "")
        naval_plan = naval_plan.replace("vehicle_rating(name, v, match['difficulty'], 'fleet')",
                                        "rating(v, match['difficulty'], 'fleet')")
    elif "from modes import bot_vehicle_allowed, primary_groups, vehicle_rating" not in norm:
        raise WorkshopError("海战编制补丁无法识别游戏的舰种与权重接口。")
    if norm.count(signature) == 1:
        norm = _replace_once(norm, signature, NAVAL_MARKER + "\n" + naval_plan
                             + "def plan(profile, catalog, bot_count=None, match=None, *, fleet_layout=None):",
                             "bots.plan")
    elif norm.count(signature_096) == 1:
        norm = _replace_once(norm, signature_096, NAVAL_MARKER + "\n" + naval_plan
                             + "def plan(profile, catalog, bot_count=None, match=None, *, reserved_names=(), fleet_layout=None):",
                             "bots.plan")
    else:
        raise WorkshopError("海战编制补丁定位失败：bots.plan")
    norm = _replace_once(norm, '    "interfaceVersion": 1,\n',
                         '    "interfaceVersion": 1,\n    "navalFleetSize": 1,\n', "BOT_INTERFACE")
    norm = _replace_once(norm, "    separate_spawns = None\n    if match",
                         "    separate_spawns = fleet_layout\n    if separate_spawns is None and match", "SpawnLayout")
    allow_top_095 = "allow_top=cooperative or top_count < 4,"
    allow_top_096 = "allow_top=cooperative or 'customSettings' in match or top_count < 4,"
    if norm.count(allow_top_095) == 1:
        norm = _replace_once(norm, allow_top_095,
                             "allow_top=fleet_layout is not None or cooperative or top_count < 4,", "AI legal groups")
    elif norm.count(allow_top_096) == 1:
        norm = _replace_once(norm, allow_top_096,
                             "allow_top=fleet_layout is not None or cooperative or 'customSettings' in match or top_count < 4,",
                             "AI legal groups")
    else:
        raise WorkshopError("海战编制补丁定位失败：AI legal groups")
    _syntax_check(norm, "backend/bots.py")
    return norm


_NAVAL_SERVICE_IMPORT = "from bots import naval_fleet_layout  " + NAVAL_MARKER + "\n"
_NAVAL_SERVICE_CALL = """                fleet_layout = None
                if not event and not cooperative and diagnostic is None:
                    fleet = naval_fleet_layout(self.catalog, match)
                    if fleet is not None:
                        fleet_size, fleet_layout = fleet
                        bot_count = 2 * fleet_size - 1
                        size_name = 'small' if fleet_size <= 12 else 'large'
"""
_NAVAL_SERVICE_CALL_096 = """                fleet_layout = None
                if not event and not custom_room and not cooperative and diagnostic is None:
                    fleet = naval_fleet_layout(self.catalog, match)
                    if fleet is not None:
                        fleet_size, fleet_layout = fleet
                        bot_count = 2 * fleet_size - 1
                        size_name = 'small' if fleet_size <= 12 else 'large'
"""
_NAVAL_SERVICE_IMPORT_ANCHOR = "from bots import INTERFACE as BOT_INTERFACE, plan as make_bot_plan\n"
_NAVAL_SERVICE_START = '                profile["activeBattle"] = {"id": str(uuid.uuid4()), "unit": unit,\n'
_NAVAL_SERVICE_START_096 = '                profile["activeBattle"] = {"id": custom_id if custom_room else str(uuid.uuid4()), "unit": unit,\n'
_NAVAL_SERVICE_PLAN = "self.catalog,bot_count,match)}"
_NAVAL_SERVICE_PLAN_PATCHED = "self.catalog,bot_count,match,fleet_layout=fleet_layout)}"
_NAVAL_SERVICE_PLAN_096 = "self.catalog,bot_count,match))}"
_NAVAL_SERVICE_PLAN_PATCHED_096 = "self.catalog,bot_count,match,fleet_layout=fleet_layout))}"


_NAVAL_REWARD_FLAG = """def _naval_reward_enabled():
    root = Path(__file__).resolve().parents[1] / 'work'
    try:
        state = json.loads((root / 'script-mod-runtime/state.json').read_text('utf-8-sig'))
        cfg = json.loads((root / 'mod-runtime/script-mods/naval_ai_overhaul.json').read_text('utf-8-sig'))
        enabled = state.get('enabled') if isinstance(state, dict) else None
        return (isinstance(enabled, list) and 'naval_ai_overhaul' in enabled
                and isinstance(cfg, dict) and cfg.get('enabled', True) is True)
    except (OSError, ValueError):
        return False


"""


def apply_naval_rewards_patch_text(text: str) -> str:
    if NAVAL_REWARD_MARKER in text:
        return text
    norm = text.replace("\r\n", "\n")
    if sha256_bytes(norm.encode("utf-8")) not in _NAVAL_REWARD_STOCK:
        raise WorkshopError("backend/rewards.py 与已核验的两版原文件均不匹配，保留现有经济脚本。")
    norm = _replace_once(norm, "def hud_quotes(active,catalog):", NAVAL_REWARD_MARKER + "\n" + _NAVAL_REWARD_FLAG
                         + "def hud_quotes(active,catalog):", "rewards.hud_quotes")
    anchor = "    names=set(active.get('modeRules',{}).get('lineup',[]))"
    freeze = ("    if active.get('modeRules', {}).get('group') == 'fleet' and 'navalRewardV1' not in active:\n"
              "        active['navalRewardV1'] = 'hudRewardQuotes' not in active and _naval_reward_enabled()\n")
    norm = _replace_once(norm, anchor, freeze + anchor, "freeze fleet economy at battle creation")
    anchor = "    silver=DATA['baseKillSilver']"
    weight = """    if (active.get('navalRewardV1') is True and active.get('modeRules', {}).get('group') == 'fleet'
            and target_data['shopGroup'] in ('boats', 'ships') and not world
            and ((kind == 'kill' and points in (0, 15, 30)) or (kind == 'severe' and points == 15))):
        # Keep the scoreboard and shared completion credit. Use one full base SL
        # payout and the ground roster's 180-point RP budget for a 30-point kill.
        base_points = 180
        reward_points = points * 6
"""
    norm = _replace_once(norm, anchor, weight + anchor, "rewards.quote")
    _syntax_check(norm, "backend/rewards.py")
    return norm


def apply_naval_service_hook(text: str) -> str:
    if NAVAL_MARKER in text:
        return text
    norm = text.replace("\r\n", "\n")
    norm = _replace_once(norm, _NAVAL_SERVICE_IMPORT_ANCHOR,
                         _NAVAL_SERVICE_IMPORT_ANCHOR + _NAVAL_SERVICE_IMPORT, "service import")
    if norm.count(_NAVAL_SERVICE_START) == 1:
        norm = _replace_once(norm, _NAVAL_SERVICE_START, _NAVAL_SERVICE_CALL + _NAVAL_SERVICE_START, "start_battle")
        norm = _replace_once(norm, _NAVAL_SERVICE_PLAN, _NAVAL_SERVICE_PLAN_PATCHED, "make_bot_plan")
    elif norm.count(_NAVAL_SERVICE_START_096) == 1:
        norm = _replace_once(norm, _NAVAL_SERVICE_START_096, _NAVAL_SERVICE_CALL_096 + _NAVAL_SERVICE_START_096, "start_battle")
        norm = _replace_once(norm, _NAVAL_SERVICE_PLAN_096, _NAVAL_SERVICE_PLAN_PATCHED_096, "make_bot_plan")
    else:
        raise WorkshopError("海战编制补丁定位失败：start_battle")
    _syntax_check(norm, "backend/service.py")
    return norm


def revert_naval_service_hook(text: str) -> str:
    if NAVAL_MARKER not in text:
        return text
    norm = text.replace("\r\n", "\n")
    norm = _replace_once(norm, _NAVAL_SERVICE_IMPORT, "", "service import")
    if _NAVAL_SERVICE_CALL_096 in norm:
        norm = _replace_once(norm, _NAVAL_SERVICE_CALL_096, "", "start_battle")
        return _replace_once(norm, _NAVAL_SERVICE_PLAN_PATCHED_096, _NAVAL_SERVICE_PLAN_096, "make_bot_plan")
    norm = _replace_once(norm, _NAVAL_SERVICE_CALL, "", "start_battle")
    return _replace_once(norm, _NAVAL_SERVICE_PLAN_PATCHED, _NAVAL_SERVICE_PLAN, "make_bot_plan")


# ---------------------------------------------------------------------------
# Backup pinning & lifecycle
# ---------------------------------------------------------------------------

def _ensure_stock_backup_for(
    game_root: Path,
    bdir: Path,
    key: str,
    rel: str,
    raw_bytes: bytes,
    text: str,
    manifest: dict[str, Any],
) -> None:
    backup_file = bdir / Path(rel).name
    meta_entry = manifest.setdefault("files", {}).get(key)
    if backup_file.is_file() and meta_entry:
        return  # NEVER overwrite earliest pinned stock backup!

    newline = _detect_newline(raw_bytes)
    if key == "mod_loader":
        if is_mod_loader_patched(text):
            raise WorkshopError(
                "backend/mod_loader.py 已携带未知/已打补丁标记但缺少原版备份，无法确立纯净基线。"
            )
        stock_bytes = raw_bytes
        pre_patched = False
    elif key == "rebuild":
        if REBUILD_MARKER in text or "extra_names = document.get('names', [])" in text:
            raise WorkshopError(
                "tools/rebuild_mod_resources.py 已被修改但缺少原版备份，无法确立纯净基线。"
            )
        stock_bytes = raw_bytes
        pre_patched = False
    elif key == "service":
        if NAVAL_MARKER in text:
            raise WorkshopError("backend/service.py 已有海战编制补丁，缺少原版备份。")
        if is_service_stock(text):
            stock_bytes = raw_bytes
            pre_patched = False
        elif is_service_patched(text):
            reverted = revert_service_patch_text(text)
            stock_bytes = (reverted.replace("\n", "\r\n") if newline == "\r\n" else reverted).encode("utf-8")
            pre_patched = True
        else:
            raise WorkshopError("backend/service.py 状态无法识别（既非原版也非标准三行保护）。")
    elif key in ("naval_fleet", "naval_rewards"):
        if key == "naval_rewards" and sha256_bytes(text.replace("\r\n", "\n").encode("utf-8")) not in _NAVAL_REWARD_STOCK:
            raise WorkshopError("backend/rewards.py 缺少已核验的原版基线，保留现有文件。")
        marker = NAVAL_MARKER if key == "naval_fleet" else NAVAL_REWARD_MARKER
        if marker in text:
            raise WorkshopError(f"{rel} 已有海战补丁，缺少原版备份。")
        stock_bytes = raw_bytes
        pre_patched = False
    elif key == "weapon_entitlements":
        if is_entitlements_patched(text):
            raise WorkshopError(
                "backend/weapon_entitlements.py 已携带兼容补丁标记但缺少原版备份，无法确立纯净基线。"
            )
        stock_bytes = raw_bytes
        pre_patched = False
    else:
        raise WorkshopError(f"未知补丁项：{key}")

    bdir.mkdir(parents=True, exist_ok=True)
    backup_file.write_bytes(stock_bytes)
    manifest["files"][key] = {
        "relativePath": rel,
        "backupName": backup_file.name,
        "stockSHA256": sha256_bytes(stock_bytes),
        "newline": newline,
        "preExistingPatched": pre_patched,
    }


def patch_status(game_root: Path) -> dict[str, Any]:
    root = Path(game_root).resolve()
    info = detect_game_build(root)
    bdir = _backup_dir(root, info["clientVersion"])
    manifest = json.loads((bdir / "manifest.json").read_text("utf-8-sig")) if (bdir / "manifest.json").is_file() else {}

    ml_raw = (root / FILES["mod_loader"]).read_bytes()
    rb_raw = (root / FILES["rebuild"]).read_bytes()
    sv_raw = (root / FILES["service"]).read_bytes()

    ml_builtin = is_mod_loader_native_compatible(ml_raw.decode("utf-8"))
    ml_ok = is_mod_loader_patched(ml_raw.decode("utf-8")) or ml_builtin
    rb_text = rb_raw.decode("utf-8")
    rb_builtin = is_rebuild_native_overlay(rb_text)
    rb_ok = is_rebuild_patched(rb_text)
    sv_ok = is_service_patched(sv_raw.decode("utf-8"))

    def _entry_state(key: str, current_raw: bytes, patched_flag: bool) -> dict[str, Any]:
        meta = (manifest.get("files") or {}).get(key, {})
        stock_sha = meta.get("stockSHA256")
        cur_sha = sha256_bytes(current_raw)
        return {
            "path": FILES[key],
            "applicable": True,
            "patched": patched_flag,
            "hasStockBackup": bool(stock_sha and (bdir / Path(FILES[key]).name).is_file()),
            "matchesStock": bool(stock_sha and cur_sha == stock_sha),
            "currentSHA256": cur_sha,
            "stockSHA256": stock_sha or "",
        }

    we_path = root / FILES["weapon_entitlements"]
    if we_path.is_file():
        we_raw = we_path.read_bytes()
        we_ok = is_entitlements_patched(we_raw.decode("utf-8"))
        we_entry = _entry_state("weapon_entitlements", we_raw, we_ok)
    else:
        we_ok = True
        we_entry = {
            "path": FILES["weapon_entitlements"],
            "applicable": False,
            "patched": True,
            "hasStockBackup": False,
            "matchesStock": True,
            "currentSHA256": "",
            "stockSHA256": "",
        }

    naval_raw = (root / FILES["naval_fleet"]).read_bytes()
    naval_ok = FLEET_ENABLE_GUARD.encode() in naval_raw and NAVAL_MARKER.encode() in sv_raw
    rewards_raw = (root / FILES["naval_rewards"]).read_bytes()
    rewards_ok = NAVAL_REWARD_MARKER.encode() in rewards_raw
    items = {
        "navalRewards": _entry_state("naval_rewards", rewards_raw, rewards_ok),
        "navalFleet": _entry_state("naval_fleet", naval_raw, naval_ok),
        "modLoader": {**_entry_state("mod_loader", ml_raw, ml_ok), "builtIn": ml_builtin},
        "rebuildResources": {**_entry_state("rebuild", rb_raw, rb_ok), "builtIn": rb_builtin},
        "serviceGuard": _entry_state("service", sv_raw, sv_ok),
        "weaponEntitlements": we_entry,
    }
    session = script_session_patch.status(root)
    if session is not None:
        items["scriptSession"] = session
    return {
        "clientVersion": info["clientVersion"],
        "displayVersion": info["displayVersion"],
        "allPatched": all(v["patched"] for v in items.values()),
        "allStock": all(v["matchesStock"] for v in items.values()),
        "items": items,
    }


def ensure_patches(game_root: Path, *, require_script_session: bool = False) -> dict[str, Any]:
    root = Path(game_root).resolve()
    session_change = script_session_patch.pending(root, required=require_script_session)
    info = detect_game_build(root)
    bdir = _backup_dir(root, info["clientVersion"])
    manifest_path = bdir / "manifest.json"
    manifest = (
        json.loads(manifest_path.read_text("utf-8-sig"))
        if manifest_path.is_file()
        else {"schemaVersion": 1, "clientVersion": info["clientVersion"], "createdUTC": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "files": {}}
    )

    patches = [
        ("mod_loader", apply_mod_loader_patch_text),
        ("rebuild", apply_rebuild_patch_text),
        ("naval_fleet", apply_naval_fleet_patch_text),
        ("naval_rewards", apply_naval_rewards_patch_text),
        ("service", lambda text: apply_naval_service_hook(apply_service_patch_text(text))),
    ]
    if (root / FILES["weapon_entitlements"]).is_file():
        patches.append(("weapon_entitlements", apply_entitlements_patch_text))

    updates = []
    for key, transform in patches:
        rel = FILES[key]
        target = root / rel
        raw = target.read_bytes()
        text = raw.decode("utf-8")
        newline = _detect_newline(raw)
        _ensure_stock_backup_for(root, bdir, key, rel, raw, text, manifest)
        # Upgrade legacy patch markers cleanly from pinned verified stock backup
        if key == "mod_loader" and not is_mod_loader_patched(text) and any(m in text for m in LEGACY_MOD_LOADER_MARKERS):
            meta = (manifest.get("files") or {}).get(key)
            if not meta or not (bdir / meta["backupName"]).is_file():
                raise WorkshopError("检测到旧版 modloader-v1 补丁，但缺少已校验的原版备份，无法升级到 v2。")
            stock_bytes = (bdir / meta["backupName"]).read_bytes()
            if sha256_bytes(stock_bytes) != meta["stockSHA256"]:
                raise WorkshopError("mod_loader.py 原版备份校验失败，拒绝升级补丁。")
            source_for_patch = stock_bytes.decode("utf-8")
        else:
            source_for_patch = text
        patched_text = transform(source_for_patch)
        if patched_text.replace("\r\n", "\n") != text.replace("\r\n", "\n"):
            updates.append((rel, target, patched_text, newline))

    atomic_write_json(manifest_path, manifest)
    changed = []
    for rel, target, patched_text, newline in updates:
        atomic_write_text(target, patched_text, newline=newline)
        changed.append(rel)
    changed.extend(script_session_patch.apply(root, session_change))
    status = patch_status(root)
    status["changed"] = changed
    return status


def restore_patches(game_root: Path, *, keep_service_guard: bool = True) -> dict[str, Any]:
    root = Path(game_root).resolve()
    info = detect_game_build(root)
    bdir = _backup_dir(root, info["clientVersion"])
    manifest_path = bdir / "manifest.json"
    manifest = json.loads(manifest_path.read_text("utf-8-sig")) if manifest_path.is_file() else {}
    files_meta = manifest.get("files") or {}

    session_change = script_session_patch.pending(root, restore=True)

    # Refuse a conflicting economy restore before changing any other backend file.
    reward_meta = files_meta.get("naval_rewards")
    if reward_meta:
        backup = bdir / reward_meta["backupName"]
        if not backup.is_file() or sha256_file(backup) != reward_meta["stockSHA256"]:
            raise WorkshopError("海战收益原版备份缺失或校验失败。")
        stock = backup.read_text("utf-8")
        current = (root / FILES["naval_rewards"]).read_text("utf-8")
        if current != stock and current != apply_naval_rewards_patch_text(stock):
            raise WorkshopError("backend/rewards.py 在安装后发生了其他修改，保留现有文件。")

    restored: list[str] = []
    for key, rel in FILES.items():
        if key == "service" and keep_service_guard:
            target = root / rel
            raw = target.read_bytes()
            text = raw.decode("utf-8")
            if NAVAL_MARKER in text:
                atomic_write_text(target, revert_naval_service_hook(text), newline=_detect_newline(raw))
                restored.append(rel)
            continue
        target = root / rel
        if key in OPTIONAL_KEYS and not target.is_file():
            continue
        meta = files_meta.get(key)
        if meta and (bdir / meta["backupName"]).is_file():
            stock_bytes = (bdir / meta["backupName"]).read_bytes()
            if sha256_bytes(stock_bytes) != meta["stockSHA256"]:
                raise WorkshopError(f"原版备份文件校验失败：{meta['backupName']}")
            if target.read_bytes() != stock_bytes:
                atomic_write_bytes(target, stock_bytes)
                restored.append(rel)
        elif key == "service":
            raw = target.read_bytes()
            text = raw.decode("utf-8")
            if is_service_patched(text):
                reverted = revert_service_patch_text(text)
                atomic_write_text(target, reverted, newline=_detect_newline(raw))
                restored.append(rel)

    restored.extend(script_session_patch.apply(root, session_change))
    status = patch_status(root)
    status["restored"] = restored
    return status
