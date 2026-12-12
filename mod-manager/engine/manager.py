"""Unified 4-stage atomic WOP Mod Workshop coordinator & CLI entry point."""
from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

# Ensure bundled engine directory is importable regardless of cwd
_ENGINE_DIR = Path(__file__).resolve().parent
if str(_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_ENGINE_DIR))

import aces_builder
import community_archives
import compat_patch
import diagnostics
import overlay_assets
import overlay_char
import offline_settings
import overlay_lang
import overlay_vehicle_extras
import script_bridge
import vehicle_mods
from common import (
    BUILTIN_VEHICLE_PACKAGES,
    CLIENT_BUILD_REL,
    WORKSHOP_REL,
    WorkshopError,
    atomic_copy,
    atomic_write_json,
    check_write_access,
    clear_last_error,
    detect_game_build,
    emit_progress,
    ensure_game_closed,
    game_python_exe,
    game_running,
    hash_package_dir,
    manager_lock,
    probe_resource_lock,
    read_applied_packages,
    read_json,
    record_last_error,
    repair_permissions,
    sha256_file,
    utc_now,
    validate_game_root,
    verify_free_notice_archive,
    write_applied_packages,
)

UNDO_REL = f"{WORKSHOP_REL}/undo/last.json"


def _detect_zip_kind(zip_path: Path) -> str:
    zp = Path(zip_path).resolve()
    if not zp.is_file() or zp.suffix.lower() != ".zip":
        raise WorkshopError(f"只支持导入 .zip 模组包：{zp}")
    with zipfile.ZipFile(zp) as zf:
        names = set(zf.namelist())
        if "mod.json" in names:
            return "vehicle"
        if "script_mod.json" in names:
            return "script"
        # Check for friendly double-nested hint on Mod API / ScriptLoader packs
        top_dirs = {n.split("/", 1)[0] for n in names if "/" in n}
        if len(top_dirs) == 1:
            d = next(iter(top_dirs))
            if f"{d}/mod.json" in names or f"{d}/script_mod.json" in names:
                raise WorkshopError(
                    f"ZIP 包多套了一层目录（{d}/...）；请使用根目录直接含 mod.json 或 script_mod.json 的单层 ZIP。"
                )
    return "community"


def _run_game_script(game_root: Path, rel_script: str) -> dict[str, Any]:
    root = Path(game_root).resolve()
    py_exe = game_python_exe(root)
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env.pop("PYTHONPATH", None)
    res = subprocess.run(
        [str(py_exe), "-B", "-X", "utf8", str(root / rel_script)],
        cwd=str(root),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if res.returncode != 0:
        detail = (res.stdout or "") + "\n" + (res.stderr or "")
        raise WorkshopError(f"执行 {rel_script} 失败（exit={res.returncode}）：\n{detail.strip()}")
    lines = [line.strip() for line in (res.stdout or "").splitlines() if line.strip()]
    if not lines:
        return {}
    try:
        return json.loads(lines[-1])
    except json.JSONDecodeError:
        return {"rawOutput": lines[-1]}


def verify_all(game_root: Path, *, check_free_notice: bool = True) -> dict[str, Any]:
    root = validate_game_root(game_root)
    build = detect_game_build(root)
    cb = read_json(root / CLIENT_BUILD_REL, {})

    if cb.get("modsFingerprint") == "scriptmod-pending":
        raise WorkshopError("校验失败：modsFingerprint 仍停留在 scriptmod-pending，aces.vromfs.bin 重建未完成。")

    archives: dict[str, dict[str, Any]] = {}
    pairs = [
        ("aces", "client/aces.vromfs.bin", cb.get("acesSHA256")),
        ("baseAces", build["baseAcesArchive"] or f"data/client-base/{build['clientVersion']}/aces.vromfs.bin", cb.get("resourceBuild", {}).get("baseAcesSHA256")),
        ("char", "client/char.vromfs.bin", cb.get("charSHA256")),
        ("lang", "client/lang.vromfs.bin", cb.get("langSHA256")),
        ("game", "client/game.vromfs.bin", cb.get("gameSHA256")),
        ("gui", "client/gui.vromfs.bin", cb.get("guiSHA256")),
    ]
    all_hash_ok = True
    for key, rel, expected in pairs:
        p = root / rel
        if not p.is_file():
            archives[key] = {"path": rel, "exists": False, "ok": False, "actual": "", "expected": expected or ""}
            all_hash_ok = False
            continue
        actual = sha256_file(p)
        exp = str(expected or "").lower()
        ok = (not exp) or (actual.lower() == exp)
        if not ok:
            all_hash_ok = False
        archives[key] = {"path": rel, "exists": True, "ok": ok, "actual": actual, "expected": exp}

    if not all_hash_ok:
        bad = [v["path"] for v in archives.values() if not v["ok"]]
        raise WorkshopError(f"档案哈希一致性校验失败：{', '.join(bad)}")

    # Verify registry fingerprint matches client-build.json
    registry = read_json(root / "work/mod-runtime/registry.json", {})
    reg_fp = str(registry.get("fingerprint", "none")) if isinstance(registry, dict) else "none"
    if cb.get("modsFingerprint", "none") != reg_fp:
        raise WorkshopError(
            f"modsFingerprint ({cb.get('modsFingerprint')}) 与 work/mod-runtime/registry.json ({reg_fp}) 不一致。"
        )

    # Verify 0.9.5+ builtin vehicles remain loaded when present on disk
    loaded = list(registry.get("loaded", []) if isinstance(registry, dict) else [])
    if build["is095Plus"]:
        for builtin in sorted(BUILTIN_VEHICLE_PACKAGES):
            if (root / "Mod" / builtin / "mod.json").is_file() and builtin not in loaded:
                raise WorkshopError(f"0.9.5+ 官方内置载具 {builtin} 未出现在已构建 registry 中。")

    # Verify free_notice_policy (including 0.9.5+ versionAnnouncementRequired) on gui.vromfs.bin
    free_notice_ok = True
    if check_free_notice:
        verify_free_notice_archive(root, root / "client/gui.vromfs.bin")

    patches = compat_patch.patch_status(root)
    return {
        "verified": True,
        "build": build,
        "modsFingerprint": reg_fp,
        "loadedPackages": loaded,
        "archives": archives,
        "freeNoticeVerified": free_notice_ok,
        "patches": patches,
    }


def scan(game_root: Path) -> dict[str, Any]:
    root = validate_game_root(game_root)
    build = detect_game_build(root)
    proc = game_running(root)
    access = check_write_access(root)
    patches = compat_patch.patch_status(root)
    veh_scan = vehicle_mods.scan_vehicle_mods(root)
    scr_scan = script_bridge.scan_script_mods(root)
    comm_scan = community_archives.scan_community_packs(root)
    lock_state = probe_resource_lock(root)

    undo_data = read_json(root / UNDO_REL)
    has_undo = isinstance(undo_data, dict) and "vehicleEnabled" in undo_data and "scriptEnabled" in undo_data

    # Lightweight non-mutating archive hash health check
    cb = read_json(root / CLIENT_BUILD_REL, {})
    archive_health: list[dict[str, Any]] = []
    for label, rel, cb_key in (
        ("aces.vromfs.bin", "client/aces.vromfs.bin", cb.get("acesSHA256")),
        ("base-aces", build["baseAcesArchive"] or f"data/client-base/{build['clientVersion']}/aces.vromfs.bin", (cb.get("resourceBuild") or {}).get("baseAcesSHA256")),
        ("char.vromfs.bin", "client/char.vromfs.bin", cb.get("charSHA256")),
        ("lang.vromfs.bin", "client/lang.vromfs.bin", cb.get("langSHA256")),
        ("game.vromfs.bin", "client/game.vromfs.bin", cb.get("gameSHA256")),
        ("gui.vromfs.bin", "client/gui.vromfs.bin", cb.get("guiSHA256")),
    ):
        p = root / rel
        if not p.is_file():
            archive_health.append({"name": label, "path": rel, "ok": False, "status": "缺失", "actualSHA256": ""})
        else:
            try:
                actual = sha256_file(p)
                exp = str(cb_key or "").lower()
                ok = (not exp) or (actual.lower() == exp)
                archive_health.append({
                    "name": label,
                    "path": rel,
                    "ok": ok,
                    "status": "一致" if ok else "哈希不匹配",
                    "actualSHA256": actual,
                })
            except OSError as exc:
                archive_health.append({"name": label, "path": rel, "ok": False, "status": f"不可读: {exc}", "actualSHA256": ""})

    return {
        "build": build,
        "process": proc,
        "access": access,
        "lockState": lock_state,
        "patches": patches,
        "vehicleMods": veh_scan["mods"],
        "scriptMods": scr_scan["mods"],
        "communityMods": comm_scan["mods"],
        "scriptBaselineInitialized": scr_scan["baselineInitialized"],
        "lastScriptApplyUTC": scr_scan["lastApplyUTC"],
        "hasUndo": has_undo,
        "undoInfo": {"savedUTC": undo_data.get("savedUTC")} if has_undo else None,
        "archives": archive_health,
    }


def plan_apply(
    game_root: Path,
    vehicle_enabled_ids: list[str],
    script_enabled_ids: list[str],
    *,
    deep_wpcost: bool = False,
) -> dict[str, Any]:
    root = validate_game_root(game_root)
    veh_check = vehicle_mods.check_vehicle_conflicts(root, vehicle_enabled_ids, deep_wpcost=deep_wpcost)
    scr_check = script_bridge.check_script_conflicts(root, script_enabled_ids)
    return {
        "ok": veh_check["ok"] and scr_check["ok"],
        "errors": veh_check["errors"] + scr_check["errors"],
        "warnings": veh_check["warnings"],
        "wpcostMerge": veh_check["wpcostMerge"],
        "wpcostMods": veh_check["wpcostMods"],
    }


def _current_enabled_sets(root: Path) -> tuple[list[str], list[str], list[str]]:
    veh_scan = vehicle_mods.scan_vehicle_mods(root)
    scr_scan = script_bridge.scan_script_mods(root)
    comm_scan = community_archives.scan_community_packs(root)
    v_ids = sorted(m["id"] for m in veh_scan["mods"] if m["enabled"] and not m["isBuiltin"] and not m["error"])
    s_ids = sorted(m["id"] for m in scr_scan["mods"] if m["enabled"])
    c_ids = sorted(m["id"] for m in comm_scan["mods"] if m["enabled"])
    return v_ids, s_ids, c_ids


def apply_all(
    game_root: Path,
    vehicle_enabled_ids: list[str],
    script_enabled_ids: list[str],
    community_enabled_ids: list[str] | None = None,
    *,
    no_process_check: bool = False,
    save_undo: bool = True,
    force_rebuild: bool = False,
) -> dict[str, Any]:
    root = validate_game_root(game_root)
    with manager_lock(root):
        try:
            ensure_game_closed(root, no_process_check=no_process_check)
            ensure_writable_err = check_write_access(root)
            if not ensure_writable_err["writable"]:
                from common import ensure_writable

                ensure_writable(root)

            veh_clean = sorted({str(x) for x in vehicle_enabled_ids if x not in BUILTIN_VEHICLE_PACKAGES})
            scr_clean = sorted({str(x) for x in script_enabled_ids})
            comm_clean = sorted({str(x) for x in (community_enabled_ids or [])})

            emit_progress("preflight", 0, 4, "正在执行依赖与 wpcost/纹理/挂载冲突预检...")
            precheck = plan_apply(root, veh_clean, scr_clean, deep_wpcost=True)
            if not precheck["ok"]:
                raise WorkshopError("应用前冲突预检未通过：\n" + "\n".join(precheck["errors"]))

            overlays = vehicle_mods.collect_overlay_inputs(root, veh_clean)
            extras = overlays["workshop"]
            extra_plan = overlay_vehicle_extras.prepare(root, extras)

            if save_undo:
                prev_v, prev_s, prev_c = _current_enabled_sets(root)
                atomic_write_json(
                    root / UNDO_REL,
                    {
                        "schemaVersion": 1,
                        "savedUTC": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "vehicleEnabled": prev_v,
                        "scriptEnabled": prev_s,
                        "communityEnabled": prev_c,
                    },
                )

            # Stage 1: pin stock aces & apply minimal compat patches (idempotent)
            emit_progress("compat_patch", 1, 4, "步骤 1/4：检查并应用适用的最小兼容补丁（含海战舰队编制与击沉收益）...")
            aces_builder.pin_stock_aces(root)
            patch_res = compat_patch.ensure_patches(root, require_script_session=bool(scr_clean))

            # Stage 2: script + safe community overlays onto game, gui, base-aces (defer aces rebuild)
            emit_progress("script_layer", 2, 4, f"步骤 2/4：叠加脚本/AI ({len(scr_clean)}) 与社区归档 ({len(comm_clean)})...")
            script_res = script_bridge.apply_script_layer(root, scr_clean, no_process_check=no_process_check)
            comm_res = community_archives.apply_community_overlays(root, comm_clean)

            # Stage 3: vehicle/weapon Mod/config.json -> prepare -> rebuild_aces_in_memory -> char -> assets -> lang
            emit_progress("vehicle_layer", 3, 4, f"步骤 3/4：构建载具/挂载模组 ({len(veh_clean)} 个，含内置载具)...")
            scan_v = vehicle_mods.scan_vehicle_mods(root)
            any_vehicle_needs_rebuild = any(
                m["id"] in veh_clean and bool(m.get("needsRebuild"))
                for m in scan_v["mods"]
            )
            cfg_map = {
                mod["id"]: mod["id"] in veh_clean
                for mod in scan_v["mods"] if not mod["isBuiltin"] and not mod["error"]
            }
            vehicle_mods.write_mod_config(root, cfg_map)

            prep_res = _run_game_script(root, "tools/prepare_mods.py")
            loaded_set = set(prep_res.get("loaded", []))
            reg_doc = read_json(root / "work/mod-runtime/registry.json", {})
            report_map = {r.get("id"): r for r in (reg_doc.get("report") or []) if isinstance(r, dict)}
            missing_loaded = [mid for mid in veh_clean if mid not in loaded_set]
            if missing_loaded:
                details = "; ".join(f"{mid}: {report_map.get(mid, {}).get('error', '未知错误')}" for mid in missing_loaded)
                raise WorkshopError(f"prepare_mods 未能加载选中的模组：{details}")
            if detect_game_build(root)["is095Plus"]:
                for builtin in sorted(BUILTIN_VEHICLE_PACKAGES):
                    if (root / "Mod" / builtin / "mod.json").is_file() and builtin not in loaded_set:
                        err_txt = report_map.get(builtin, {}).get("error", "未出现在 loaded 列表")
                        raise WorkshopError(f"0.9.5+ 官方内置载具 {builtin} 加载失败：{err_txt}")

            file_owners = vehicle_mods.collect_file_owners(root, veh_clean)
            rebuild_res = aces_builder.rebuild_aces_in_memory(
                root,
                file_owners=file_owners,
                force_rebuild=force_rebuild or any_vehicle_needs_rebuild,
            )

            emit_progress("vehicle_layer", 3, 4, "正在合成 char (wpcost.blk) / 模型资产 / 本地化覆盖层...")
            char_res = overlay_char.apply_char(
                root, overlays["wpcost"], wpcost_additions=extras.wpcost, definitions=extras.definitions,
            )
            asset_res = overlay_assets.apply_assets(root, overlays["assets"], overlays["descriptors"])
            lang_res = overlay_lang.apply_lang(root, overlays["lang"])

            # Stage 4: unified integrity verification
            emit_progress("verify", 4, 4, "步骤 4/4：正在核验全部 6 份客户端档案与一致性校验...")
            verify_res = verify_all(root)
            extra_res = extra_plan.apply()

            applied_doc = read_applied_packages(root)
            mod_dirs = {m["id"]: Path(m["directory"]) for m in scan_v["mods"] if m.get("directory")}
            mod_vers = {m["id"]: str(m.get("version") or "") for m in scan_v["mods"]}
            apply_ts = utc_now()
            applied_doc["vehicle"] = {
                mid: {
                    "version": mod_vers.get(mid, ""),
                    "packageHash": hash_package_dir(mod_dirs[mid]),
                    "appliedUTC": apply_ts,
                }
                for mid in veh_clean
                if mid in mod_dirs
            }
            write_applied_packages(root, applied_doc)
            clear_last_error(root)

            return {
                "applied": True,
                "vehicleEnabled": veh_clean,
                "scriptEnabled": scr_clean,
                "communityEnabled": comm_clean,
                "warnings": precheck["warnings"],
                "patch": patch_res,
                "script": script_res,
                "community": comm_res,
                "prepare": prep_res,
                "rebuild": rebuild_res,
                "char": char_res,
                "assets": asset_res,
                "lang": lang_res,
                "vehicleExtras": extra_res,
                "verify": verify_res,
            }
        except Exception as exc:
            record_last_error(root, "apply", str(exc))
            raise


def undo_last(game_root: Path, *, no_process_check: bool = False) -> dict[str, Any]:
    root = validate_game_root(game_root)
    undo_data = read_json(root / UNDO_REL)
    if not isinstance(undo_data, dict) or "vehicleEnabled" not in undo_data or "scriptEnabled" not in undo_data:
        raise WorkshopError("当前没有可撤销的历史快照。")
    v_ids = list(undo_data["vehicleEnabled"])
    s_ids = list(undo_data["scriptEnabled"])
    c_ids = list(undo_data.get("communityEnabled") or [])
    res = apply_all(root, v_ids, s_ids, c_ids, no_process_check=no_process_check, save_undo=True)
    res["undone"] = True
    return res


def restore_clean(
    game_root: Path,
    *,
    mode: str = "disable-all",
    no_process_check: bool = False,
) -> dict[str, Any]:
    """Restore clean state.
    - disable-all: disable user vehicle & script mods, keep Mod/<id> folders & keep service.py login guard.
    - full-stock: archive non-builtin Mod/ folders, reset stock Mod/config.json (39B LF), restore all overlays AND revert all 3 patched files for WtSynth upgrades.
    """
    if mode not in ("disable-all", "full-stock"):
        raise WorkshopError(f"未知还原模式：{mode}")

    root = validate_game_root(game_root)
    with manager_lock(root):
        ensure_game_closed(root, no_process_check=no_process_check)
        from common import ensure_writable

        ensure_writable(root)
        extra_plan = overlay_vehicle_extras.prepare(root, overlay_vehicle_extras.VehicleExtras())
        emit_progress("restore", 1, 4, "正在停用所有用户脚本/社区模组并恢复游戏基础档案...")
        script_res = script_bridge.apply_script_layer(root, [], no_process_check=no_process_check)
        community_archives.apply_community_overlays(root, [])

        emit_progress("restore", 2, 4, "正在恢复 char / 模型资产 / 本地化原版基线...")
        char_changed = overlay_char.restore_char(root)
        asset_changed = overlay_assets.restore_assets(root)
        lang_changed = overlay_lang.restore_lang(root)

        archived_mods: list[str] = []
        if mode == "full-stock":
            stamp = time.strftime("%Y%m%d-%H%M%S")
            archive_dir = root / WORKSHOP_REL / "archived-mods" / stamp
            archived_mods = vehicle_mods.archive_user_vehicle_mods(root, archive_dir)
            vehicle_mods.reset_stock_mod_config(root)
        else:
            scan_v = vehicle_mods.scan_vehicle_mods(root)
            cfg_map = {mod["id"]: False for mod in scan_v["mods"] if not mod["isBuiltin"] and not mod["error"]}
            vehicle_mods.write_mod_config(root, cfg_map)

        emit_progress("restore", 3, 4, "正在重建内置载具基线 aces.vromfs.bin...")
        prep_res = _run_game_script(root, "tools/prepare_mods.py")
        rebuild_res = aces_builder.rebuild_aces_in_memory(root)

        # For full-stock on 0.9.5+, ensure Mod/config.json stays exact 39-byte LF stock
        if mode == "full-stock":
            vehicle_mods.reset_stock_mod_config(root)

        emit_progress("restore", 4, 4, "正在还原补丁文件并校验纯净状态...")
        patch_res = compat_patch.restore_patches(root, keep_service_guard=(mode == "disable-all"))
        verify_res = verify_all(root)
        extra_res = extra_plan.apply()

        applied_doc = read_applied_packages(root)
        applied_doc["vehicle"] = {}
        if mode == "full-stock":
            applied_doc["vehicleImported"] = {}
        write_applied_packages(root, applied_doc)

        return {
            "mode": mode,
            "archivedMods": archived_mods,
            "script": script_res,
            "charRestored": char_changed,
            "assetsRestored": asset_changed,
            "langRestored": lang_changed,
            "vehicleExtras": extra_res,
            "prepare": prep_res,
            "rebuild": rebuild_res,
            "patches": patch_res,
            "verify": verify_res,
        }


def import_zips(game_root: Path, zip_paths: list[Path]) -> dict[str, Any]:
    root = validate_game_root(game_root)
    imported: list[dict[str, Any]] = []
    with manager_lock(root):
        for zp in zip_paths:
            kind = _detect_zip_kind(zp)
            if kind == "vehicle":
                imported.append(vehicle_mods.import_vehicle_zip(root, zp))
            elif kind == "script":
                imported.append(script_bridge.import_script_zip(root, zp))
            else:
                imported.append(community_archives.import_community_zip(root, zp))
    return {"imported": imported}


_DEFAULT_WT_CLOG_XOR_KEY = (
    130, 135, 151, 64, 141, 139, 70, 11, 187, 115, 148, 3, 229, 179, 131, 83,
    105, 107, 131, 218, 149, 175, 74, 35, 135, 229, 151, 172, 36, 88, 175, 54,
    78, 225, 90, 249, 241, 1, 75, 177, 173, 182, 76, 76, 250, 116, 40, 105,
    194, 139, 17, 23, 213, 182, 71, 206, 179, 183, 205, 85, 254, 249, 193, 36,
    255, 174, 144, 46, 73, 108, 78, 9, 146, 129, 78, 103, 188, 107, 156, 222,
    177, 15, 104, 186, 139, 128, 68, 5, 135, 94, 243, 78, 254, 9, 151, 50,
    192, 173, 159, 233, 187, 253, 77, 6, 145, 80, 137, 110, 224, 232, 238, 153,
    83, 0, 60, 166, 184, 34, 65, 50, 177, 189, 245, 40, 80, 224, 114, 174,
)


def _find_clog_xor_key(root: Path) -> list[int]:
    for candidate in (
        root / "work/clog-decrypter-reference.py",
        root.parent / "WarThunderOffline/work/clog-decrypter-reference.py",
    ):
        if not candidate.is_file():
            continue
        try:
            tree = ast.parse(candidate.read_text(encoding="utf-8-sig"))
            for node in tree.body:
                if isinstance(node, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "xor_key" for t in node.targets
                ):
                    key = ast.literal_eval(node.value)
                    if isinstance(key, (list, tuple)) and len(key) == 128:
                        return list(key)
        except Exception:
            pass
    return list(_DEFAULT_WT_CLOG_XOR_KEY)


def decode_latest_clog(game_root: Path) -> dict[str, Any]:
    root = validate_game_root(game_root)
    log_dir = root / "client/.game_logs"
    if not log_dir.is_dir():
        return {"found": False, "path": "", "text": "", "message": "未找到 client/.game_logs 日志目录（尚未运行过新版客户端）。"}
    logs = sorted((p for p in log_dir.glob("*.clog") if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    if not logs:
        return {"found": False, "path": "", "text": "", "message": "client/.game_logs 目录下暂无 .clog 日志文件。"}

    latest = logs[0]
    raw_bytes = latest.read_bytes()
    head_sample = raw_bytes[:512]
    looks_plain = False
    if head_sample:
        try:
            decoded_head = head_sample.decode("utf-8")
            printable = sum(1 for ch in decoded_head if ch.isprintable() or ch in "\r\n\t")
            looks_plain = (printable / len(decoded_head)) >= 0.90
        except UnicodeDecodeError:
            looks_plain = False

    if looks_plain:
        text = raw_bytes.decode("utf-8", errors="ignore")
        decoded_via = "raw (plaintext)"
    else:
        xor_key = _find_clog_xor_key(root)
        klen = len(xor_key)
        text = bytes(b ^ xor_key[i % klen] for i, b in enumerate(raw_bytes)).decode("utf-8", errors="replace")
        decoded_via = "xor-key (in-memory)"

    return {
        "found": True,
        "path": str(latest),
        "modifiedUTC": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(latest.stat().st_mtime)),
        "sizeBytes": latest.stat().st_size,
        "decodedVia": decoded_via,
        "text": text,
    }


def clog_summary(game_root: Path, *, max_lines: int = 80) -> dict[str, Any]:
    decoded = decode_latest_clog(game_root)
    if not decoded.get("found"):
        return {
            "found": False,
            "path": "",
            "lines": [],
            "message": decoded.get("message", "未找到 .clog 日志文件。"),
        }

    keywords = (
        "script", "wpcost", "air_wingman", "naval_ai", "tald",
        "texname conflict", "not found", "error", "err ", "fail", "exception",
    )
    mod_prefix_rx = re.compile(r"(?<![a-z0-9_])mod_")
    matched = [
        line.strip()
        for line in decoded["text"].splitlines()
        if line.strip() and (mod_prefix_rx.search(line.lower()) or any(k in line.lower() for k in keywords))
    ]
    return {
        "found": True,
        "path": decoded["path"],
        "modifiedUTC": decoded["modifiedUTC"],
        "sizeBytes": decoded["sizeBytes"],
        "decodedVia": decoded["decodedVia"],
        "totalMatched": len(matched),
        "lines": matched[-max_lines:],
    }


def _parse_payload(args: argparse.Namespace) -> dict[str, Any]:
    if args.stdin_json:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    return {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wop-workshop-engine")
    parser.add_argument("--game-root", required=True, help="WOP game root directory")
    parser.add_argument("--stdin-json", action="store_true", help="Read JSON request parameters from stdin")
    parser.add_argument("--no-process-check", action="store_true", help="Skip aces.exe / port check (for isolated tests)")

    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scan")
    sub.add_parser("verify")
    sub.add_parser("check-compat")
    sub.add_parser("clog-summary")
    sub.add_parser("script-settings")
    sub.add_parser("save-script-settings")
    sub.add_parser("repair-acl")
    sub.add_parser("doctor")
    sub.add_parser("auto-repair")
    p_export = sub.add_parser("export-report")
    p_export.add_argument("--output", default="")
    sub.add_parser("undo")

    p_import = sub.add_parser("import")
    p_import.add_argument("zips", nargs="*", help="Zip package paths")

    p_remove = sub.add_parser("remove")
    p_remove.add_argument("--kind", choices=("vehicle", "script", "community"), default="vehicle")
    p_remove.add_argument("--id", required=False, default="")

    p_plan = sub.add_parser("plan")
    p_plan.add_argument("--vehicle", nargs="*", default=[])
    p_plan.add_argument("--script", nargs="*", default=[])
    p_plan.add_argument("--community", nargs="*", default=[])
    p_plan.add_argument("--deep-wpcost", action="store_true")

    p_apply = sub.add_parser("apply")
    p_apply.add_argument("--vehicle", nargs="*", default=[])
    p_apply.add_argument("--script", nargs="*", default=[])
    p_apply.add_argument("--community", nargs="*", default=None)

    p_restore = sub.add_parser("restore-clean")
    p_restore.add_argument("--mode", choices=("disable-all", "full-stock"), default="disable-all")

    p_reset_cfg = sub.add_parser("reset-config")
    p_reset_cfg.add_argument("--id", required=False, default="")

    args = parser.parse_args(argv)
    payload = _parse_payload(args)
    root = Path(args.game_root)

    try:
        if args.cmd == "scan":
            result = scan(root)
        elif args.cmd == "verify":
            result = verify_all(root)
        elif args.cmd == "check-compat":
            result = script_bridge.check_compat_all(root, payload.get("ids"))
        elif args.cmd == "script-settings":
            result = offline_settings.load(validate_game_root(root))
        elif args.cmd == "save-script-settings":
            result = offline_settings.save(validate_game_root(root), payload)
        elif args.cmd == "clog-summary":
            result = clog_summary(root)
        elif args.cmd == "repair-acl":
            result = repair_permissions(root)
        elif args.cmd == "doctor":
            result = diagnostics.run_doctor(root)
        elif args.cmd == "auto-repair":
            result = diagnostics.run_auto_repair(root, no_process_check=args.no_process_check)
        elif args.cmd == "export-report":
            out_raw = payload.get("output", args.output)
            result = diagnostics.export_report(root, Path(out_raw) if out_raw else None)
        elif args.cmd == "import":
            zips = [Path(p) for p in (payload.get("zips") or args.zips)]
            result = import_zips(root, zips)
        elif args.cmd == "remove":
            kind = payload.get("kind", args.kind)
            mod_id = payload.get("id", args.id)
            if kind == "vehicle":
                result = vehicle_mods.remove_vehicle_mod(root, mod_id)
            elif kind == "script":
                result = script_bridge.remove_script_mod(root, mod_id)
            else:
                result = community_archives.remove_community_pack(root, mod_id)
        elif args.cmd == "reset-config":
            mod_id = payload.get("id", args.id)
            result = script_bridge.reset_runtime_config(root, mod_id)
        elif args.cmd == "plan":
            v_ids = payload.get("vehicleEnabled", args.vehicle)
            s_ids = payload.get("scriptEnabled", args.script)
            deep = bool(payload.get("deepWpcost", args.deep_wpcost))
            result = plan_apply(root, v_ids, s_ids, deep_wpcost=deep)
        elif args.cmd == "apply":
            v_ids = payload.get("vehicleEnabled", args.vehicle)
            s_ids = payload.get("scriptEnabled", args.script)
            c_ids = payload.get("communityEnabled", args.community)
            result = apply_all(root, v_ids, s_ids, c_ids, no_process_check=args.no_process_check)
        elif args.cmd == "undo":
            result = undo_last(root, no_process_check=args.no_process_check)
        elif args.cmd == "restore-clean":
            mode = payload.get("mode", args.mode)
            result = restore_clean(root, mode=mode, no_process_check=args.no_process_check)
        else:
            raise WorkshopError(f"未知命令：{args.cmd}")

        sys.stdout.write(json.dumps({"ok": True, "data": result}, ensure_ascii=False) + "\n")
        return 0
    except Exception as exc:
        sys.stdout.write(
            json.dumps(
                {"ok": False, "error": str(exc), "errorType": type(exc).__name__},
                ensure_ascii=False,
            )
            + "\n"
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
