"""Shared paths, atomic I/O, locking, progress emission, and permission checks."""
from __future__ import annotations

import ctypes
import hashlib
import importlib.util
import inspect
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scriptmod_core import hash_package_dir, is_utc_later

WORKSHOP_REL = "work/unified-manager"
LOCK_REL = "work/unified-manager/manager.lock"
LAST_ERROR_REL = "work/unified-manager/last-error.json"
APPLIED_PACKAGES_REL = "work/unified-manager/applied-packages.json"
RESOURCE_LOCK_REL = "work/mod-runtime/resource-build.lock"
CLIENT_BUILD_REL = "data/client-build.json"
BUILTIN_VEHICLE_PACKAGES = frozenset({"m1agds", "zbd100"})
ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,47}$")
MAX_PACKAGE_BYTES = 128 * 1024 * 1024


class WorkshopError(RuntimeError):
    """Domain error with user-facing Chinese explanation."""


def emit_progress(stage: str, step: int, total: int, message: str) -> None:
    """Emit structured single-line progress to stderr without polluting stdout JSON."""
    payload = {
        "stage": stage,
        "step": step,
        "total": total,
        "message": message,
    }
    sys.stderr.write("@PROGRESS " + json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stderr.flush()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_applied_packages(game_root: Path) -> dict[str, Any]:
    raw = read_json(Path(game_root).resolve() / APPLIED_PACKAGES_REL, {})
    return raw if isinstance(raw, dict) else {}


def write_applied_packages(game_root: Path, data: dict[str, Any]) -> None:
    atomic_write_json(Path(game_root).resolve() / APPLIED_PACKAGES_REL, data)


def read_json(path: Path, default: Any = None) -> Any:
    p = Path(path)
    if not p.is_file():
        return default
    return json.loads(p.read_text(encoding="utf-8-sig"))


def atomic_write_bytes(path: Path, payload: bytes) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".next", dir=target.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def atomic_write_text(path: Path, text: str, *, newline: str = "\n") -> None:
    data = text.replace("\r\n", "\n")
    if newline == "\r\n":
        data = data.replace("\n", "\r\n")
    atomic_write_bytes(path, data.encode("utf-8"))


def atomic_write_json(path: Path, value: Any) -> None:
    atomic_write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def atomic_copy(src: Path, dst: Path) -> None:
    source = Path(src)
    target = Path(dst)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".next", dir=target.parent)
    tmp = Path(tmp_name)
    try:
        os.close(fd)
        shutil.copy2(source, tmp)
        with tmp.open("rb+") as stream:
            os.fsync(stream.fileno())
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def safe_relative(text: str) -> str:
    if not isinstance(text, str) or not text or "\\" in text or ":" in text or text.startswith("/"):
        raise WorkshopError(f"非法相对路径：{text!r}")
    parts = [part for part in text.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise WorkshopError(f"路径越界或为空：{text!r}")
    return "/".join(parts)


def is_admin() -> bool:
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def validate_game_root(game_root: Path) -> Path:
    root = Path(game_root).resolve()
    if not root.is_dir():
        raise WorkshopError(f"游戏目录不存在：{root}")
    if not (root / CLIENT_BUILD_REL).is_file():
        raise WorkshopError(f"缺少 data/client-build.json，不是有效的 WOP 目录：{root}")
    if not (root / "backend/service.py").is_file():
        raise WorkshopError(f"缺少 backend/service.py，不是有效的 WOP 目录：{root}")
    return root


def detect_game_build(game_root: Path) -> dict[str, Any]:
    root = validate_game_root(game_root)
    cb = read_json(root / CLIENT_BUILD_REL, {})
    client_ver = str(cb.get("clientVersion", ""))
    rb = cb.get("resourceBuild") or {}
    is_095_plus = bool(
        cb.get("offlineZbd100")
        or cb.get("infantryDeployment")
        or cb.get("ww2Infantry")
        or cb.get("coldwarInfantry")
        or (root / "Mod/zbd100").is_dir()
    )
    raw_dv = str(cb.get("displayVersion") or "").strip()
    display_ver = raw_dv if (raw_dv and raw_dv != "WOP 0.9.5") else ("WOP 0.9.5+" if is_095_plus else "WOP 0.9.5")
    has_native_overlay = bool(
        int(rb.get("schemaVersion", 1) or 1) >= 2
        and (root / "tools/mod_resource_overlay.py").is_file()
    )
    return {
        "gameRoot": str(root),
        "clientVersion": client_ver,
        "displayVersion": display_ver,
        "is095Plus": is_095_plus,
        "hasNativeOverlay": has_native_overlay,
        "modsFingerprint": str(cb.get("modsFingerprint", "none")),
        "acesSHA256": str(cb.get("acesSHA256", "")),
        "charSHA256": str(cb.get("charSHA256", "")),
        "langSHA256": str(cb.get("langSHA256", "")),
        "gameSHA256": str(cb.get("gameSHA256", "")),
        "guiSHA256": str(cb.get("guiSHA256", "")),
        "baseAcesArchive": str(rb.get("baseAcesArchive", "")),
        "baseAcesSHA256": str(rb.get("baseAcesSHA256", "")),
        "baseCharArchive": str(rb.get("baseCharArchive", "")),
        "baseCharSHA256": str(rb.get("baseCharSHA256", "")),
    }


def _backend_port_open(port: int = 43173) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.25):
            return True
    except OSError:
        return False


def game_running(game_root: Path) -> dict[str, Any]:
    root = Path(game_root).resolve()
    wanted = str((root / "client/win64/aces.exe").resolve()).casefold()
    aces_running = False
    if os.name == "nt":
        cmd = (
            "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); "
            "@(Get-Process aces -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }) | "
            "ConvertTo-Json -Compress"
        )
        res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        raw = (res.stdout or "").strip()
        if res.returncode == 0 and raw:
            try:
                paths = json.loads(raw)
                if isinstance(paths, str):
                    paths = [paths]
                if isinstance(paths, list):
                    aces_running = any(isinstance(p, str) and str(Path(p).resolve()).casefold() == wanted for p in paths)
            except Exception:
                pass
    backend_listening = _backend_port_open(43173)
    return {
        "acesRunning": aces_running,
        "backendListening": backend_listening,
        "running": aces_running,
    }


def ensure_game_closed(game_root: Path, *, no_process_check: bool = False) -> None:
    if no_process_check:
        return
    status = game_running(game_root)
    if status["acesRunning"]:
        raise WorkshopError("检测到 WOP 客户端 (aces.exe) 正在运行，请先完全退出游戏后再应用模组更改。")
    if status["backendListening"]:
        raise WorkshopError("检测到本地登录服务端口 43173 仍处于监听状态，请先关闭启动器/残留服务后再重试。")


def check_write_access(game_root: Path) -> dict[str, Any]:
    root = Path(game_root).resolve()
    targets = [
        "client/aces.vromfs.bin",
        "client/char.vromfs.bin",
        "client/lang.vromfs.bin",
        "client/game.vromfs.bin",
        "client/gui.vromfs.bin",
        "data/client-build.json",
        "backend/mod_loader.py",
        "backend/service.py",
        "tools/rebuild_mod_resources.py",
    ]
    blocked: list[str] = []
    for rel in targets:
        p = root / rel
        if not p.exists():
            continue
        try:
            with p.open("r+b"):
                pass
        except OSError:
            blocked.append(rel)
    for rel_dir in ("work/mod-runtime", "work/mod-runtime/assets"):
        d = root / rel_dir
        if not d.is_dir():
            continue
        try:
            probe = d / f".wop-acl-probe-{os.getpid()}.tmp"
            probe.write_bytes(b"ok")
            probe.unlink(missing_ok=True)
        except OSError:
            blocked.append(rel_dir)
    return {
        "writable": len(blocked) == 0,
        "blockedPaths": blocked,
        "isAdmin": is_admin(),
        "needsElevation": len(blocked) > 0 and not is_admin(),
    }


def ensure_writable(game_root: Path) -> None:
    access = check_write_access(game_root)
    if not access["writable"]:
        joined = "、".join(access["blockedPaths"][:4])
        if len(access["blockedPaths"]) > 4:
            joined += f" 等 {len(access['blockedPaths'])} 个文件"
        raise WorkshopError(
            f"写入权限不足（常见原因：曾以管理员启动过游戏/旧管理器导致 ACL 受限）：{joined}。\n"
            "请点击顶部“管理员模式重启”或以管理员身份运行 WOPModWorkshop.exe。"
        )


@contextmanager
def manager_lock(game_root: Path):
    import msvcrt

    lock_path = Path(game_root) / LOCK_REL
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise WorkshopError("另一个 WOP 模组工坊操作正在进行中，请等待其完成。") from exc
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def game_python_exe(game_root: Path) -> Path:
    candidate = Path(game_root) / "runtime/python/python.exe"
    if candidate.is_file():
        return candidate
    return Path(sys.executable)


def probe_resource_lock(game_root: Path) -> dict[str, Any]:
    """Non-blocking Windows LK_NBLCK probe on resource-build.lock (no false stale alarms)."""
    import msvcrt

    lock_path = Path(game_root) / RESOURCE_LOCK_REL
    if not lock_path.is_file():
        return {"exists": False, "locked": False, "staleFile": False}
    try:
        with lock_path.open("r+b") as stream:
            if stream.tell() == 0 and lock_path.stat().st_size == 0:
                pass
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                return {"exists": True, "locked": True, "staleFile": False}
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            return {"exists": True, "locked": False, "staleFile": True}
    except PermissionError:
        return {"exists": True, "locked": True, "staleFile": False}


def repair_permissions(game_root: Path) -> dict[str, Any]:
    """Grant Authenticated Users (*S-1-5-11) modify rights and clear unlocked stale lock file."""
    root = Path(game_root).resolve()
    fixed: list[str] = []
    failed: list[str] = []

    file_targets = [
        "client/aces.vromfs.bin",
        "client/char.vromfs.bin",
        "client/lang.vromfs.bin",
        "client/game.vromfs.bin",
        "client/gui.vromfs.bin",
        "client/content/base/res/grp_hdr.vromfs.bin",
        "client/content/base/res/dynModelDesc.bin",
        "data/client-build.json",
        "Mod/config.json",
    ]
    for rel in file_targets:
        p = root / rel
        if not p.is_file():
            continue
        res = subprocess.run(
            ["icacls", str(p), "/grant", "*S-1-5-11:(M)", "/C"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode == 0:
            fixed.append(rel)
        else:
            failed.append(f"{rel}: {(res.stderr or res.stdout).strip()}")

    assets_dir = root / "work/mod-runtime/assets"
    if assets_dir.is_dir():
        res = subprocess.run(
            ["icacls", str(assets_dir), "/grant", "*S-1-5-11:(OI)(CI)M", "/T", "/C"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode == 0:
            fixed.append("work/mod-runtime/assets")

    cleared_stale_lock = False
    lock_state = probe_resource_lock(root)
    if lock_state["staleFile"]:
        try:
            (root / RESOURCE_LOCK_REL).unlink(missing_ok=True)
            cleared_stale_lock = True
        except OSError:
            pass

    return {
        "fixed": fixed,
        "failed": failed,
        "clearedStaleLock": cleared_stale_lock,
        "lockAfter": probe_resource_lock(root),
        "accessAfter": check_write_access(root),
    }


def verify_vromfs_structure(
    game_root: Path,
    archive_path: Path,
    expected_members: dict[str, bytes] | None = None,
    *,
    expected_version: tuple[int, ...] | None = None,
    baseline_nm: list[Any] | None = None,
) -> dict[str, Any]:
    """Post-pack structural verifier: blocks nested .vromfs.bin, unsorted names, SHA1 drift, or reordered nm."""
    import io

    tools_dir = str(Path(game_root).resolve() / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import extract_resources  # noqa: F401
    from blk.binary import compose_names
    from vromfs.bin import BinFile
    from vromfs.vromfs import VromfsFile

    with BinFile(archive_path) as packed:
        if expected_version is not None and tuple(packed.version) != tuple(expected_version):
            raise WorkshopError(f"{archive_path.name} 版本不匹配：{packed.version} != {expected_version}")
        with VromfsFile(packed) as arc:
            names = [m.as_posix() for m in arc.meta.names_data]
            for rel in names:
                if rel != rel.lower():
                    raise WorkshopError(f"{archive_path.name} 包含非小写路径：{rel}")
                if rel.endswith(".vromfs.bin") and not rel.startswith("idx/"):
                    raise WorkshopError(f"{archive_path.name} 检测到嵌套整份归档成员：{rel}（已拦截以防写坏客户端）")
            encoded_sort_keys = [rel.encode("utf-8") if rel != "nm" else b"\xff?nm" for rel in names]
            if encoded_sort_keys != sorted(encoded_sort_keys):
                raise WorkshopError(f"{archive_path.name} 内部成员名称未按 VROMFS 规范排序。")
            actual_digests = {p.as_posix(): d.hex() for p, d in arc.digests_table().items()}
            if expected_members is not None:
                wanted_digests = {rel: hashlib.sha1(payload).hexdigest() for rel, payload in expected_members.items()}
                if actual_digests != wanted_digests:
                    raise WorkshopError(
                        f"{archive_path.name} 成员数/SHA1 往返校验失败（actual={len(actual_digests)}, wanted={len(wanted_digests)}）。"
                    )
            if baseline_nm is not None and "nm" in actual_digests:
                nm_raw = arc.unpack_into(Path("nm")).getvalue()
                new_names = list(compose_names(io.BytesIO(nm_raw), arc.dctx).names)
                if len(new_names) < len(baseline_nm) or new_names[: len(baseline_nm)] != list(baseline_nm):
                    raise WorkshopError(f"{archive_path.name} 的 nm 名表被重排或截断（仅允许 append-only 扩展）。")
    return {"members": len(actual_digests)}


def record_last_error(game_root: Path, action: str, message: str) -> None:
    """Best-effort persist the latest failure reason so doctor / export-report can surface it."""
    try:
        root = Path(game_root).resolve()
        atomic_write_json(
            root / LAST_ERROR_REL,
            {
                "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "action": str(action),
                "error": str(message)[:2000],
            },
        )
    except Exception:
        pass


def clear_last_error(game_root: Path) -> None:
    try:
        p = Path(game_root).resolve() / LAST_ERROR_REL
        p.unlink(missing_ok=True)
    except Exception:
        pass


def verify_free_notice_archive(game_root: Path, gui_path: Path | None = None) -> None:
    """Enforce both free-notice and 0.9.5+ versionAnnouncementRequired policy when present."""
    root = Path(game_root).resolve()
    policy_path = root / "tools/free_notice_policy.py"
    target_gui = Path(gui_path) if gui_path is not None else (root / "client/gui.vromfs.bin")
    if not policy_path.is_file() or not target_gui.is_file():
        return
    tools_dir = str(root / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    spec = importlib.util.spec_from_file_location("wop_free_notice_policy_shared", policy_path)
    if not spec or not spec.loader:
        return
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cb = read_json(root / CLIENT_BUILD_REL, {}) or {}
    require_ann = bool(cb.get("versionAnnouncementRequired"))
    sig = inspect.signature(mod.verify_archive)
    if require_ann and "require_version_announcement" in sig.parameters:
        mod.verify_archive(target_gui, require_version_announcement=True)
    else:
        mod.verify_archive(target_gui)
