"""Reversible, transaction-safe script & AI overlay loader for WarThunderOffline (2.61.x).

Manages declarative script mods (`script_mod.json`) targeting:
  - client/game.vromfs.bin (.das scripts)
  - client/gui.vromfs.bin (.nut scripts, excluding protected free-notice files)
  - data/client-base/<ver>/aces.vromfs.bin (ailist.blk, wtlibs/templates/units.blk, etc.)
    with automatic handoff to WOP Mod Manager v1.6 (`tools/rebuild_mod_resources.py`)

Design guarantees:
  1. Read-only baseline snapshot under <game>/work/script-mod-runtime/baseline/<ver>/
  2. Never mutates WarThunderOffline files unless enable/disable/restore-all is invoked
  3. Order-preserving binary BLK append (`blkAppendBlocks`) without DictSection reordering
  4. Enforces `free_notice_policy.verify_tree` before committing any gui.vromfs.bin
  5. Crash-safe atomic transaction journal & automatic recovery
"""
from __future__ import annotations

import argparse
from collections import OrderedDict, deque
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import importlib.util
import inspect
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile


DEFAULT_GAME_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
SCHEMA_VERSION = 1
MOD_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,47}$")
PROTECTED_FILES = {
    ("gui", "gui/offline/free_notice.tpl"),
    ("gui", "scripts/offline/settings.nut"),
    ("gui", "scripts/offline/versionannouncement.nut"),
    ("gui", "scripts/changelog/changelogstate.nut"),
    ("gui", "reactivegui/changelog/changelog.ui.nut"),
    ("gui", "scripts/login/loginwt.nut"),
    ("gui", "scripts/mainmenu/topmenubuttonsconfigs.nut"),
    ("gui", "scripts/onlineshop/url.nut"),
    ("game", "nm"),
    ("gui", "nm"),
    ("aces", "nm"),
}
RUNTIME_SUBDIR = Path("work/script-mod-runtime")
RUNTIME_CONFIG_DIR = Path("work/mod-runtime/script-mods")
ALLOWED_ARCHIVES = ("game", "gui", "aces")
ALLOWED_TEXT_MODES = ("insert_after", "insert_before", "replace_exact", "append")

LONG_WIDTHS = {4: 8, 5: 12, 6: 16, 7: 8, 8: 12, 11: 48, 12: 8, 13: 16}
INLINE_TYPES = {2, 3, 9, 10}


class ScriptModError(RuntimeError):
    pass


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_utc(text: str | None) -> datetime | None:
    if not isinstance(text, str) or not text.strip():
        return None
    raw = text.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def is_utc_later(candidate: str | None, baseline: str | None) -> bool:
    dt_c = _parse_utc(candidate)
    dt_b = _parse_utc(baseline)
    if dt_c is None or dt_b is None:
        return False
    return dt_c > dt_b


def hash_package_dir(pkg_dir: Path) -> str:
    """Hash package paths and file contents, ignoring generated cache files."""
    pkg_dir = Path(pkg_dir)
    if not pkg_dir.is_dir():
        return ""
    h = hashlib.sha256()
    entries: list[tuple[str, Path]] = []
    for p in pkg_dir.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(pkg_dir).as_posix()
        parts_lower = [part.lower() for part in p.relative_to(pkg_dir).parts]
        if "__pycache__" in parts_lower or parts_lower[-1].endswith(".pyc") or parts_lower[-1] in ("thumbs.db", ".ds_store"):
            continue
        entries.append((rel, p))
    entries.sort(key=lambda item: item[0])
    for rel, p in entries:
        fh = hashlib.sha256()
        size = 0
        with p.open("rb") as stream:
            while chunk := stream.read(65536):
                size += len(chunk)
                fh.update(chunk)
        h.update(rel.encode("utf-8"))
        h.update(f"\0{size}\0{fh.hexdigest()}\n".encode("ascii"))
    return h.hexdigest()


def _progress(msg: str) -> None:
    if os.environ.get("SCRIPTMOD_PROGRESS") == "1":
        print(f"[progress] {msg}", file=sys.stderr, flush=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, payload: object) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    atomic_write_bytes(path, text.encode("utf-8"))


def _ensure_sys_libs(game_root: Path) -> None:
    candidates = [
        game_root / "work/python-libs",
        game_root / "work/vromfs-tool/src",
        game_root / "work/blk-tool/src",
        game_root / "tools",
        DEFAULT_GAME_ROOT / "work/python-libs",
        DEFAULT_GAME_ROOT / "work/vromfs-tool/src",
        DEFAULT_GAME_ROOT / "work/blk-tool/src",
        DEFAULT_GAME_ROOT / "tools",
    ]
    for path in reversed(candidates):
        if path.is_dir() and str(path) not in sys.path:
            sys.path.insert(0, str(path))


def _load_codecs(game_root: Path):
    _ensure_sys_libs(game_root)
    import construct as ct

    if not getattr(ct, "_wop_scriptmod_patched", False):
        _read, _write, _seek, _tell = (
            ct.stream_read,
            ct.stream_write,
            ct.stream_seek,
            ct.stream_tell,
        )
        ct.stream_read = lambda stream, length, path="(vromfs)": _read(stream, length, path)
        ct.stream_write = lambda stream, data, length=None, path="(vromfs)": _write(
            stream, data, len(data) if length is None else length, path
        )
        ct.stream_seek = lambda stream, offset, whence=0, path="(vromfs)": _seek(
            stream, offset, whence, path
        )
        ct.stream_tell = lambda stream, path="(vromfs)": _tell(stream, path)
        ct._wop_scriptmod_patched = True

    from vromfs.bin import BinFile, PlatformType
    from vromfs.vromfs import VromfsFile

    return BinFile, PlatformType, VromfsFile


def _check_readable(path: Path, label: str) -> None:
    try:
        with path.open("rb") as stream:
            stream.read(1)
    except PermissionError as exc:
        raise ScriptModError(
            f"权限不足，无法读取 {label}（{path}）。请以管理员身份运行命令或终端"
            "（部分客户端档案可能由管理员权限的 WOP 管理器生成）。"
        ) from exc
    except FileNotFoundError as exc:
        raise ScriptModError(f"缺少必要文件 {label}：{path}") from exc


def _check_writable_target(path: Path, label: str) -> None:
    if not path.exists():
        return
    try:
        with path.open("r+b"):
            pass
    except PermissionError as exc:
        raise ScriptModError(
            f"权限不足，无法写入 {label}（{path}）。请以管理员身份运行。"
        ) from exc


def _running_client(game_root: Path) -> bool:
    exe = (game_root / "client/win64/aces.exe").resolve()
    if not exe.exists():
        return False
    cmd = (
        "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); "
        "@(Get-Process aces -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }) "
        "| ConvertTo-Json -Compress"
    )
    res = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if res.returncode != 0 or not res.stdout.strip():
        return False
    paths = json.loads(res.stdout)
    if isinstance(paths, str):
        paths = [paths]
    wanted = str(exe).casefold()
    return any(isinstance(p, str) and str(Path(p).resolve()).casefold() == wanted for p in paths)


@contextmanager
def _runtime_lock(game_root: Path):
    import msvcrt

    lock_path = game_root / RUNTIME_SUBDIR / "scriptmod.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise ScriptModError("另一个 scriptmod 操作正在进行中，请稍后再试。") from exc
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def _parse_ver_tuple(ver: str) -> tuple[int, ...]:
    parts = ver.strip().split(".")
    if not parts or any(not p.isdigit() for p in parts):
        raise ScriptModError(f"版本号格式非法：{ver!r}")
    return tuple(int(p) for p in parts)


def _pad4(t: tuple[int, ...]) -> tuple[int, int, int, int]:
    if len(t) > 4:
        return (t[0], t[1], t[2], t[3])
    return t + (0,) * (4 - len(t))


def _validate_version_spec(spec: str) -> list[str]:
    if not isinstance(spec, str) or not spec.strip():
        raise ScriptModError(f"clientVersion 不能为空：{spec!r}")
    clauses = [c for c in re.split(r"[\s,]+", spec.strip()) if c]
    if not clauses:
        raise ScriptModError(f"clientVersion 不能为空：{spec!r}")
    for clause in clauses:
        if clause == "*":
            continue
        if clause.endswith(".*"):
            _parse_ver_tuple(clause[:-2])
            continue
        m = re.fullmatch(r"(>=|<=|!=|==|>|<)?(.+)", clause)
        if not m:
            raise ScriptModError(f"clientVersion 条件非法：{clause!r}")
        _parse_ver_tuple(m.group(2))
    return clauses


def version_matches(spec: str, actual: str) -> bool:
    """Match an exact version, wildcard ('2.61.*', '*'), or comparator clauses ('>=2.61.0.0 <3.0.0')."""
    clauses = _validate_version_spec(spec)
    actual_tuple = _parse_ver_tuple(actual)
    actual_4 = _pad4(actual_tuple)
    for clause in clauses:
        if clause == "*":
            continue
        if clause.endswith(".*"):
            prefix = _parse_ver_tuple(clause[:-2])
            if actual_tuple[: len(prefix)] != prefix:
                return False
            continue
        m = re.fullmatch(r"(>=|<=|!=|==|>|<)?(.+)", clause)
        assert m is not None
        op = m.group(1) or "=="
        target_4 = _pad4(_parse_ver_tuple(m.group(2)))
        if op == "==" and actual_4 != target_4:
            return False
        if op == "!=" and actual_4 == target_4:
            return False
        if op == ">=" and actual_4 < target_4:
            return False
        if op == "<=" and actual_4 > target_4:
            return False
        if op == ">" and actual_4 <= target_4:
            return False
        if op == "<" and actual_4 >= target_4:
            return False
    return True


def _validate_rel_posix(value: str, label: str, *, require_lowercase: bool = True) -> str:
    if not isinstance(value, str) or not value:
        raise ScriptModError(f"{label} 必须为非空字符串")
    if "\\" in value or ":" in value or value.startswith("/"):
        raise ScriptModError(f"{label} 必须为 POSIX 相对路径，禁止反斜杠或绝对路径：{value}")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ScriptModError(f"{label} 包含非法路径段：{value}")
    if require_lowercase and value != value.lower():
        raise ScriptModError(f"{label} 必须全小写（VROMFS 检索区分大小写）：{value}")
    return value


def _safe_join(root: Path, rel: str, label: str) -> Path:
    _validate_rel_posix(rel, label, require_lowercase=False)
    resolved = (root / PurePosixPath(rel)).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ScriptModError(f"{label} 路径越界：{rel}")
    return resolved


# ---------------------------------------------------------------------------
# Order-preserving binary BLK parser & serializer (zero DictSection)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OrderedNode:
    block_type: str | None
    parameters: tuple[tuple[str, int, bytes], ...]
    children: tuple["OrderedNode", ...]

    def label(self) -> str:
        name = next(
            (
                v.decode("utf-8", errors="backslashreplace")
                for k, t, v in self.parameters
                if k == "name" and t == 1
            ),
            None,
        )
        return f"{self.block_type}:{name}" if name else (self.block_type or "ROOT")


def _parse_text_blk_scalar(kind: str, raw_value: str, line_no: int) -> tuple[int, bytes]:
    val = raw_value.strip()
    if kind == "t":
        parsed = json.loads(val)
        if not isinstance(parsed, str):
            raise ScriptModError(f"BLK 第 {line_no} 行字符串字面量无效：{raw_value}")
        return 1, parsed.encode("utf-8")
    if kind == "i":
        return 2, struct.pack("<i", int(val, 0))
    if kind == "r":
        return 3, struct.pack("<f", float(val))
    if kind in ("p2", "p3", "p4"):
        n = int(kind[1])
        parts = [float(x.strip()) for x in val.split(",")]
        if len(parts) != n:
            raise ScriptModError(f"BLK 第 {line_no} 行 {kind} 维度不匹配：{raw_value}")
        return n + 2, struct.pack("<" + "f" * n, *parts)
    if kind in ("ip2", "ip3"):
        n = int(kind[2])
        parts = [int(x.strip(), 0) for x in val.split(",")]
        if len(parts) != n:
            raise ScriptModError(f"BLK 第 {line_no} 行 {kind} 维度不匹配：{raw_value}")
        return n + 5, struct.pack("<" + "i" * n, *parts)
    if kind == "b":
        if val not in ("yes", "no"):
            raise ScriptModError(f"BLK 第 {line_no} 行布尔值必须为 yes/no：{raw_value}")
        return 9, struct.pack("<I", 1 if val == "yes" else 0)
    if kind == "c":
        parts = [int(x.strip(), 0) for x in val.split(",")]
        if len(parts) != 4 or any(not 0 <= x <= 255 for x in parts):
            raise ScriptModError(f"BLK 第 {line_no} 行颜色值无效：{raw_value}")
        r, g, b, a = parts
        return 10, bytes((b, g, r, a))
    if kind == "m":
        nums = re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", val)
        if len(nums) != 12:
            raise ScriptModError(f"BLK 第 {line_no} 行矩阵元素数量必须为 12：{raw_value}")
        return 11, struct.pack("<12f", *map(float, nums))
    if kind == "i64":
        return 12, struct.pack("<q", int(val, 0))
    if kind == "ip4":
        parts = [int(x.strip(), 0) for x in val.split(",")]
        if len(parts) != 4:
            raise ScriptModError(f"BLK 第 {line_no} 行 ip4 维度不匹配：{raw_value}")
        return 13, struct.pack("<4i", *parts)
    raise ScriptModError(f"BLK 第 {line_no} 行不支持的参数类型 :{kind}")


def parse_blk_text(text: str) -> OrderedNode:
    stack: list[list] = [[None, [], []]]

    def close() -> None:
        kind, params, children = stack.pop()
        stack[-1][2].append(OrderedNode(kind, tuple(params), tuple(children)))

    for line_no, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("//"):
            continue
        if line == "}":
            if len(stack) == 1:
                raise ScriptModError(f"BLK 第 {line_no} 行出现多余的 '}}'")
            close()
            continue
        m_blk = re.fullmatch(r'("(?:[^"\\]|\\.)*"|[\w./-]+)\s*\{\s*(\})?', line)
        if m_blk:
            name = json.loads(m_blk[1]) if m_blk[1].startswith('"') else m_blk[1]
            stack.append([name, [], []])
            if m_blk[2]:
                close()
            continue
        m_param = re.fullmatch(r'("(?:[^"\\]|\\.)*"|[\w./-]+):(\w+)=(.*)', line)
        if not m_param:
            raise ScriptModError(f"BLK 第 {line_no} 行无法解析：{line}")
        name = json.loads(m_param[1]) if m_param[1].startswith('"') else m_param[1]
        type_id, payload = _parse_text_blk_scalar(m_param[2], m_param[3], line_no)
        stack[-1][1].append((name, type_id, payload))

    if len(stack) != 1:
        raise ScriptModError("BLK 文本存在未闭合的 '{'")
    return OrderedNode(None, tuple(stack[0][1]), tuple(stack[0][2]))


def parse_ordered_blk(raw: bytes, game_root: Path) -> tuple[int, OrderedNode]:
    """Parse FAT (1), FAT_ZST (2), or plain text (0) BLK preserving exact child & parameter order."""
    if not raw:
        raise ScriptModError("BLK 文件为空")
    first = raw[0]
    if first not in (1, 2, 3, 4, 5):
        return 0, parse_blk_text(raw.decode("utf-8-sig"))

    _ensure_sys_libs(game_root)
    from blk.binary.constructor import BlockCon, Names, TaggedOffset
    from zstandard import ZstdDecompressor

    if first == 2:
        dctx = ZstdDecompressor()
        inner = dctx.decompress(raw[4:])
        _, root = parse_ordered_blk(inner, game_root)
        return 2, root
    if first != 1:
        raise ScriptModError(f"暂不支持的二进制 BLK 类型 {first}（blkAppendBlocks 仅支持 FAT/FAT_ZST/文本 BLK）")

    stream = io.BytesIO(raw[1:])
    names = Names.parse_stream(stream)
    body = BlockCon.parse_stream(stream)

    param_offsets = []
    cursor = 0
    for block in body.blocks:
        param_offsets.append(cursor)
        cursor += block.params_count
    if cursor != len(body.params):
        raise ScriptModError("二进制 BLK 参数计数不匹配")

    def str_at(idx: int) -> str:
        if not 0 <= idx < len(names):
            raise ScriptModError(f"BLK 名称索引越界：{idx}")
        return str(names[idx])

    def data_at(offset: int, width: int) -> bytes:
        if offset < 0 or offset + width > len(body.params_data):
            raise ScriptModError("BLK 参数数据偏移越界")
        return bytes(body.params_data[offset : offset + width])

    visited: set[int] = set()

    def visit(index: int) -> OrderedNode:
        if index in visited or not 0 <= index < len(body.blocks):
            raise ScriptModError("二进制 BLK 存在环或无效块索引")
        visited.add(index)
        block = body.blocks[index]
        params = []
        start = param_offsets[index]
        for name_id, type_id, val in body.params[start : start + block.params_count]:
            if type_id == 1:
                tagged_name, offset = TaggedOffset.parse(val)
                if tagged_name:
                    val_bytes = str_at(offset).encode("utf-8")
                else:
                    if not 0 <= offset < len(body.params_data):
                        raise ScriptModError("BLK 字符串偏移越界")
                    end = body.params_data.find(b"\x00", offset)
                    if end < 0:
                        raise ScriptModError("BLK 字符串缺少 NUL 结束符")
                    val_bytes = bytes(body.params_data[offset:end])
            elif type_id in LONG_WIDTHS:
                val_bytes = data_at(int.from_bytes(val, "little"), LONG_WIDTHS[type_id])
            elif type_id in INLINE_TYPES:
                val_bytes = bytes(val)
            else:
                raise ScriptModError(f"不支持的二进制 BLK 参数类型：{type_id}")
            params.append((str_at(name_id), type_id, val_bytes))
        children = (
            tuple(visit(c) for c in range(block.block_offset, block.block_offset + block.blocks_count))
            if block.blocks_count
            else ()
        )
        return OrderedNode(
            None if block.name_id is None else str_at(block.name_id),
            tuple(params),
            children,
        )

    tree = visit(0)
    if len(visited) != len(body.blocks):
        raise ScriptModError("二进制 BLK 存在不可达块")
    return 1, tree


def _bfs_nodes(root: OrderedNode) -> list[OrderedNode]:
    order: list[OrderedNode] = []
    q: deque[OrderedNode] = deque([root])
    while q:
        node = q.popleft()
        order.append(node)
        q.extend(node.children)
    return order


def serialize_ordered_blk(root: OrderedNode, kind: int, game_root: Path) -> bytes:
    """Serialize OrderedNode back to FAT (1) or FAT_ZST (2) preserving exact child & parameter order."""
    if kind not in (1, 2):
        raise ScriptModError(f"无法序列化为类型 {kind}")
    _ensure_sys_libs(game_root)
    from blk.binary.constructor import BlockCon, Names, TaggedOffset
    from blk.types import Name
    from zstandard import ZstdCompressor

    bfs = _bfs_nodes(root)
    inv_names: OrderedDict[Name, int] = OrderedDict()

    def intern(text: str) -> int:
        key = Name.of(text)
        if key not in inv_names:
            inv_names[key] = len(inv_names)
        return inv_names[key]

    for node in bfs:
        if node.block_type is not None:
            intern(node.block_type)
        for p_name, _, _ in node.parameters:
            intern(p_name)

    params_data = io.BytesIO()
    str_offsets: dict[bytes, int] = {}
    long_offsets: dict[tuple[int, bytes], int] = {}

    for node in bfs:
        for _, type_id, val_bytes in node.parameters:
            if type_id == 1 and val_bytes not in str_offsets:
                str_offsets[val_bytes] = params_data.tell()
                params_data.write(val_bytes + b"\x00")

    pad = (-params_data.tell()) % 4
    if pad:
        params_data.write(b"\x00" * pad)

    for node in bfs:
        for _, type_id, val_bytes in node.parameters:
            if type_id in LONG_WIDTHS:
                key = (type_id, val_bytes)
                if key not in long_offsets:
                    if len(val_bytes) != LONG_WIDTHS[type_id]:
                        raise ScriptModError(
                            f"BLK 长字段长度不匹配：type={type_id}, len={len(val_bytes)}"
                        )
                    long_offsets[key] = params_data.tell()
                    params_data.write(val_bytes)

    params: list[tuple[int, int, bytes]] = []
    blocks: list[tuple[object, int, int, int | None]] = []
    next_child_idx = 1

    for idx, node in enumerate(bfs):
        name_id = Name.of_root if idx == 0 else intern(node.block_type or "")
        for p_name, type_id, val_bytes in node.parameters:
            p_name_id = intern(p_name)
            if type_id == 1:
                data = TaggedOffset.build([0, str_offsets[val_bytes]])
            elif type_id in LONG_WIDTHS:
                data = long_offsets[(type_id, val_bytes)].to_bytes(4, "little")
            elif type_id in INLINE_TYPES:
                if len(val_bytes) != 4:
                    raise ScriptModError(f"BLK 内联字段长度必须为 4：type={type_id}")
                data = val_bytes
            else:
                raise ScriptModError(f"不支持写入的参数类型：{type_id}")
            params.append((p_name_id, type_id, data))

        child_count = len(node.children)
        if child_count == 0:
            block_offset = None
        else:
            block_offset = next_child_idx
            next_child_idx += child_count
        blocks.append((name_id, len(node.parameters), child_count, block_offset))

    fat_stream = io.BytesIO()
    fat_stream.write(b"\x01")
    Names.build_stream(inv_names, fat_stream)
    BlockCon.build_stream(
        {
            "params_data": params_data.getvalue(),
            "params": params,
            "blocks": blocks,
        },
        fat_stream,
    )
    fat_bytes = fat_stream.getvalue()

    if kind == 1:
        return fat_bytes

    cctx = ZstdCompressor()
    compressed = cctx.compress(fat_bytes)
    return b"\x02" + len(compressed).to_bytes(3, "little") + compressed


# ---------------------------------------------------------------------------
# Manifest loading & validation
# ---------------------------------------------------------------------------


def _load_manifest_from_dir(mod_dir: Path) -> tuple[dict, dict[str, bytes]]:
    manifest_path = mod_dir / "script_mod.json"
    if not manifest_path.is_file():
        raise ScriptModError(f"缺少清单文件：{manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ScriptModError(f"script_mod.json 解析失败：{exc}") from exc

    files: dict[str, bytes] = {}
    for p in mod_dir.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
            rel = p.relative_to(mod_dir).as_posix()
            files[rel] = p.read_bytes()
    return manifest, files


def _load_manifest_from_zip(zip_path: Path) -> tuple[dict, dict[str, bytes]]:
    with zipfile.ZipFile(zip_path, "r") as zf:
        if "script_mod.json" not in zf.namelist():
            raise ScriptModError(f"ZIP 根目录缺少 script_mod.json：{zip_path}")
        files: dict[str, bytes] = {}
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            _validate_rel_posix(name, "ZIP 条目", require_lowercase=False)
            if "__pycache__" in Path(name).parts or name.endswith(".pyc"):
                continue
            files[name] = zf.read(info)
        try:
            manifest = json.loads(files["script_mod.json"].decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ScriptModError(f"ZIP 内 script_mod.json 解析失败：{exc}") from exc
        return manifest, files


def load_mod_source(source: Path) -> tuple[dict, dict[str, bytes]]:
    if source.is_dir():
        return _load_manifest_from_dir(source)
    if source.is_file() and source.suffix.lower() == ".zip":
        return _load_manifest_from_zip(source)
    raise ScriptModError(f"模组路径既不是目录也不是 ZIP：{source}")


def validate_manifest(manifest: dict, files: dict[str, bytes]) -> dict:
    if not isinstance(manifest, dict):
        raise ScriptModError("script_mod.json 顶层必须是 JSON 对象")

    allowed_keys = {
        "schemaVersion",
        "id",
        "name",
        "version",
        "clientVersion",
        "description",
        "author",
        "priority",
        "dependencies",
        "conflicts",
        "runtimeConfig",
        "addFiles",
        "textPatches",
        "blkAppendBlocks",
    }
    unknown = set(manifest) - allowed_keys
    if unknown:
        raise ScriptModError(f"存在未识别的清单字段：{sorted(unknown)}")

    if manifest.get("schemaVersion") != SCHEMA_VERSION:
        raise ScriptModError(f"schemaVersion 必须为 {SCHEMA_VERSION}")

    mod_id = manifest.get("id")
    if not isinstance(mod_id, str) or not MOD_ID_RE.fullmatch(mod_id):
        raise ScriptModError(f"id 非法（需 2-48 位小写字母/数字/下划线且字母开头）：{mod_id!r}")

    for field, max_len in (("name", 100), ("version", 40), ("clientVersion", 64)):
        val = manifest.get(field)
        if not isinstance(val, str) or not (1 <= len(val) <= max_len):
            raise ScriptModError(f"字段 {field} 非法：{val!r}")
    _validate_version_spec(manifest["clientVersion"])

    priority = manifest.get("priority", 100)
    if type(priority) is not int or not (-1000 <= priority <= 1000):
        raise ScriptModError(f"priority 必须为 [-1000, 1000] 整数：{priority!r}")

    for list_field in ("dependencies", "conflicts"):
        items = manifest.get(list_field, [])
        if not isinstance(items, list) or any(
            not isinstance(x, str) or not MOD_ID_RE.fullmatch(x) for x in items
        ):
            raise ScriptModError(f"字段 {list_field} 必须为合法 mod id 列表")

    rc = manifest.get("runtimeConfig")
    if rc is not None:
        if not isinstance(rc, dict):
            raise ScriptModError("runtimeConfig 必须为对象")
        src = _validate_rel_posix(rc.get("source", ""), "runtimeConfig.source", require_lowercase=False)
        if src not in files:
            raise ScriptModError(f"runtimeConfig.source 不存在：{src}")
        try:
            json.loads(files[src].decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ScriptModError(f"runtimeConfig JSON 无效：{exc}") from exc
        target_name = rc.get("targetName", f"{mod_id}.json")
        if not isinstance(target_name, str) or "/" in target_name or "\\" in target_name or ".." in target_name:
            raise ScriptModError(f"runtimeConfig.targetName 非法：{target_name!r}")

    add_files = manifest.get("addFiles", [])
    if not isinstance(add_files, list):
        raise ScriptModError("addFiles 必须为数组")
    seen_targets: set[tuple[str, str]] = set()
    for idx, entry in enumerate(add_files):
        if not isinstance(entry, dict):
            raise ScriptModError(f"addFiles[{idx}] 必须为对象")
        arc = entry.get("archive")
        if arc not in ALLOWED_ARCHIVES:
            raise ScriptModError(f"addFiles[{idx}].archive 必须为 {ALLOWED_ARCHIVES} 之一：{arc!r}")
        src = _validate_rel_posix(entry.get("source", ""), f"addFiles[{idx}].source", require_lowercase=False)
        tgt = _validate_rel_posix(entry.get("target", ""), f"addFiles[{idx}].target", require_lowercase=True)
        if (arc, tgt) in PROTECTED_FILES:
            raise ScriptModError(f"禁止覆盖受保护文件：{arc}:{tgt}")
        if (arc, tgt) in seen_targets:
            raise ScriptModError(f"addFiles 存在重复目标：{arc}:{tgt}")
        seen_targets.add((arc, tgt))
        if src not in files:
            raise ScriptModError(f"addFiles[{idx}] 源文件不存在：{src}")

    text_patches = manifest.get("textPatches", [])
    if not isinstance(text_patches, list):
        raise ScriptModError("textPatches 必须为数组")
    for idx, entry in enumerate(text_patches):
        if not isinstance(entry, dict):
            raise ScriptModError(f"textPatches[{idx}] 必须为对象")
        arc = entry.get("archive")
        if arc not in ALLOWED_ARCHIVES:
            raise ScriptModError(f"textPatches[{idx}].archive 无效：{arc!r}")
        tgt = _validate_rel_posix(entry.get("target", ""), f"textPatches[{idx}].target", require_lowercase=True)
        if (arc, tgt) in PROTECTED_FILES:
            raise ScriptModError(f"禁止通过 textPatches 修改受保护文件：{arc}:{tgt}")
        mode = entry.get("mode")
        if mode not in ALLOWED_TEXT_MODES:
            raise ScriptModError(f"textPatches[{idx}].mode 无效：{mode!r}")
        if mode != "append":
            has_anchor = "anchor" in entry and entry["anchor"] is not None
            has_anchors = "anchors" in entry and entry["anchors"] is not None
            if has_anchor == has_anchors:
                raise ScriptModError(f"textPatches[{idx}] 必须且只能提供 anchor 或 anchors 之一")
            if has_anchor:
                anchor = entry["anchor"]
                if not isinstance(anchor, str) or not anchor:
                    raise ScriptModError(f"textPatches[{idx}].anchor 必须为非空字符串")
            else:
                anchors = entry["anchors"]
                if not isinstance(anchors, list) or not anchors or any(
                    not isinstance(a, str) or not a for a in anchors
                ):
                    raise ScriptModError(f"textPatches[{idx}].anchors 必须为非空字符串列表")
        if "skipIfPresent" in entry and entry["skipIfPresent"] is not None:
            if not isinstance(entry["skipIfPresent"], str):
                raise ScriptModError(f"textPatches[{idx}].skipIfPresent 必须为字符串")
        if "optional" in entry and type(entry["optional"]) is not bool:
            raise ScriptModError(f"textPatches[{idx}].optional 必须为布尔值")
        content = entry.get("content")
        if not isinstance(content, str):
            raise ScriptModError(f"textPatches[{idx}].content 必须为字符串")

    blk_appends = manifest.get("blkAppendBlocks", [])
    if not isinstance(blk_appends, list):
        raise ScriptModError("blkAppendBlocks 必须为数组")
    for idx, entry in enumerate(blk_appends):
        if not isinstance(entry, dict):
            raise ScriptModError(f"blkAppendBlocks[{idx}] 必须为对象")
        arc = entry.get("archive", "aces")
        if arc != "aces":
            raise ScriptModError(f"blkAppendBlocks[{idx}].archive 目前仅支持 'aces'：{arc!r}")
        tgt = _validate_rel_posix(entry.get("target", ""), f"blkAppendBlocks[{idx}].target", require_lowercase=True)
        if (arc, tgt) in PROTECTED_FILES:
            raise ScriptModError(f"禁止修改受保护文件：{arc}:{tgt}")
        has_src = "source" in entry and entry["source"] is not None
        has_cnt = "content" in entry and entry["content"] is not None
        if has_src == has_cnt:
            raise ScriptModError(f"blkAppendBlocks[{idx}] 必须且只能提供 source 或 content 之一")
        if has_src:
            src = _validate_rel_posix(entry["source"], f"blkAppendBlocks[{idx}].source", require_lowercase=False)
            if src not in files:
                raise ScriptModError(f"blkAppendBlocks[{idx}] 源文件不存在：{src}")
            raw_text = files[src].decode("utf-8-sig")
        else:
            if not isinstance(entry["content"], str):
                raise ScriptModError(f"blkAppendBlocks[{idx}].content 必须为字符串")
            raw_text = entry["content"]
        parsed = parse_blk_text(raw_text)
        if not parsed.children:
            raise ScriptModError(f"blkAppendBlocks[{idx}] 未包含任何顶层 BLK 块")

    return manifest


def validate_command(source: Path) -> dict:
    manifest, files = load_mod_source(source)
    validate_manifest(manifest, files)
    return {
        "valid": True,
        "id": manifest["id"],
        "version": manifest["version"],
        "clientVersion": manifest["clientVersion"],
        "addFiles": len(manifest.get("addFiles", [])),
        "textPatches": len(manifest.get("textPatches", [])),
        "blkAppendBlocks": len(manifest.get("blkAppendBlocks", [])),
    }


# ---------------------------------------------------------------------------
# Baseline, transaction journal, and VROMFS rebuild engine
# ---------------------------------------------------------------------------


def _read_client_build(game_root: Path) -> tuple[dict, bytes]:
    manifest_path = game_root / "data/client-build.json"
    _check_readable(manifest_path, "data/client-build.json")
    raw = manifest_path.read_bytes()
    return json.loads(raw.decode("utf-8-sig")), raw


def _base_aces_rel(manifest: dict, client_ver: str) -> Path:
    rb = manifest.get("resourceBuild", {})
    rel = rb.get("baseAcesArchive") or f"data/client-base/{client_ver}/aces.vromfs.bin"
    return Path(rel)


def _baseline_dir(game_root: Path, client_ver: str) -> Path:
    return game_root / RUNTIME_SUBDIR / "baseline" / client_ver


def _state_path(game_root: Path) -> Path:
    return game_root / RUNTIME_SUBDIR / "state.json"


def _tx_dir(game_root: Path) -> Path:
    return game_root / RUNTIME_SUBDIR / "transaction"


def recover_transaction(game_root: Path) -> bool:
    tx = _tx_dir(game_root)
    journal_path = tx / "journal.json"
    if not journal_path.exists():
        if tx.exists():
            shutil.rmtree(tx)
        return False
    journal = json.loads(journal_path.read_text("utf-8"))
    records = journal.get("files", [])
    all_after = all(
        (game_root / item["target"]).exists()
        and sha256_file(game_root / item["target"]) == item["afterSHA256"]
        for item in records
    )
    if not all_after:
        for item in records:
            before_file = tx / item["backup"]
            target_file = game_root / item["target"]
            if sha256_file(before_file) != item["beforeSHA256"]:
                raise ScriptModError(f"事务恢复备份校验失败：{before_file}")
            tmp = tx / (item["backup"] + ".restore")
            shutil.copyfile(before_file, tmp)
            target_file.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp, target_file)
    shutil.rmtree(tx)
    return True


def atomic_commit_files(game_root: Path, staged_map: dict[Path, Path]) -> None:
    """Atomically replace multiple relative files under game_root with crash recovery journal."""
    tx = _tx_dir(game_root)
    if tx.exists():
        recover_transaction(game_root)
    tx.mkdir(parents=True)
    records = []
    try:
        for idx, (rel_target, staged_src) in enumerate(staged_map.items()):
            live_target = game_root / rel_target
            _check_readable(live_target, rel_target.as_posix())
            _check_writable_target(live_target, rel_target.as_posix())
            backup_name = f"backup_{idx}.bin"
            backup_path = tx / backup_name
            shutil.copyfile(live_target, backup_path)
            records.append(
                {
                    "target": rel_target.as_posix(),
                    "backup": backup_name,
                    "beforeSHA256": sha256_file(live_target),
                    "afterSHA256": sha256_file(staged_src),
                }
            )
        atomic_write_json(tx / "journal.json", {"createdUTC": _utc_now(), "files": records})
        for rel_target, staged_src in staged_map.items():
            live_target = game_root / rel_target
            incoming = live_target.parent / (live_target.name + ".scriptmod_tmp")
            shutil.copyfile(staged_src, incoming)
            os.replace(incoming, live_target)
        for item in records:
            if sha256_file(game_root / item["target"]) != item["afterSHA256"]:
                raise ScriptModError(f"事务提交后哈希校验失败：{item['target']}")
    except BaseException:
        recover_transaction(game_root)
        raise
    shutil.rmtree(tx)


def _load_state(game_root: Path, client_ver: str) -> dict:
    p = _state_path(game_root)
    if not p.is_file():
        return {
            "schemaVersion": SCHEMA_VERSION,
            "clientVersion": client_ver,
            "enabled": [],
            "installed": {},
            "lastApplyUTC": None,
        }
    return json.loads(p.read_text("utf-8-sig"))


def init_baseline(game_root: Path) -> dict:
    cb, _ = _read_client_build(game_root)
    client_ver = cb["clientVersion"]
    bdir = _baseline_dir(game_root, client_ver)
    meta_path = bdir / "baseline.json"
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text("utf-8-sig"))
        for key, rel_name in (
            ("gameSHA256", "game.vromfs.bin"),
            ("guiSHA256", "gui.vromfs.bin"),
            ("baseAcesSHA256", "base-aces.vromfs.bin"),
        ):
            snap = bdir / rel_name
            if not snap.is_file() or sha256_file(snap) != meta[key]:
                raise ScriptModError(f"基线快照损坏：{snap}")
        return {"initialized": False, "alreadyExists": True, "baseline": meta}

    game_src = game_root / "client/game.vromfs.bin"
    gui_src = game_root / "client/gui.vromfs.bin"
    base_aces_rel = _base_aces_rel(cb, client_ver)
    base_aces_src = game_root / base_aces_rel
    if not base_aces_src.is_file():
        base_aces_rel = Path("client/aces.vromfs.bin")
        base_aces_src = game_root / base_aces_rel

    for p, label in (
        (game_src, "client/game.vromfs.bin"),
        (gui_src, "client/gui.vromfs.bin"),
        (base_aces_src, base_aces_rel.as_posix()),
    ):
        _check_readable(p, label)

    game_sha = sha256_file(game_src)
    gui_sha = sha256_file(gui_src)
    if cb.get("gameSHA256") and game_sha != cb["gameSHA256"].lower():
        raise ScriptModError("client/game.vromfs.bin 与 data/client-build.json 不一致，拒绝建立脏基线")
    if cb.get("guiSHA256") and gui_sha != cb["guiSHA256"].lower():
        raise ScriptModError("client/gui.vromfs.bin 与 data/client-build.json 不一致，拒绝建立脏基线")

    base_aces_sha = sha256_file(base_aces_src)
    expected_base_aces = cb.get("resourceBuild", {}).get("baseAcesSHA256")
    if expected_base_aces and base_aces_sha != expected_base_aces.lower():
        raise ScriptModError("base aces 档案与 data/client-build.json resourceBuild.baseAcesSHA256 不一致")

    _progress(f"正在创建 {client_ver} 只读基线快照（game / gui / base-aces）...")
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(game_src, bdir / "game.vromfs.bin")
    shutil.copyfile(gui_src, bdir / "gui.vromfs.bin")
    shutil.copyfile(base_aces_src, bdir / "base-aces.vromfs.bin")
    meta = {
        "schemaVersion": SCHEMA_VERSION,
        "clientVersion": client_ver,
        "createdUTC": _utc_now(),
        "gameSHA256": game_sha,
        "guiSHA256": gui_sha,
        "baseAcesArchive": base_aces_rel.as_posix(),
        "baseAcesSHA256": base_aces_sha,
        "modsFingerprint": cb.get("modsFingerprint", ""),
    }
    atomic_write_json(meta_path, meta)
    return {"initialized": True, "alreadyExists": False, "baseline": meta}


def _verify_free_notice_members(game_root: Path, members: dict[str, bytes]) -> None:
    policy_path = game_root / "tools/free_notice_policy.py"
    if not policy_path.is_file():
        return
    spec = importlib.util.spec_from_file_location("wop_free_notice_policy", policy_path)
    if spec is None or spec.loader is None:
        return
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    tpl_raw = members.get("gui/offline/free_notice.tpl")
    settings_raw = members.get("scripts/offline/settings.nut")
    if tpl_raw is None or settings_raw is None:
        raise ScriptModError("完整性验证未通过：gui.vromfs 缺少免费声明模板或 settings.nut")
    if hasattr(module, "verify_contents"):
        module.verify_contents(tpl_raw.decode("utf-8-sig"), settings_raw.decode("utf-8-sig"))
    else:
        with tempfile.TemporaryDirectory(prefix="scriptmod-notice-") as tmp:
            tmp_dir = Path(tmp)
            for rel, raw in (("gui/offline/free_notice.tpl", tpl_raw), ("scripts/offline/settings.nut", settings_raw)):
                p = tmp_dir / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
            module.verify_tree(tmp_dir)

    require_ann = False
    cb_path = game_root / "data/client-build.json"
    if cb_path.is_file():
        try:
            require_ann = bool(json.loads(cb_path.read_text("utf-8-sig")).get("versionAnnouncementRequired"))
        except Exception:
            require_ann = False
    if require_ann and hasattr(module, "verify_announcement"):
        def _read_member(path_obj: Path | str) -> str:
            key = Path(path_obj).as_posix().lower()
            raw = members.get(key)
            if raw is None:
                raise ScriptModError(f"完整性验证未通过：gui.vromfs 缺少受保护公告文件 {key}")
            return raw.decode("utf-8-sig")

        try:
            module.verify_announcement(_read_member)
        except Exception as exc:
            raise ScriptModError(str(exc)) from exc


def _pack_vromfs_in_memory(members: dict[str, bytes]) -> bytes:
    """Serialize member dict into raw VROMFS binary matching VromfsFile.pack_into(extended=False, checked=False)."""
    if not members:
        raise ScriptModError("VROMFS 成员为空，无法打包")

    ordered_names = sorted(
        members.keys(),
        key=lambda rel: b"\xff?nm" if rel == "nm" else rel.encode("utf-8"),
    )
    count = len(ordered_names)
    names_info_offset = 0x20
    names_info_padded_len = ((count * 8) + 15) & ~15
    names_data_offset = names_info_offset + names_info_padded_len

    names_buf = bytearray()
    name_offsets: list[int] = []
    for rel in ordered_names:
        name_offsets.append(names_data_offset + len(names_buf))
        names_buf.extend(b"\xff?nm\x00" if rel == "nm" else (rel.encode("utf-8") + b"\x00"))
    names_pad = (-len(names_buf)) & 15
    if names_pad:
        names_buf.extend(b"\x00" * names_pad)

    data_info_offset = names_data_offset + len(names_buf)
    data_offset = data_info_offset + count * 16

    data_info_buf = bytearray(count * 16)
    data_chunks: list[bytes] = []
    cur_offset = data_offset
    for idx, rel in enumerate(ordered_names):
        payload = members[rel]
        size = len(payload)
        struct.pack_into("<II", data_info_buf, idx * 16, cur_offset, size)
        data_chunks.append(payload)
        pad = (-size) & 15
        if pad:
            data_chunks.append(b"\x00" * pad)
        cur_offset += size + pad

    names_header = struct.pack("<II8x", names_info_offset, count)
    data_header = struct.pack("<II8x", data_info_offset, count)
    names_info_buf = bytearray(names_info_padded_len)
    for idx, off in enumerate(name_offsets):
        struct.pack_into("<Q", names_info_buf, idx * 8, off)

    return b"".join(
        [names_header, data_header, bytes(names_info_buf), bytes(names_buf), bytes(data_info_buf), *data_chunks]
    )


def _apply_text_patch(
    text: str, patch: dict, mod_id: str, *, return_info: bool = False
) -> str | tuple[str, dict]:
    eol = "\r\n" if "\r\n" in text else "\n"
    normalized = text.replace("\r\n", "\n")
    content = patch["content"].replace("\r\n", "\n")
    mode = patch["mode"]
    target = patch["target"]
    skip_marker = patch.get("skipIfPresent")
    if skip_marker:
        norm_skip = skip_marker.replace("\r\n", "\n")
        if norm_skip in normalized:
            return (text, {"status": "skipped_if_present"}) if return_info else text

    info: dict[str, object] = {"status": "applied"}
    if mode == "append":
        if normalized and not normalized.endswith("\n"):
            normalized += "\n"
        result = normalized + content
    else:
        candidates = (
            [patch["anchor"]] if patch.get("anchor") is not None else list(patch.get("anchors", []))
        )
        matched_anchor = None
        counts: list[int] = []
        for idx, cand in enumerate(candidates):
            norm_cand = cand.replace("\r\n", "\n")
            c = normalized.count(norm_cand)
            counts.append(c)
            if c == 1:
                matched_anchor = norm_cand
                info["matchedAnchorIndex"] = idx
                break
        if matched_anchor is None:
            if patch.get("optional"):
                return (text, {"status": "skipped_optional", "counts": counts}) if return_info else text
            raise ScriptModError(
                f"模组 {mod_id} 的 textPatch 锚点在 {target} 中未能唯一匹配（候选匹配次数={counts}）：{candidates[0][:80]!r}"
            )
        if mode == "insert_after":
            result = normalized.replace(matched_anchor, matched_anchor + content, 1)
        elif mode == "insert_before":
            result = normalized.replace(matched_anchor, content + matched_anchor, 1)
        elif mode == "replace_exact":
            result = normalized.replace(matched_anchor, content, 1)
        else:
            raise ScriptModError(f"未知 textPatch mode：{mode}")

    if eol == "\r\n":
        result = result.replace("\n", "\r\n")
    return (result, info) if return_info else result


def _pack_vromfs_from_baseline(
    game_root: Path,
    baseline_archive: Path,
    output_archive: Path,
    client_ver: str,
    add_files: dict[str, bytes],
    text_patches: list[tuple[str, dict]],
    blk_appends: list[tuple[str, dict, bytes]],
    *,
    is_gui: bool,
) -> dict:
    BinFile, PlatformType, VromfsFile = _load_codecs(game_root)
    version = tuple(int(p) for p in client_ver.split("."))
    baseline_bytes = baseline_archive.read_bytes()
    trailer = baseline_bytes[-256:]

    members: dict[str, bytes] = {}
    with BinFile(baseline_archive) as packed:
        if tuple(packed.version) != version:
            raise ScriptModError(f"基线档案版本 {packed.version} 与 {version} 不符")
        with VromfsFile(packed) as arc:
            for member in arc.meta.names_data:
                rel = member.as_posix()
                _validate_rel_posix(rel, "基线 VROMFS 条目", require_lowercase=False)
                buf = io.BytesIO()
                arc.unpack_into(member, buf)
                members[rel] = buf.getvalue()

    # 1. Add-only files (reject overwriting baseline files)
    for rel, payload in add_files.items():
        if rel in members:
            raise ScriptModError(f"addFiles 禁止覆盖原版已存在文件：{rel}（请改用 textPatches）")
        members[rel] = payload

    # 2. Text patches grouped by target
    patches_by_target: dict[str, list[tuple[str, dict]]] = {}
    for mod_id, patch in text_patches:
        patches_by_target.setdefault(patch["target"], []).append((mod_id, patch))

    for target, patches in patches_by_target.items():
        if target not in members:
            if all(patch.get("optional") for _, patch in patches):
                continue
            raise ScriptModError(f"textPatches 目标文件不存在于基线中：{target}")
        raw_bytes = members[target]
        has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
        text = raw_bytes.decode("utf-8-sig")
        for mod_id, patch in patches:
            text = _apply_text_patch(text, patch, mod_id)
        members[target] = ("\ufeff" + text if has_bom else text).encode("utf-8")

    # 3. Order-preserving binary BLK block appends
    appends_by_target: dict[str, list[tuple[str, dict, bytes]]] = {}
    for mod_id, entry, raw_text_bytes in blk_appends:
        appends_by_target.setdefault(entry["target"], []).append((mod_id, entry, raw_text_bytes))

    for target, entries in appends_by_target.items():
        if target not in members:
            raise ScriptModError(f"blkAppendBlocks 目标文件不存在于基线中：{target}")
        orig_bytes = members[target]
        kind, orig_tree = parse_ordered_blk(orig_bytes, game_root)
        seen_block_names = {
            child.label() for child in orig_tree.children if child.block_type is not None
        }
        new_children = list(orig_tree.children)
        for mod_id, _entry, snippet_bytes in entries:
            snippet_tree = parse_blk_text(snippet_bytes.decode("utf-8-sig"))
            for child in snippet_tree.children:
                lbl = child.label()
                if ":" in lbl and lbl in seen_block_names:
                    raise ScriptModError(
                        f"模组 {mod_id} 追加到 {target} 的顶层命名块冲突：{lbl}"
                    )
                seen_block_names.add(lbl)
                new_children.append(child)
        merged_tree = OrderedNode(orig_tree.block_type, orig_tree.parameters, tuple(new_children))
        if kind == 0:
            raise ScriptModError(f"{target} 是文本 BLK，请使用 textPatches 而非 blkAppendBlocks")
        encoded = serialize_ordered_blk(merged_tree, kind, game_root)
        _, roundtrip = parse_ordered_blk(encoded, game_root)
        if roundtrip.children[: len(orig_tree.children)] != orig_tree.children:
            raise ScriptModError(f"BLK 往返校验失败：{target} 原有块顺序或参数发生漂移")
        if roundtrip.children[len(orig_tree.children) :] != tuple(new_children[len(orig_tree.children) :]):
            raise ScriptModError(f"BLK 往返校验失败：{target} 追加块未准确还原")
        members[target] = encoded

    if is_gui:
        _verify_free_notice_members(game_root, members)

    for rel in members:
        if rel != rel.lower():
            raise ScriptModError(f"打包前检测到非小写路径：{rel}")

    raw_bytes = _pack_vromfs_in_memory(members)
    raw_vromfs = io.BytesIO(raw_bytes)
    with output_archive.open("wb") as stream:
        BinFile.pack_into(raw_vromfs, stream, PlatformType.PC, version, True, True, len(raw_bytes))
        stream.write(trailer)

    with BinFile(output_archive) as packed:
        if tuple(packed.version) != version:
            raise ScriptModError("重打包 VROMFS 版本不匹配")
        with VromfsFile(packed) as arc:
            names = [
                p.as_posix().encode("utf-8") if p.as_posix() != "nm" else b"\xff?nm"
                for p in arc.meta.names_data
            ]
            if names != sorted(names):
                raise ScriptModError("重打包 VROMFS 名称排序非法")
            actual = {p.as_posix(): d.hex() for p, d in arc.digests_table().items()}
            wanted = {rel: hashlib.sha1(payload).hexdigest() for rel, payload in members.items()}
            if actual != wanted:
                raise ScriptModError("重打包 VROMFS SHA1 往返校验失败")

    return {"members": len(wanted), "sha256": sha256_file(output_archive)}


def _add_missing_config_keys(current: dict, defaults: dict) -> bool:
    changed = False
    for key, default in defaults.items():
        if key not in current:
            current[key] = default
            changed = True
        elif isinstance(current[key], dict) and isinstance(default, dict):
            if _add_missing_config_keys(current[key], default):
                changed = True
    return changed


def _sync_runtime_configs(game_root: Path, ordered_mods: list[tuple[dict, Path]], *, reset: bool = False) -> list[str]:
    cfg_dir = game_root / RUNTIME_CONFIG_DIR
    desired: dict[str, bytes] = {}
    for manifest, pkg_dir in ordered_mods:
        rc = manifest.get("runtimeConfig")
        if rc is None:
            continue
        target_name = rc.get("targetName", f"{manifest['id']}.json")
        desired[target_name] = (pkg_dir / PurePosixPath(rc["source"])).read_bytes()

    if cfg_dir.is_dir():
        for existing in list(cfg_dir.glob("*.json")):
            if existing.name not in desired:
                existing.unlink()

    written: list[str] = []
    if desired:
        cfg_dir.mkdir(parents=True, exist_ok=True)
        for name, data in desired.items():
            dest = cfg_dir / name
            if reset or not dest.exists():
                atomic_write_bytes(dest, data)
            else:
                try:
                    current = json.loads(dest.read_text("utf-8-sig"))
                except (UnicodeError, json.JSONDecodeError):
                    print(f"热配置格式有误，保留原文件并跳过新增字段：{dest}", file=sys.stderr)
                else:
                    defaults = json.loads(data.decode("utf-8-sig"))
                    if isinstance(current, dict) and isinstance(defaults, dict):
                        if _add_missing_config_keys(current, defaults):
                            atomic_write_json(dest, current)
            written.append(name)
    return written


def _maybe_run_v16_rebuild(game_root: Path) -> dict | None:
    tool = game_root / "tools/rebuild_mod_resources.py"
    if not tool.is_file():
        return None
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    res = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(tool)],
        cwd=str(game_root),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if res.returncode != 0:
        raise ScriptModError(
            f"调用 v1.6 rebuild_mod_resources.py 失败（exit={res.returncode}）：\n{res.stdout}\n{res.stderr}"
        )
    try:
        return json.loads(res.stdout.strip().splitlines()[-1])
    except Exception:
        return {"rawOutput": res.stdout.strip()}


def _apply_enabled_set(
    game_root: Path,
    enabled_ids: list[str],
    *,
    no_process_check: bool = False,
    skip_v16_rebuild: bool = False,
    reset_config: bool = False,
) -> dict:
    if not no_process_check and _running_client(game_root):
        raise ScriptModError("请先完全关闭游戏客户端 (aces.exe) 再修改脚本模组。")

    recover_transaction(game_root)
    init_baseline(game_root)
    cb, _ = _read_client_build(game_root)
    client_ver = cb["clientVersion"]
    bdir = _baseline_dir(game_root, client_ver)
    baseline_meta = json.loads((bdir / "baseline.json").read_text("utf-8-sig"))
    state = _load_state(game_root, client_ver)

    packages_root = game_root / RUNTIME_SUBDIR / "packages"
    loaded: list[tuple[dict, Path]] = []
    for mod_id in enabled_ids:
        pkg_dir = packages_root / mod_id
        manifest, files = _load_manifest_from_dir(pkg_dir)
        validate_manifest(manifest, files)
        if not version_matches(manifest.get("clientVersion", ""), client_ver):
            raise ScriptModError(
                f"模组 {mod_id} 目标版本 {manifest.get('clientVersion')} 与当前客户端 {client_ver} 不匹配"
            )
        loaded.append((manifest, pkg_dir))

    # Dependency and explicit conflict checks
    enabled_set = set(enabled_ids)
    for manifest, _ in loaded:
        for dep in manifest.get("dependencies", []):
            if dep not in enabled_set:
                raise ScriptModError(f"模组 {manifest['id']} 依赖未启用的模组：{dep}")
        for conflict in manifest.get("conflicts", []):
            if conflict in enabled_set:
                raise ScriptModError(f"模组 {manifest['id']} 与已启用模组冲突：{conflict}")

    loaded.sort(key=lambda item: (item[0].get("priority", 100), item[0]["id"]))
    _progress(
        f"正在准备叠加 {len(loaded)} 个模组：{', '.join(m['id'] for m, _ in loaded) or '无（复原基线）'}"
    )

    add_by_arc: dict[str, dict[str, bytes]] = {a: {} for a in ALLOWED_ARCHIVES}
    add_owners: dict[tuple[str, str], str] = {}
    text_by_arc: dict[str, list[tuple[str, dict]]] = {a: [] for a in ALLOWED_ARCHIVES}
    blk_by_arc: dict[str, list[tuple[str, dict, bytes]]] = {a: [] for a in ALLOWED_ARCHIVES}

    for manifest, pkg_dir in loaded:
        mod_id = manifest["id"]
        for entry in manifest.get("addFiles", []):
            arc = entry["archive"]
            tgt = entry["target"]
            if (arc, tgt) in add_owners:
                raise ScriptModError(
                    f"文件新增冲突：{arc}:{tgt} 同时被 {add_owners[(arc, tgt)]} 与 {mod_id} 声明"
                )
            add_owners[(arc, tgt)] = mod_id
            add_by_arc[arc][tgt] = (pkg_dir / PurePosixPath(entry["source"])).read_bytes()
        for entry in manifest.get("textPatches", []):
            text_by_arc[entry["archive"]].append((mod_id, entry))
        for entry in manifest.get("blkAppendBlocks", []):
            raw_snippet = (
                (pkg_dir / PurePosixPath(entry["source"])).read_bytes()
                if entry.get("source")
                else entry["content"].encode("utf-8")
            )
            blk_by_arc[entry.get("archive", "aces")].append((mod_id, entry, raw_snippet))

    base_aces_rel = Path(baseline_meta["baseAcesArchive"])
    has_v16_base = base_aces_rel != Path("client/aces.vromfs.bin")
    aces_modified = bool(add_by_arc["aces"] or text_by_arc["aces"] or blk_by_arc["aces"])

    with tempfile.TemporaryDirectory(prefix="scriptmod-stage-") as stage_tmp:
        stage_dir = Path(stage_tmp)
        staged_commits: dict[Path, Path] = {}
        new_cb = json.loads(json.dumps(cb))
        stats: dict[str, dict] = {}

        for arc, live_rel, base_name, cb_key in (
            ("game", Path("client/game.vromfs.bin"), "game.vromfs.bin", "gameSHA256"),
            ("gui", Path("client/gui.vromfs.bin"), "gui.vromfs.bin", "guiSHA256"),
        ):
            base_snap = bdir / base_name
            has_edits = bool(add_by_arc[arc] or text_by_arc[arc] or blk_by_arc[arc])
            staged_out = stage_dir / base_name
            if not has_edits:
                shutil.copyfile(base_snap, staged_out)
                stats[arc] = {"restoredBaseline": True, "sha256": baseline_meta[cb_key]}
            else:
                _progress(f"正在内存重打包 {arc}.vromfs.bin...")
                stats[arc] = _pack_vromfs_from_baseline(
                    game_root,
                    base_snap,
                    staged_out,
                    client_ver,
                    add_by_arc[arc],
                    text_by_arc[arc],
                    blk_by_arc[arc],
                    is_gui=(arc == "gui"),
                )
            if sha256_file(game_root / live_rel) != sha256_file(staged_out):
                staged_commits[live_rel] = staged_out
                new_cb[cb_key] = sha256_file(staged_out)

        base_aces_snap = bdir / "base-aces.vromfs.bin"
        staged_aces = stage_dir / "base-aces.vromfs.bin"
        aces_needs_v16_rebuild = False
        if not aces_modified:
            shutil.copyfile(base_aces_snap, staged_aces)
            expected_sha = baseline_meta["baseAcesSHA256"]
            stats["aces"] = {"restoredBaseline": True, "sha256": expected_sha}
        else:
            _progress("正在内存重打包 base-aces.vromfs.bin...")
            stats["aces"] = _pack_vromfs_from_baseline(
                game_root,
                base_aces_snap,
                staged_aces,
                client_ver,
                add_by_arc["aces"],
                text_by_arc["aces"],
                blk_by_arc["aces"],
                is_gui=False,
            )
            expected_sha = stats["aces"]["sha256"]

        v16_tool_exists = (game_root / "tools/rebuild_mod_resources.py").is_file()
        base_aces_changed = sha256_file(game_root / base_aces_rel) != expected_sha
        pending_v16_rebuild = (
            has_v16_base and (cb.get("modsFingerprint") == "scriptmod-pending")
        )
        if pending_v16_rebuild and not v16_tool_exists and not skip_v16_rebuild:
            raise ScriptModError("上次资源重建尚未完成，缺少 tools/rebuild_mod_resources.py")
        if base_aces_changed:
            staged_commits[base_aces_rel] = staged_aces
            if has_v16_base:
                new_cb.setdefault("resourceBuild", {})["baseAcesSHA256"] = expected_sha
                if v16_tool_exists or pending_v16_rebuild:
                    new_cb["modsFingerprint"] = "scriptmod-pending"
                    aces_needs_v16_rebuild = True
            else:
                new_cb["acesSHA256"] = expected_sha
        elif pending_v16_rebuild:
            aces_needs_v16_rebuild = True

        if staged_commits:
            _progress("正在原子提交档案与 data/client-build.json...")
            cb_stage = stage_dir / "client-build.json"
            atomic_write_json(cb_stage, new_cb)
            staged_commits[Path("data/client-build.json")] = cb_stage
            atomic_commit_files(game_root, staged_commits)

    configs = _sync_runtime_configs(game_root, loaded, reset=reset_config)
    v16_result = None
    if aces_needs_v16_rebuild and not skip_v16_rebuild:
        _progress("正在调用 v1.6 rebuild_mod_resources.py 合并载具模组（若有已装载具模组，此步可能需数分钟，请保持等待）...")
        v16_result = _maybe_run_v16_rebuild(game_root)
        if v16_tool_exists:
            cb_after, _ = _read_client_build(game_root)
            if cb_after.get("modsFingerprint") == "scriptmod-pending":
                raise ScriptModError(
                    "v1.6 资源重建返回成功但 data/client-build.json 仍停留在 scriptmod-pending，请检查 rebuild_mod_resources.py"
                )

    apply_ts = _utc_now()
    state["enabled"] = [m["id"] for m, _ in loaded]
    state["lastApplyUTC"] = apply_ts
    state["appliedPackages"] = {
        m["id"]: {
            "version": m.get("version", ""),
            "packageHash": hash_package_dir(pkg_dir),
            "appliedUTC": apply_ts,
        }
        for m, pkg_dir in loaded
    }
    atomic_write_json(_state_path(game_root), state)
    rebuild_deferred = aces_needs_v16_rebuild and skip_v16_rebuild
    _progress("已暂缓 v1.6 重建，请再次正常启用完成应用。" if rebuild_deferred else "全部档案叠加与校验已完成。")

    return {
        "enabled": state["enabled"],
        "configs": configs,
        "archives": stats,
        "v16Rebuild": v16_result,
        "v16RebuildPending": rebuild_deferred,
    }


@contextmanager
def replace_package_directory(staged: Path, target: Path, recorded_hash: str | None):
    """Keep the previous package until its replacement and installation record both succeed."""
    previous = target.with_name(f".{target.name}.previous")
    if previous.exists():
        # A prior process stopped during promotion or cleanup. The installation
        # record tells us which directory was committed before it stopped.
        if target.is_dir() and recorded_hash and hash_package_dir(target) == recorded_hash:
            shutil.rmtree(previous)
        else:
            if target.exists():
                target.replace(staged.parent / "interrupted")
            previous.replace(target)

    package_hash = hash_package_dir(staged)
    if target.is_dir() and hash_package_dir(target) == package_hash:
        yield False, package_hash
        return

    had_previous = target.exists()
    if had_previous:
        target.replace(previous)
    try:
        staged.replace(target)
        try:
            yield True, package_hash
        except BaseException:
            target.replace(staged)
            raise
    except BaseException:
        if had_previous:
            previous.replace(target)
        raise
    if had_previous:
        shutil.rmtree(previous, ignore_errors=True)


def install_mod(game_root: Path, source: Path) -> dict:
    manifest, files = load_mod_source(source)
    validate_manifest(manifest, files)
    cb, _ = _read_client_build(game_root)
    if not version_matches(manifest["clientVersion"], cb["clientVersion"]):
        raise ScriptModError(
            f"模组版本 {manifest['clientVersion']} 与客户端 {cb['clientVersion']} 不匹配"
        )
    mod_id = manifest["id"]
    pkg_dir = game_root / RUNTIME_SUBDIR / "packages" / mod_id
    pkg_dir.parent.mkdir(parents=True, exist_ok=True)
    state = _load_state(game_root, cb["clientVersion"])
    installed = state.setdefault("installed", {})
    previous = installed.get(mod_id, {})
    with tempfile.TemporaryDirectory(prefix=".install-", dir=pkg_dir.parent) as temp:
        staged = Path(temp) / "package"
        staged.mkdir()
        for rel, payload in files.items():
            dest = _safe_join(staged, rel, "包内文件")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(payload)
        with replace_package_directory(staged, pkg_dir, previous.get("packageHash")) as (changed, digest):
            if changed or not previous:
                installed[mod_id] = {
                    "id": mod_id,
                    "name": manifest["name"],
                    "version": manifest["version"],
                    "priority": manifest.get("priority", 100),
                    "installedUTC": _utc_now(),
                    "packageHash": digest,
                }
                atomic_write_json(_state_path(game_root), state)
    return {**installed[mod_id], "replaced": bool(previous)}


def enable_mods(
    game_root: Path,
    mod_ids: list[str],
    *,
    no_process_check: bool = False,
    skip_v16_rebuild: bool = False,
    reset_config: bool = False,
) -> dict:
    if not mod_ids:
        raise ScriptModError("请至少指定一个要启用的模组 ID")
    cb, _ = _read_client_build(game_root)
    state = _load_state(game_root, cb["clientVersion"])
    installed = state.get("installed", {})
    for mod_id in mod_ids:
        if mod_id not in installed:
            raise ScriptModError(f"模组未安装：{mod_id}")
    enabled = list(state.get("enabled", []))
    for mod_id in mod_ids:
        if mod_id not in enabled:
            enabled.append(mod_id)
    return _apply_enabled_set(
        game_root,
        enabled,
        no_process_check=no_process_check,
        skip_v16_rebuild=skip_v16_rebuild,
        reset_config=reset_config,
    )


def enable_mod(
    game_root: Path,
    mod_id: str,
    *,
    no_process_check: bool = False,
    skip_v16_rebuild: bool = False,
    reset_config: bool = False,
) -> dict:
    return enable_mods(
        game_root,
        [mod_id],
        no_process_check=no_process_check,
        skip_v16_rebuild=skip_v16_rebuild,
        reset_config=reset_config,
    )


def disable_mods(
    game_root: Path,
    mod_ids: list[str],
    *,
    no_process_check: bool = False,
    skip_v16_rebuild: bool = False,
) -> dict:
    if not mod_ids:
        raise ScriptModError("请至少指定一个要停用的模组 ID")
    cb, _ = _read_client_build(game_root)
    state = _load_state(game_root, cb["clientVersion"])
    target_set = set(mod_ids)
    enabled = [m for m in state.get("enabled", []) if m not in target_set]
    return _apply_enabled_set(
        game_root,
        enabled,
        no_process_check=no_process_check,
        skip_v16_rebuild=skip_v16_rebuild,
    )


def disable_mod(
    game_root: Path,
    mod_id: str,
    *,
    no_process_check: bool = False,
    skip_v16_rebuild: bool = False,
) -> dict:
    return disable_mods(
        game_root,
        [mod_id],
        no_process_check=no_process_check,
        skip_v16_rebuild=skip_v16_rebuild,
    )


def remove_mod(game_root: Path, mod_id: str, *, force: bool = False, no_process_check: bool = False) -> dict:
    cb, _ = _read_client_build(game_root)
    state = _load_state(game_root, cb["clientVersion"])
    if mod_id in state.get("enabled", []):
        if not force:
            raise ScriptModError(f"模组 {mod_id} 处于启用状态，请先 disable 或使用 --force")
        disable_mod(game_root, mod_id, no_process_check=no_process_check)
        state = _load_state(game_root, cb["clientVersion"])
    state.get("installed", {}).pop(mod_id, None)
    pkg_dir = game_root / RUNTIME_SUBDIR / "packages" / mod_id
    if pkg_dir.exists():
        shutil.rmtree(pkg_dir)
    atomic_write_json(_state_path(game_root), state)
    return {"removed": mod_id}


def restore_all(
    game_root: Path,
    *,
    no_process_check: bool = False,
    skip_v16_rebuild: bool = False,
) -> dict:
    return _apply_enabled_set(
        game_root,
        [],
        no_process_check=no_process_check,
        skip_v16_rebuild=skip_v16_rebuild,
    )


def _discover_local_projects(projects_dir: Path) -> tuple[dict[str, dict], list[str]]:
    discovered: dict[str, dict] = {}
    warnings: list[str] = []
    if not projects_dir.is_dir():
        return discovered, warnings

    for manifest_path in sorted(projects_dir.glob("*/package/*/script_mod.json")):
        pkg_dir = manifest_path.parent
        proj_root = pkg_dir.parent.parent
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            warnings.append(f"{manifest_path}: {exc}")
            continue
        if not isinstance(manifest, dict) or not isinstance(manifest.get("id"), str):
            warnings.append(f"{manifest_path}: 缺少合法 id")
            continue

        mod_id = manifest["id"]
        rc = manifest.get("runtimeConfig")
        default_cfg_path: str | None = None
        rc_target: str | None = None
        if isinstance(rc, dict) and isinstance(rc.get("source"), str) and rc.get("source"):
            rc_target = rc.get("targetName", f"{mod_id}.json")
            try:
                cand_cfg = _safe_join(pkg_dir, rc["source"], "runtimeConfig.source")
                if cand_cfg.is_file():
                    default_cfg_path = str(cand_cfg)
            except ScriptModError:
                pass

        latest_zip: str | None = None
        dist_dir = proj_root / "dist"
        if dist_dir.is_dir():
            zips = [z for z in dist_dir.glob("*.zip") if z.is_file()]
            if zips:
                zips.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
                latest_zip = str(zips[0])

        discovered[mod_id] = {
            "id": mod_id,
            "name": str(manifest.get("name", mod_id)),
            "version": str(manifest.get("version", "")),
            "clientVersion": str(manifest.get("clientVersion", "")),
            "priority": manifest.get("priority", 100) if type(manifest.get("priority", 100)) is int else 100,
            "description": str(manifest.get("description", "")),
            "sourcePath": str(pkg_dir),
            "zipPath": latest_zip,
            "hasRuntimeConfig": isinstance(rc, dict),
            "runtimeConfigTarget": rc_target,
            "defaultConfigPath": default_cfg_path,
        }
    return discovered, warnings


def inventory_report(game_root: Path, projects_dir: Path | None = None) -> dict:
    """Strictly read-only inventory combining game state, installed mods, and local projects."""
    cb, _ = _read_client_build(game_root)
    client_ver = cb["clientVersion"]
    state = _load_state(game_root, client_ver)
    bdir = _baseline_dir(game_root, client_ver)
    baseline_initialized = (bdir / "baseline.json").is_file()
    running = bool(_running_client(game_root))

    pdir = projects_dir if projects_dir is not None else (Path(__file__).resolve().parent / "projects")
    discovered, warnings = _discover_local_projects(pdir)

    installed_map = state.get("installed", {})
    enabled_list = list(state.get("enabled", []))
    enabled_set = set(enabled_list)
    applied_packages = state.get("appliedPackages") or {}
    last_apply_utc = state.get("lastApplyUTC")

    mods: list[dict] = []
    for mod_id in sorted(set(installed_map.keys()) | set(discovered.keys())):
        inst_entry = installed_map.get(mod_id)
        local_info = discovered.get(mod_id)
        is_installed = inst_entry is not None
        is_enabled = mod_id in enabled_set

        inst_manifest: dict | None = None
        pkg_dir = game_root / RUNTIME_SUBDIR / "packages" / mod_id
        if is_installed and (pkg_dir / "script_mod.json").is_file():
            try:
                inst_manifest = json.loads((pkg_dir / "script_mod.json").read_text(encoding="utf-8-sig"))
            except (OSError, json.JSONDecodeError) as exc:
                warnings.append(f"{pkg_dir / 'script_mod.json'}: {exc}")

        name = (
            str(inst_manifest.get("name"))
            if isinstance(inst_manifest, dict) and inst_manifest.get("name")
            else (
                str(inst_entry.get("name"))
                if isinstance(inst_entry, dict) and inst_entry.get("name")
                else (local_info["name"] if local_info else mod_id)
            )
        )
        installed_ver = (
            str(inst_entry.get("version"))
            if isinstance(inst_entry, dict) and inst_entry.get("version") is not None
            else (
                str(inst_manifest.get("version"))
                if isinstance(inst_manifest, dict) and inst_manifest.get("version") is not None
                else None
            )
        )
        local_ver = local_info["version"] if local_info else None
        version = installed_ver if is_installed and installed_ver else (local_ver or "")

        mod_client_ver = (
            str(inst_manifest.get("clientVersion"))
            if isinstance(inst_manifest, dict) and inst_manifest.get("clientVersion")
            else (local_info["clientVersion"] if local_info else "")
        )
        try:
            ver_ok = bool(mod_client_ver) and version_matches(mod_client_ver, client_ver)
        except ScriptModError:
            ver_ok = False

        priority = (
            inst_manifest.get("priority", 100)
            if isinstance(inst_manifest, dict) and type(inst_manifest.get("priority")) is int
            else (
                inst_entry.get("priority", 100)
                if isinstance(inst_entry, dict) and type(inst_entry.get("priority")) is int
                else (local_info["priority"] if local_info else 100)
            )
        )
        description = (
            str(inst_manifest.get("description", ""))
            if isinstance(inst_manifest, dict) and inst_manifest.get("description")
            else (local_info["description"] if local_info else "")
        )

        inst_rc = inst_manifest.get("runtimeConfig") if isinstance(inst_manifest, dict) else None
        has_rc = isinstance(inst_rc, dict) or bool(local_info and local_info["hasRuntimeConfig"])
        rc_target: str | None = None
        if isinstance(inst_rc, dict):
            rc_target = inst_rc.get("targetName", f"{mod_id}.json")
        elif local_info and local_info["runtimeConfigTarget"]:
            rc_target = local_info["runtimeConfigTarget"]
        elif has_rc:
            rc_target = f"{mod_id}.json"

        rc_path = str(game_root / RUNTIME_CONFIG_DIR / rc_target) if (has_rc and rc_target) else None
        rc_exists = bool(rc_path and Path(rc_path).is_file())

        default_cfg_path: str | None = None
        if isinstance(inst_rc, dict) and isinstance(inst_rc.get("source"), str) and pkg_dir.is_dir():
            try:
                cand = _safe_join(pkg_dir, inst_rc["source"], "runtimeConfig.source")
                if cand.is_file():
                    default_cfg_path = str(cand)
            except ScriptModError:
                pass
        if default_cfg_path is None and local_info:
            default_cfg_path = local_info["defaultConfigPath"]

        local_source_path = local_info["sourcePath"] if local_info else None
        check_source_path = str(pkg_dir) if (is_installed and pkg_dir.is_dir()) else local_source_path
        has_local_update = bool(
            is_installed and local_ver and installed_ver and local_ver != installed_ver
        )
        installed_utc = inst_entry.get("installedUTC") if isinstance(inst_entry, dict) else None
        current_hash = hash_package_dir(pkg_dir) if is_installed and pkg_dir.is_dir() else ""
        applied_meta = applied_packages.get(mod_id) if isinstance(applied_packages, dict) else None
        applied_ver = str(applied_meta.get("version") or "") if isinstance(applied_meta, dict) else ""
        needs_rebuild = False
        rebuild_reason = ""
        if is_enabled:
            if not is_installed or not pkg_dir.is_dir():
                needs_rebuild = True
                rebuild_reason = "已启用模组的解包目录缺失，尚未同步构建进游戏档案"
            elif isinstance(applied_meta, dict) and applied_meta.get("packageHash"):
                if current_hash != applied_meta.get("packageHash") or str(version) != applied_ver:
                    needs_rebuild = True
                    if applied_ver and str(version) != applied_ver:
                        rebuild_reason = f"已覆盖导入新版（v{applied_ver} -> v{version}），尚未写入游戏档案"
                    else:
                        rebuild_reason = f"已覆盖更新模组包内容（v{version}），尚未写入游戏档案"
            elif not last_apply_utc or is_utc_later(installed_utc, last_apply_utc):
                needs_rebuild = True
                rebuild_reason = f"已在最近一次应用后导入新版（v{version}），尚未写入游戏档案"
        status_text = (
            "待重建生效"
            if needs_rebuild
            else ("已启用" if is_enabled else ("已安装(停用)" if is_installed else "本地项目(未安装)"))
        )

        mods.append(
            {
                "id": mod_id,
                "name": name,
                "version": version,
                "clientVersion": mod_client_ver,
                "versionCompatible": ver_ok,
                "priority": priority,
                "description": description,
                "installed": is_installed,
                "enabled": is_enabled,
                "installedVersion": installed_ver,
                "installedUTC": installed_utc,
                "packageHash": current_hash,
                "appliedVersion": applied_ver,
                "needsRebuild": needs_rebuild,
                "rebuildReason": rebuild_reason,
                "installedPath": str(pkg_dir) if is_installed else None,
                "localSourcePath": local_source_path,
                "localVersion": local_ver,
                "localZipPath": local_info["zipPath"] if local_info else None,
                "hasLocalUpdate": has_local_update,
                "checkSourcePath": check_source_path,
                "hasRuntimeConfig": has_rc,
                "runtimeConfigPath": rc_path,
                "runtimeConfigExists": rc_exists,
                "defaultConfigPath": default_cfg_path,
                "statusText": status_text,
            }
        )

    mods.sort(
        key=lambda m: (
            0 if m["enabled"] else (1 if m["installed"] else 2),
            m["priority"],
            m["id"],
        )
    )

    return {
        "gameRoot": str(game_root),
        "clientVersion": client_ver,
        "running": running,
        "baselineInitialized": baseline_initialized,
        "lastApplyUTC": state.get("lastApplyUTC"),
        "enabled": enabled_list,
        "enabledCount": len(enabled_list),
        "installedCount": len(installed_map),
        "projectsDir": str(pdir),
        "discoveryWarnings": warnings,
        "mods": mods,
    }


def status_report(game_root: Path) -> dict:
    cb, _ = _read_client_build(game_root)
    client_ver = cb["clientVersion"]
    bdir = _baseline_dir(game_root, client_ver)
    state = _load_state(game_root, client_ver)
    baseline = None
    if (bdir / "baseline.json").is_file():
        baseline = json.loads((bdir / "baseline.json").read_text("utf-8-sig"))
    return {
        "gameRoot": str(game_root),
        "clientVersion": client_ver,
        "baselineInitialized": baseline is not None,
        "installed": state.get("installed", {}),
        "enabled": state.get("enabled", []),
        "lastApplyUTC": state.get("lastApplyUTC"),
        "clientBuild": {
            "gameSHA256": cb.get("gameSHA256"),
            "guiSHA256": cb.get("guiSHA256"),
            "acesSHA256": cb.get("acesSHA256"),
            "baseAcesSHA256": cb.get("resourceBuild", {}).get("baseAcesSHA256"),
            "modsFingerprint": cb.get("modsFingerprint"),
        },
    }


def verify_installation(game_root: Path) -> dict:
    cb, _ = _read_client_build(game_root)
    client_ver = cb["clientVersion"]
    if cb.get("modsFingerprint") == "scriptmod-pending":
        raise ScriptModError(
            "校验失败：v1.6 资源重建尚未完成（modsFingerprint=scriptmod-pending），"
            "client/aces.vromfs.bin 可能仍为旧档，请重新执行启用或 restore-all 补跑重建"
        )
    game_path = game_root / "client/game.vromfs.bin"
    gui_path = game_root / "client/gui.vromfs.bin"
    aces_path = game_root / "client/aces.vromfs.bin"
    base_aces_rel = _base_aces_rel(cb, client_ver)
    base_aces_path = game_root / base_aces_rel

    for p, lbl in ((game_path, "game.vromfs.bin"), (gui_path, "gui.vromfs.bin")):
        _check_readable(p, lbl)

    game_sha = sha256_file(game_path)
    gui_sha = sha256_file(gui_path)
    if cb.get("gameSHA256", "").lower() != game_sha:
        raise ScriptModError("校验失败：client/game.vromfs.bin 与 data/client-build.json 不一致")
    if cb.get("guiSHA256", "").lower() != gui_sha:
        raise ScriptModError("校验失败：client/gui.vromfs.bin 与 data/client-build.json 不一致")

    aces_verified = False
    aces_warning: str | None = None
    expected_aces = cb.get("acesSHA256")
    try:
        actual_aces = sha256_file(aces_path)
    except FileNotFoundError as exc:
        raise ScriptModError("缺少必要文件 client/aces.vromfs.bin") from exc
    except PermissionError:
        aces_warning = "权限不足，未能校验 client/aces.vromfs.bin"
    else:
        if not expected_aces:
            aces_warning = "client-build.json 中缺少 acesSHA256，无法核对 client/aces.vromfs.bin"
        elif actual_aces != expected_aces.lower():
            raise ScriptModError("校验失败：client/aces.vromfs.bin 与 data/client-build.json 的 acesSHA256 不一致")
        else:
            aces_verified = True

    expected_base = cb.get("resourceBuild", {}).get("baseAcesSHA256")
    if expected_base and base_aces_path != aces_path:
        _check_readable(base_aces_path, base_aces_rel.as_posix())
        if sha256_file(base_aces_path) != expected_base.lower():
            raise ScriptModError("校验失败：baseAcesArchive 与 data/client-build.json resourceBuild 不一致")

    policy_path = game_root / "tools/free_notice_policy.py"
    if policy_path.is_file():
        _ensure_sys_libs(game_root)
        spec = importlib.util.spec_from_file_location("wop_free_notice_policy", policy_path)
        if spec and spec.loader:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            require_ann = bool(cb.get("versionAnnouncementRequired"))
            if require_ann and "require_version_announcement" in inspect.signature(module.verify_archive).parameters:
                module.verify_archive(gui_path, require_version_announcement=True)
            else:
                module.verify_archive(gui_path)

    bdir = _baseline_dir(game_root, client_ver)
    baseline_ok = False
    if (bdir / "baseline.json").is_file():
        meta = json.loads((bdir / "baseline.json").read_text("utf-8-sig"))
        for key, fname in (
            ("gameSHA256", "game.vromfs.bin"),
            ("guiSHA256", "gui.vromfs.bin"),
            ("baseAcesSHA256", "base-aces.vromfs.bin"),
        ):
            if sha256_file(bdir / fname) != meta[key]:
                raise ScriptModError(f"基线快照哈希不匹配：{fname}")
        baseline_ok = True

    state = _load_state(game_root, client_ver)
    result = {
        "verified": True,
        "clientVersion": client_ver,
        "baselineOk": baseline_ok,
        "acesVerified": aces_verified,
        "enabled": state.get("enabled", []),
        "gameSHA256": game_sha,
        "guiSHA256": gui_sha,
    }
    if aces_warning:
        result["acesWarning"] = aces_warning
    return result


def check_compat(game_root: Path, source: Path) -> dict:
    """Read-only dry-run verifying version range, addFiles, textPatches (including fallback anchors), and blkAppendBlocks."""
    manifest, files = load_mod_source(source)
    validate_manifest(manifest, files)
    cb, _ = _read_client_build(game_root)
    client_ver = cb["clientVersion"]
    ver_ok = version_matches(manifest["clientVersion"], client_ver)

    bdir = _baseline_dir(game_root, client_ver)
    base_aces_rel = _base_aces_rel(cb, client_ver)
    arc_paths: dict[str, Path] = {
        "game": (bdir / "game.vromfs.bin") if (bdir / "game.vromfs.bin").is_file() else (game_root / "client/game.vromfs.bin"),
        "gui": (bdir / "gui.vromfs.bin") if (bdir / "gui.vromfs.bin").is_file() else (game_root / "client/gui.vromfs.bin"),
        "aces": (
            (bdir / "base-aces.vromfs.bin")
            if (bdir / "base-aces.vromfs.bin").is_file()
            else ((game_root / base_aces_rel) if (game_root / base_aces_rel).is_file() else (game_root / "client/aces.vromfs.bin"))
        ),
    }

    BinFile, _, VromfsFile = _load_codecs(game_root)
    needed_arcs = {
        *(e["archive"] for e in manifest.get("addFiles", [])),
        *(e["archive"] for e in manifest.get("textPatches", [])),
        *(e.get("archive", "aces") for e in manifest.get("blkAppendBlocks", [])),
    }
    member_sets: dict[str, set[str]] = {}
    unpacked: dict[tuple[str, str], bytes] = {}
    wanted_members: dict[str, set[str]] = {a: set() for a in needed_arcs}
    for e in manifest.get("textPatches", []):
        wanted_members[e["archive"]].add(e["target"])
    for e in manifest.get("blkAppendBlocks", []):
        wanted_members[e.get("archive", "aces")].add(e["target"])

    for arc_name in sorted(needed_arcs):
        p = arc_paths[arc_name]
        _check_readable(p, f"{arc_name} ({p})")
        with BinFile(p) as packed:
            with VromfsFile(packed) as arc:
                names = {m.as_posix() for m in arc.meta.names_data}
                member_sets[arc_name] = names
                for m in arc.meta.names_data:
                    rel = m.as_posix()
                    if rel in wanted_members.get(arc_name, ()):
                        buf = io.BytesIO()
                        arc.unpack_into(m, buf)
                        unpacked[(arc_name, rel)] = buf.getvalue()

    add_results = []
    add_ok = True
    for e in manifest.get("addFiles", []):
        exists = e["target"] in member_sets.get(e["archive"], set())
        if exists:
            add_ok = False
        add_results.append({"archive": e["archive"], "target": e["target"], "ok": not exists})

    patch_results = []
    patches_ok = True
    simulated_texts: dict[tuple[str, str], str] = {}
    for e in manifest.get("textPatches", []):
        key = (e["archive"], e["target"])
        if key not in unpacked:
            ok = bool(e.get("optional"))
            if not ok:
                patches_ok = False
            patch_results.append(
                {
                    "archive": e["archive"],
                    "target": e["target"],
                    "ok": ok,
                    "status": "missing_target_optional" if ok else "missing_target",
                }
            )
            continue
        if key not in simulated_texts:
            simulated_texts[key] = unpacked[key].decode("utf-8-sig")
        try:
            new_text, info = _apply_text_patch(
                simulated_texts[key], e, manifest["id"], return_info=True
            )
            simulated_texts[key] = new_text
            patch_results.append({"archive": e["archive"], "target": e["target"], "ok": True, **info})
        except ScriptModError as exc:
            patches_ok = False
            patch_results.append(
                {"archive": e["archive"], "target": e["target"], "ok": False, "error": str(exc)}
            )

    blk_results = []
    blk_ok = True
    blk_trees: dict[tuple[str, str], tuple[int, OrderedNode, set[str]]] = {}
    for e in manifest.get("blkAppendBlocks", []):
        arc_name = e.get("archive", "aces")
        key = (arc_name, e["target"])
        if key not in unpacked:
            blk_ok = False
            blk_results.append({"archive": arc_name, "target": e["target"], "ok": False, "error": "目标 BLK 不存在"})
            continue
        if key not in blk_trees:
            kind, orig_tree = parse_ordered_blk(unpacked[key], game_root)
            seen = {c.label() for c in orig_tree.children if c.block_type is not None}
            blk_trees[key] = (kind, orig_tree, seen)
        kind, _orig_tree, seen = blk_trees[key]
        if kind == 0:
            blk_ok = False
            blk_results.append({"archive": arc_name, "target": e["target"], "ok": False, "error": "目标不是二进制 BLK"})
            continue
        snippet_text = (
            files[e["source"]].decode("utf-8-sig") if e.get("source") else e["content"]
        )
        snippet_tree = parse_blk_text(snippet_text)
        conflicts = []
        for child in snippet_tree.children:
            lbl = child.label()
            if ":" in lbl and lbl in seen:
                conflicts.append(lbl)
            seen.add(lbl)
        if conflicts:
            blk_ok = False
        blk_results.append(
            {
                "archive": arc_name,
                "target": e["target"],
                "ok": not conflicts,
                "blocks": [c.label() for c in snippet_tree.children],
                "conflicts": conflicts,
            }
        )

    return {
        "compatible": ver_ok and add_ok and patches_ok and blk_ok,
        "id": manifest["id"],
        "modClientVersion": manifest["clientVersion"],
        "actualClientVersion": client_ver,
        "versionCompatible": ver_ok,
        "addFiles": add_results,
        "textPatches": patch_results,
        "blkAppendBlocks": blk_results,
    }


def pack_mod(mod_dir: Path, output_zip: Path) -> dict:
    validate_command(mod_dir)
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(mod_dir.rglob("*")):
            if not p.is_file():
                continue
            if "__pycache__" in p.parts or p.suffix == ".pyc" or ".git" in p.parts:
                continue
            rel = p.relative_to(mod_dir).as_posix()
            zf.write(p, rel)
            count += 1
    return {"packed": str(output_zip), "files": count, "sha256": sha256_file(output_zip)}


def build_parser() -> argparse.ArgumentParser:
    default_root = Path(os.environ.get("WOP_GAME_ROOT", str(DEFAULT_GAME_ROOT)))
    p = argparse.ArgumentParser(description="WOP 可逆脚本与 AI 模组叠加管理器")
    p.add_argument("--root", type=Path, default=default_root, help="WarThunderOffline 根目录")
    sub = p.add_subparsers(dest="command", required=True)

    s_val = sub.add_parser("validate", help="校验模组目录或 ZIP")
    s_val.add_argument("source", type=Path)

    s_chk = sub.add_parser("check-compat", help="只读检查模组与当前游戏版本的兼容性（版本范围/锚点/BLK）")
    s_chk.add_argument("source", type=Path)

    sub.add_parser("init-baseline", help="创建或校验只读基线快照")

    s_inst = sub.add_parser("install", help="安装一个或多个模组包")
    s_inst.add_argument("sources", nargs="+", type=Path)
    s_inst.add_argument("--enable", action="store_true")
    s_inst.add_argument("--no-process-check", action="store_true")
    s_inst.add_argument("--skip-v16-rebuild", action="store_true")

    s_en = sub.add_parser("enable", help="启用一个或多个已安装模组")
    s_en.add_argument("ids", nargs="+")
    s_en.add_argument("--reset-config", action="store_true")
    s_en.add_argument("--no-process-check", action="store_true")
    s_en.add_argument("--skip-v16-rebuild", action="store_true")

    s_dis = sub.add_parser("disable", help="停用一个或多个模组并重算叠加")
    s_dis.add_argument("ids", nargs="+")
    s_dis.add_argument("--no-process-check", action="store_true")
    s_dis.add_argument("--skip-v16-rebuild", action="store_true")

    s_rm = sub.add_parser("remove", help="卸载模组包")
    s_rm.add_argument("id")
    s_rm.add_argument("--force", action="store_true")
    s_rm.add_argument("--no-process-check", action="store_true")

    sub.add_parser("list", help="列出已安装与已启用模组")
    sub.add_parser("status", help="查看当前状态")
    s_inv = sub.add_parser("inventory", help="只读聚合游戏状态、已安装模组与本地项目列表（供 GUI 调用）")
    s_inv.add_argument("--projects-dir", type=Path, default=None, help="覆盖默认 projects 扫描目录")
    sub.add_parser("verify", help="校验基线、哈希和免费声明完整性")

    s_rest = sub.add_parser("restore-all", help="停用全部脚本模组并无损复原基线")
    s_rest.add_argument("--no-process-check", action="store_true")
    s_rest.add_argument("--skip-v16-rebuild", action="store_true")

    s_pack = sub.add_parser("pack", help="校验并打包单层分发 ZIP")
    s_pack.add_argument("source", type=Path)
    s_pack.add_argument("-o", "--output", type=Path, required=True)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    game_root = args.root.resolve()

    try:
        if args.command == "validate":
            res = validate_command(args.source.resolve())
        elif args.command == "check-compat":
            res = check_compat(game_root, args.source.resolve())
        elif args.command == "init-baseline":
            with _runtime_lock(game_root):
                res = init_baseline(game_root)
        elif args.command == "install":
            with _runtime_lock(game_root):
                metas = [install_mod(game_root, src.resolve()) for src in args.sources]
                if args.enable:
                    applied = enable_mods(
                        game_root,
                        [m["id"] for m in metas],
                        no_process_check=args.no_process_check,
                        skip_v16_rebuild=args.skip_v16_rebuild,
                    )
                    res = (
                        {"installed": metas[0], "applied": applied}
                        if len(metas) == 1
                        else {"installed": metas, "applied": applied}
                    )
                else:
                    res = {"installed": metas[0]} if len(metas) == 1 else {"installed": metas}
        elif args.command == "enable":
            with _runtime_lock(game_root):
                res = enable_mods(
                    game_root,
                    args.ids,
                    no_process_check=args.no_process_check,
                    skip_v16_rebuild=args.skip_v16_rebuild,
                    reset_config=args.reset_config,
                )
        elif args.command == "disable":
            with _runtime_lock(game_root):
                res = disable_mods(
                    game_root,
                    args.ids,
                    no_process_check=args.no_process_check,
                    skip_v16_rebuild=args.skip_v16_rebuild,
                )
        elif args.command == "remove":
            with _runtime_lock(game_root):
                res = remove_mod(
                    game_root,
                    args.id,
                    force=args.force,
                    no_process_check=args.no_process_check,
                )
        elif args.command in ("list", "status"):
            res = status_report(game_root)
        elif args.command == "inventory":
            pdir = args.projects_dir.resolve() if args.projects_dir else None
            res = inventory_report(game_root, projects_dir=pdir)
        elif args.command == "verify":
            res = verify_installation(game_root)
        elif args.command == "restore-all":
            with _runtime_lock(game_root):
                res = restore_all(
                    game_root,
                    no_process_check=args.no_process_check,
                    skip_v16_rebuild=args.skip_v16_rebuild,
                )
        elif args.command == "pack":
            res = pack_mod(args.source.resolve(), args.output.resolve())
        else:
            raise ScriptModError(f"未知命令：{args.command}")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    except ScriptModError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
