"""Bridge between Unified WOP Workshop and embedded scriptmod_core."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import scriptmod_core as sm
from common import WorkshopError, emit_progress


def _with_progress_hook(fn, stage: str, step: int, total: int):
    orig_progress = sm._progress
    sm._progress = lambda msg: emit_progress(stage, step, total, msg)
    try:
        return fn()
    finally:
        sm._progress = orig_progress


def scan_script_mods(game_root: Path) -> dict[str, Any]:
    root = Path(game_root).resolve()
    report = sm.inventory_report(root, projects_dir=root / "__no_external_projects__")
    mods: list[dict[str, Any]] = []
    for m in report.get("mods", []):
        pkg_dir = Path(m["installedPath"]) if m.get("installedPath") else None
        archives: list[str] = []
        patch_count = 0
        manifest: dict[str, Any] = {}
        if pkg_dir and (pkg_dir / "script_mod.json").is_file():
            try:
                manifest = json.loads((pkg_dir / "script_mod.json").read_text("utf-8-sig"))
                arcs = set()
                for key in ("addFiles", "textPatches", "blkAppendBlocks"):
                    for entry in manifest.get(key) or []:
                        arcs.add(str(entry.get("archive", "aces")))
                        patch_count += 1
                archives = sorted(arcs)
            except Exception:
                pass

        needs_rebuild = bool(m.get("needsRebuild", False))
        rebuild_reason = str(m.get("rebuildReason") or "")
        enabled_flag = bool(m.get("enabled", False))
        mods.append({
            "kind": "script",
            "id": m["id"],
            "name": m["name"],
            "version": m["version"],
            "clientVersion": m.get("clientVersion", ""),
            "versionCompatible": bool(m.get("versionCompatible", True)),
            "priority": m.get("priority", 100),
            "description": m.get("description", ""),
            "directory": m.get("installedPath") or "",
            "isBuiltin": False,
            "readOnly": False,
            "installed": bool(m.get("installed", True)),
            "enabled": enabled_flag,
            "active": enabled_flag and not needs_rebuild,
            "needsRebuild": needs_rebuild,
            "rebuildReason": rebuild_reason,
            "installedUTC": m.get("installedUTC"),
            "appliedVersion": str(m.get("appliedVersion") or ""),
            "archives": archives,
            "patchCount": patch_count,
            "dependencies": list(manifest.get("dependencies") or []),
            "conflicts": list(manifest.get("conflicts") or []),
            "hasRuntimeConfig": bool(m.get("hasRuntimeConfig")),
            "runtimeConfigPath": m.get("runtimeConfigPath"),
            "runtimeConfigExists": bool(m.get("runtimeConfigExists")),
            "defaultConfigPath": m.get("defaultConfigPath"),
            "error": "",
        })
    return {
        "mods": mods,
        "baselineInitialized": bool(report.get("baselineInitialized")),
        "lastApplyUTC": report.get("lastApplyUTC"),
        "warnings": list(report.get("discoveryWarnings") or []),
    }


def import_script_zip(game_root: Path, source_path: Path) -> dict[str, Any]:
    root = Path(game_root).resolve()
    try:
        with sm._runtime_lock(root):
            res = sm.install_mod(root, Path(source_path).resolve())
            row = next(m for m in scan_script_mods(root)["mods"] if m["id"] == res["id"])
    except sm.ScriptModError as exc:
        raise WorkshopError(str(exc)) from exc
    return {
        "kind": "script",
        "id": res["id"],
        "name": res["name"],
        "version": res["version"],
        "replaced": res["replaced"],
        "needsRebuild": row["needsRebuild"],
        "directory": str(root / sm.RUNTIME_SUBDIR / "packages" / res["id"]),
    }


def remove_script_mod(game_root: Path, mod_id: str) -> dict[str, Any]:
    root = Path(game_root).resolve()
    scan = scan_script_mods(root)
    found = next((m for m in scan["mods"] if m["id"] == mod_id), None)
    if found is None:
        raise WorkshopError(f"未找到脚本模组：{mod_id}")
    if found["enabled"]:
        raise WorkshopError(f"脚本模组 {mod_id} 处于启用状态，请先停用并点击“应用更改”后再移除。")
    try:
        return sm.remove_mod(root, mod_id, force=False, no_process_check=True)
    except sm.ScriptModError as exc:
        raise WorkshopError(str(exc)) from exc


def reset_runtime_config(game_root: Path, mod_id: str) -> dict[str, Any]:
    root = Path(game_root).resolve()
    scan = scan_script_mods(root)
    found = next((m for m in scan["mods"] if m["id"] == mod_id), None)
    if found is None or not found.get("hasRuntimeConfig"):
        raise WorkshopError(f"脚本模组 {mod_id} 没有热配置文件。")
    default_path = Path(found["defaultConfigPath"]) if found.get("defaultConfigPath") else None
    target_path = Path(found["runtimeConfigPath"]) if found.get("runtimeConfigPath") else None
    if not default_path or not default_path.is_file() or not target_path:
        raise WorkshopError(f"找不到 {mod_id} 的默认配置模板。")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(default_path, target_path)
    return {"id": mod_id, "runtimeConfigPath": str(target_path), "reset": True}


def check_script_conflicts(game_root: Path, target_enabled_ids: list[str]) -> dict[str, Any]:
    scan = scan_script_mods(game_root)
    by_id = {m["id"]: m for m in scan["mods"]}
    target_set = set(target_enabled_ids)
    errors: list[str] = []
    for mod_id in target_enabled_ids:
        row = by_id.get(mod_id)
        if row is None:
            errors.append(f"要启用的脚本模组未安装：{mod_id}")
            continue
        if not row["versionCompatible"]:
            errors.append(f"脚本模组 {mod_id} 目标版本 ({row['clientVersion']}) 与当前客户端不匹配。")
        for dep in row["dependencies"]:
            if dep not in target_set:
                errors.append(f"脚本模组 {mod_id} 缺少已启用的前置依赖：{dep}")
        for conflict in row["conflicts"]:
            if conflict in target_set:
                errors.append(f"脚本模组 {mod_id} 与 {conflict} 互斥冲突。")
    return {"ok": len(errors) == 0, "errors": errors}


def check_compat_all(game_root: Path, mod_ids: list[str] | None = None) -> dict[str, Any]:
    root = Path(game_root).resolve()
    scan = scan_script_mods(root)
    results: list[dict[str, Any]] = []
    wanted = set(mod_ids) if mod_ids is not None else None
    for mod in scan["mods"]:
        if wanted is not None and mod["id"] not in wanted:
            continue
        src = Path(mod["directory"])
        if not src.is_dir():
            continue
        try:
            res = sm.check_compat(root, src)
            results.append(res)
        except sm.ScriptModError as exc:
            results.append({
                "id": mod["id"],
                "version": mod["version"],
                "compatible": False,
                "error": str(exc),
                "summary": {"bad": 1, "totalChecks": 0},
            })
    all_ok = all(r.get("compatible", False) for r in results)
    return {"allCompatible": all_ok, "count": len(results), "results": results}


def apply_script_layer(
    game_root: Path,
    enabled_ids: list[str],
    *,
    no_process_check: bool = False,
) -> dict[str, Any]:
    """Patch game/gui/base-aces and user_configs; ALWAYS defer v1.6 rebuild to Stage 3."""
    root = Path(game_root).resolve()
    ordered = sorted(set(enabled_ids))
    try:
        return _with_progress_hook(
            lambda: sm._apply_enabled_set(
                root,
                ordered,
                no_process_check=no_process_check,
                skip_v16_rebuild=True,
                reset_config=False,
            ),
            "script_layer",
            2,
            4,
        )
    except sm.ScriptModError as exc:
        raise WorkshopError(f"脚本模组叠加失败：{exc}") from exc


def verify_script_baseline(game_root: Path) -> dict[str, Any]:
    try:
        return sm.verify_installation(Path(game_root).resolve())
    except sm.ScriptModError as exc:
        raise WorkshopError(str(exc)) from exc
