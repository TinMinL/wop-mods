"""Add-only native model asset overlay (grp_hdr + dynModelDesc + mod_*.grp/.dxp.bin)."""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import scriptmod_core as sm
from common import (
    WORKSHOP_REL,
    WorkshopError,
    atomic_copy,
    atomic_write_json,
    detect_game_build,
    read_json,
    sha256_file,
    verify_vromfs_structure,
)

BASE_RES_REL = "client/content/base/res"
GRP_HDR = "grp_hdr.vromfs.bin"
DESC = "dynModelDesc.bin"
ASSET_STATE_REL = "work/mod-runtime/asset-state.json"


def _codecs(game_root: Path) -> dict[str, Any]:
    tools_dir = str(Path(game_root).resolve() / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import extract_resources  # noqa: F401
    from blk.binary import compose_fat, compose_partial_fat, serialize_fat
    from blk.types import Name, Str
    from vromfs.bin import BinFile, PlatformType
    from vromfs.vromfs import VromfsFile
    from zstandard import ZstdCompressor, ZstdDecompressor

    return {
        "BinFile": BinFile,
        "PlatformType": PlatformType,
        "VromfsFile": VromfsFile,
        "compose_fat": compose_fat,
        "compose_partial_fat": compose_partial_fat,
        "serialize_fat": serialize_fat,
        "Name": Name,
        "Str": Str,
        "ZstdCompressor": ZstdCompressor,
        "ZstdDecompressor": ZstdDecompressor,
    }


def _md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_base(game_root: Path, client_version: str) -> Path:
    root = Path(game_root).resolve()
    base_dir = root / WORKSHOP_REL / "asset-base" / client_version
    if (base_dir / GRP_HDR).is_file() and (base_dir / DESC).is_file():
        return base_dir

    # Reuse validated legacy base if present
    legacy_dir = root / "work/mod-manager/asset-base" / client_version
    if (legacy_dir / GRP_HDR).is_file() and (legacy_dir / DESC).is_file():
        base_dir.mkdir(parents=True, exist_ok=True)
        atomic_copy(legacy_dir / GRP_HDR, base_dir / GRP_HDR)
        atomic_copy(legacy_dir / DESC, base_dir / DESC)
        atomic_write_json(
            base_dir / "base.json",
            {
                "grpHdrSHA256": sha256_file(base_dir / GRP_HDR),
                "descSHA256": sha256_file(base_dir / DESC),
            },
        )
        return base_dir

    live_dir = root / BASE_RES_REL
    if not (live_dir / GRP_HDR).is_file() or not (live_dir / DESC).is_file():
        raise WorkshopError("当前客户端缺少 client/content/base/res/grp_hdr.vromfs.bin 或 dynModelDesc.bin")
    base_dir.mkdir(parents=True, exist_ok=True)
    atomic_copy(live_dir / GRP_HDR, base_dir / GRP_HDR)
    atomic_copy(live_dir / DESC, base_dir / DESC)
    atomic_write_json(
        base_dir / "base.json",
        {
            "grpHdrSHA256": sha256_file(base_dir / GRP_HDR),
            "descSHA256": sha256_file(base_dir / DESC),
        },
    )
    return base_dir


def _read_state(game_root: Path, client_version: str) -> dict[str, Any]:
    raw = read_json(Path(game_root) / ASSET_STATE_REL)
    if isinstance(raw, dict):
        return raw
    return {"schemaVersion": 1, "version": client_version, "files": [], "ready": False}


def _load_respacks(m: dict[str, Any], source: Path):
    raw = (source / "respacks.blk").read_bytes()
    if raw[0] == 1:
        return m["compose_partial_fat"](io.BytesIO(raw[1:]))
    raise WorkshopError("respacks.blk 格式不支持")


def _add_pack(m: dict[str, Any], manifest, listing_name: str, pack: str, hash_value: str) -> None:
    listing = manifest.get_first(m["Name"].of(listing_name))
    if listing is None:
        raise WorkshopError(f"respacks.blk 缺少 {listing_name}")
    packs = listing[m["Name"].of("pack")]
    if any(str(v) == pack for v in packs):
        raise WorkshopError(f"资产包冲突（已存在）：{pack}")
    packs.append(m["Str"](pack))
    hashes = manifest.get_first(m["Name"].of("hash_md5"))
    if m["Name"].of(pack) in hashes:
        raise WorkshopError(f"资产哈希冲突（已存在）：{pack}")
    hashes[m["Name"].of(pack)] = [m["Str"](hash_value)]


def _load_desc(m: dict[str, Any], path: Path):
    raw = path.read_bytes()
    if raw[0] == 2:
        size = int.from_bytes(raw[1:4], "little")
        if size != len(raw) - 4:
            raise WorkshopError(f"dynModelDesc 长度不一致：{path}")
        data = m["ZstdDecompressor"]().decompress(raw[4:])
        return m["compose_fat"](io.BytesIO(data)), True
    if raw[0] == 1:
        return m["compose_partial_fat"](io.BytesIO(raw[1:])), False
    raise WorkshopError(f"不支持的 dynModelDesc 格式：{path}")


def _save_desc(m: dict[str, Any], section, path: Path, compressed: bool) -> None:
    stream = io.BytesIO()
    m["serialize_fat"](section, stream)
    payload = stream.getvalue()
    if compressed:
        packed = m["ZstdCompressor"]().compress(payload)
        raw = b"\x02" + len(packed).to_bytes(3, "little") + packed
    else:
        raw = b"\x01" + payload
    path.write_bytes(raw)


def _cleanup_orphans(root: Path, previous_files: list[str], current_files: set[str]) -> list[str]:
    removed: list[str] = []
    res_root = (root / BASE_RES_REL).resolve()
    for rel in previous_files:
        norm_rel = rel.replace("\\", "/")
        if norm_rel in current_files:
            continue
        candidate = (root / norm_rel).resolve()
        if candidate.is_relative_to(res_root) and candidate.name.startswith("mod_") and candidate.is_file():
            candidate.unlink()
            removed.append(norm_rel)
    return removed


def apply_assets(
    game_root: Path,
    assets: list[dict[str, str]],
    descriptors: list[Path] | None = None,
) -> dict[str, Any]:
    """Deploy native GRP/DXP assets + descriptors and remove stale mod_* orphans."""
    root = Path(game_root).resolve()
    info = detect_game_build(root)
    client_ver = info["clientVersion"]
    descriptors = list(descriptors or [])

    if not assets and not descriptors:
        changed = restore_assets(root)
        return {"ready": False, "changed": changed, "files": 0}

    base_dir = ensure_base(root, client_ver)
    target_root = root / BASE_RES_REL
    prev_state = _read_state(root, client_ver)
    previous_files = list(prev_state.get("files", []))
    m = _codecs(root)

    with tempfile.TemporaryDirectory(prefix="asset-apply-") as tmp_dir:
        work = Path(tmp_dir)
        members: dict[str, bytes] = {}
        with m["BinFile"](base_dir / GRP_HDR) as packed:
            version = packed.version
            with m["VromfsFile"](packed) as archive:
                for member in archive.meta.names_data:
                    rel = member.as_posix()
                    if member.is_absolute() or ".." in member.parts or ":" in rel or "\\" in rel:
                        raise WorkshopError(f"grp_hdr 索引路径非法：{rel}")
                    buf = io.BytesIO()
                    archive.unpack_into(member, buf)
                    members[rel] = buf.getvalue()

        raw_res = members.get("respacks.blk")
        if not raw_res or raw_res[0] != 1:
            raise WorkshopError("respacks.blk 格式不支持")
        manifest = m["compose_partial_fat"](io.BytesIO(raw_res[1:]))
        deployed_rels: list[str] = []
        newly_created: list[Path] = []

        try:
            for asset in assets:
                kind = asset["kind"]
                target_name = asset["target"]
                if not target_name.startswith("mod_") or "/" in target_name or "\\" in target_name:
                    raise WorkshopError(f"资产目标必须位于 mod_* 顶层命名空间：{target_name}")
                src_file = Path(asset["source"])
                cache_file = Path(asset["cache"])
                if not src_file.is_file() or not cache_file.is_file():
                    raise WorkshopError(f"资产文件或缓存不存在：{target_name}")

                dest = target_root / target_name
                rel_posix = str(dest.relative_to(root)).replace("\\", "/")
                existed_before = dest.is_file()
                if not existed_before or sha256_file(dest) != sha256_file(src_file):
                    atomic_copy(src_file, dest)
                    if not existed_before:
                        newly_created.append(dest)
                deployed_rels.append(rel_posix)

                if kind == "model":
                    if not target_name.endswith(".grp") or not cache_file.name.endswith(".grpcache.bin"):
                        raise WorkshopError(f"模型资产格式错误：{target_name}")
                    members[target_name[:-4] + ".grpcache.bin"] = cache_file.read_bytes()
                    _add_pack(m, manifest, "gameResPacks", target_name, _md5_file(src_file))
                elif kind == "texture":
                    if not target_name.endswith(".dxp.bin") or not cache_file.name.endswith(".dxp.bincache.bin"):
                        raise WorkshopError(f"纹理资产格式错误：{target_name}")
                    members[target_name + "cache.bin"] = cache_file.read_bytes()
                    _add_pack(m, manifest, "ddsxTexPacks", target_name, _md5_file(src_file))
                else:
                    raise WorkshopError(f"未知资产类型：{kind}")

            out_res = io.BytesIO()
            m["serialize_fat"](manifest, out_res)
            members["respacks.blk"] = out_res.getvalue()

            raw_hdr_bytes = sm._pack_vromfs_in_memory(members)
            raw_hdr_stream = io.BytesIO(raw_hdr_bytes)
            next_index = work / GRP_HDR
            with next_index.open("wb") as out:
                m["BinFile"].pack_into(raw_hdr_stream, out, m["PlatformType"].PC, version, True, False, len(raw_hdr_bytes))
            verify_vromfs_structure(root, next_index, members)

            next_desc = work / DESC
            if descriptors:
                base_desc, compressed = _load_desc(m, base_dir / DESC)
                for desc_path in descriptors:
                    delta, _ = _load_desc(m, Path(desc_path))
                    for key in delta.keys():
                        if key in base_desc:
                            raise WorkshopError(f"dynModelDesc 条目冲突：{key}")
                        base_desc[key] = delta[key]
                _save_desc(m, base_desc, next_desc, compressed)
            else:
                shutil.copy2(base_dir / DESC, next_desc)

            atomic_copy(next_index, target_root / GRP_HDR)
            atomic_copy(next_desc, target_root / DESC)
        except BaseException:
            for p in newly_created:
                p.unlink(missing_ok=True)
            atomic_copy(base_dir / GRP_HDR, target_root / GRP_HDR)
            atomic_copy(base_dir / DESC, target_root / DESC)
            raise

    orphans = _cleanup_orphans(root, previous_files, set(deployed_rels))
    atomic_write_json(
        root / ASSET_STATE_REL,
        {
            "schemaVersion": 1,
            "version": client_ver,
            "ready": True,
            "files": sorted(set(deployed_rels)),
            "assets": len(assets),
            "descriptors": len(descriptors),
        },
    )
    return {
        "ready": True,
        "changed": True,
        "files": len(deployed_rels),
        "orphansRemoved": orphans,
    }


def restore_assets(game_root: Path) -> bool:
    root = Path(game_root).resolve()
    info = detect_game_build(root)
    client_ver = info["clientVersion"]
    base_dir = root / WORKSHOP_REL / "asset-base" / client_ver
    if not (base_dir / GRP_HDR).is_file() or not (base_dir / DESC).is_file():
        legacy_dir = root / "work/mod-manager/asset-base" / client_ver
        if (legacy_dir / GRP_HDR).is_file() and (legacy_dir / DESC).is_file():
            base_dir = legacy_dir
        else:
            return False

    target_root = root / BASE_RES_REL
    state = _read_state(root, client_ver)
    changed = False
    for fname in (GRP_HDR, DESC):
        if not (target_root / fname).is_file() or sha256_file(target_root / fname) != sha256_file(base_dir / fname):
            atomic_copy(base_dir / fname, target_root / fname)
            changed = True

    removed = _cleanup_orphans(root, list(state.get("files", [])), set())
    if removed:
        changed = True
    atomic_write_json(
        root / ASSET_STATE_REL,
        {"schemaVersion": 1, "version": client_ver, "ready": False, "files": []},
    )
    return changed
