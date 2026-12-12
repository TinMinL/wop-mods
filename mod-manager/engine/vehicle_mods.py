"""Discovery, conflict detection, ZIP import/removal, and overlay collection for vehicle/weapon mods."""
from __future__ import annotations

import json
import re
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import scriptmod_core as sm
from common import (
    BUILTIN_VEHICLE_PACKAGES,
    CLIENT_BUILD_REL,
    ID_RE,
    MAX_PACKAGE_BYTES,
    WorkshopError,
    atomic_write_bytes,
    atomic_write_json,
    hash_package_dir,
    is_utc_later,
    read_applied_packages,
    read_json,
    safe_relative,
    utc_now,
    write_applied_packages,
)
from overlay_char import cached_wpcost_units
from overlay_vehicle_extras import VehicleExtras

MOD_CONFIG_STOCK_TEXT = '{\n  "apiVersion": 1,\n  "enabled": {}\n}\n'


def _infer_capabilities(manifest: dict[str, Any], mod_dir: Path) -> list[str]:
    declared = manifest.get("capabilities")
    caps = set(declared) if isinstance(declared, list) else set()
    if "vehicles" in manifest:
        caps.add("vehicle.variant")
        try:
            vehs = read_json(mod_dir / safe_relative(manifest["vehicles"]), [])
            if isinstance(vehs, list) and any(isinstance(v, dict) and "nativeFile" in v for v in vehs):
                caps.add("vehicle.native")
        except Exception:
            pass
    if manifest.get("nativeFiles"):
        caps.add("weapon.native")
    if manifest.get("weaponPresets") or manifest.get("loadouts"):
        caps.add("air.loadout")
    if manifest.get("wpcost"):
        caps.add("char.wpcost")
    if manifest.get("assets") or manifest.get("descriptor"):
        caps.add("vehicle.asset")
    if manifest.get("localization"):
        caps.add("localization")
    if manifest.get("mechanics"):
        caps.add("mechanic.scalar")
    return sorted(caps)


def _valid_mod_switches(enabled: dict[str, Any]) -> dict[str, bool]:
    # Invalid display rows may use a filename as their ID. WOP rejects the whole config
    # if any key is not a manifest ID, even when that row has been switched off.
    return {
        mod_id: selected for mod_id, selected in enabled.items()
        if isinstance(mod_id, str) and ID_RE.fullmatch(mod_id) and isinstance(selected, bool)
    }


def _read_mod_config(game_root: Path) -> dict[str, Any]:
    cfg_path = Path(game_root) / "Mod/config.json"
    if not cfg_path.is_file():
        return {"apiVersion": 1, "enabled": {}}
    raw = read_json(cfg_path, {})
    if not isinstance(raw, dict) or not isinstance(raw.get("enabled"), dict):
        return {"apiVersion": 1, "enabled": {}}
    return {"apiVersion": 1, "enabled": _valid_mod_switches(raw["enabled"])}


def write_mod_config(game_root: Path, enabled_map: dict[str, bool]) -> None:
    cfg_path = Path(game_root) / "Mod/config.json"
    clean = {mod_id: selected for mod_id, selected in sorted(_valid_mod_switches(enabled_map).items())
             if mod_id not in BUILTIN_VEHICLE_PACKAGES}
    atomic_write_json(cfg_path, {"apiVersion": 1, "enabled": clean})


def reset_stock_mod_config(game_root: Path) -> None:
    from common import atomic_write_bytes

    cfg_path = Path(game_root) / "Mod/config.json"
    atomic_write_bytes(cfg_path, MOD_CONFIG_STOCK_TEXT.encode("utf-8"))


def scan_vehicle_mods(game_root: Path) -> dict[str, Any]:
    root = Path(game_root).resolve()
    mod_root = root / "Mod"
    mod_root.mkdir(parents=True, exist_ok=True)
    cfg = _read_mod_config(root)
    enabled_cfg = cfg["enabled"]
    registry_path = root / "work/mod-runtime/registry.json"
    registry = read_json(registry_path, {})
    reg_mtime_utc = (
        datetime.fromtimestamp(registry_path.stat().st_mtime, timezone.utc).isoformat()
        if registry_path.is_file()
        else None
    )
    applied_doc = read_applied_packages(root)
    applied_vehicle = applied_doc.get("vehicle") or {}
    imported_vehicle = applied_doc.get("vehicleImported") or {}
    active_ids = set(registry.get("loaded", []) if isinstance(registry, dict) else [])
    report_errors: dict[str, str] = {}
    if isinstance(registry, dict):
        for r in registry.get("report") or []:
            if isinstance(r, dict) and r.get("id") and r.get("error"):
                report_errors[str(r["id"])] = str(r["error"])

    mods: list[dict[str, Any]] = []
    seen_ids: dict[str, list[str]] = {}

    for entry in sorted(mod_root.iterdir(), key=lambda p: p.name.casefold()):
        if not entry.is_dir():
            if entry.is_file() and entry.suffix.lower() == ".zip":
                # Surface stray Mod/*.zip cleanly so user knows mod_loader inspects them too
                pass
            else:
                continue
        manifest_path = entry / "mod.json"
        if entry.is_dir() and not manifest_path.is_file():
            continue

        row: dict[str, Any] = {
            "kind": "vehicle",
            "id": entry.name,
            "name": entry.name,
            "version": "",
            "description": "",
            "directory": str(entry),
            "sourceName": entry.name,
            "isBuiltin": False,
            "readOnly": False,
            "enabled": False,
            "active": False,
            "needsRebuild": False,
            "rebuildReason": "",
            "capabilities": [],
            "vehicles": [],
            "loadoutUnits": [],
            "wpcostUnits": [],
            "hasWpcost": False,
            "assetCount": 0,
            "nativeFileCount": 0,
            "weaponPresetCount": 0,
            "localizationCount": 0,
            "dependencies": [],
            "requires": {},
            "registryError": "",
            "error": "",
        }
        try:
            doc = read_json(manifest_path)
            if not isinstance(doc, dict) or doc.get("apiVersion") != 1:
                raise WorkshopError("mod.json 缺少合法的 apiVersion=1")
            mod_id = doc.get("id")
            if not isinstance(mod_id, str) or not ID_RE.fullmatch(mod_id):
                raise WorkshopError("mod.json id 非法")
            is_builtin = mod_id in BUILTIN_VEHICLE_PACKAGES
            default_enabled = bool(doc.get("defaultEnabled", True))
            enabled = True if is_builtin else bool(enabled_cfg.get(mod_id, default_enabled))
            caps = _infer_capabilities(doc, entry)

            vehicles_info: list[dict[str, Any]] = []
            if "vehicles" in doc:
                vehs = read_json(entry / safe_relative(doc["vehicles"]), [])
                if isinstance(vehs, list):
                    for v in vehs:
                        if isinstance(v, dict):
                            vehicles_info.append({
                                "id": str(v.get("id", "")),
                                "displayName": str(v.get("displayName", v.get("id", ""))),
                                "base": str(v.get("base", "")),
                                "battleRating": v.get("battleRating"),
                                "rank": v.get("rank"),
                                "hasFm": "fm" in v,
                                "model": v.get("model"),
                            })

            loadout_units = sorted(((doc.get("loadouts") or {}).get("units") or {}).keys())
            has_wpcost = isinstance(doc.get("wpcost"), str) and bool(doc.get("wpcost"))
            wpcost_units: list[str] = []
            if has_wpcost:
                wp_rel = safe_relative(doc["wpcost"])
                cached_units = cached_wpcost_units(root, entry / wp_rel)
                wpcost_units = cached_units if cached_units is not None else loadout_units

            mod_version = str(doc.get("version") or "")
            is_active = mod_id in active_ids
            needs_rebuild = False
            rebuild_reason = ""
            if enabled and not is_builtin and is_active:
                pkg_hash = hash_package_dir(entry)
                applied_meta = applied_vehicle.get(mod_id) if isinstance(applied_vehicle, dict) else None
                imported_meta = imported_vehicle.get(mod_id) if isinstance(imported_vehicle, dict) else None
                if isinstance(applied_meta, dict) and applied_meta.get("packageHash"):
                    applied_ver = str(applied_meta.get("version") or "")
                    if pkg_hash != applied_meta.get("packageHash") or mod_version != applied_ver:
                        needs_rebuild = True
                        if applied_ver and mod_version != applied_ver:
                            rebuild_reason = f"已覆盖导入新版（v{applied_ver} -> v{mod_version}），尚未写入游戏档案"
                        else:
                            rebuild_reason = f"已覆盖更新模组包内容（v{mod_version}），尚未写入游戏档案"
                elif isinstance(imported_meta, dict) and is_utc_later(imported_meta.get("importedUTC"), reg_mtime_utc):
                    needs_rebuild = True
                    rebuild_reason = f"已在最近一次应用后导入新版（v{mod_version}），尚未写入游戏档案"

            row.update({
                "id": mod_id,
                "name": str(doc.get("name") or mod_id),
                "version": mod_version,
                "description": str(doc.get("description") or ""),
                "isBuiltin": is_builtin,
                "readOnly": is_builtin,
                "enabled": enabled,
                "active": is_active and not needs_rebuild,
                "needsRebuild": needs_rebuild,
                "rebuildReason": rebuild_reason,
                "capabilities": caps,
                "vehicles": vehicles_info,
                "loadoutUnits": loadout_units,
                "hasWpcost": has_wpcost,
                "wpcostUnits": wpcost_units,
                "wpcostUnitsCached": has_wpcost and (cached_wpcost_units(root, entry / safe_relative(doc["wpcost"])) is not None),
                "assetCount": len(doc.get("assets") or []),
                "nativeFileCount": len(doc.get("nativeFiles") or []),
                "weaponPresetCount": len(doc.get("weaponPresets") or []),
                "localizationCount": len(doc.get("localization") or []),
                "dependencies": list(doc.get("dependencies") or []),
                "requires": dict(doc.get("requires") or {}) if isinstance(doc.get("requires"), dict) else {},
                "registryError": "" if mod_id in active_ids else report_errors.get(mod_id, ""),
            })
            seen_ids.setdefault(mod_id, []).append(entry.name)
        except Exception as exc:
            row["error"] = str(exc)
        mods.append(row)

    for m in mods:
        dups = seen_ids.get(m["id"], [])
        if len(dups) > 1 and not m["error"]:
            m["error"] = f"存在重复模组目录：{', '.join(dups)}"

    mods.sort(key=lambda m: (1 if m["isBuiltin"] else 0, not m["enabled"], m["id"]))
    return {"mods": mods, "configEnabled": enabled_cfg}


def inspect_vehicle_zip(zip_path: Path) -> dict[str, Any]:
    zp = Path(zip_path).resolve()
    if not zp.is_file() or zp.suffix.lower() != ".zip":
        raise WorkshopError(f"仅支持 .zip 文件：{zp}")

    with zipfile.ZipFile(zp) as zf:
        total_size = 0
        seen: set[str] = set()
        top_dirs: set[str] = set()
        for info in zf.infolist():
            if info.is_dir():
                continue
            rel = safe_relative(info.filename)
            if (info.external_attr >> 16) & 0xF000 == 0xA000:
                raise WorkshopError(f"ZIP 内包含符号链接：{rel}")
            key = rel.casefold()
            if key in seen:
                raise WorkshopError(f"ZIP 内包含重复路径：{rel}")
            seen.add(key)
            total_size += info.file_size
            if "/" in rel:
                top_dirs.add(rel.split("/", 1)[0])
        if total_size > MAX_PACKAGE_BYTES:
            raise WorkshopError("ZIP 解压大小超过 128 MiB 上限。")
        if "mod.json" not in zf.namelist():
            if len(top_dirs) == 1:
                only_dir = next(iter(top_dirs))
                if f"{only_dir}/mod.json" in zf.namelist():
                    raise WorkshopError(
                        f"ZIP 多套了一层目录（{only_dir}/mod.json）；单层安装包要求 mod.json 位于 ZIP 根目录。"
                    )
            raise WorkshopError("ZIP 根目录缺少 mod.json。")
        doc = json.loads(zf.read("mod.json").decode("utf-8-sig"))

    if not isinstance(doc, dict) or doc.get("apiVersion") != 1:
        raise WorkshopError("mod.json 缺少有效的 apiVersion=1。")
    mod_id = doc.get("id")
    if not isinstance(mod_id, str) or not ID_RE.fullmatch(mod_id):
        raise WorkshopError(f"mod.json id 非法：{mod_id!r}")
    if mod_id in BUILTIN_VEHICLE_PACKAGES:
        raise WorkshopError(f"模组 id {mod_id} 与游戏官方内置载具冲突，禁止覆盖。")
    if not isinstance(doc.get("version"), str) or not doc["version"]:
        raise WorkshopError("mod.json 缺少 version。")
    return {"id": mod_id, "name": str(doc.get("name") or mod_id), "version": doc["version"], "manifest": doc}


def import_vehicle_zip(game_root: Path, zip_path: Path) -> dict[str, Any]:
    root = Path(game_root).resolve()
    info = inspect_vehicle_zip(zip_path)
    mod_id = info["id"]
    mod_root = root / "Mod"
    mod_root.mkdir(parents=True, exist_ok=True)
    target_dir = mod_root / mod_id
    applied_doc = read_applied_packages(root)
    imported = applied_doc.setdefault("vehicleImported", {})
    previous = imported.get(mod_id, {})
    replaced = target_dir.exists()
    with tempfile.TemporaryDirectory(prefix=".import-", dir=mod_root) as temp:
        staging_dir = Path(temp) / "package"
        staging_dir.mkdir()
        with zipfile.ZipFile(zip_path) as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                rel = safe_relative(member.filename)
                dest = (staging_dir / rel).resolve()
                if not dest.is_relative_to(staging_dir.resolve()):
                    raise WorkshopError(f"ZIP 路径越界：{rel}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member) as src, dest.open("wb") as out:
                    shutil.copyfileobj(src, out)

        with sm.replace_package_directory(staging_dir, target_dir, previous.get("packageHash")) as (changed, digest):
            enabled_map = _read_mod_config(root)["enabled"]
            new_setting = mod_id not in enabled_map
            config_path = root / "Mod/config.json"
            if new_setting:
                old_config = config_path.read_bytes() if config_path.exists() else None
                enabled_map[mod_id] = False
                write_mod_config(root, enabled_map)
            if changed:
                imported[mod_id] = {
                    "version": info["version"],
                    "packageHash": digest,
                    "importedUTC": utc_now(),
                }
                try:
                    write_applied_packages(root, applied_doc)
                except BaseException:
                    if new_setting:
                        if old_config is None:
                            config_path.unlink(missing_ok=True)
                        else:
                            atomic_write_bytes(config_path, old_config)
                    raise

    row = next(m for m in scan_vehicle_mods(root)["mods"] if m["directory"] == str(target_dir))
    return {
        "kind": "vehicle",
        "id": mod_id,
        "name": info["name"],
        "version": info["version"],
        "replaced": replaced,
        "needsRebuild": row["needsRebuild"],
        "directory": str(target_dir),
    }


def remove_vehicle_mod(game_root: Path, mod_id: str) -> dict[str, Any]:
    root = Path(game_root).resolve()
    if mod_id in BUILTIN_VEHICLE_PACKAGES:
        raise WorkshopError(f"{mod_id} 为官方内置载具，禁止移除。")
    scan = scan_vehicle_mods(root)
    found = next((m for m in scan["mods"] if m["id"] == mod_id), None)
    if found is None:
        raise WorkshopError(f"未找到载具/武器模组：{mod_id}")
    if found["enabled"] or found["active"]:
        raise WorkshopError(f"模组 {mod_id} 仍处于启用/已构建状态，请先停用并点击“应用更改”后再移除。")
    target = Path(found["directory"]).resolve()
    if not target.is_relative_to((root / "Mod").resolve()):
        raise WorkshopError("待移除路径越界。")
    shutil.rmtree(target)
    cfg = _read_mod_config(root)
    if mod_id in cfg["enabled"]:
        cfg["enabled"].pop(mod_id, None)
        write_mod_config(root, cfg["enabled"])
    applied_doc = read_applied_packages(root)
    changed_applied = False
    for section in ("vehicle", "vehicleImported"):
        sec_map = applied_doc.get(section)
        if isinstance(sec_map, dict) and mod_id in sec_map:
            sec_map.pop(mod_id, None)
            changed_applied = True
    if changed_applied:
        write_applied_packages(root, applied_doc)
    return {"removed": mod_id, "kind": "vehicle"}


def archive_user_vehicle_mods(game_root: Path, archive_root: Path) -> list[str]:
    """Move non-builtin user Mod/<id> folders to archive_root for full-stock WtSynth prep."""
    root = Path(game_root).resolve()
    mod_root = root / "Mod"
    moved: list[str] = []
    if not mod_root.is_dir():
        return moved
    archive_root.mkdir(parents=True, exist_ok=True)
    for entry in sorted(mod_root.iterdir(), key=lambda p: p.name.casefold()):
        if not entry.is_dir():
            continue
        if entry.name.casefold() in BUILTIN_VEHICLE_PACKAGES or entry.name.casefold() == "examples":
            continue
        dest = archive_root / entry.name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(entry), str(dest))
        moved.append(entry.name)
    return moved


def _extract_dxp_tex_names(cache_path: Path) -> list[str]:
    if not cache_path.is_file():
        return []
    raw = cache_path.read_bytes()
    tokens = re.findall(rb"[A-Za-z0-9_./-]{4,}(?:\*\?[A-Za-z0-9_-]*)?", raw)
    out: set[str] = set()
    for t in tokens:
        s = t.decode("ascii", errors="ignore")
        base = s.split("*?", 1)[0].lower()
        if base.startswith(("ddsx", "q0-", "q1-")) or base in ("dxp2",):
            continue
        if len(base) >= 4:
            out.add(base)
    return sorted(out)


def _extract_grp_res_names(cache_path: Path) -> list[str]:
    if not cache_path.is_file():
        return []
    raw = cache_path.read_bytes()
    tokens = re.findall(rb"[a-z][a-z0-9_]{3,}(?:_char|_cockpit_char|_cockpit|_dmg\d*)", raw)
    return sorted({t.decode("ascii", errors="ignore").lower() for t in tokens})


def check_vehicle_conflicts(
    game_root: Path,
    target_enabled_ids: list[str],
    *,
    deep_wpcost: bool = False,
) -> dict[str, Any]:
    """Validate dependencies, file/unit targets, internal DXP/GRP asset names, and unit-level wpcost merge."""
    root = Path(game_root).resolve()
    scan = scan_vehicle_mods(root)
    by_id = {m["id"]: m for m in scan["mods"]}
    target_set = set(target_enabled_ids) | set(BUILTIN_VEHICLE_PACKAGES & set(by_id))

    errors: list[str] = []
    warnings: list[str] = []
    wpcost_owners: dict[str, str] = {}
    native_owners: dict[str, str] = {}
    unit_owners: dict[str, str] = {}
    tex_owners: dict[str, str] = {}
    grp_owners: dict[str, str] = {}
    wpcost_mods: list[str] = []

    for mod_id in sorted(target_set):
        row = by_id.get(mod_id)
        if row is None:
            errors.append(f"要启用的模组不存在：{mod_id}")
            continue
        if row["error"]:
            errors.append(f"模组 {mod_id} 清单有误：{row['error']}")
            continue
        for dep in row["dependencies"]:
            if dep not in target_set:
                errors.append(f"模组 {mod_id} 缺少已启用的前置依赖：{dep}")

        pkg_dir = Path(row["directory"])
        doc = read_json(pkg_dir / "mod.json", {})

        # Vehicle IDs + FM targets
        for v in row["vehicles"]:
            uid = v["id"]
            if uid in unit_owners:
                errors.append(f"载具 ID 冲突：{uid} 同时被 {unit_owners[uid]} 与 {mod_id} 声明。")
            unit_owners[uid] = mod_id
            if v.get("hasFm"):
                vehs = read_json(pkg_dir / safe_relative(doc["vehicles"]), [])
                for raw_v in vehs:
                    if isinstance(raw_v, dict) and raw_v.get("id") == uid and "fm" in raw_v:
                        fm_tgt = "gamedata/flightmodels/fm/" + Path(safe_relative(raw_v["fm"])).name
                        if fm_tgt in native_owners:
                            errors.append(f"气动文件冲突：{fm_tgt}（{native_owners[fm_tgt]} vs {mod_id}）")
                        native_owners[fm_tgt] = mod_id

        # weaponPresets / nativeFiles / loadouts / assets
        for wp in doc.get("weaponPresets") or []:
            tgt = safe_relative(wp["target"])
            if tgt in native_owners:
                errors.append(f"weaponPresets 目标冲突：{tgt}（{native_owners[tgt]} vs {mod_id}）")
            native_owners[tgt] = mod_id

        for nf in doc.get("nativeFiles") or []:
            tgt = safe_relative(nf["target"])
            if tgt in native_owners:
                errors.append(f"nativeFiles 目标冲突：{tgt}（{native_owners[tgt]} vs {mod_id}）")
            native_owners[tgt] = mod_id

        for lu in row["loadoutUnits"]:
            tgt = f"gamedata/flightmodels/{lu}.blk"
            if tgt in native_owners:
                errors.append(f"机身挂载文件冲突：{tgt}（{native_owners[tgt]} 与 {mod_id} 修改了同一架飞机 {lu}）")
            native_owners[tgt] = mod_id

        for asset in doc.get("assets") or []:
            tgt = "content/base/res/" + safe_relative(asset["target"])
            if tgt in native_owners:
                errors.append(f"模型资产目标冲突：{tgt}（{native_owners[tgt]} vs {mod_id}）")
            native_owners[tgt] = mod_id

            cache_rel = safe_relative(asset.get("cache", ""))
            cache_path = pkg_dir / cache_rel
            if asset.get("kind") == "texture":
                collided: list[str] = []
                for tex_name in _extract_dxp_tex_names(cache_path):
                    prev = tex_owners.get(tex_name)
                    if prev and prev != mod_id:
                        collided.append(f"{tex_name}({prev})")
                    else:
                        tex_owners[tex_name] = mod_id
                if collided:
                    sample = ", ".join(collided[:3])
                    errors.append(
                        f"内部贴图资源重名冲突：{mod_id} 与 {collided[0].split('(')[1].rstrip(')')} "
                        f"包含相同 DDSx 贴图（{sample}），同时启用会导致后加载方涂装被跳过！"
                    )
            elif asset.get("kind") == "model":
                collided_grp: list[str] = []
                for res_name in _extract_grp_res_names(cache_path):
                    prev = grp_owners.get(res_name)
                    if prev and prev != mod_id:
                        collided_grp.append(f"{res_name}({prev})")
                    else:
                        grp_owners[res_name] = mod_id
                if collided_grp:
                    sample = ", ".join(collided_grp[:3])
                    errors.append(
                        f"内部 3D 模型资源重名冲突：{mod_id} 与 {collided_grp[0].split('(')[1].rstrip(')')} "
                        f"包含相同 GRP 模型节点（{sample}），请仅启用其中之一。"
                    )

        # wpcost unit-level overlap check
        if row["hasWpcost"]:
            wpcost_mods.append(mod_id)
            if deep_wpcost:
                from overlay_char import inspect_wpcost_diff

                wp_path = pkg_dir / safe_relative(doc["wpcost"])
                units = inspect_wpcost_diff(root, wp_path)["touchedUnits"]
            else:
                units = row["wpcostUnits"] or row["loadoutUnits"]
            for u in units:
                if u in wpcost_owners:
                    errors.append(f"wpcost.blk 载具块冲突：{u} 同时被 {wpcost_owners[u]} 与 {mod_id} 修改")
                wpcost_owners[u] = mod_id

    if len(wpcost_mods) > 1 and not errors:
        warnings.append(
            f"将自动按载具块合并 {len(wpcost_mods)} 个模组的 wpcost.blk（{', '.join(wpcost_mods)}）。"
        )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "wpcostMerge": len(wpcost_mods) > 1,
        "wpcostMods": wpcost_mods,
    }


def collect_file_owners(game_root: Path, enabled_ids: list[str]) -> dict[str, tuple[str, list[str]]]:
    """Map generated aces target paths -> (mod_id, names) for SLIM_ZST nm index remapping."""
    root = Path(game_root).resolve()
    scan = scan_vehicle_mods(root)
    by_id = {m["id"]: m for m in scan["mods"]}
    ordered_ids = sorted(set(enabled_ids) | (BUILTIN_VEHICLE_PACKAGES & set(by_id)))
    catalog = (read_json(root / "data/unit-catalog.json", {}) or {}).get("units", {})

    owners: dict[str, tuple[str, list[str]]] = {}
    for mod_id in ordered_ids:
        row = by_id.get(mod_id)
        if not row or row["error"]:
            continue
        pkg_dir = Path(row["directory"])
        doc = read_json(pkg_dir / "mod.json", {})
        mod_names = [str(x) for x in (doc.get("names") or []) if isinstance(x, str)]

        if "vehicles" in doc:
            vehs = read_json(pkg_dir / safe_relative(doc["vehicles"]), [])
            if isinstance(vehs, list):
                for v in vehs:
                    if not isinstance(v, dict) or not v.get("id") or not v.get("base"):
                        continue
                    uid = str(v["id"])
                    base = str(v["base"])
                    sg = (catalog.get(base) or {}).get("shopGroup", "")
                    family = {
                        "army": "tankmodels",
                        "aviation": "flightmodels",
                        "helicopters": "flightmodels",
                        "ships": "ships",
                        "boats": "ships",
                    }.get(sg, "")
                    if family == "flightmodels":
                        owners[f"gamedata/flightmodels/{uid}.blk"] = (mod_id, mod_names)
                    elif family:
                        owners[f"gamedata/units/{family}/{uid}.blk"] = (mod_id, mod_names)
                    if isinstance(v.get("fm"), str):
                        fm_base = Path(safe_relative(v["fm"])).name
                        owners[f"gamedata/flightmodels/fm/{fm_base}"] = (mod_id, mod_names)

        for wp in doc.get("weaponPresets") or []:
            owners[safe_relative(wp["target"])] = (mod_id, mod_names)
        for nf in doc.get("nativeFiles") or []:
            owners[safe_relative(nf["target"])] = (mod_id, mod_names)
        for lu in ((doc.get("loadouts") or {}).get("units") or {}):
            owners[f"gamedata/flightmodels/{lu}.blk"] = (mod_id, mod_names)

    return owners


def collect_overlay_inputs(game_root: Path, enabled_ids: list[str]) -> dict[str, Any]:
    """Collect ordered overlay entries (wpcost, assets, descriptors, lang) for enabled mods."""
    root = Path(game_root).resolve()
    scan = scan_vehicle_mods(root)
    by_id = {m["id"]: m for m in scan["mods"]}
    ordered_ids = sorted(set(enabled_ids) | (BUILTIN_VEHICLE_PACKAGES & set(by_id)))

    wpcost_entries: list[tuple[str, Path]] = []
    assets: list[dict[str, str]] = []
    descriptors: list[Path] = []
    lang_entries: list[dict[str, str]] = []
    workshop = VehicleExtras()

    for mod_id in ordered_ids:
        row = by_id.get(mod_id)
        if not row or row["error"]:
            continue
        pkg_dir = Path(row["directory"])
        doc = read_json(pkg_dir / "mod.json", {})

        if "workshop" in doc:
            if "wpcost" in doc and isinstance(doc["workshop"], dict) and "wpcost" in doc["workshop"]:
                raise WorkshopError(f"模组 {mod_id} 不能同时声明完整价格表和新增价格块。")
            unit_ids = {unit["id"] for unit in row["vehicles"] if unit["id"].startswith("mod_")}
            workshop.add(mod_id, pkg_dir, doc["workshop"], unit_ids)

        if isinstance(doc.get("wpcost"), str) and doc["wpcost"]:
            wp_path = pkg_dir / safe_relative(doc["wpcost"])
            if not wp_path.is_file():
                raise WorkshopError(f"模组 {mod_id} 缺少 wpcost 文件：{doc['wpcost']}")
            wpcost_entries.append((mod_id, wp_path))

        for asset in doc.get("assets") or []:
            assets.append({
                "mod": mod_id,
                "kind": str(asset["kind"]),
                "target": safe_relative(asset["target"]),
                "source": str(pkg_dir / safe_relative(asset["source"])),
                "cache": str(pkg_dir / safe_relative(asset["cache"])),
            })

        if isinstance(doc.get("descriptor"), str) and doc["descriptor"]:
            desc_path = pkg_dir / safe_relative(doc["descriptor"])
            if not desc_path.is_file():
                raise WorkshopError(f"模组 {mod_id} 缺少 descriptor 文件：{doc['descriptor']}")
            descriptors.append(desc_path)

        for loc in doc.get("localization") or []:
            if not isinstance(loc, dict) or not isinstance(loc.get("path"), str) or not isinstance(loc.get("source"), str):
                raise WorkshopError(f"模组 {mod_id} 的 localization 条目格式错误。")
            lang_entries.append({
                "mod": mod_id,
                "path": safe_relative(loc["path"]),
                "source": str(pkg_dir / safe_relative(loc["source"])),
            })

    workshop.validate_build(root)
    return {
        "wpcost": wpcost_entries,
        "assets": assets,
        "descriptors": descriptors,
        "lang": lang_entries,
        "workshop": workshop,
    }
