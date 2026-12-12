"""Merge price tables and modification definitions into the char archive."""
from __future__ import annotations

import copy
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Sequence

import scriptmod_core as sm
from common import (
    CLIENT_BUILD_REL,
    WORKSHOP_REL,
    WorkshopError,
    atomic_copy,
    atomic_write_json,
    detect_game_build,
    read_json,
    sha256_bytes,
    sha256_file,
    verify_vromfs_structure,
)

CHAR_REL = "client/char.vromfs.bin"


def _codecs(game_root: Path) -> dict[str, Any]:
    tools_dir = str(Path(game_root).resolve() / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import extract_resources  # noqa: F401
    from blk.binary import (
        compose_partial_fat,
        compose_partial_fat_zst,
        compose_partial_slim_zst,
        serialize_fat_zst,
    )
    from vromfs.bin import BinFile, PlatformType
    from vromfs.vromfs import VromfsFile
    from zstandard import ZstdCompressor, ZstdDecompressor

    return {
        "BinFile": BinFile,
        "PlatformType": PlatformType,
        "VromfsFile": VromfsFile,
        "compose_partial_fat": compose_partial_fat,
        "compose_partial_fat_zst": compose_partial_fat_zst,
        "compose_partial_slim_zst": compose_partial_slim_zst,
        "serialize_fat_zst": serialize_fat_zst,
        "ZstdCompressor": ZstdCompressor,
        "ZstdDecompressor": ZstdDecompressor,
    }


def _base_rel(client_version: str) -> str:
    return f"data/client-base/{client_version}/char.vromfs.bin"


def ensure_base(game_root: Path) -> tuple[Path, str]:
    root = Path(game_root).resolve()
    build_path = root / CLIENT_BUILD_REL
    manifest = read_json(build_path, {})
    client_ver = str(manifest.get("clientVersion") or "2.61.0.11")
    rel = ((manifest.get("resourceBuild") or {}).get("baseCharArchive")) or _base_rel(client_ver)
    base = (root / rel).resolve()
    current = root / CHAR_REL
    resource = manifest.setdefault("resourceBuild", {})

    if not base.is_file():
        if not current.is_file():
            raise WorkshopError("客户端缺少 client/char.vromfs.bin")
        actual = sha256_file(current)
        expected_live = manifest.get("charSHA256")
        if isinstance(expected_live, str) and len(expected_live) == 64 and actual.lower() != expected_live.lower():
            raise WorkshopError(
                "当前 client/char.vromfs.bin 哈希与 client-build.json 不一致，且尚未固定 baseCharArchive，拒绝缓存为基线。"
            )
        base.parent.mkdir(parents=True, exist_ok=True)
        atomic_copy(current, base)
        resource["baseCharArchive"] = rel
        resource["baseCharSHA256"] = actual
        atomic_write_json(build_path, manifest)
        return base, actual

    expected = resource.get("baseCharSHA256")
    actual_base = sha256_file(base)
    if not expected:
        resource["baseCharArchive"] = rel
        resource["baseCharSHA256"] = actual_base
        atomic_write_json(build_path, manifest)
        return base, actual_base
    if actual_base.lower() != str(expected).lower():
        raise WorkshopError("data/client-base 中的 char.vromfs.bin 校验值与 client-build.json 不一致。")
    return base, actual_base


def _parse_char_blk(m: dict[str, Any], raw: bytes, nm: Any, dctx: Any):
    if not raw:
        raise WorkshopError("char 档案中的 BLK 为空")
    b0 = raw[0]
    if b0 == 1:
        return m["compose_partial_fat"](io.BytesIO(raw[1:]))
    if b0 == 2:
        return m["compose_partial_fat_zst"](io.BytesIO(raw[1:]), m["ZstdDecompressor"]())
    if b0 in (4, 5):
        decomp = dctx if (b0 == 5 and dctx is not None) else m["ZstdDecompressor"]()
        return m["compose_partial_slim_zst"](nm, io.BytesIO(raw[1:]), decomp)
    raise WorkshopError(f"不支持的 char BLK 二进制格式标记：0x{b0:02x}")


def _section_key_map(section) -> dict[str, tuple[Any, Any]]:
    mapping: dict[str, tuple[Any, Any]] = {}
    for key in section.keys():
        mapping[str(key)] = (key, section[key])
    return mapping


def inspect_wpcost_diff(
    game_root: Path,
    wpcost_path: Path,
    *,
    base_state: tuple[dict[str, tuple[Any, Any]], str, Any, Any, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return cached or freshly computed unit-level diff keys against base char/wpcost.blk."""
    root = Path(game_root).resolve()
    base_archive, base_sha = ensure_base(root)
    wp_bytes = Path(wpcost_path).read_bytes()
    wp_sha = sha256_bytes(wp_bytes)

    cache_dir = root / WORKSHOP_REL / "wpcost-cache"
    cache_file = cache_dir / f"{wp_sha[:24]}_{base_sha[:16]}.json"
    if cache_file.is_file():
        cached = read_json(cache_file)
        if isinstance(cached, dict) and "changedKeys" in cached and "addedKeys" in cached:
            return cached

    if base_state is not None:
        base_map, _, arc_nm, arc_dctx, m = base_state
    else:
        m = _codecs(root)
        with m["BinFile"](base_archive) as packed:
            with m["VromfsFile"](packed) as arc:
                raw_base = arc.unpack_into(Path("config/wpcost.blk")).getvalue()
                arc_nm, arc_dctx = arc.nm, arc.dctx
                base_wp = _parse_char_blk(m, raw_base, arc_nm, arc_dctx)
        base_map = _section_key_map(base_wp)

    mod_wp = _parse_char_blk(m, wp_bytes, arc_nm, arc_dctx)
    mod_map = _section_key_map(mod_wp)

    base_names = set(base_map)
    mod_names = set(mod_map)
    added = sorted(mod_names - base_names)
    removed = sorted(base_names - mod_names)
    changed = sorted(name for name in (base_names & mod_names) if base_map[name][1] != mod_map[name][1])

    result = {
        "schemaVersion": 1,
        "wpcostSHA256": wp_sha,
        "baseCharSHA256": base_sha,
        "changedKeys": changed,
        "addedKeys": added,
        "removedKeys": removed,
        "touchedUnits": sorted(set(changed) | set(added) | set(removed)),
    }
    try:
        atomic_write_json(cache_file, result)
    except OSError:
        pass
    return result


def cached_wpcost_units(game_root: Path, wpcost_path: Path) -> list[str] | None:
    """Fast non-blocking cache lookup for UI scanning; returns None if not cached yet."""
    root = Path(game_root).resolve()
    manifest = read_json(root / CLIENT_BUILD_REL, {})
    base_sha = str((manifest.get("resourceBuild") or {}).get("baseCharSHA256", ""))
    if not base_sha or not Path(wpcost_path).is_file():
        return None
    wp_sha = sha256_file(wpcost_path)
    cache_file = root / WORKSHOP_REL / "wpcost-cache" / f"{wp_sha[:24]}_{base_sha[:16]}.json"
    if cache_file.is_file():
        cached = read_json(cache_file)
        if isinstance(cached, dict) and isinstance(cached.get("touchedUnits"), list):
            return list(cached["touchedUnits"])
    return None


def _load_base_bundle(root: Path, base_archive: Path):
    m = _codecs(root)
    with m["BinFile"](base_archive) as packed:
        with m["VromfsFile"](packed) as arc:
            raw_base = arc.unpack_into(Path("config/wpcost.blk")).getvalue()
            arc_nm, arc_dctx = arc.nm, arc.dctx
            base_wp = _parse_char_blk(m, raw_base, arc_nm, arc_dctx)
    return base_wp, _section_key_map(base_wp), arc_nm, arc_dctx, m


def _pack_char_archive(
    root: Path,
    base_archive: Path,
    updates: dict[str, bytes],
    output_archive: Path,
) -> str:
    m = _codecs(root)
    base_bytes = base_archive.read_bytes()
    trailer = base_bytes[-256:]
    members: dict[str, bytes] = {}
    with m["BinFile"](base_archive) as packed:
        version = tuple(packed.version)
        with m["VromfsFile"](packed) as arc:
            for member in arc.meta.names_data:
                rel = member.as_posix()
                if member.is_absolute() or ".." in member.parts or ":" in rel or "\\" in rel:
                    raise WorkshopError(f"char.vromfs.bin 路径非法：{rel}")
                buf = io.BytesIO()
                arc.unpack_into(member, buf)
                members[rel] = buf.getvalue()
    members.update(updates)
    raw_bytes = sm._pack_vromfs_in_memory(members)
    raw_stream = io.BytesIO(raw_bytes)
    output_archive.parent.mkdir(parents=True, exist_ok=True)
    with output_archive.open("wb") as out_stream:
        m["BinFile"].pack_into(raw_stream, out_stream, m["PlatformType"].PC, version, True, True, len(raw_bytes))
        out_stream.write(trailer)
    verify_vromfs_structure(root, output_archive, members, expected_version=version)
    return sha256_file(output_archive)


def _install_char_archive(root: Path, archive_path: Path, expected_sha: str) -> str:
    target = root / CHAR_REL
    manifest_path = root / CLIENT_BUILD_REL
    before = manifest_path.read_bytes()
    manifest = json.loads(before.decode("utf-8-sig"))
    backup = root / WORKSHOP_REL / "char-before.vromfs.bin"
    if target.is_file():
        atomic_copy(target, backup)
    try:
        atomic_copy(archive_path, target)
        actual = sha256_file(target)
        if actual != expected_sha:
            raise WorkshopError("安装 client/char.vromfs.bin 后哈希核验失败。")
        manifest["charSHA256"] = actual
        atomic_write_json(manifest_path, manifest)
        return actual
    except BaseException:
        if backup.is_file():
            atomic_copy(backup, target)
        manifest_path.write_bytes(before)
        raise
    finally:
        backup.unlink(missing_ok=True)


def _merge_wpcost_bytes(root: Path, entries: list[tuple[str, Path]]) -> tuple[bytes, dict[str, list[str]]]:
    base_archive, base_sha = ensure_base(root)
    base_wp, base_map, arc_nm, arc_dctx, m = _load_base_bundle(root, base_archive)
    merged = copy.deepcopy(base_wp)

    owner_of_unit: dict[str, str] = {}
    mod_touched: dict[str, list[str]] = {}
    applied_blocks: list[tuple[str, Any, Any]] = []

    for mod_id, wp_path in entries:
        mod_bytes = Path(wp_path).read_bytes()
        mod_wp = _parse_char_blk(m, mod_bytes, arc_nm, arc_dctx)
        mod_map = _section_key_map(mod_wp)

        wp_sha = sha256_bytes(mod_bytes)
        cache_dir = root / WORKSHOP_REL / "wpcost-cache"
        cache_file = cache_dir / f"{wp_sha[:24]}_{base_sha[:16]}.json"
        cached = read_json(cache_file) if cache_file.is_file() else None
        if isinstance(cached, dict) and "changedKeys" in cached and "addedKeys" in cached and "removedKeys" in cached:
            diff = cached
        else:
            base_names = set(base_map)
            mod_names = set(mod_map)
            added = sorted(mod_names - base_names)
            removed = sorted(base_names - mod_names)
            changed = sorted(name for name in (base_names & mod_names) if base_map[name][1] != mod_map[name][1])
            diff = {
                "schemaVersion": 1,
                "wpcostSHA256": wp_sha,
                "baseCharSHA256": base_sha,
                "changedKeys": changed,
                "addedKeys": added,
                "removedKeys": removed,
                "touchedUnits": sorted(set(changed) | set(added) | set(removed)),
            }
            try:
                atomic_write_json(cache_file, diff)
            except OSError:
                pass

        if diff["removedKeys"]:
            raise WorkshopError(
                f"模组 {mod_id} 的 wpcost.blk 删除了基线载具块 {diff['removedKeys'][:5]}，拒绝自动合并。"
            )
        touched = sorted(set(diff["changedKeys"]) | set(diff["addedKeys"]))
        for unit_key in touched:
            if unit_key in owner_of_unit:
                raise WorkshopError(
                    f"wpcost.blk 载具块冲突：{unit_key} 同时被 {owner_of_unit[unit_key]} 与 {mod_id} 修改，不能同时启用。"
                )
            owner_of_unit[unit_key] = mod_id

        for unit_key in touched:
            key_obj, block_val = mod_map[unit_key]
            merged[key_obj] = copy.deepcopy(block_val)
            applied_blocks.append((unit_key, key_obj, block_val))
        mod_touched[mod_id] = touched

    out_stream = io.BytesIO()
    m["serialize_fat_zst"](merged, m["ZstdCompressor"](), out_stream)
    merged_bytes = out_stream.getvalue()

    # Round-trip sanity check: verify byte0==0x02, key count, and every merged unit block equality
    roundtrip = _parse_char_blk(m, merged_bytes, arc_nm, arc_dctx)
    rt_map = _section_key_map(roundtrip)
    if len(rt_map) < len(base_map):
        raise WorkshopError("wpcost 合并往返校验失败：载具数量少于基线。")
    for unit_key, _, expected_val in applied_blocks:
        if unit_key not in rt_map or rt_map[unit_key][1] != expected_val:
            raise WorkshopError(f"wpcost 合并往返校验失败：{unit_key} 未准确写入。")

    return merged_bytes, mod_touched


def _add_blocks(
    root: Path, base_archive: Path, member: str, entries: Sequence[tuple[str, Path, set[str]]],
    *, current: bytes | None = None, parent: str | None = None,
) -> tuple[bytes, dict[str, list[str]]]:
    m = _codecs(root)
    from blk.types import DictSection

    with m["BinFile"](base_archive) as packed, m["VromfsFile"](packed) as arc:
        nm, dctx = arc.nm, arc.dctx
        raw = current if current is not None else arc.unpack_into(Path(member)).getvalue()
        section = _parse_char_blk(m, raw, nm, dctx)

    def destination(tree):
        if parent is None:
            return tree
        children = tree.get(parent, [])
        if len(children) != 1 or not isinstance(children[0], DictSection):
            raise WorkshopError(f"{member} 缺少唯一的 {parent} 根块。")
        return children[0]

    target = destination(section)
    touched = {}
    for mod_id, path, allowed in entries:
        snippet = sm.parse_blk_text(path.read_text(encoding="utf-8-sig"))
        names = [block.block_type for block in snippet.children]
        if snippet.parameters or not names or len(set(names)) != len(names) or set(names) - allowed:
            raise WorkshopError(f"模组 {mod_id} 的 {path.name} 含重复块或未声明的载具/改装件。")
        delta = _parse_char_blk(m, sm.serialize_ordered_blk(snippet, 1, root), nm, dctx)
        for key, values in delta.items():
            if key in target:
                raise WorkshopError(f"模组 {mod_id} 的 {member} 块已存在：{key}")
            target[key] = values
        touched[mod_id] = names

    out = io.BytesIO()
    m["serialize_fat_zst"](section, m["ZstdCompressor"](), out)
    result = out.getvalue()
    if destination(_parse_char_blk(m, result, nm, dctx)) != target:
        raise WorkshopError(f"{member} 合并往返校验失败。")
    return result, touched


def apply_char(
    game_root: Path,
    wpcost_entries: list[tuple[str, Path]],
    *,
    wpcost_additions: Sequence[tuple[str, Path, set[str]]] = (),
    definitions: Sequence[tuple[str, Path, set[str]]] = (),
) -> dict[str, Any]:
    root = Path(game_root).resolve()
    base_archive, base_sha = ensure_base(root)
    build_info = detect_game_build(root)

    if not (wpcost_entries or wpcost_additions or definitions):
        restored = restore_char(root)
        return {"mode": "baseline", "changed": restored, "charSHA256": detect_game_build(root)["charSHA256"], "mergedUnits": {}}

    with tempfile.TemporaryDirectory(prefix="char-apply-") as tmp_dir:
        tmp = Path(tmp_dir)
        out_arc = tmp / "char.vromfs.bin"
        merged_units: dict[str, list[str]] = {}
        updates: dict[str, bytes] = {}
        wpcost_member = "config/wpcost.blk"
        mode = "additions"
        if len(wpcost_entries) == 1:
            mod_id, wp_path = wpcost_entries[0]
            diff = inspect_wpcost_diff(root, wp_path)
            merged_units[mod_id] = diff["touchedUnits"]
            updates[wpcost_member] = Path(wp_path).read_bytes()
            mode = "single"
        elif wpcost_entries:
            updates[wpcost_member], merged_units = _merge_wpcost_bytes(root, wpcost_entries)
            mode = "merged"
        if wpcost_additions:
            updates[wpcost_member], added_units = _add_blocks(
                root, base_archive, wpcost_member, wpcost_additions, current=updates.get(wpcost_member),
            )
            for mod_id, units in added_units.items():
                merged_units.setdefault(mod_id, []).extend(units)
        mod_definitions = {}
        if definitions:
            member = "config/modifications.blk"
            updates[member], mod_definitions = _add_blocks(root, base_archive, member, definitions, parent="modifications")

        next_sha = _pack_char_archive(root, base_archive, updates, out_arc)
        changed = build_info["charSHA256"].lower() != next_sha or sha256_file(root / CHAR_REL).lower() != next_sha
        if changed:
            _install_char_archive(root, out_arc, next_sha)
        return {"mode": mode, "changed": changed, "charSHA256": next_sha, "mergedUnits": merged_units,
                "modificationDefinitions": mod_definitions}


def restore_char(game_root: Path) -> bool:
    root = Path(game_root).resolve()
    base_archive, base_sha = ensure_base(root)
    target = root / CHAR_REL
    manifest_path = root / CLIENT_BUILD_REL
    manifest = read_json(manifest_path, {})
    changed = False
    if not target.is_file() or sha256_file(target) != base_sha:
        _install_char_archive(root, base_archive, base_sha)
        changed = True
    elif str(manifest.get("charSHA256", "")).lower() != base_sha.lower():
        manifest["charSHA256"] = base_sha
        atomic_write_json(manifest_path, manifest)
        changed = True
    return changed
