"""Add-only localization CSV overlay for client/lang.vromfs.bin (WOP 2.61.0.11)."""
from __future__ import annotations

import csv
import io
import json
import tempfile
from pathlib import Path
from typing import Any

import scriptmod_core as sm
from common import (
    CLIENT_BUILD_REL,
    WORKSHOP_REL,
    WorkshopError,
    atomic_copy,
    atomic_write_json,
    detect_game_build,
    read_json,
    sha256_file,
    verify_vromfs_structure,
)

LANG_REL = "client/lang.vromfs.bin"
LANG_STATE_REL = "work/mod-runtime/lang-state.json"


def _codecs(game_root: Path) -> dict[str, Any]:
    import sys

    tools_dir = str(Path(game_root).resolve() / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import extract_resources  # noqa: F401
    from vromfs.bin import BinFile, PlatformType
    from vromfs.vromfs import VromfsFile

    return {"BinFile": BinFile, "PlatformType": PlatformType, "VromfsFile": VromfsFile}


def ensure_base(game_root: Path, client_version: str) -> tuple[Path, str]:
    root = Path(game_root).resolve()
    bdir = root / WORKSHOP_REL / "lang-base" / client_version
    cached = bdir / "lang.vromfs.bin"
    meta_path = bdir / "base.json"

    if cached.is_file():
        meta = read_json(meta_path, {})
        expected = meta.get("langSHA256")
        actual = sha256_file(cached)
        if isinstance(expected, str) and len(expected) == 64 and actual.lower() != expected.lower():
            raise WorkshopError("lang-base 缓存哈希校验失败，缓存已损坏。")
        return cached, actual

    legacy = root / "work/mod-manager/lang-base" / client_version / "lang.vromfs.bin"
    if legacy.is_file():
        actual = sha256_file(legacy)
        bdir.mkdir(parents=True, exist_ok=True)
        atomic_copy(legacy, cached)
        atomic_write_json(meta_path, {"langSHA256": actual})
        return cached, actual

    live = root / LANG_REL
    if not live.is_file():
        raise WorkshopError("客户端缺少 client/lang.vromfs.bin")
    manifest = read_json(root / CLIENT_BUILD_REL, {})
    expected = manifest.get("langSHA256")
    actual = sha256_file(live)
    if isinstance(expected, str) and len(expected) == 64 and actual.lower() != expected.lower():
        raise WorkshopError(
            "当前 client/lang.vromfs.bin 与 client-build.langSHA256 不一致，拒绝缓存为基线。"
        )
    bdir.mkdir(parents=True, exist_ok=True)
    atomic_copy(live, cached)
    atomic_write_json(meta_path, {"langSHA256": actual})
    return cached, actual


def _rows(raw: bytes) -> list[list[str]]:
    text = raw.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text, newline=""), delimiter=";"))


def _append_csv(base_raw: bytes, delta_path: Path) -> tuple[bytes, int]:
    rows = _rows(base_raw)
    if not rows or not rows[0] or not rows[0][0].startswith("<ID"):
        raise WorkshopError("游戏本地化基表缺少 <ID 表头。")
    header = rows[0]
    existing = {row[0] for row in rows[1:] if row}
    delta = _rows(delta_path.read_bytes())
    if delta and delta[0] and delta[0][0].startswith("<ID"):
        if delta[0] != header:
            raise WorkshopError(f"本地化增量表头与游戏不一致：{delta_path.name}")
        delta = delta[1:]
    added: list[list[str]] = []
    for row in delta:
        if not row:
            continue
        if len(row) != len(header):
            raise WorkshopError(f"本地化行列数不一致：{row[0] if row else ''}")
        key = row[0]
        if not key or key in existing:
            raise WorkshopError(f"本地化 ID 重复或为空：{key}")
        existing.add(key)
        added.append(row)
    if not added:
        return base_raw, 0
    out = io.StringIO(newline="")
    writer = csv.writer(out, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerows(rows + added)
    return ("\ufeff" + out.getvalue()).encode("utf-8"), len(added)


def _set_manifest_hash(root: Path, sha_val: str) -> None:
    manifest_path = root / CLIENT_BUILD_REL
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    manifest["langSHA256"] = sha_val
    atomic_write_json(manifest_path, manifest)


def apply_lang(game_root: Path, entries: list[dict[str, str]]) -> dict[str, Any]:
    root = Path(game_root).resolve()
    info = detect_game_build(root)
    client_ver = info["clientVersion"]

    if not entries:
        changed = restore_lang(root)
        return {"ready": False, "changed": changed, "files": 0, "rows": 0, "langSHA256": detect_game_build(root)["langSHA256"]}

    base_arc, _ = ensure_base(root, client_ver)
    m = _codecs(root)
    target = root / LANG_REL

    with tempfile.TemporaryDirectory(prefix="lang-apply-") as tmp_dir:
        work = Path(tmp_dir)
        members: dict[str, bytes] = {}
        with m["BinFile"](base_arc) as packed:
            version = packed.version
            base_tail = packed.meta.extra
            with m["VromfsFile"](packed) as archive:
                for member in archive.meta.names_data:
                    rel = member.as_posix()
                    if member.is_absolute() or ".." in member.parts or ":" in rel or "\\" in rel:
                        raise WorkshopError(f"lang 索引路径非法：{rel}")
                    buf = io.BytesIO()
                    archive.unpack_into(member, buf)
                    members[rel] = buf.getvalue()

        counts: dict[str, int] = {}
        for entry in entries:
            rel_csv = entry["path"]
            if not rel_csv.startswith("lang/") or not rel_csv.endswith(".csv"):
                raise WorkshopError(f"本地化目标必须是 lang/*.csv：{rel_csv}")
            if rel_csv not in members:
                raise WorkshopError(f"游戏本地化表不存在：{rel_csv}")
            next_bytes, added_count = _append_csv(members[rel_csv], Path(entry["source"]))
            members[rel_csv] = next_bytes
            counts[rel_csv] = counts.get(rel_csv, 0) + added_count

        raw_bytes = sm._pack_vromfs_in_memory(members)
        raw_stream = io.BytesIO(raw_bytes)
        next_lang = work / "lang.vromfs.bin"
        with next_lang.open("wb") as output:
            m["BinFile"].pack_into(raw_stream, output, m["PlatformType"].PC, version, True, True, len(raw_bytes))
        if base_tail:
            with next_lang.open("ab") as output:
                output.write(base_tail)

        verify_vromfs_structure(root, next_lang, members, expected_version=version)
        next_sha = sha256_file(next_lang)
        atomic_copy(next_lang, target)

    _set_manifest_hash(root, next_sha)
    atomic_write_json(
        root / LANG_STATE_REL,
        {"schemaVersion": 1, "ready": True, "langSHA256": next_sha, "counts": counts},
    )
    return {"ready": True, "changed": True, "files": len(counts), "rows": sum(counts.values()), "langSHA256": next_sha}


def restore_lang(game_root: Path) -> bool:
    root = Path(game_root).resolve()
    info = detect_game_build(root)
    base_arc, base_sha = ensure_base(root, info["clientVersion"])
    target = root / LANG_REL
    manifest = read_json(root / CLIENT_BUILD_REL, {})
    changed = False
    if not target.is_file() or sha256_file(target) != base_sha:
        atomic_copy(base_arc, target)
        changed = True
    if str(manifest.get("langSHA256", "")).lower() != base_sha.lower():
        _set_manifest_hash(root, base_sha)
        changed = True
    atomic_write_json(root / LANG_STATE_REL, {"schemaVersion": 1, "ready": False})
    return changed
