"""Active pitfall self-check (doctor), safe auto-repair, and privacy-redacted bug report generator."""
from __future__ import annotations

import getpass
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import aces_builder
import community_archives
import compat_patch
import overlay_assets
import script_bridge
import vehicle_mods
from common import (
    BUILTIN_VEHICLE_PACKAGES,
    CLIENT_BUILD_REL,
    LAST_ERROR_REL,
    WORKSHOP_REL,
    WorkshopError,
    atomic_write_json,
    atomic_write_text,
    check_write_access,
    detect_game_build,
    ensure_game_closed,
    game_running,
    manager_lock,
    probe_resource_lock,
    read_json,
    record_last_error,
    repair_permissions,
    safe_relative,
    sha256_file,
    validate_game_root,
    verify_free_notice_archive,
)

LEGACY_FRAMEWORK_FILES = (
    "backend/crew_qualifications.py",
    "backend/profile_progression.py",
    "backend/modes.py",
)
LEGACY_MARKERS = ("WOPModManager", "framework-patch", "wop_mod_manager")
MOD_CONFIG_STOCK_BYTES = b'{\n  "apiVersion": 1,\n  "enabled": {}\n}\n'

CLOG_PATTERNS = (
    ("blk_not_found", "缺少载具/模型 BLK", re.compile(r"BLK not found|no file on filePath", re.IGNORECASE)),
    ("texname_conflict", "DDSx 贴图重名冲突被跳过", re.compile(r"texname conflict", re.IGNORECASE)),
    ("weapon_preset_missing", "挂载预设索引失效或丢失", re.compile(r"Weapon preset .*not found", re.IGNORECASE)),
    ("deployment_rejected", "出击挂载被后端拒绝", re.compile(r"offline_deployment_failed|无效的载具挂载预设|无效的自定义挂载")),
    ("squirrel_error", "Squirrel 脚本运行异常", re.compile(r"AN ERROR HAS OCCURRED")),
    ("dx12_device_lost", "DX12 显卡超时重置或内存枯竭", re.compile(r"DXGI_ERROR_DEVICE_REMOVED|System commit pressure.*PANIC|Stall of \d{4,} ms")),
    ("weapon_slot_error", "载具挂点定义不匹配 [WeaponSlots]", re.compile(r"\[WeaponSlots\]")),
    ("sqrl_missing_file", "武器/SQRL 资源引用丢失", re.compile(r"SQRL no file on filePath", re.IGNORECASE)),
    ("dascript_error", "daScript 脚本编译/运行异常", re.compile(r"(dascript|das:).*\b(error|err|fail|failed|exception|fatal)\b", re.IGNORECASE)),
    ("fatal_or_assert", "致命错误或脚本崩溃", re.compile(r"FATAL ERROR|ASSERT|Traceback|KeyError", re.IGNORECASE)),
)


def _redact_text(text: str, game_root: Path) -> str:
    """Strip local OS usernames, absolute install paths, and Save account names before report export."""
    if not text:
        return text
    out = text
    root_str = str(Path(game_root).resolve())
    candidates = [
        (root_str, "<GAME_ROOT>"),
        (root_str.replace("\\", "/"), "<GAME_ROOT>"),
    ]
    user_prof = os.environ.get("USERPROFILE") or str(Path.home())
    if user_prof:
        candidates.append((user_prof, "<USER_PROFILE>"))
        candidates.append((user_prof.replace("\\", "/"), "<USER_PROFILE>"))
    for raw, repl in candidates:
        if raw:
            out = re.sub(re.escape(raw), repl, out, flags=re.IGNORECASE)

    # Replace Save/<account> segments (preserving filenames inside)
    out = re.sub(r"(Save[/\\])([^/\\\r\n\"'`,;]+)", r"\1<ACCOUNT>", out, flags=re.IGNORECASE)

    try:
        uname = getpass.getuser()
        if uname and len(uname) >= 3:
            out = re.sub(rf"(?i)\b{re.escape(uname)}\b", "<USER>", out)
    except Exception:
        pass
    return out


def _redact_obj(obj: Any, game_root: Path) -> Any:
    if isinstance(obj, str):
        return _redact_text(obj, game_root)
    if isinstance(obj, list):
        return [_redact_obj(x, game_root) for x in obj]
    if isinstance(obj, dict):
        return {k: _redact_obj(v, game_root) for k, v in obj.items()}
    return obj


def _open_vromfs_members(root: Path, arc_path: Path) -> dict[str, Any]:
    tools_dir = str(root / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import extract_resources  # noqa: F401
    from blk.binary import compose_names
    from vromfs.bin import BinFile
    from vromfs.vromfs import VromfsFile

    with BinFile(arc_path) as packed:
        with VromfsFile(packed) as arc:
            names = [m.as_posix() for m in arc.meta.names_data]
            out: dict[str, Any] = {"names": names, "nmNames": None, "dctx": None}
            if "nm" in names:
                nm_raw = arc.unpack_into(Path("nm")).getvalue()
                out["nmNames"] = list(compose_names(io.BytesIO(nm_raw), arc.dctx).names)
            return out


def _decode_slim_blk_text(root: Path, arc_path: Path, rel_paths: list[str]) -> dict[str, tuple[bool, str]]:
    tools_dir = str(root / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import extract_resources  # noqa: F401
    from blk.binary import compose_names, compose_partial_slim_zst
    from blk.text import StrictDialect, serialize as serialize_text
    from vromfs.bin import BinFile
    from vromfs.vromfs import VromfsFile
    from zstandard import ZstdDecompressor

    results: dict[str, tuple[bool, str]] = {}
    with BinFile(arc_path) as packed:
        with VromfsFile(packed) as arc:
            member_set = {m.as_posix() for m in arc.meta.names_data}
            if "nm" not in member_set:
                for rel in rel_paths:
                    results[rel] = (False, "aces.vromfs.bin 缺少 nm 名表")
                return results
            nm_names = list(compose_names(io.BytesIO(arc.unpack_into(Path("nm")).getvalue()), arc.dctx).names)
            for rel in rel_paths:
                if rel not in member_set:
                    results[rel] = (False, "归档内缺少该文件")
                    continue
                try:
                    raw = arc.unpack_into(Path(rel)).getvalue()
                    if raw and raw[0] in (4, 5):
                        dctx = arc.dctx if raw[0] == 5 else ZstdDecompressor()
                        sec = compose_partial_slim_zst(nm_names, io.BytesIO(raw[1:]), dctx)
                        buf = io.StringIO()
                        serialize_text(sec, buf, dialect=StrictDialect)
                        results[rel] = (True, buf.getvalue())
                    else:
                        results[rel] = (True, raw.decode("utf-8", errors="replace"))
                except Exception as exc:
                    results[rel] = (False, f"SLIM_ZST 解析异常: {exc}")
    return results


def _collect_save_owned_units(root: Path) -> tuple[int, dict[str, list[str]]]:
    """Read-only inspect Save/*/profile.json using anonymized labels ('存档 #1', ...)."""
    save_dir = root / "Save"
    if not save_dir.is_dir():
        return 0, {}
    save_folders = sorted((p for p in save_dir.iterdir() if p.is_dir()), key=lambda p: p.name.casefold())
    owned_by_save: dict[str, list[str]] = {}
    for idx, folder in enumerate(save_folders, 1):
        prof_path = folder / "profile.json"
        if not prof_path.is_file():
            continue
        try:
            doc = read_json(prof_path, {})
            profile = doc.get("profile") if isinstance(doc, dict) and isinstance(doc.get("profile"), dict) else doc
            owned = profile.get("ownedUnits") if isinstance(profile, dict) else []
            mod_units = sorted({str(u) for u in (owned or []) if isinstance(u, str) and u.startswith("mod_")})
            if mod_units:
                owned_by_save[f"存档 #{idx}"] = mod_units
        except Exception:
            owned_by_save[f"存档 #{idx}"] = ["<读取失败>"]
    return len(save_folders), owned_by_save


def _expected_asset_files(root: Path, enabled_veh: list[str]) -> set[str]:
    expected: set[str] = set()
    try:
        inputs = vehicle_mods.collect_overlay_inputs(root, enabled_veh)
        for a in inputs.get("assets") or []:
            expected.add(Path(a["target"]).name)
    except Exception:
        pass
    return expected


def _latest_build_mtime(root: Path) -> float:
    mtimes = []
    for rel in (CLIENT_BUILD_REL, "client/aces.vromfs.bin", "client/game.vromfs.bin"):
        p = root / rel
        if p.is_file():
            try:
                mtimes.append(p.stat().st_mtime)
            except OSError:
                pass
    return max(mtimes) if mtimes else 0.0


def _analyze_clog(root: Path) -> dict[str, Any]:
    import manager

    decoded = manager.decode_latest_clog(root)
    if not decoded.get("found"):
        return {
            "found": False,
            "isStale": False,
            "path": "",
            "decodedVia": "",
            "modifiedUTC": "",
            "categories": {},
            "categoryCounts": {},
            "totalMatched": 0,
            "lines": [],
        }

    clog_path = Path(decoded["path"])
    try:
        clog_mtime = clog_path.stat().st_mtime
    except OSError:
        clog_mtime = 0.0
    build_mtime = _latest_build_mtime(root)
    is_stale = bool(build_mtime > 0 and clog_mtime > 0 and clog_mtime < (build_mtime - 2.0))

    full_text = decoded.get("text") or ""
    keywords = (
        "script", "wpcost", "air_wingman", "naval_ai", "tald",
        "texname conflict", "not found", "error", "err ", "fail", "exception",
        "offline_deployment_failed", "dxgi_error_device_removed", "weaponslots",
    )
    mod_prefix_rx = re.compile(r"(?<![a-z0-9_])mod_")

    category_counts: dict[str, int] = {}
    head_samples: dict[str, list[str]] = {}
    tail_samples: dict[str, list[str]] = {}
    matched_lines: list[str] = []

    for raw_line in full_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        low = line.lower()
        line_matched_pattern = False
        for cid, _label, rx in CLOG_PATTERNS:
            if rx.search(line):
                line_matched_pattern = True
                category_counts[cid] = category_counts.get(cid, 0) + 1
                hs = head_samples.setdefault(cid, [])
                if len(hs) < 2:
                    if line not in hs:
                        hs.append(line)
                else:
                    ts = tail_samples.setdefault(cid, [])
                    if line not in hs and line not in ts:
                        ts.append(line)
                        if len(ts) > 3:
                            ts.pop(0)
        if line_matched_pattern or mod_prefix_rx.search(low) or any(k in low for k in keywords):
            matched_lines.append(line)

    categories: dict[str, list[str]] = {}
    for cid in category_counts:
        merged = list(head_samples.get(cid) or [])
        for s in tail_samples.get(cid) or []:
            if s not in merged:
                merged.append(s)
        categories[cid] = merged[:5]

    return {
        "found": True,
        "isStale": is_stale,
        "path": str(clog_path),
        "decodedVia": decoded.get("decodedVia", ""),
        "modifiedUTC": decoded.get("modifiedUTC", ""),
        "categories": categories,
        "categoryCounts": category_counts,
        "totalMatched": len(matched_lines),
        "lines": matched_lines[-120:],
    }


def _inspect_dx12_rt_config(root: Path) -> dict[str, Any]:
    cfg_path = root / "client/config.blk"
    if not cfg_path.is_file():
        return {"exists": False, "driver": "", "isDx12": False, "rtFlags": []}
    raw = cfg_path.read_text("utf-8", errors="ignore")
    clean = "\n".join(ln.split("//", 1)[0] for ln in raw.splitlines())
    m_drv = re.search(r'(?mi)^\s*driver:t\s*=\s*"([^"]+)"', clean)
    driver = m_drv.group(1).strip() if m_drv else ""
    rt_flags: list[str] = []
    for key in ("enableRTSM", "RTAOQuality", "RTRQuality", "RTSMQuality", "RTQuality", "RTRTranslucentQuality"):
        m = re.search(rf'(?mi)^\s*{key}:t\s*=\s*"([^"]+)"', clean)
        if m and m.group(1).strip().lower() not in ("", "off", "none", "no", "false"):
            rt_flags.append(f"{key}={m.group(1).strip()}")
    for key in ("RTDecals", "RTRWater", "RTRTranslucent", "enableRT"):
        m = re.search(rf'(?mi)^\s*{key}:b\s*=\s*(\S+)', clean)
        if m and m.group(1).strip().lower() in ("yes", "true", "1"):
            rt_flags.append(f"{key}={m.group(1).strip()}")
    return {
        "exists": True,
        "driver": driver,
        "isDx12": driver.lower() == "dx12",
        "rtFlags": rt_flags,
    }


def _collect_large_dxp_assets(veh_scan: dict[str, Any], threshold_bytes: int = 10 * 1024 * 1024) -> list[str]:
    hits: list[str] = []
    for row in veh_scan.get("mods") or []:
        if not row.get("enabled") or row.get("isBuiltin") or row.get("error"):
            continue
        pkg_dir = Path(row["directory"])
        doc = read_json(pkg_dir / "mod.json", {}) or {}
        for asset in doc.get("assets") or []:
            if not isinstance(asset, dict):
                continue
            src = str(asset.get("source") or "")
            if not src.lower().endswith(".dxp.bin"):
                continue
            try:
                src_path = pkg_dir / safe_relative(src)
                if src_path.is_file() and src_path.stat().st_size >= threshold_bytes:
                    mb = src_path.stat().st_size / (1024.0 * 1024.0)
                    hits.append(f"{row['id']}: {src_path.name} ({mb:.1f} MB)")
            except Exception:
                pass
    return hits


def run_doctor(game_root: Path) -> dict[str, Any]:
    """Run all 14 read-only pitfall checks on game_root without mutating any game files."""
    root = validate_game_root(game_root)
    build = detect_game_build(root)
    proc = game_running(root)
    access = check_write_access(root)
    lock_state = probe_resource_lock(root)
    patches = compat_patch.patch_status(root)
    veh_scan = vehicle_mods.scan_vehicle_mods(root)
    scr_scan = script_bridge.scan_script_mods(root)
    comm_scan = community_archives.scan_community_packs(root)
    cb = read_json(root / CLIENT_BUILD_REL, {}) or {}
    reg_path = root / "work/mod-runtime/registry.json"
    registry = read_json(reg_path, {}) or {}
    last_err = read_json(root / LAST_ERROR_REL, None)
    if not isinstance(last_err, dict):
        last_err = None
    reg_report_errors: list[dict[str, str]] = []
    if isinstance(registry, dict):
        for r in registry.get("report") or []:
            if isinstance(r, dict) and r.get("error"):
                reg_report_errors.append({
                    "id": str(r.get("id") or r.get("source") or "?"),
                    "error": str(r.get("error") or ""),
                })
    catalog = (read_json(root / "data/unit-catalog.json", {}) or {}).get("units", {})

    enabled_veh = sorted(m["id"] for m in veh_scan["mods"] if m["enabled"] and not m["isBuiltin"] and not m["error"])
    active_user_mods_all = sorted(m["id"] for m in veh_scan["mods"] if not m["isBuiltin"])
    enabled_scr = sorted(m["id"] for m in scr_scan["mods"] if m["enabled"])

    checks: list[dict[str, Any]] = []

    def add_check(
        cid: str,
        title: str,
        status: str,
        summary: str,
        *,
        repairable: bool = False,
        details: list[str] | None = None,
        advice: str = "",
    ) -> None:
        checks.append({
            "id": cid,
            "title": title,
            "status": status,
            "repairable": repairable,
            "summary": summary,
            "details": list(details or []),
            "advice": advice,
        })

    # 1. Process / stale local backend check
    if proc["acesRunning"] or proc["backendListening"]:
        p_details = []
        if proc["acesRunning"]:
            p_details.append("检测到 aces.exe 正在运行")
        if proc["backendListening"]:
            p_details.append("检测到 43173 本地后端服务端口处于监听状态")
        add_check(
            "process_busy",
            "客户端进程与本地登录服务占用",
            "error",
            "游戏客户端或后台服务仍在运行（会锁死档案，且改完后端不会生效）",
            repairable=False,
            details=p_details,
            advice="请先彻底退出 WarThunderOffline / aces.exe 及启动器，再执行修复或应用更改。",
        )
    else:
        add_check("process_busy", "客户端进程与本地登录服务占用", "ok", "客户端与 43173 服务均处于空闲状态。")

    # 2. ACL write access & non-blocking lock probe
    if not access["writable"] or lock_state["locked"]:
        acl_details = [f"受阻路径：{p}" for p in access["blockedPaths"][:8]]
        if lock_state["locked"]:
            acl_details.append("work/mod-runtime/resource-build.lock 正被另一个重建进程持有")
        add_check(
            "acl_and_lock",
            "核心目录写权限 (ACL) 与资源锁",
            "error",
            "关键游戏档案不可写或资源锁被占用" if not access["writable"] else "资源锁正在被占用",
            repairable=not lock_state["locked"],
            details=acl_details,
            advice="点“修复权限与残留锁”或“尝试一键修复”；若普通权限受限，请点右上角【管理员模式重启】。",
        )
    elif lock_state["staleFile"]:
        add_check(
            "acl_and_lock",
            "核心目录写权限 (ACL) 与资源锁",
            "ok",
            "全部核心档案可写；检测到未加锁的 1 字节占位文件 resource-build.lock（正常残留，不阻塞构建）。",
            repairable=True,
            details=["msvcrt 文件锁已释放；如需消除占位文件可点“修复权限与残留锁”。"],
        )
    else:
        add_check("acl_and_lock", "核心目录写权限 (ACL) 与资源锁", "ok", "全部核心档案可写，无锁占用。")

    # Scan Save/* owned mod units (shared across check #3 & #11)
    save_count, owned_by_save = _collect_save_owned_units(root)
    active_reg_units = set((registry.get("units") or {}).keys()) if isinstance(registry, dict) else set()
    orphaned_save_units: list[str] = []
    for s_label, ulist in owned_by_save.items():
        missing = [u for u in ulist if u != "<读取失败>" and u not in catalog and u not in active_reg_units]
        if missing:
            orphaned_save_units.append(f"{s_label}: {', '.join(missing[:6])}")

    # 3. Service login KeyError guard (Bug 1)
    sv_item = patches["items"]["serviceGuard"]
    if not sv_item["patched"]:
        if orphaned_save_units:
            add_check(
                "service_login_guard",
                "本地登录服务停用载具容错 (Bug 1)",
                "error",
                "service.py 未打登录容错补丁，且玩家存档含当前未加载的 mod_* 载具，登录会直接报错",
                repairable=True,
                details=orphaned_save_units,
                advice="点击“尝试一键修复”为 service.py 补齐 3 处 .get() 容错（绝不删改 Save 存档）。",
            )
        elif active_user_mods_all:
            add_check(
                "service_login_guard",
                "本地登录服务停用载具容错 (Bug 1)",
                "warn",
                "service.py 尚未应用 3 行停用载具防爆补丁（未来停用载具 mod 后可能触发登录 KeyError）",
                repairable=True,
                advice="点“尝试一键修复”或任意应用一次更改即可自动打上保护。",
            )
        else:
            add_check("service_login_guard", "本地登录服务停用载具容错 (Bug 1)", "ok", "当前无未加载 mod 存档风险。")
    else:
        add_check("service_login_guard", "本地登录服务停用载具容错 (Bug 1)", "ok", "已启用 service.py 3 处缺失载具 .get() 防爆保护。")

    # Inspect live aces.vromfs.bin & other VROMFS early for checks #4, #6, #9
    aces_members: list[str] = []
    aces_path = root / "client/aces.vromfs.bin"
    aces_read_err = ""
    if aces_path.is_file():
        try:
            aces_members = _open_vromfs_members(root, aces_path)["names"]
        except Exception as exc:
            aces_read_err = str(exc)

    # 4. Mod loader aircraft BLK path check (Bug 7)
    ml_item = patches["items"]["modLoader"]
    misplaced_aircraft = [m for m in aces_members if m.startswith("gamedata/units/flightmodels/mod_") and m.endswith(".blk")]
    has_aviation_mod = any(
        (catalog.get(v.get("base", "")) or {}).get("shopGroup", "") in ("aviation", "helicopters")
        for row in veh_scan["mods"] if row["enabled"] for v in row.get("vehicles") or []
    )
    if misplaced_aircraft or (not ml_item["patched"] and has_aviation_mod):
        d4 = [f"错位文件: {x}" for x in misplaced_aircraft[:6]]
        if not ml_item["patched"]:
            d4.append("backend/mod_loader.py 未升级至 modloader-v2")
        add_check(
            "modloader_aircraft_path",
            "飞机/直升机 BLK 路径分流 (Bug 7)",
            "error",
            "检测到原版 modloader 飞机路径错位风险，进游戏会触发 FATAL ERROR BLK not found",
            repairable=True,
            details=d4,
            advice="点击“尝试一键修复”自动升级 modloader-v2 并内存重编 aces.vromfs.bin。",
        )
    elif not ml_item["patched"]:
        add_check(
            "modloader_aircraft_path",
            "飞机/直升机 BLK 路径分流 (Bug 7)",
            "warn",
            "backend/mod_loader.py 仍为原版或旧 v1 补丁（启用飞机 mod 前建议先升级至 v2）",
            repairable=True,
            advice="点击“尝试一键修复”可自动无损升级至 modloader-v2。",
        )
    else:
        add_check("modloader_aircraft_path", "飞机/直升机 BLK 路径分流 (Bug 7)", "ok", "modloader-v2 在位，飞机 BLK 路径分流正确且无错位文件。")

    # 5. Legacy v1.6 contamination & 39B Mod/config.json check (Bug 2 & 4)
    legacy_hits: list[str] = []
    if build["is095Plus"]:
        for rel in LEGACY_FRAMEWORK_FILES:
            fp = root / rel
            if fp.is_file():
                try:
                    txt = fp.read_text("utf-8", errors="ignore")
                    if any(mk in txt for mk in LEGACY_MARKERS):
                        legacy_hits.append(rel)
                except OSError:
                    pass
    cfg_path = root / "Mod/config.json"
    cfg_dirty_when_empty = False
    if len(enabled_veh) == 0 and cfg_path.is_file():
        try:
            cfg_dirty_when_empty = cfg_path.read_bytes() != MOD_CONFIG_STOCK_BYTES
        except OSError:
            pass
    has_legacy_bak_dir = (root / "work/mod-manager/framework-backups").is_dir()

    if legacy_hits:
        add_check(
            "legacy_v16_contamination",
            "0.9.5+ 过渡期 v1.6 框架污染与 WtSynth 净度 (Bug 2/4)",
            "error",
            "检测到面向旧 0.9.5 的 v1.6 框架补丁被覆盖进了 0.9.5+ 核心后端脚本",
            repairable=False,
            details=[f"含旧框架标记：{x}" for x in legacy_hits],
            advice="请参照排雷手册 Bug 2 从最早的原始备份或 WtSynth 完整性校验还原上述文件。",
        )
    elif cfg_dirty_when_empty:
        add_check(
            "legacy_v16_contamination",
            "0.9.5+ 过渡期 v1.6 框架污染与 WtSynth 净度 (Bug 2/4)",
            "warn",
            "当前未启用用户载具 Mod，但 Mod/config.json 非原版 39 字节 LF 空配置（可能影响 WtSynth 迁移）",
            repairable=True,
            advice="点击“尝试一键修复”即可重设为原版 39B LF 空配置。",
        )
    else:
        msg = "未发现旧版 v1.6 框架混装污染。"
        if has_legacy_bak_dir:
            msg += "（检测到遗留 work/mod-manager/framework-backups 备份目录，仅历史留档不影响运行）"
        add_check("legacy_v16_contamination", "0.9.5+ 过渡期 v1.6 框架污染与 WtSynth 净度 (Bug 2/4)", "ok", msg)

    # 6. Core 6 VROMFS SHA-256 + fingerprint + builtin + free_notice + nested *.vromfs.bin check
    arc_pairs = [
        ("aces.vromfs.bin", "client/aces.vromfs.bin", cb.get("acesSHA256")),
        ("base-aces", build["baseAcesArchive"] or f"data/client-base/{build['clientVersion']}/aces.vromfs.bin", (cb.get("resourceBuild") or {}).get("baseAcesSHA256")),
        ("char.vromfs.bin", "client/char.vromfs.bin", cb.get("charSHA256")),
        ("lang.vromfs.bin", "client/lang.vromfs.bin", cb.get("langSHA256")),
        ("game.vromfs.bin", "client/game.vromfs.bin", cb.get("gameSHA256")),
        ("gui.vromfs.bin", "client/gui.vromfs.bin", cb.get("guiSHA256")),
    ]
    arc_errs: list[str] = []
    if aces_read_err:
        arc_errs.append(f"aces.vromfs.bin 解包异常: {aces_read_err}")
    for label, rel, exp_sha in arc_pairs:
        ap = root / rel
        if not ap.is_file():
            arc_errs.append(f"缺失档案: {rel}")
            continue
        if exp_sha and sha256_file(ap).lower() != str(exp_sha).lower():
            arc_errs.append(f"哈希不一致: {rel}")
        try:
            mnames = aces_members if label == "aces.vromfs.bin" and aces_members else _open_vromfs_members(root, ap)["names"]
            nested = [n for n in mnames if n.endswith(".vromfs.bin") and not n.startswith("idx/")]
            if nested:
                arc_errs.append(f"{rel} 内部发现非法嵌套归档成员: {', '.join(nested[:3])}")
        except Exception as exc:
            arc_errs.append(f"{rel} 结构读取失败: {exc}")

    reg_fp = str(registry.get("fingerprint", "none")) if isinstance(registry, dict) else "none"
    if cb.get("modsFingerprint") == "scriptmod-pending":
        arc_errs.append("modsFingerprint 停留在 scriptmod-pending（上次重建未收尾）")
    elif cb.get("modsFingerprint") == "repair-pending":
        arc_errs.append("modsFingerprint 停留在 repair-pending（上次自动修复中途被报错中断）")
    elif cb.get("modsFingerprint", "none") != reg_fp:
        arc_errs.append("client-build.json 指纹与 registry.json 不一致")
    if last_err and last_err.get("error"):
        arc_errs.append(f"最近一次应用/修复报错 ({last_err.get('action', '')}): {str(last_err['error'])[:260]}")

    if build["is095Plus"]:
        loaded_list = list(registry.get("loaded", []) if isinstance(registry, dict) else [])
        for bi in sorted(BUILTIN_VEHICLE_PACKAGES):
            if (root / "Mod" / bi / "mod.json").is_file() and bi not in loaded_list:
                arc_errs.append(f"0.9.5+ 内置载具 {bi} 未载入 registry")

    if (root / "tools/free_notice_policy.py").is_file() and (root / "client/gui.vromfs.bin").is_file():
        try:
            verify_free_notice_archive(root, root / "client/gui.vromfs.bin")
        except Exception as exc:
            arc_errs.append(f"gui 免费声明/版本公告红线校验未通过: {exc}")

    if arc_errs:
        add_check(
            "archive_integrity_and_nested",
            "核心 VROMFS 一致性、内置载具与嵌套归档校验",
            "error",
            f"发现 {len(arc_errs)} 项档案一致性或结构异常",
            repairable=True,
            details=arc_errs,
            advice="点击“尝试一键修复”重新同步并核验 6 份客户端档案。",
        )
    else:
        add_check(
            "archive_integrity_and_nested",
            "核心 VROMFS 一致性、内置载具与嵌套归档校验",
            "ok",
            "6 份 VROMFS 哈希、指纹、内置 m1agds/zbd100 与免费声明均校验通过，无嵌套归档。",
        )

    # 7. grp_hdr .dxp.dxp.bincache.bin naming & orphan mod_* disk files
    grp_path = root / "client/content/base/res/grp_hdr.vromfs.bin"
    dxp_bad: list[str] = []
    if grp_path.is_file():
        try:
            grp_names = _open_vromfs_members(root, grp_path)["names"]
            dxp_bad = [n for n in grp_names if n.endswith(".dxp.dxp.bincache.bin")]
            nested_grp = [n for n in grp_names if n.endswith(".vromfs.bin") and not n.startswith("idx/")]
            if nested_grp:
                dxp_bad.extend(nested_grp)
        except Exception as exc:
            dxp_bad.append(f"grp_hdr.vromfs.bin 读取失败: {exc}")

    res_dir = root / "client/content/base/res"
    actual_mod_res = {p.name for p in res_dir.glob("mod_*")} if res_dir.is_dir() else set()
    expected_mod_res = _expected_asset_files(root, enabled_veh)
    orphan_res = sorted(actual_mod_res - expected_mod_res)
    missing_res = sorted(expected_mod_res - actual_mod_res)

    if dxp_bad or missing_res:
        d7 = [f"grp_hdr 异常条目: {x}" for x in dxp_bad[:5]] + [f"缺少已启用模组资产: {x}" for x in missing_res[:5]]
        add_check(
            "grp_hdr_dxp_naming_and_orphans",
            "3D 模型/涂装索引 (.dxp.bincache.bin) 与孤儿资产",
            "error",
            "检测到贴图缓存后缀错误或已启用模组资产缺失（可能导致涂装/模型丢失）",
            repairable=True,
            details=d7,
            advice="点击“尝试一键修复”用新版覆盖层引擎重建 grp_hdr 并部署资产。",
        )
    elif orphan_res:
        add_check(
            "grp_hdr_dxp_naming_and_orphans",
            "3D 模型/涂装索引 (.dxp.bincache.bin) 与孤儿资产",
            "warn",
            f"res 目录存在 {len(orphan_res)} 个未归属当前启用模组的残留 mod_* 资产文件",
            repairable=True,
            details=[f"孤儿文件: client/content/base/res/{x}" for x in orphan_res[:8]],
            advice="点击“尝试一键修复”可自动清理这些残留资产。",
        )
    else:
        add_check(
            "grp_hdr_dxp_naming_and_orphans",
            "3D 模型/涂装索引 (.dxp.bincache.bin) 与孤儿资产",
            "ok",
            "grp_hdr 缓存命名规范（无 .dxp.dxp），磁盘 mod_* 资产与启用状态一致。",
        )

    # 8. Enabled mod conflicts (wpcost unit clash, DDSx/GRP name collisions, script conflicts, broken mod.json / mod_loader rejections)
    broken_mods = [f"{m['id']}: {m['error']}" for m in (veh_scan["mods"] + scr_scan["mods"] + comm_scan["mods"]) if m.get("error")]
    ml_mtime = (root / "backend/mod_loader.py").stat().st_mtime if (root / "backend/mod_loader.py").is_file() else 0.0
    reg_mtime = reg_path.stat().st_mtime if reg_path.is_file() else 0.0
    reg_after_patch = bool(ml_item["patched"] and reg_path.is_file() and reg_mtime >= (ml_mtime - 1.0))
    enabled_reg_errors = [
        f"模组 {m['id']} 未通过 mod_loader 校验：{m['registryError']}"
        for m in veh_scan["mods"]
        if m.get("enabled") and not m.get("isBuiltin") and m.get("registryError")
    ] if reg_after_patch else []
    veh_conf = vehicle_mods.check_vehicle_conflicts(root, enabled_veh, deep_wpcost=True)
    scr_conf = script_bridge.check_script_conflicts(root, enabled_scr)
    all_conf_errors = broken_mods + enabled_reg_errors + veh_conf["errors"] + scr_conf["errors"]
    if all_conf_errors:
        add_check(
            "mod_conflicts_and_textures",
            "模组互斥、wpcost 冲突与 DDSx/GRP 重名预检",
            "error",
            f"发现 {len(all_conf_errors)} 项冲突或清单/校验异常",
            repairable=False,
            details=all_conf_errors,
            advice="请先在列表中关闭报异常/冲突的模组（例如未通过 mod_loader 字段校验的第三方旧包，或互斥挂载）后再点应用。",
        )
    else:
        note = veh_conf["warnings"][0] if veh_conf["warnings"] else "当前启用模组在单位块、贴图节点与依赖上完全兼容。"
        add_check("mod_conflicts_and_textures", "模组互斥、wpcost 冲突与 DDSx/GRP 重名预检", "ok", note)

    # 9. SLIM_ZST live nm decode & multi-mod preset verification
    slim_targets: list[str] = []
    expected_presets_by_blk: dict[str, list[str]] = {}
    for row in veh_scan["mods"]:
        if not row["enabled"] or row["isBuiltin"] or row["error"]:
            continue
        pkg_dir = Path(row["directory"])
        doc = read_json(pkg_dir / "mod.json", {}) or {}
        for lu, linfo in ((doc.get("loadouts") or {}).get("units") or {}).items():
            rel = f"gamedata/flightmodels/{lu}.blk"
            if rel not in slim_targets:
                slim_targets.append(rel)
            if isinstance(linfo, dict):
                presets = [str(p) for p in (linfo.get("presets") or []) if isinstance(p, str)]
                expected_presets_by_blk.setdefault(rel, []).extend(presets)
        for v in row.get("vehicles") or []:
            uid = v.get("id")
            base = v.get("base", "")
            sg = (catalog.get(base) or {}).get("shopGroup", "")
            if uid and sg in ("aviation", "helicopters"):
                rel = f"gamedata/flightmodels/{uid}.blk"
                if rel not in slim_targets:
                    slim_targets.append(rel)

    slim_errs: list[str] = []
    if slim_targets and aces_path.is_file():
        decoded_map = _decode_slim_blk_text(root, aces_path, slim_targets)
        for rel in slim_targets:
            ok_dec, content = decoded_map.get(rel, (False, "未读取"))
            if not ok_dec:
                slim_errs.append(f"{rel}: {content}")
                continue
            for p_name in expected_presets_by_blk.get(rel, []):
                if p_name not in content:
                    slim_errs.append(f"{rel} 缺失预设 {p_name}（疑似多模组 nm 名表索引偏移）")
                    break
    if slim_errs:
        add_check(
            "slim_zst_nm_health",
            "多模组 SLIM_ZST 与 nm 词表索引健康探针",
            "error",
            f"检测到 {len(slim_errs)} 处多模组 nm 索引漂移或载具 BLK 无法解码",
            repairable=True,
            details=slim_errs,
            advice="点击“尝试一键修复”强制走新版 _remap_slim_zst_nm 无损重映射重建 aces.vromfs.bin。",
        )
    elif slim_targets:
        add_check(
            "slim_zst_nm_health",
            "多模组 SLIM_ZST 与 nm 词表索引健康探针",
            "ok",
            f"已活体解码校验 {len(slim_targets)} 份受模组影响的飞机/挂载 BLK，全部预设与词表指针完整。",
        )
    else:
        add_check("slim_zst_nm_health", "多模组 SLIM_ZST 与 nm 词表索引健康探针", "ok", "当前未启用含载具/挂载的航空 SLIM_ZST 覆盖。")

    # 10. Script anchor compatibility (Bug 6)
    if scr_scan["mods"]:
        cc = script_bridge.check_compat_all(root)
        enabled_set = set(enabled_scr)
        bad_enabled: list[str] = []
        bad_disabled: list[str] = []
        for r in cc["results"]:
            if not r.get("compatible", False):
                bad_cnt = (r.get("summary") or {}).get("bad", 0)
                line = f"{r.get('id')} v{r.get('version')}: 未命中锚点 {bad_cnt} 处" + (f" ({r['error']})" if r.get("error") else "")
                if r.get("id") in enabled_set:
                    bad_enabled.append(line)
                else:
                    bad_disabled.append(line)
        if bad_enabled:
            add_check(
                "script_anchor_compat",
                "脚本模组跨版本锚点兼容性 (Bug 6)",
                "error",
                f"已启用的脚本模组中有 {len(bad_enabled)} 个未通过当前版本锚点检查",
                repairable=False,
                details=bad_enabled,
                advice="请更新至适配当前客户端版本的脚本包（如 air_wingman_ac8 v0.4.17+）或暂时停用该脚本。",
            )
        elif bad_disabled:
            add_check(
                "script_anchor_compat",
                "脚本模组跨版本锚点兼容性 (Bug 6)",
                "warn",
                f"有 {len(bad_disabled)} 个未启用的旧脚本包与当前客户端锚点不兼容",
                repairable=False,
                details=bad_disabled,
                advice="启用前请先升级到兼容版本。",
            )
        else:
            add_check("script_anchor_compat", "脚本模组跨版本锚点兼容性 (Bug 6)", "ok", f"已安装 {len(cc['results'])} 个脚本模组，静态锚点预检全部通过。")
    else:
        add_check("script_anchor_compat", "脚本模组跨版本锚点兼容性 (Bug 6)", "info", "当前尚未导入任何脚本/AI 模组（可将 release/latest/*.zip 拖入窗口导入）。")

    # 11. Save orphaned mod_* units (privacy-redacted)
    if orphaned_save_units:
        if not sv_item["patched"]:
            add_check(
                "save_orphaned_units",
                "存档残留停用 Mod 载具检查 (只读脱敏)",
                "error",
                f"扫描 {save_count} 个本地存档发现已购未载入 mod 载具且登录容错未打补丁",
                repairable=True,
                details=orphaned_save_units,
                advice="点击“尝试一键修复”补齐 service.py 防爆保护（绝不改写任何玩家存档）。",
            )
        else:
            add_check(
                "save_orphaned_units",
                "存档残留停用 Mod 载具检查 (只读脱敏)",
                "info",
                f"检测到 {len(orphaned_save_units)} 份存档含当前未加载的 mod_* 载具，已由登录防爆补丁安全保护。",
                details=orphaned_save_units,
            )
    else:
        add_check("save_orphaned_units", "存档残留停用 Mod 载具检查 (只读脱敏)", "ok", f"已扫描 {save_count} 个本地存档，无未加载 mod_* 残留。")

    # 12. Latest .clog runtime analysis (full-file pattern scan)
    clog_info = _analyze_clog(root)
    if not clog_info["found"]:
        add_check("clog_runtime_scan", "最新实战 .clog 运行日志扫描", "info", "未检测到 .clog 日志（尚未运行客户端或日志目录为空）。")
    else:
        cat_lines: list[str] = []
        cats = clog_info.get("categories") or {}
        cat_counts = clog_info.get("categoryCounts") or {}
        has_severe = any(
            k in cats
            for k in ("blk_not_found", "fatal_or_assert", "deployment_rejected", "squirrel_error", "dx12_device_lost")
        )
        for cid, label, _ in CLOG_PATTERNS:
            hits = cats.get(cid) or []
            cnt = int(cat_counts.get(cid) or len(hits))
            if hits:
                cat_lines.append(f"[{label}] 共 {cnt} 处（示例）：{hits[-1][:180]}")
        if clog_info["isStale"]:
            add_check(
                "clog_runtime_scan",
                "最新实战 .clog 运行日志扫描",
                "info",
                f"最新 .clog（{clog_info['modifiedUTC']}）早于最近一次模组应用，属于修复前旧日志（重进游戏即可生成新日志）",
                details=cat_lines,
                advice="直接进游戏试飞一局即可刷新 .clog 后再核对。",
            )
        elif cat_lines:
            add_check(
                "clog_runtime_scan",
                "最新实战 .clog 运行日志扫描",
                "error" if has_severe else "warn",
                f"最新 .clog 中发现 {len(cat_lines)} 类异常特征（关键词命中 {clog_info['totalMatched']} 行）",
                repairable=False,
                details=cat_lines,
                advice="请点击“导出排障报告 (.md)”并结合上表排查对应载具、贴图、显卡设置或脚本包。",
            )
        else:
            add_check(
                "clog_runtime_scan",
                "最新实战 .clog 运行日志扫描",
                "ok",
                f"最新 .clog（{clog_info['modifiedUTC']}）全量扫描未命中严重报错特征。",
            )

    # 13. 0.9.5+ weapon_entitlements compat patch check
    we_item = patches["items"].get("weaponEntitlements", {})
    if not we_item.get("applicable", True):
        add_check(
            "weapon_entitlements_patch",
            "0.9.5+ Mod 挂载校验放行补丁",
            "ok",
            "当前客户端版本不含 weapon_entitlements.py，无需此补丁。",
        )
    elif we_item.get("patched"):
        add_check(
            "weapon_entitlements_patch",
            "0.9.5+ Mod 挂载校验放行补丁",
            "ok",
            "已启用 weapon_entitlements.py 放行补丁，支持 mod_* 预设与自定义挂点出击。",
        )
    else:
        mods_with_presets: list[str] = []
        for row in veh_scan["mods"]:
            if not row.get("enabled") or row.get("isBuiltin") or row.get("error"):
                continue
            doc_m = read_json(Path(row["directory"]) / "mod.json", {}) or {}
            if doc_m.get("weaponPresets") or ((doc_m.get("loadouts") or {}).get("units")):
                mods_with_presets.append(row["id"])
        if mods_with_presets:
            add_check(
                "weapon_entitlements_patch",
                "0.9.5+ Mod 挂载校验放行补丁",
                "error",
                "weapon_entitlements.py 未应用 mod_* 挂载放行补丁，带自定义挂载（如 PL-15 / ADM-141）进局会被拒绝部署",
                repairable=True,
                details=[f"受影响已启用模组：{m}" for m in mods_with_presets],
                advice="点击“尝试一键修复”或重新点“应用并验证”，即可自动补齐挂载放行补丁并备份原版。",
            )
        else:
            add_check(
                "weapon_entitlements_patch",
                "0.9.5+ Mod 挂载校验放行补丁",
                "warn",
                "weapon_entitlements.py 尚未应用 mod_* 挂载放行补丁（启用武器挂载模组前建议先打补丁）",
                repairable=True,
                advice="点击“尝试一键修复”可自动无损打上保护。",
            )

    # 14. DX12 + Ray Tracing + large-texture TDR / hangar black-screen risk check
    dx12_cfg = _inspect_dx12_rt_config(root)
    large_dxps = _collect_large_dxp_assets(veh_scan)
    dx12_clog_hit = (not clog_info.get("isStale")) and ("dx12_device_lost" in (clog_info.get("categories") or {}))
    driver_label = dx12_cfg["driver"] or "默认/未显式指定"
    if dx12_cfg["isDx12"] and dx12_cfg["rtFlags"] and (large_dxps or dx12_clog_hit):
        d14 = [f"图形驱动：driver:t=\"{dx12_cfg['driver']}\" · 光追开关：{', '.join(dx12_cfg['rtFlags'][:6])}"]
        d14.extend([f"大贴图高模资产：{x}" for x in large_dxps[:4]])
        if dx12_clog_hit:
            d14.extend([f".clog 实测记录：{x[:160]}" for x in clog_info["categories"]["dx12_device_lost"][:2]])
        add_check(
            "dx12_rt_stability",
            "DX12 光追与高模切机库黑屏 (TDR) 风险预检",
            "warn",
            "检测到 DX12 + 光追开启，配合 10MB+ 大贴图高模切机库/内存紧张时极易触发 >5000ms 超时黑屏重置",
            repairable=False,
            details=d14,
            advice="建议在游戏画面设置中切回 DX11 或关闭光追 (RTSM/RTAO/RTR)，并确保可用虚拟内存 ≥4GB，可避免机库切换 Su-47 等高模卡屏黑屏。",
        )
    elif dx12_clog_hit:
        add_check(
            "dx12_rt_stability",
            "DX12 光追与高模切机库黑屏 (TDR) 风险预检",
            "warn",
            "最近一次试玩 .clog 出现了 DX12 设备移除 (DXGI_ERROR_DEVICE_REMOVED) 或内存 PANIC 导致的秒级停顿",
            repairable=False,
            details=[x[:180] for x in clog_info["categories"]["dx12_device_lost"][:4]],
            advice="若在机库切飞机时卡屏黑屏，建议改用 DX11 / 关闭光追，或关闭后台占内存程序后重试。",
        )
    elif dx12_cfg["isDx12"] and dx12_cfg["rtFlags"]:
        add_check(
            "dx12_rt_stability",
            "DX12 光追与高模切机库黑屏 (TDR) 风险预检",
            "info",
            f"当前 client/config.blk 开启了 DX12 与光追（{', '.join(dx12_cfg['rtFlags'][:3])}）；若后续启用 4K 大贴图高模切机库黑屏，建议切回 DX11 或关闭光追。",
        )
    else:
        add_check(
            "dx12_rt_stability",
            "DX12 光追与高模切机库黑屏 (TDR) 风险预检",
            "ok",
            f"图形配置为 {driver_label}，未检测到 DX12 光追 TDR 黑屏风险。",
        )

    counts = {"ok": 0, "info": 0, "warn": 0, "error": 0}
    repairable_cnt = 0
    for chk in checks:
        counts[chk["status"]] = counts.get(chk["status"], 0) + 1
        if chk["status"] in ("warn", "error") and chk["repairable"]:
            repairable_cnt += 1

    overall = "error" if counts["error"] > 0 else ("warn" if counts["warn"] > 0 else "ok")
    scan_snapshot = {
        "patches": patches,
        "archives": [
            {
                "name": label,
                "path": rel,
                "expectedSHA256": str(exp or ""),
                "actualSHA256": sha256_file(root / rel) if (root / rel).is_file() else "",
            }
            for label, rel, exp in arc_pairs
        ],
        "vehicleMods": [
            {
                "id": m["id"],
                "version": m["version"],
                "enabled": m["enabled"],
                "active": m["active"],
                "isBuiltin": m["isBuiltin"],
                "error": m["error"],
                "registryError": m.get("registryError", ""),
            }
            for m in veh_scan["mods"]
        ],
        "scriptMods": [
            {"id": m["id"], "version": m["version"], "enabled": m["enabled"], "versionCompatible": m["versionCompatible"], "error": m["error"]}
            for m in scr_scan["mods"]
        ],
        "communityMods": [
            {"id": m["id"], "enabled": m["enabled"], "memberCount": m["memberCount"], "error": m["error"]}
            for m in comm_scan["mods"]
        ],
        "registryReportErrors": reg_report_errors,
        "lastError": last_err,
    }

    return {
        "generatedUTC": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "generatedLocal": time.strftime("%Y-%m-%d %H:%M:%S"),
        "overall": overall,
        "summary": {
            "total": len(checks),
            "ok": counts["ok"],
            "info": counts["info"],
            "warn": counts["warn"],
            "error": counts["error"],
            "repairable": repairable_cnt,
        },
        "build": build,
        "checks": checks,
        "clogAnalysis": clog_info,
        "scanSnapshot": scan_snapshot,
    }


def run_auto_repair(game_root: Path, *, no_process_check: bool = False) -> dict[str, Any]:
    """Safely fix repairable issues without mutating Save/ or disabling user's chosen mods."""
    root = validate_game_root(game_root)
    import manager

    with manager_lock(root):
        ensure_game_closed(root, no_process_check=no_process_check)
        before = run_doctor(root)
        by_id = {c["id"]: c for c in before["checks"]}
        actions: list[str] = []
        skipped: list[str] = []

        # A. ACL permissions & stale lock
        if by_id["acl_and_lock"]["status"] in ("warn", "error"):
            rep = repair_permissions(root)
            if rep["clearedStaleLock"]:
                actions.append("已清理未锁定的残留文件 work/mod-runtime/resource-build.lock")
            if rep["fixed"]:
                actions.append(f"已为 {len(rep['fixed'])} 项核心文件/目录授予当前登录用户修改权限")
            if not rep["accessAfter"]["writable"]:
                skipped.append("关键文件写权限仍不足，请点击右上角【管理员模式重启】后再试一次。")
                after_early = run_doctor(root)
                return {
                    "repaired": len(actions) > 0,
                    "actions": actions,
                    "skipped": skipped,
                    "beforeSummary": before["summary"],
                    "afterSummary": after_early["summary"],
                    "report": after_early,
                }

        veh_ids, scr_ids, comm_ids = manager._current_enabled_sets(root)

        # B. Clean 39B LF Mod/config.json when 0 user vehicle mods are enabled
        if len(veh_ids) == 0:
            cfg_path = root / "Mod/config.json"
            if not cfg_path.is_file() or cfg_path.read_bytes() != MOD_CONFIG_STOCK_BYTES:
                vehicle_mods.reset_stock_mod_config(root)
                actions.append("已将 Mod/config.json 恢复为原版 39 字节 LF 空配置")

        # C. Compat patches (service.py + mod_loader v2 + rebuild_mod_resources)
        if not compat_patch.patch_status(root)["allPatched"]:
            aces_builder.pin_stock_aces(root)
            p_res = compat_patch.ensure_patches(root)
            if p_res.get("changed"):
                actions.append("已应用/升级最小兼容补丁：" + ", ".join(p_res["changed"]))

        # D. Clean disk orphan mod_* asset files before/alongside rebuild
        res_dir = root / "client/content/base/res"
        if res_dir.is_dir():
            expected_res = _expected_asset_files(root, veh_ids)
            removed_orphans: list[str] = []
            for p in sorted(res_dir.glob("mod_*")):
                if p.is_file() and p.name not in expected_res:
                    p.unlink(missing_ok=True)
                    removed_orphans.append(p.name)
            if removed_orphans:
                actions.append(f"已清理 {len(removed_orphans)} 个未归属残留资产文件（如 {', '.join(removed_orphans[:3])}）")

        # Note unrepairable items clearly
        if by_id["legacy_v16_contamination"]["status"] == "error":
            skipped.append("检测到旧版 v1.6 框架对 0.9.5+ 核心脚本的污染，请按排雷手册从最早原版备份或 WtSynth 恢复。")
        if by_id["script_anchor_compat"]["status"] == "error":
            skipped.append("存在与当前版本不兼容的已启用脚本模组，请手动升级或关闭后再应用。")

        # E. Full atomic rebuild if archives/dxp/SLIM_ZST/modloader-aircraft need syncing
        needs_rebuild = any(
            by_id[k]["status"] in ("warn", "error")
            for k in ("archive_integrity_and_nested", "grp_hdr_dxp_naming_and_orphans", "slim_zst_nm_health")
        ) or by_id["modloader_aircraft_path"]["status"] == "error"

        if needs_rebuild:
            if by_id["mod_conflicts_and_textures"]["status"] == "error":
                skipped.append(
                    "存在无法自动裁决的模组互斥/校验异常，无法自动重打包（请先手动关闭其中报错的一方）："
                    + "；".join(by_id["mod_conflicts_and_textures"]["details"][:4])
                )
                need_apply_outside_lock = False
            else:
                # Lock acquired cleanly above; call apply_all outside this lock with force_rebuild=True
                # without prematurely mutating client-build.json to "repair-pending".
                need_apply_outside_lock = True
        else:
            need_apply_outside_lock = False

    if need_apply_outside_lock:
        try:
            manager.apply_all(
                root,
                veh_ids,
                scr_ids,
                comm_ids,
                no_process_check=no_process_check,
                save_undo=True,
                force_rebuild=True,
            )
            actions.append("已按当前启停列表重做 4 段原子构建（含 SLIM_ZST 词表重映射、grp_hdr 与全量校验）")
            if probe_resource_lock(root)["staleFile"]:
                repair_permissions(root)
        except Exception as exc:
            record_last_error(root, "auto-repair", str(exc))
            skipped.append(f"重打包被以下错误中断（请关闭或修复报错模组后再试）：{exc}")

    after = run_doctor(root)
    return {
        "repaired": len(actions) > 0,
        "actions": actions,
        "skipped": skipped,
        "beforeSummary": before["summary"],
        "afterSummary": after["summary"],
        "report": after,
    }


def export_report(game_root: Path, output_path: Path | None = None) -> dict[str, Any]:
    """Generate a redacted Markdown diagnostic report containing checks, hashes, mod inventory, and clog clues."""
    root = validate_game_root(game_root)
    doc = run_doctor(root)

    if output_path is None:
        out_file = root / WORKSHOP_REL / "reports" / f"WOP-诊断报告-{time.strftime('%Y%m%d-%H%M%S')}.md"
    else:
        out_file = Path(output_path)

    status_tag = {"ok": "PASS", "info": "INFO", "warn": "WARN", "error": "FAIL"}
    lines: list[str] = [
        "# WOP 统一模组工坊 — 诊断与排雷报告",
        "",
        f"- **生成时间（本地）**：`{doc['generatedLocal']}`（UTC `{doc['generatedUTC']}`）",
        f"- **客户端基线**：`{doc['build']['displayVersion']}` · 引擎 `{doc['build']['clientVersion']}`",
        f"- **总体状态**：**{status_tag.get(doc['overall'], doc['overall'])}**（共 {doc['summary']['total']} 项：通过 {doc['summary']['ok']} / 信息 {doc['summary']['info']} / 警告 {doc['summary']['warn']} / 异常 {doc['summary']['error']}，可自动修复 {doc['summary']['repairable']} 项）",
        "- *隐私脱敏声明：本报告已自动将本地游戏根目录、系统用户路径及 `Save/<账号>` 名称替换成匿名占位符，未读取账号凭据。*",
        "",
        "## 一、14 项避坑体检汇总",
        "",
        "| 状态 | 检查项 | 可一键修复 | 结论 |",
        "| --- | --- | --- | --- |",
    ]

    for chk in doc["checks"]:
        badge = status_tag.get(chk["status"], chk["status"])
        rep_txt = "是" if chk["repairable"] else "-"
        lines.append(f"| **{badge}** | {chk['title']} (`{chk['id']}`) | {rep_txt} | {_redact_text(chk['summary'], root)} |")

    non_ok = [c for c in doc["checks"] if c["status"] != "ok"]
    if non_ok:
        lines.extend(["", "## 二、告警与异常明细及建议", ""])
        for chk in non_ok:
            lines.append(f"### [{status_tag.get(chk['status'], chk['status'])}] {chk['title']}")
            lines.append(f"- **概要**：{_redact_text(chk['summary'], root)}")
            for d in chk["details"]:
                lines.append(f"  - {_redact_text(d, root)}")
            if chk["advice"]:
                lines.append(f"- **建议处理**：{_redact_text(chk['advice'], root)}")
            lines.append("")

    snap = doc["scanSnapshot"]
    lines.extend(["## 三、4 文件兼容补丁与 6 份核心档案状态", "", "| 档案/文件 | 状态 / SHA-256 |", "| --- | --- |"])
    for key, pinfo in (snap["patches"].get("items") or {}).items():
        if not pinfo.get("applicable", True):
            st = "当前版本无需此补丁"
        else:
            st = "已打补丁" if pinfo.get("patched") else ("原版" if pinfo.get("matchesStock") else "已修改(非本工坊补丁)")
        sha_short = str(pinfo.get("currentSHA256", ""))[:16]
        sha_txt = f"`{sha_short}...`" if sha_short else "`-`"
        lines.append(f"| `{pinfo.get('path', key)}` | {st} ({sha_txt}) |")
    for a in snap["archives"]:
        match_flag = "一致" if (not a["expectedSHA256"] or a["actualSHA256"].lower() == a["expectedSHA256"].lower()) else "不匹配"
        lines.append(f"| `{a['path']}` | {match_flag} (`{a['actualSHA256'][:16]}...`) |")

    lines.extend(["", "## 四、已安装模组清单", ""])
    lines.append("- **载具/武器模组**：" + (
        "、".join(f"`{m['id']}` v{m['version']}({'启用' if m['enabled'] else '停用'})" for m in snap["vehicleMods"]) or "无"
    ))
    lines.append("- **脚本/AI 模组**：" + (
        "、".join(f"`{m['id']}` v{m['version']}({'启用' if m['enabled'] else '停用'}/{'兼容' if m['versionCompatible'] else '不兼容'})" for m in snap["scriptMods"]) or "无"
    ))
    lines.append("- **社区差异归档**：" + (
        "、".join(f"`{m['id']}`({'启用' if m['enabled'] else '停用'}/{m['memberCount']}项)" for m in snap["communityMods"]) or "无"
    ))
    reg_errs = snap.get("registryReportErrors") or []
    last_err_snap = snap.get("lastError")
    if reg_errs or (isinstance(last_err_snap, dict) and last_err_snap.get("error")):
        lines.append("- **mod_loader 拒载与最近操作报错记录**：")
        for re_item in reg_errs[:10]:
            lines.append(f"  - `prepare_mods` 拒载 `{re_item.get('id', '?')}`：{_redact_text(str(re_item.get('error', '')), root)}")
        if isinstance(last_err_snap, dict) and last_err_snap.get("error"):
            lines.append(
                f"  - 最近一次失败（`{last_err_snap.get('action', '')}` @ `{last_err_snap.get('utc', '')}`）："
                f"{_redact_text(str(last_err_snap['error']), root)}"
            )

    clog = doc["clogAnalysis"]
    lines.extend(["", "## 五、最近 `.clog` 运行日志分析", ""])
    if not clog["found"]:
        lines.append("- 暂无 `.clog` 日志文件。")
    else:
        stale_txt = "（**旧日志**：早于最近一次模组应用）" if clog["isStale"] else "（当前配置之后生成）"
        lines.append(f"- 日志文件：`{_redact_text(clog['path'], root)}` · 修改时间 `{clog['modifiedUTC']}` {stale_txt}")
        lines.append(f"- 解码：`{clog['decodedVia']}` · 总命中关键词行数：`{clog['totalMatched']}`")
        cat_counts = clog.get("categoryCounts") or {}
        cats = clog.get("categories") or {}
        if cats:
            lines.append("- **全量特征分类命中**：")
            for cid, label, _ in CLOG_PATTERNS:
                samples = cats.get(cid) or []
                if samples:
                    cnt = int(cat_counts.get(cid) or len(samples))
                    lines.append(f"  - **{label}**（`{cid}`）：共 **{cnt}** 处，示例：`{_redact_text(samples[-1][:180], root)}`")
        tail_lines = clog["lines"][-60:]
        if tail_lines:
            lines.extend(["", "```text", *(_redact_text(x, root) for x in tail_lines), "```"])

    redacted_json = json.dumps(_redact_obj(doc, root), ensure_ascii=False, indent=2)
    lines.extend([
        "",
        "<details>",
        "<summary>结构化诊断快照 (JSON，已脱敏)</summary>",
        "",
        "```json",
        redacted_json,
        "```",
        "",
        "</details>",
        "",
    ])

    report_text = "\n".join(lines)
    atomic_write_text(out_file, report_text)
    return {
        "path": str(out_file),
        "sizeBytes": out_file.stat().st_size,
        "overall": doc["overall"],
        "summary": doc["summary"],
    }
