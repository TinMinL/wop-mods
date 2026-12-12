"""Workshop-managed loose vehicle resources and modification catalog entries."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from common import (
    WORKSHOP_REL, WorkshopError, atomic_write_bytes, atomic_write_json,
    detect_game_build, read_json, safe_relative, sha256_bytes, sha256_file,
)


CATALOG = "data/modification-catalog.json"
STATE = f"{WORKSHOP_REL}/vehicle-extras"
RESOURCE = re.compile(
    r"client/(?:content/pkg_local/(?:"
    r"res/pkg_local_/[a-z0-9_]+\.(?:grp|dxp\.bin)|"
    r"gamedata/(?:sensors|flightmodels/dm)/[a-z0-9_]+\.blk)|"
    r"ui/(?:aircrafts/mod_[a-z0-9_]+\.avif|units/mod_[a-z0-9_]+\.ddsx))",
    re.IGNORECASE | re.ASCII,
)


@dataclass
class VehicleExtras:
    loose_files: dict[str, Path] = field(default_factory=dict)
    catalog_entries: dict[str, dict[str, Any]] = field(default_factory=dict)
    wpcost: list[tuple[str, Path, set[str]]] = field(default_factory=list)
    definitions: list[tuple[str, Path, set[str]]] = field(default_factory=list)

    def add(self, mod_id: str, package: Path, spec: object, unit_ids: set[str]) -> None:
        fields = {"schemaVersion", "clientFiles", "catalog", "wpcost", "modifications"}
        if not isinstance(spec, dict) or type(spec.get("schemaVersion")) is not int or spec["schemaVersion"] != 1:
            raise WorkshopError(f"模组 {mod_id} 的 workshop.schemaVersion 必须为 1。")
        if spec.keys() - fields:
            raise WorkshopError(f"模组 {mod_id} 包含未知的 workshop 字段。")

        def source(relative: str) -> Path:
            path = _direct_path(package, safe_relative(relative))
            if not path.is_file():
                raise WorkshopError(f"模组 {mod_id} 缺少工坊资源：{relative}")
            return path

        files = spec.get("clientFiles", {})
        if not isinstance(files, dict):
            raise WorkshopError(f"模组 {mod_id} 的 workshop.clientFiles 必须是对象。")
        occupied_paths = {target.casefold() for target in self.loose_files}
        for target, relative in files.items():
            if not RESOURCE.fullmatch(target) or target.casefold() in occupied_paths:
                raise WorkshopError(f"模组 {mod_id} 的客户端资源路径不支持或重复：{target}")
            self.loose_files[target] = source(relative)
            occupied_paths.add(target.casefold())

        catalog = spec.get("catalog", {})
        if not isinstance(catalog, dict) or catalog.keys() - unit_ids or catalog.keys() & self.catalog_entries.keys():
            raise WorkshopError(f"模组 {mod_id} 的改装目录只能新增本包载具，且载具 ID 不能重复。")
        modules = set()
        for unit, relative in catalog.items():
            entry = read_json(source(relative))
            if not isinstance(entry, dict) or not isinstance(entry.get("modules"), dict):
                raise WorkshopError(f"模组 {mod_id} 的改装目录缺少 modules 对象：{unit}")
            self.catalog_entries[unit] = entry
            modules.update(entry["modules"])
        if "wpcost" in spec:
            self.wpcost.append((mod_id, source(spec["wpcost"]), unit_ids))
        if "modifications" in spec:
            self.definitions.append((mod_id, source(spec["modifications"]), modules))

    def validate_build(self, root: Path) -> None:
        if self.loose_files or self.catalog_entries or self.wpcost or self.definitions:
            info = detect_game_build(root)
            if info["clientVersion"] != "2.61.0.11" or not info["hasNativeOverlay"]:
                raise WorkshopError("此工坊扩展需要 WOP 0.9.6 原生资源覆盖和客户端 2.61.0.11。")


def _direct_path(root: Path, relative: str) -> Path:
    target = root / safe_relative(relative)
    if target.resolve() != target:
        raise WorkshopError(f"工坊资源路径不能经过链接：{relative}")
    return target


def _live_hash(path: Path) -> str | None:
    if path.is_file():
        return sha256_file(path)
    if path.exists():
        raise WorkshopError(f"工坊目标已被目录占用：{path}")
    return None


def _target(root: Path, relative: str) -> Path:
    if relative != CATALOG and not RESOURCE.fullmatch(relative):
        raise WorkshopError(f"工坊资源记录中存在非法目标：{relative}")
    return _direct_path(root, relative)


def _replace(path: Path, data: bytes | None) -> None:
    if data is None:
        path.unlink(missing_ok=True)
    else:
        atomic_write_bytes(path, data)


def _recover(root: Path, state_dir: Path, state: dict[str, Any]) -> None:
    pending = state.get("pending")
    if not pending:
        return
    rollback = {}
    for relative, change in pending.items():
        path = _target(root, relative)
        actual = _live_hash(path)
        if actual == change["before"]:
            continue
        if actual != change["after"]:
            raise WorkshopError(f"中断后发现工坊资源已被外部修改：{relative}")
        before = change["before"]
        data = (state_dir / "backups" / before).read_bytes() if before else None
        if data is not None and sha256_bytes(data) != before:
            raise WorkshopError(f"工坊事务备份校验失败：{relative}")
        rollback[path] = data
    for path, data in rollback.items():
        _replace(path, data)
    atomic_write_json(state_dir / "state.json", {"owned": state["owned"], "stockCatalog": state.get("stockCatalog")})


@dataclass
class OverlayPlan:
    root: Path
    state_dir: Path
    owned: dict[str, str]
    stock_catalog: str | None
    original_catalog: bytes | None
    desired: dict[str, bytes]

    def apply(self) -> dict[str, Any]:
        updates = {}
        next_owned = {relative: sha256_bytes(data) for relative, data in self.desired.items()}
        for relative in sorted(self.owned.keys() | next_owned.keys()):
            path = _target(self.root, relative)
            before = _live_hash(path)
            expected = self.owned.get(relative)
            if relative == CATALOG and expected is None:
                expected = self.stock_catalog
            if before != expected:
                raise WorkshopError(f"工坊资源已被外部修改或占用：{relative}")
            data = self.desired.get(relative)
            after = next_owned.get(relative)
            if relative == CATALOG and after is None:
                data, after = self.original_catalog, self.stock_catalog
            if before != after:
                updates[relative] = (path, before, after, data)

        if updates:
            backups = self.state_dir / "backups"
            for path, before, _, _ in updates.values():
                if before is not None:
                    atomic_write_bytes(backups / before, path.read_bytes())
            state_file = self.state_dir / "state.json"
            state = {
                "owned": self.owned, "stockCatalog": self.stock_catalog,
                "pending": {
                    relative: {"before": before, "after": after}
                    for relative, (_, before, after, _) in updates.items()
                },
            }
            atomic_write_json(state_file, state)
            try:
                for path, _, after, data in updates.values():
                    _replace(path, data)
                    if _live_hash(path) != after:
                        raise WorkshopError(f"工坊资源写入校验失败：{path}")
                atomic_write_json(state_file, {
                    "owned": next_owned,
                    "stockCatalog": self.stock_catalog if CATALOG in next_owned else None,
                })
            except BaseException:
                _recover(self.root, self.state_dir, state)
                raise
            keep = {self.stock_catalog} if CATALOG in next_owned else set()
            for _, before, _, _ in updates.values():
                if before and before not in keep:
                    try:
                        (backups / before).unlink(missing_ok=True)
                    except OSError:
                        pass
            if CATALOG not in next_owned and self.stock_catalog:
                try:
                    (backups / self.stock_catalog).unlink(missing_ok=True)
                except OSError:
                    pass
        return {"changed": len(updates), "clientFiles": len(next_owned.keys() - {CATALOG}), "catalog": CATALOG in next_owned}


def prepare(root: Path, extras: VehicleExtras) -> OverlayPlan:
    root = root.resolve()
    state_dir = _direct_path(root, STATE)
    state_file = state_dir / "state.json"
    state = read_json(state_file, {"owned": {}})
    _recover(root, state_dir, state)
    state = read_json(state_file, {"owned": {}})
    owned = state["owned"]
    desired = {name: path.read_bytes() for name, path in extras.loose_files.items()}
    # Use the installed spelling for paths which compare equal on Windows.
    previous_paths = {name.casefold(): name for name in owned}
    desired = {previous_paths.get(name.casefold(), name): data for name, data in desired.items()}
    for relative in owned.keys() | desired.keys():
        if _live_hash(_target(root, relative)) != owned.get(relative):
            raise WorkshopError(f"工坊资源已被外部修改或占用：{relative}")

    stock_catalog = None
    original_catalog = None
    if CATALOG in owned:
        stock_catalog = state["stockCatalog"]
        original_catalog = (state_dir / "backups" / stock_catalog).read_bytes()
        if sha256_bytes(original_catalog) != stock_catalog:
            raise WorkshopError("工坊的原版改装目录备份校验失败。")
    elif extras.catalog_entries:
        original_catalog = _target(root, CATALOG).read_bytes()
        stock_catalog = sha256_bytes(original_catalog)
    if extras.catalog_entries:
        catalog = json.loads(original_catalog.decode("utf-8-sig"))
        units = catalog["units"]
        collisions = units.keys() & extras.catalog_entries.keys()
        if collisions:
            raise WorkshopError(f"改装目录已有同名载具：{', '.join(sorted(collisions))}。请先还原手工安装的版本。")
        units.update(extras.catalog_entries)
        desired[CATALOG] = json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return OverlayPlan(root, state_dir, owned, stock_catalog, original_catalog, desired)
