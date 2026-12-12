"""Safe community archive overlay adapter (ModCompat-inspired member diff + firewall).

Allows non-Mod-API, non-script_mod community ZIPs containing safe archive diffs
(loose gamedata/game/gui members or aces/game/gui .vromfs.bin diffs) to coexist cleanly:
- Hard-blocks platform-exclusive files (backend/service.py, match-maps, mode-worlds, aces.exe)
- Strips benign bundled data/client-build.json automatically
- Rejects nested .vromfs.bin or reordered nm tables
- Applies member diffs onto base-aces/game/gui BEFORE Stage 3 Mod API rebuild
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any

import platform_guard
import scriptmod_core as sm
from common import (
    WORKSHOP_REL,
    WorkshopError,
    atomic_copy,
    atomic_write_json,
    detect_game_build,
    hash_package_dir,
    is_utc_later,
    read_json,
    safe_relative,
    sha256_file,
    utc_now,
    verify_vromfs_structure,
)

COMMUNITY_STATE_REL = f"{WORKSHOP_REL}/community-state.json"
COMMUNITY_PACKS_REL = f"{WORKSHOP_REL}/community-packs"
TRACKED_ARCHIVES = ("aces", "game", "gui")


def _slugify_pack_id(name: str) -> str:
    stem = Path(name).stem.lower()
    clean = re.sub(r"[^a-z0-9_]+", "_", stem).strip("_")
    if not clean or not clean[0].isalpha():
        clean = "comm_" + (clean or hashlib.sha1(name.encode("utf-8")).hexdigest()[:8])
    return clean[:44]


def _read_state(game_root: Path) -> dict[str, Any]:
    raw = read_json(Path(game_root) / COMMUNITY_STATE_REL)
    if isinstance(raw, dict):
        return raw
    return {"schemaVersion": 1, "enabled": [], "installed": {}}


def _write_state(game_root: Path, state: dict[str, Any]) -> None:
    atomic_write_json(Path(game_root) / COMMUNITY_STATE_REL, state)


def _archive_baseline_paths(game_root: Path, client_ver: str) -> dict[str, Path]:
    root = Path(game_root).resolve()
    sm.init_baseline(root)
    bdir = sm._baseline_dir(root, client_ver)
    return {
        "aces": bdir / "base-aces.vromfs.bin",
        "game": bdir / "game.vromfs.bin",
        "gui": bdir / "gui.vromfs.bin",
    }


def _unpack_arc_members(game_root: Path, arc_path: Path) -> tuple[dict[str, bytes], list[Any]]:
    tools_dir = str(Path(game_root).resolve() / "tools")
    import sys

    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import extract_resources  # noqa: F401
    from blk.binary import compose_names
    from vromfs.bin import BinFile
    from vromfs.vromfs import VromfsFile

    members: dict[str, bytes] = {}
    nm_seq: list[Any] = []
    with BinFile(arc_path) as packed:
        with VromfsFile(packed) as arc:
            for member in arc.meta.names_data:
                rel = member.as_posix()
                if rel.endswith(".vromfs.bin") and not rel.startswith("idx/"):
                    raise WorkshopError(f"{arc_path.name} 包含非法嵌套归档成员：{rel}")
                buf = io.BytesIO()
                arc.unpack_into(member, buf)
                members[rel] = buf.getvalue()
            if "nm" in members:
                nm_seq = list(compose_names(io.BytesIO(members["nm"]), arc.dctx).names)
    return members, nm_seq


def _classify_loose_member(rel: str) -> tuple[str, str] | None:
    low = rel.lower()
    for container in ("payload/", "files/", "client/"):
        if low.startswith(container):
            low = low[len(container) :]
            break
    if low.startswith("aces/"):
        return "aces", low[len("aces/") :]
    if low.startswith(("game/game/", "game/daslib/", "game/gamecommon/", "game/danetlibs/", "game/gamelibs/", "game/config/")):
        return "game", low[len("game/") :]
    if low.startswith(("gui/gui/", "gui/scripts/")):
        return "gui", low[len("gui/") :]
    if low.startswith(("gamedata/", "config/", "levels/", "templates/")):
        return "aces", low
    if low.startswith(("game/", "daslib/", "gamecommon/", "danetlibs/", "gamelibs/")) or low.endswith(".das"):
        return "game", low
    if low.startswith(("scripts/", "gui/")):
        return "gui", low
    return None


def scan_community_packs(game_root: Path) -> dict[str, Any]:
    root = Path(game_root).resolve()
    state = _read_state(root)
    enabled_set = set(state.get("enabled") or [])
    applied_packages = state.get("appliedPackages") or {}
    last_apply_utc = state.get("lastApplyUTC")
    packs_dir = root / COMMUNITY_PACKS_REL
    mods: list[dict[str, Any]] = []
    for pack_id, meta in sorted((state.get("installed") or {}).items()):
        pdir = packs_dir / pack_id
        manifest = read_json(pdir / "community_pack.json", meta) if pdir.is_dir() else meta
        archives = sorted((manifest.get("members") or {}).keys())
        member_count = sum(len(v) for v in (manifest.get("members") or {}).values())
        is_enabled = pack_id in enabled_set
        needs_rebuild = False
        rebuild_reason = ""
        if is_enabled:
            if not pdir.is_dir():
                needs_rebuild = True
                rebuild_reason = "已启用社区归档解包目录丢失，需先停用或重新导入"
            else:
                cur_hash = hash_package_dir(pdir)
                applied_meta = applied_packages.get(pack_id) if isinstance(applied_packages, dict) else None
                if isinstance(applied_meta, dict) and applied_meta.get("packageHash"):
                    if cur_hash != applied_meta.get("packageHash"):
                        needs_rebuild = True
                        rebuild_reason = "已覆盖更新社区归档内容，尚未写入游戏档案"
                else:
                    inst_utc = meta.get("installedUTC") if isinstance(meta, dict) else None
                    if not last_apply_utc or is_utc_later(inst_utc, last_apply_utc):
                        needs_rebuild = True
                        rebuild_reason = "已在最近一次应用后重新导入社区归档，尚未写入游戏档案"
        mods.append({
            "kind": "community",
            "id": pack_id,
            "name": str(manifest.get("name") or pack_id),
            "version": str(manifest.get("version") or "archive"),
            "description": str(manifest.get("description") or ""),
            "directory": str(pdir),
            "isBuiltin": False,
            "readOnly": False,
            "enabled": is_enabled,
            "active": is_enabled and not needs_rebuild,
            "needsRebuild": needs_rebuild,
            "rebuildReason": rebuild_reason,
            "archives": archives,
            "memberCount": member_count,
            "warnings": list(manifest.get("warnings") or []),
            "ignoredManifests": list(manifest.get("ignoredManifests") or []),
            "error": "" if pdir.is_dir() else "社区归档解包目录丢失",
        })
    return {"mods": mods}


def import_community_zip(game_root: Path, zip_path: Path) -> dict[str, Any]:
    root = Path(game_root).resolve()
    zp = Path(zip_path).resolve()
    info = detect_game_build(root)
    pack_id = _slugify_pack_id(zp.name)

    with zipfile.ZipFile(zp) as zf:
        raw_map = {safe_relative(i.filename): i.filename for i in zf.infolist() if not i.is_dir()}
        guard = platform_guard.classify_archive_paths(list(raw_map.keys()))
        if not guard["ok"]:
            blocked = "、".join(guard["hardBlocked"][:5])
            raise WorkshopError(
                f"社区包防火墙拦截（覆盖平台独占文件会导致匹配/登录或免费声明异常）：{blocked}"
            )

        extracted: dict[str, dict[str, bytes]] = {a: {} for a in TRACKED_ARCHIVES}
        vromfs_entries: dict[str, str] = {}
        for rel in guard["safePaths"]:
            low = rel.lower()
            base_name = Path(low).name
            if base_name in ("aces.vromfs.bin", "game.vromfs.bin", "gui.vromfs.bin"):
                arc_key = base_name.split(".", 1)[0]
                vromfs_entries[arc_key] = rel
                continue
            mapped = _classify_loose_member(rel)
            if mapped:
                arc_key, arc_rel = mapped
                if arc_rel in platform_guard.PROTECTED_GUI_NOTICE_FILES:
                    raise WorkshopError(f"社区包尝试修改受保护免费声明/版本公告文件：{arc_rel}")
                extracted[arc_key][arc_rel] = zf.read(raw_map[rel])

        # Extract diffs for any full .vromfs.bin files supplied by the community pack
        skipped_protected: list[str] = []
        if vromfs_entries:
            base_arcs = _archive_baseline_paths(root, info["clientVersion"])
            with tempfile.TemporaryDirectory(prefix="comm-vrom-") as tmp:
                for arc_key, zip_member in vromfs_entries.items():
                    tmp_arc = Path(tmp) / f"{arc_key}.vromfs.bin"
                    tmp_arc.write_bytes(zf.read(raw_map[zip_member]))
                    base_members, base_nm = _unpack_arc_members(root, base_arcs[arc_key])
                    mod_members, mod_nm = _unpack_arc_members(root, tmp_arc)
                    if ("nm" in base_members) != ("nm" in mod_members):
                        raise WorkshopError(f"社区包 {zp.name} 中的 {arc_key}.vromfs.bin 与原版的名表结构不同。")
                    if mod_nm[:len(base_nm)] != base_nm:
                        raise WorkshopError(
                            f"社区包 {zp.name} 中的 {arc_key}.vromfs.bin 重排或截断了 nm 名表，已拦截以防损坏归档。"
                        )
                    for m_rel, m_bytes in mod_members.items():
                        if m_rel == "nm":
                            # Allow strict append-only extra names if present
                            if len(mod_nm) > len(base_nm):
                                extracted[arc_key]["__extra_nm__"] = json.dumps(
                                    [str(x) for x in mod_nm[len(base_nm) :]], ensure_ascii=False
                                ).encode("utf-8")
                            continue
                        if arc_key == "gui" and m_rel in platform_guard.PROTECTED_GUI_NOTICE_FILES:
                            if base_members.get(m_rel) != m_bytes:
                                skipped_protected.append(m_rel)
                            continue
                        if base_members.get(m_rel) != m_bytes:
                            extracted[arc_key][m_rel] = m_bytes
        if skipped_protected:
            guard["warnings"].append(
                f"已自动剥离 {len(skipped_protected)} 个受保护免费声明/版本公告成员（防止旧版包破坏 0.9.5+ 启动校验）："
                + ", ".join(sorted(skipped_protected)[:4])
            )

    total_members = sum(len(v) for v in extracted.values())
    if total_members == 0:
        raise WorkshopError(f"压缩包 {zp.name} 中没有可识别或相对于纯净基线发生变化的归档成员。")

    packs_dir = root / COMMUNITY_PACKS_REL
    pdir = packs_dir / pack_id
    packs_dir.mkdir(parents=True, exist_ok=True)
    manifest_members = {key: sorted(members) for key, members in extracted.items() if members}
    note_parts = [f"安全社区归档差异包（源：{zp.name}）"]
    if guard["ignoredManifests"]:
        note_parts.append(f"已自动剥离随包清单：{', '.join(guard['ignoredManifests'])}")
    manifest = {
        "schemaVersion": 1,
        "id": pack_id,
        "name": zp.stem,
        "version": "community",
        "description": "；".join(note_parts),
        "members": manifest_members,
        "warnings": guard["warnings"],
        "ignoredManifests": guard["ignoredManifests"],
    }
    state = _read_state(root)
    installed = state.setdefault("installed", {})
    previous = installed.get(pack_id, {})
    with tempfile.TemporaryDirectory(prefix=".import-", dir=packs_dir) as temp:
        staged = Path(temp) / "package"
        for arc_key, members in extracted.items():
            for rel, payload in members.items():
                dest = staged / "files" / arc_key / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(payload)
        atomic_write_json(staged / "community_pack.json", manifest)
        with sm.replace_package_directory(staged, pdir, previous.get("packageHash")) as (changed, digest):
            if changed or not previous:
                installed[pack_id] = {
                    "id": pack_id,
                    "name": manifest["name"],
                    "membersCount": total_members,
                    "installedUTC": utc_now(),
                    "packageHash": digest,
                }
                _write_state(root, state)

    row = next(m for m in scan_community_packs(root)["mods"] if m["id"] == pack_id)
    return {
        "kind": "community",
        "id": pack_id,
        "name": manifest["name"],
        "version": "community",
        "membersCount": total_members,
        "replaced": bool(previous),
        "needsRebuild": row["needsRebuild"],
        "ignoredManifests": guard["ignoredManifests"],
        "warnings": guard["warnings"],
    }


def remove_community_pack(game_root: Path, pack_id: str) -> dict[str, Any]:
    root = Path(game_root).resolve()
    state = _read_state(root)
    if pack_id in (state.get("enabled") or []):
        raise WorkshopError(f"社区归档包 {pack_id} 处于启用状态，请先停用并应用后再移除。")
    (state.get("installed") or {}).pop(pack_id, None)
    _write_state(root, state)
    pdir = root / COMMUNITY_PACKS_REL / pack_id
    if pdir.exists():
        shutil.rmtree(pdir)
    return {"removed": pack_id, "kind": "community"}


def apply_community_overlays(game_root: Path, enabled_ids: list[str]) -> dict[str, Any]:
    """Layer enabled community member diffs onto game/gui/base-aces right after scriptmod Stage 2."""
    root = Path(game_root).resolve()
    info = detect_game_build(root)
    client_ver = info["clientVersion"]
    ver_tuple = tuple(int(p) for p in client_ver.split("."))
    state = _read_state(root)
    packs_dir = root / COMMUNITY_PACKS_REL

    # Check overlaps among enabled community packs
    arc_overlays: dict[str, dict[str, bytes]] = {a: {} for a in TRACKED_ARCHIVES}
    extra_nm_by_arc: dict[str, list[str]] = {a: [] for a in TRACKED_ARCHIVES}
    owners: dict[tuple[str, str], str] = {}

    for pid in sorted(set(enabled_ids)):
        pdir = packs_dir / pid
        manifest = read_json(pdir / "community_pack.json")
        if not isinstance(manifest, dict):
            raise WorkshopError(f"社区归档包缺失清单：{pid}")
        for arc_key, rel_list in (manifest.get("members") or {}).items():
            for rel in rel_list:
                src = pdir / "files" / arc_key / rel
                if rel == "__extra_nm__":
                    extra_nm_by_arc[arc_key].extend(json.loads(src.read_text("utf-8")))
                    continue
                if (arc_key, rel) in owners:
                    raise WorkshopError(
                        f"社区归档成员冲突：{arc_key}:{rel} 同时被 {owners[(arc_key, rel)]} 与 {pid} 修改。"
                    )
                owners[(arc_key, rel)] = pid
                arc_overlays[arc_key][rel] = src.read_bytes()

    cb_path = root / "data/client-build.json"
    cb = read_json(cb_path, {})
    cb_changed = False
    applied_counts: dict[str, int] = {}

    if any(arc_overlays.values()) or any(extra_nm_by_arc.values()):
        tools_dir = str(root / "tools")
        import sys

        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        import extract_resources  # noqa: F401
        from blk.binary import compose_names, serialize_names
        from blk.binary.constructor import InvNames
        from blk.types import Name
        from vromfs.bin import BinFile, PlatformType
        from vromfs.vromfs import VromfsFile
        from zstandard import ZstdCompressor

        target_map = {
            "game": (root / "client/game.vromfs.bin", ("gameSHA256",)),
            "gui": (root / "client/gui.vromfs.bin", ("guiSHA256",)),
            "aces": (
                root / (info["baseAcesArchive"] or f"data/client-base/{client_ver}/aces.vromfs.bin"),
                ("resourceBuild", "baseAcesSHA256"),
            ),
        }

        for arc_key, delta_map in arc_overlays.items():
            if not delta_map and not extra_nm_by_arc[arc_key]:
                continue
            live_arc, cb_keys = target_map[arc_key]
            members: dict[str, bytes] = {}
            base_bytes = live_arc.read_bytes()
            trailer = base_bytes[-256:]
            base_nm: list[Any] = []
            with BinFile(live_arc) as packed:
                with VromfsFile(packed) as arc:
                    dctx = arc.dctx
                    for m in arc.meta.names_data:
                        rel = m.as_posix()
                        buf = io.BytesIO()
                        arc.unpack_into(m, buf)
                        members[rel] = buf.getvalue()
                    if "nm" in members:
                        nf = compose_names(io.BytesIO(members["nm"]), dctx)
                        base_nm = list(nf.names)

            if extra_nm_by_arc[arc_key]:
                if "nm" not in members:
                    raise WorkshopError(f"{arc_key} 归档缺少基础名表，无法追加名称。")
                nf = compose_names(io.BytesIO(members["nm"]), dctx)
                inv = InvNames(nf.names)
                expected_names = list(base_nm)
                for val in extra_nm_by_arc[arc_key]:
                    nm_obj = Name.of(val)
                    if nm_obj not in inv:
                        inv[nm_obj] = len(inv)
                        expected_names.append(nm_obj)
                nm_out = io.BytesIO()
                serialize_names(inv, nf.dict_digest, ZstdCompressor(), nm_out)
                members["nm"] = nm_out.getvalue()

            for m_rel, m_bytes in delta_map.items():
                members[m_rel] = m_bytes

            if arc_key == "gui":
                sm._verify_free_notice_members(root, members)

            with tempfile.TemporaryDirectory(prefix=f"comm-{arc_key}-") as tmp:
                out_arc = Path(tmp) / f"{arc_key}.vromfs.bin"
                raw_bytes = sm._pack_vromfs_in_memory(members)
                with out_arc.open("wb") as stream:
                    BinFile.pack_into(io.BytesIO(raw_bytes), stream, PlatformType.PC, ver_tuple, True, True, len(raw_bytes))
                    stream.write(trailer)
                verify_vromfs_structure(
                    root,
                    out_arc,
                    members,
                    expected_version=ver_tuple,
                    baseline_nm=expected_names if extra_nm_by_arc[arc_key] else base_nm or None,
                )
                atomic_copy(out_arc, live_arc)

            new_sha = sha256_file(live_arc)
            if len(cb_keys) == 1:
                cb[cb_keys[0]] = new_sha
            else:
                cb.setdefault(cb_keys[0], {})[cb_keys[1]] = new_sha
                # Force Stage 3 aces_builder rebuild so Mod API layers cleanly on top!
                cb["modsFingerprint"] = "scriptmod-pending"
            cb_changed = True
            applied_counts[arc_key] = len(delta_map) + int(bool(extra_nm_by_arc[arc_key]))

    if cb_changed:
        atomic_write_json(cb_path, cb)

    apply_ts = utc_now()
    enabled_clean = sorted(set(enabled_ids))
    state["enabled"] = enabled_clean
    state["lastApplyUTC"] = apply_ts
    state["appliedPackages"] = {
        pid: {
            "packageHash": hash_package_dir(packs_dir / pid),
            "appliedUTC": apply_ts,
        }
        for pid in enabled_clean
    }
    _write_state(root, state)
    return {"enabled": state["enabled"], "appliedCounts": applied_counts}
