"""Copied into the game tools folder for WOP 0.9.6 isolated mod sessions."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile

STATE = Path("work/script-mod-runtime/state.json")
PACKAGES = STATE.parent / "packages"
CONFIGS = Path("work/mod-runtime/script-mods")
STAMP = Path("work/workshop-script-settings.json")


def _inside(root, rel):
    path = root / rel
    if path.resolve() != path:
        raise ValueError("模组配置路径指向安装目录以外：" + str(path))
    return path


def _read(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _json(raw):
    if raw is not None:
        try:
            return json.loads(raw.decode("utf-8-sig"))
        except (UnicodeError, ValueError):
            pass
    return None


def _hash(raw):
    return hashlib.sha256(raw).hexdigest() if raw is not None else None


def _write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(payload)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def _config_name(value):
    return (isinstance(value, str)
            and re.fullmatch(r"[a-z0-9_-][a-z0-9_.-]*[.]json", value, re.IGNORECASE)
            and ".." not in value and not os.path.isreserved(value))


def _active_settings(project, enabled):
    result = {}
    for mod in enabled:
        if not isinstance(mod, str) or not re.fullmatch(r"[a-z][a-z0-9_]{1,47}", mod):
            raise ValueError("脚本模组编号无效。")
        package = PACKAGES / mod
        manifest = _json(_read(_inside(project, package / "script_mod.json")))
        if not isinstance(manifest, dict) or manifest.get("id") != mod:
            raise ValueError(f"已启用的脚本模组缺少有效清单：{mod}")
        runtime = manifest.get("runtimeConfig")
        if runtime is None:
            continue
        if not isinstance(runtime, dict):
            raise ValueError(f"脚本模组的配置清单不合法：{mod}")
        name = runtime.get("targetName", f"{mod}.json")
        default = runtime.get("source")
        if (not _config_name(name) or not isinstance(default, str)
                or any(not x or x in (".", "..") or os.path.isreserved(x) or ":" in x
                       for x in default.split("/")) or "\\" in default):
            raise ValueError(f"脚本模组的配置路径不合法：{mod}")
        key = name.casefold()
        if key in result:
            raise ValueError(f"多个启用的脚本模组使用同一个配置文件：{name}")
        result[key] = (name, package / PurePosixPath(default))
    return result


def _enabled(project):
    registry = _json(_read(_inside(project, STATE)))
    items = registry.get("enabled") if isinstance(registry, dict) else None
    return items if isinstance(items, list) else []


def prepare_script_settings(project, view):
    enabled = _enabled(project)
    if not enabled:
        return
    records = {}
    for name, default in _active_settings(project, enabled).values():
        rel = CONFIGS / name
        before = _read(_inside(project, rel))
        initial = before
        for fallback in (rel.with_suffix(".json.prev"), default):
            if isinstance(_json(initial), dict):
                break
            initial = _read(_inside(project, fallback))
        if not isinstance(_json(initial), dict):
            raise ValueError(f"主配置、备份和包内默认配置均不可读：{name}")
        _write(_inside(view, rel), initial)
        records[name] = {"base": _hash(before), "initial": _hash(initial)}
    _write(_inside(view, STATE), json.dumps({"enabled": enabled}).encode("utf-8"))
    _write(_inside(view, STAMP), json.dumps(records).encode("utf-8"))


def retain_script_settings(project, view):
    records = _json(_read(_inside(view, STAMP)))
    if not records:
        return
    active = _active_settings(project, _enabled(project))
    for name, record in records.items():
        if not _config_name(name):
            raise ValueError("临时会话的配置名无效。")
        rel = CONFIGS / name
        local = _read(_inside(view, rel))
        if not isinstance(_json(local), dict):
            local = _read(_inside(view, rel.with_suffix(".json.prev")))
        if not isinstance(_json(local), dict):
            raise ValueError(f"临时会话的配置和备份均不可读，保留会话：{name}")
        if _hash(local) == record["initial"]:
            continue
        target = _inside(project, rel)
        current = _read(target)
        if current == local:
            continue
        if name.casefold() not in active or _hash(current) != record["base"]:
            target = _inside(project, Path("work/mod-runtime/script-settings-conflicts") / view.name / name)
            print("主目录的脚本模组配置已变动，会话版另存于：" + str(target), file=sys.stderr)
        elif isinstance(_json(current), dict):
            _write(_inside(project, rel.with_suffix(".json.prev")), current)
        _write(target, local)
