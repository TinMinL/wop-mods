"""In-memory ACES resource builder (~2s vs ~4min disk unpack) with stock baseline pinning."""
from __future__ import annotations

import hashlib
import io
import json
import msvcrt
import os
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import scriptmod_core as sm
from common import (
    CLIENT_BUILD_REL,
    RESOURCE_LOCK_REL,
    WORKSHOP_REL,
    WorkshopError,
    atomic_copy,
    atomic_write_json,
    detect_game_build,
    read_json,
    sha256_file,
    verify_vromfs_structure,
)


def _codecs(game_root: Path) -> dict[str, Any]:
    tools_dir = str(Path(game_root).resolve() / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import extract_resources  # noqa: F401
    from blk.binary import compose_names, compose_partial_slim_zst, serialize_names
    from blk.binary.constructor import (
        BlockCon,
        BlockInfo,
        Id_of_root,
        InvNames,
        Names,
        ParamInfo,
        TaggedOffset,
        codes_types_map,
    )
    from blk.types import Name, Str
    from vromfs.bin import BinFile, PlatformType
    from vromfs.vromfs import VromfsFile
    from zstandard import ZstdCompressor, ZstdDecompressor

    return {
        "BinFile": BinFile,
        "PlatformType": PlatformType,
        "VromfsFile": VromfsFile,
        "compose_names": compose_names,
        "compose_partial_slim_zst": compose_partial_slim_zst,
        "serialize_names": serialize_names,
        "BlockCon": BlockCon,
        "BlockInfo": BlockInfo,
        "Id_of_root": Id_of_root,
        "InvNames": InvNames,
        "Names": Names,
        "ParamInfo": ParamInfo,
        "TaggedOffset": TaggedOffset,
        "codes_types_map": codes_types_map,
        "Name": Name,
        "Str": Str,
        "ZstdCompressor": ZstdCompressor,
        "ZstdDecompressor": ZstdDecompressor,
    }


@contextmanager
def _resource_lock(game_root: Path):
    lock_path = Path(game_root) / RESOURCE_LOCK_REL
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise WorkshopError("work/mod-runtime/resource-build.lock 正被占用。") from exc
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def _stock_dir(game_root: Path, client_version: str) -> Path:
    return Path(game_root) / WORKSHOP_REL / "stock-aces" / (client_version or "unknown")


def pin_stock_aces(game_root: Path) -> dict[str, Any] | None:
    """Capture stock client/aces.vromfs.bin cleanly BEFORE script overlays alter base-aces."""
    root = Path(game_root).resolve()
    cb = read_json(root / CLIENT_BUILD_REL, {})
    client_ver = str(cb.get("clientVersion") or "")
    sdir = _stock_dir(root, client_ver)
    meta_path = sdir / "meta.json"
    pinned_arc = sdir / "aces.vromfs.bin"
    if pinned_arc.is_file() and meta_path.is_file():
        return read_json(meta_path)

    if cb.get("modsFingerprint") == "scriptmod-pending":
        return None
    live_aces = root / "client/aces.vromfs.bin"
    rb = cb.get("resourceBuild") or {}
    base_rel = rb.get("baseAcesArchive") or f"data/client-base/{client_ver}/aces.vromfs.bin"
    base_aces = root / base_rel
    if not live_aces.is_file() or not base_aces.is_file():
        return None

    live_sha = sha256_file(live_aces)
    base_sha = sha256_file(base_aces)
    if live_sha.lower() != str(cb.get("acesSHA256", "")).lower():
        return None
    if base_sha.lower() != str(rb.get("baseAcesSHA256", "")).lower():
        return None

    # Only pin if current state has zero non-builtin user mods enabled (or if no user mods in registry)
    reg = read_json(root / "work/mod-runtime/registry.json", {})
    loaded = list(reg.get("loaded", []) if isinstance(reg, dict) else [])
    if any(mid not in ("m1agds", "zbd100") for mid in loaded):
        return None

    sdir.mkdir(parents=True, exist_ok=True)
    atomic_copy(live_aces, pinned_arc)
    meta = {
        "schemaVersion": 1,
        "clientVersion": client_ver,
        "acesSHA256": live_sha,
        "baseAcesSHA256": base_sha,
        "modsFingerprint": str(cb.get("modsFingerprint", "none")),
    }
    atomic_write_json(meta_path, meta)
    return meta


def _commit_aces(root: Path, incoming: Path, manifest: dict[str, Any], old_manifest_bytes: bytes) -> None:
    target = root / "client/aces.vromfs.bin"
    manifest_path = root / CLIENT_BUILD_REL
    tx_dir = root / "work/mod-runtime/resource-transaction"
    if tx_dir.exists():
        shutil.rmtree(tx_dir, ignore_errors=True)
    tx_dir.mkdir(parents=True, exist_ok=True)
    aces_before = tx_dir / "aces.before"
    manifest_before = tx_dir / "manifest.before"
    atomic_copy(target, aces_before)
    manifest_before.write_bytes(old_manifest_bytes)
    try:
        atomic_copy(incoming, target)
        atomic_write_json(manifest_path, manifest)
        if sha256_file(target).lower() != str(manifest["acesSHA256"]).lower():
            raise WorkshopError("提交 client/aces.vromfs.bin 后哈希校验失败。")
    except BaseException:
        if aces_before.is_file():
            atomic_copy(aces_before, target)
        manifest_path.write_bytes(old_manifest_bytes)
        raise
    finally:
        shutil.rmtree(tx_dir, ignore_errors=True)


def _remap_slim_zst_nm(
    codecs: dict[str, Any],
    payload: bytes,
    stock_base_names: list[Any],
    mod_names: list[str],
    merged_names_seq: list[Any],
    inv_merged_names: dict[Any, int],
    arc_dctx: Any,
) -> bytes:
    """Losslessly remap SLIM_ZST (0x04/0x05) name/string indices from mod-local nm to merged nm."""
    if not payload or payload[0] not in (4, 5) or not mod_names:
        return payload

    Name = codecs["Name"]
    Str = codecs["Str"]
    base_set = set(stock_base_names)
    mod_orig_names = list(stock_base_names)
    seen = set(base_set)
    for s in mod_names:
        n = Name.of(s)
        if n not in seen:
            mod_orig_names.append(n)
            seen.add(n)

    id_map: dict[int, int] = {}
    base_len = len(stock_base_names)
    for old_idx in range(base_len, len(mod_orig_names)):
        nm_obj = mod_orig_names[old_idx]
        new_idx = inv_merged_names.get(nm_obj)
        if new_idx is not None and new_idx != old_idx:
            id_map[old_idx] = new_idx
    if not id_map:
        return payload

    decomp = arc_dctx if (payload[0] == 5 and arc_dctx is not None) else codecs["ZstdDecompressor"]()
    raw_decompressed = decomp.stream_reader(io.BytesIO(payload[1:])).read()
    bs = io.BytesIO(raw_decompressed)
    codecs["Names"].parse_stream(bs)
    obj = codecs["BlockCon"].parse_stream(bs)

    TaggedOffset = codecs["TaggedOffset"]
    codes_types_map = codecs["codes_types_map"]
    ParamInfo = codecs["ParamInfo"]
    BlockInfo = codecs["BlockInfo"]
    Id_of_root = codecs["Id_of_root"]

    new_params = []
    for p in obj.params:
        nid = id_map.get(p.name_id, p.name_id)
        pdata = p.data
        if codes_types_map[p.type_id] is Str:
            tag, off = TaggedOffset.parse(pdata)
            if tag == 1 and off in id_map:
                pdata = TaggedOffset.build([1, id_map[off]])
        new_params.append(ParamInfo(nid, p.type_id, pdata))

    new_blocks = []
    for b in obj.blocks:
        bnid = Name.of_root if b.name_id is Id_of_root else id_map.get(b.name_id, b.name_id)
        new_blocks.append(BlockInfo(bnid, b.params_count, b.blocks_count, b.block_offset))

    obj.params = new_params
    obj.blocks = new_blocks

    raw_out = io.BytesIO()
    codecs["Names"].build_stream({}, raw_out)
    codecs["BlockCon"].build_stream(obj, raw_out)
    remapped = b"\x04" + codecs["ZstdCompressor"]().compress(raw_out.getvalue())

    # Round-trip sanity verify against merged nm table
    codecs["compose_partial_slim_zst"](merged_names_seq, io.BytesIO(remapped[1:]), codecs["ZstdDecompressor"]())
    return remapped


def _read_stock_nm_names(root: Path, client_ver: str, codecs: dict[str, Any], fallback_names: list[Any]) -> list[Any]:
    stock_arc = _stock_dir(root, client_ver) / "aces.vromfs.bin"
    if stock_arc.is_file():
        with codecs["BinFile"](stock_arc) as packed:
            with codecs["VromfsFile"](packed) as arc:
                nm_raw = arc.unpack_into(Path("nm")).getvalue()
                return list(codecs["compose_names"](io.BytesIO(nm_raw), arc.dctx).names)
    return fallback_names


def _sync_native_overlay(
    root: Path,
    client_ver: str,
    extra_names: list[str],
    remapped_payloads: dict[str, bytes],
) -> str | None:
    """Write or remove 0.9.6+ official data/client-base/<ver>/overlay/ and return canonical overlaySHA256."""
    overlay_root = root / "data" / "client-base" / client_ver / "overlay"
    if overlay_root.exists():
        shutil.rmtree(overlay_root)
    if not extra_names and not remapped_payloads:
        return None

    overlay_root.mkdir(parents=True, exist_ok=True)
    members_map: dict[str, str] = {}
    for rel, payload in sorted(remapped_payloads.items()):
        norm_rel = rel.lower()
        dst = overlay_root / "aces" / norm_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(payload)
        members_map[norm_rel] = hashlib.sha256(payload).hexdigest()

    aces_entry: dict[str, Any] = {"members": members_map}
    if extra_names:
        aces_entry["nmExtras"] = list(extra_names)
    manifest_doc = {
        "schemaVersion": 1,
        "clientVersion": client_ver,
        "archives": {"aces": aces_entry},
    }
    atomic_write_json(overlay_root / "manifest.json", manifest_doc)

    tools_dir = str(root / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import mod_resource_overlay  # noqa: E402

    ov = mod_resource_overlay.load_overlay(root, client_ver)
    if ov is None:
        raise WorkshopError("写入官方 overlay 后未能通过 load_overlay() 校验。")
    return ov.sha256


def _probe_native_overlay_sha(root: Path, client_ver: str) -> str | None:
    overlay_root = root / "data" / "client-base" / client_ver / "overlay"
    if not overlay_root.is_dir():
        return None
    tools_dir = str(root / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import mod_resource_overlay  # noqa: E402

    try:
        ov = mod_resource_overlay.load_overlay(root, client_ver)
        return ov.sha256 if ov is not None else None
    except Exception:
        return "__INVALID__"


def rebuild_aces_in_memory(
    game_root: Path,
    *,
    file_owners: dict[str, tuple[str, list[str]]] | None = None,
    force_rebuild: bool = False,
) -> dict[str, Any]:
    """Rebuild client/aces.vromfs.bin purely in memory with identical SHA-1 verification."""
    root = Path(game_root).resolve()
    info = detect_game_build(root)
    client_ver = info["clientVersion"]

    with _resource_lock(root):
        manifest_path = root / CLIENT_BUILD_REL
        before_bytes = manifest_path.read_bytes()
        manifest = json.loads(before_bytes.decode("utf-8-sig"))
        rb = manifest.get("resourceBuild") or {}
        base_rel = rb.get("baseAcesArchive") or f"data/client-base/{client_ver}/aces.vromfs.bin"
        base_path = (root / base_rel).resolve()
        if not base_path.is_file():
            raise WorkshopError(f"缺少模组基础档案：{base_rel}")
        expected_base_sha = str(rb.get("baseAcesSHA256", "")).lower()
        actual_base_sha = sha256_file(base_path)
        if not expected_base_sha or actual_base_sha != expected_base_sha:
            raise WorkshopError("baseAcesArchive 校验失败：与 client-build.json 不一致。")

        pins = {
            "win64/aces.exe": "patchedSHA256",
            "gui.vromfs.bin": "guiSHA256",
            "game.vromfs.bin": "gameSHA256",
            "aces.vromfs.bin": "acesSHA256",
        }
        if manifest.get("cefHelperSHA256"):
            pins["win64/cefprocess.exe"] = "cefHelperSHA256"
        for rel, key in pins.items():
            expected = str(manifest.get(key, "")).lower()
            if expected and sha256_file(root / "client" / rel) != expected:
                raise WorkshopError(f"客户端核心文件校验失败：{rel}")

        registry = read_json(root / "work/mod-runtime/registry.json", {})
        if not isinstance(registry, dict) or "fingerprint" not in registry:
            raise WorkshopError("缺少 work/mod-runtime/registry.json，请先运行 prepare_mods.py。")

        reg_fp = str(registry["fingerprint"])
        overlay_matches = True
        if info.get("hasNativeOverlay"):
            overlay_matches = rb.get("overlaySHA256") == _probe_native_overlay_sha(root, client_ver)
        if not force_rebuild and manifest.get("modsFingerprint", "none") == reg_fp and overlay_matches:
            return {
                "rebuilt": False,
                "version": client_ver,
                "fingerprint": reg_fp,
                "loaded": list(registry.get("loaded", [])),
            }

        # Stock fast-path: restore pinned stock aces.vromfs.bin if fingerprint & base match exactly
        sdir = _stock_dir(root, client_ver)
        stock_meta = read_json(sdir / "meta.json")
        stock_arc = sdir / "aces.vromfs.bin"
        if (
            isinstance(stock_meta, dict)
            and stock_arc.is_file()
            and reg_fp == stock_meta.get("modsFingerprint")
            and actual_base_sha == str(stock_meta.get("baseAcesSHA256", "")).lower()
        ):
            stock_sha = sha256_file(stock_arc)
            if stock_sha == str(stock_meta.get("acesSHA256", "")).lower():
                if info.get("hasNativeOverlay"):
                    _sync_native_overlay(root, client_ver, [], {})
                    manifest.setdefault("resourceBuild", {}).update({
                        "schemaVersion": 2,
                        "overlayManifestVersion": 1,
                        "overlaySHA256": None,
                    })
                manifest["acesSHA256"] = stock_sha
                manifest["modsFingerprint"] = reg_fp
                _commit_aces(root, stock_arc, manifest, before_bytes)
                return {
                    "rebuilt": True,
                    "restoredStock": True,
                    "version": client_ver,
                    "fingerprint": reg_fp,
                    "acesSHA256": stock_sha,
                    "loaded": list(registry.get("loaded", [])),
                }

        # Collect generated asset overlays from work/mod-runtime/assets
        assets_dir = (root / "work/mod-runtime/assets").resolve()
        overlay_files: dict[str, bytes] = {}
        if assets_dir.is_dir():
            for p in assets_dir.rglob("*"):
                if p.is_file():
                    rel = p.relative_to(assets_dir).as_posix()
                    if rel != rel.lower():
                        raise WorkshopError(f"生成资源路径包含大写字符：{rel}")
                    overlay_files[rel] = p.read_bytes()

        extra_names = list(registry.get("names") or [])
        codecs = _codecs(root)
        BinFile = codecs["BinFile"]
        PlatformType = codecs["PlatformType"]
        VromfsFile = codecs["VromfsFile"]
        version_tuple = tuple(int(p) for p in client_ver.split("."))
        file_owners = dict(file_owners or {})
        remapped_payloads: dict[str, bytes] = {}
        remapped_files = 0
        disable_pipeline_wait = rb.get("waitForPipelinesCompilation") is False

        with tempfile.TemporaryDirectory(prefix="aces-mem-", dir=root / "work/mod-runtime") as tmp_dir:
            output = Path(tmp_dir) / "aces.next"
            if not overlay_files and not extra_names and not disable_pipeline_wait:
                shutil.copyfile(base_path, output)
            else:
                base_bytes = base_path.read_bytes()
                trailer = base_bytes[-256:]
                members: dict[str, bytes] = {}
                with BinFile(base_path) as packed:
                    if tuple(packed.version) != version_tuple:
                        raise WorkshopError("base-aces.vromfs.bin 版本不一致。")
                    with VromfsFile(packed) as arc:
                        dctx = arc.dctx
                        for member in arc.meta.names_data:
                            rel = member.as_posix()
                            if member.is_absolute() or ".." in member.parts or ":" in rel or "\\" in rel:
                                raise WorkshopError(f"base-aces 内部路径非法：{rel}")
                            buf = io.BytesIO()
                            arc.unpack_into(member, buf)
                            members[rel] = buf.getvalue()

                names_file = codecs["compose_names"](io.BytesIO(members["nm"]), dctx)
                base_arc_names = list(names_file.names)
                stock_base_names = _read_stock_nm_names(root, client_ver, codecs, base_arc_names)
                inv_names = codecs["InvNames"](base_arc_names)

                if extra_names:
                    for value in extra_names:
                        nm_obj = codecs["Name"].of(value)
                        if nm_obj not in inv_names:
                            inv_names[nm_obj] = len(inv_names)
                    nm_out = io.BytesIO()
                    codecs["serialize_names"](inv_names, names_file.dict_digest, codecs["ZstdCompressor"](), nm_out)
                    members["nm"] = nm_out.getvalue()

                merged_names_seq = list(inv_names.keys())
                for rel, payload in overlay_files.items():
                    owner_info = file_owners.get(rel)
                    if owner_info and owner_info[1] and payload and payload[0] in (4, 5):
                        new_payload = _remap_slim_zst_nm(
                            codecs,
                            payload,
                            stock_base_names,
                            owner_info[1],
                            merged_names_seq,
                            inv_names,
                            dctx,
                        )
                        if new_payload != payload:
                            remapped_files += 1
                            remapped_payloads[rel] = new_payload
                        payload = new_payload
                    members[rel] = payload

                if disable_pipeline_wait and (root / "tools/aces_render_settings.py").is_file():
                    tools_dir = str(root / "tools")
                    if tools_dir not in sys.path:
                        sys.path.insert(0, tools_dir)
                    from aces_render_settings import SETTINGS_MEMBER, disable_pipeline_loading_wait

                    if SETTINGS_MEMBER in members:
                        members[SETTINGS_MEMBER] = disable_pipeline_loading_wait(members[SETTINGS_MEMBER])

                raw_bytes = sm._pack_vromfs_in_memory(members)
                raw_stream = io.BytesIO(raw_bytes)
                with output.open("wb") as stream:
                    BinFile.pack_into(raw_stream, stream, PlatformType.PC, version_tuple, True, True, len(raw_bytes))
                    stream.write(trailer)

                verify_vromfs_structure(
                    root,
                    output,
                    members,
                    expected_version=version_tuple,
                    baseline_nm=base_arc_names,
                )

            overlay_sha: str | None = None
            if info.get("hasNativeOverlay"):
                overlay_sha = _sync_native_overlay(root, client_ver, extra_names, remapped_payloads)
                manifest.setdefault("resourceBuild", {}).update({
                    "schemaVersion": 2,
                    "overlayManifestVersion": 1,
                    "overlaySHA256": overlay_sha,
                })

            manifest["acesSHA256"] = sha256_file(output)
            manifest["modsFingerprint"] = reg_fp
            _commit_aces(root, output, manifest, before_bytes)
            return {
                "rebuilt": True,
                "restoredStock": False,
                "version": client_ver,
                "fingerprint": reg_fp,
                "overlaySHA256": overlay_sha,
                "acesSHA256": manifest["acesSHA256"],
                "loaded": list(registry.get("loaded", [])),
                "remappedSlimFiles": remapped_files,
            }
