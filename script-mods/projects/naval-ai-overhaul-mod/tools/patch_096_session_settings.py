"""Install or restore the naval settings bridge for the WOP 0.9.6 community launcher."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import tempfile


LAUNCHER = Path("tools/community_mod_session.py")
BACKUP = Path("work/unified-manager/stock-backups/0.9.6-naval-settings/community_mod_session.py")
STOCK_SHA = "1f300a56510de43875944782ab7f56c960fc1ff9cf854e4dc6e49f811a5fada7"

# Inline helpers use the launcher's existing standard-library imports. The
# session receives private copies; only validated naval settings are retained.
HOOKS = '''# WOP Workshop: persistent naval settings for official 0.9.6 sessions.
_NAVAL_CONFIG = Path("work/mod-runtime/script-mods/naval_ai_overhaul.json")
_NAVAL_STATE = Path("work/script-mod-runtime/state.json")
_NAVAL_STAMP = Path("work/naval-settings-initial.json")


def _naval_file(root, relative):
    path = root / relative
    if path.resolve() != path:
        raise ValueError("海战设置路径指向当前目录以外的文件：" + str(path))
    return path


def _naval_read(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _naval_table(raw):
    if raw is None:
        return None
    try:
        value = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _naval_hash(raw):
    return hashlib.sha256(raw).hexdigest() if raw is not None else None


def _naval_write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _prepare_naval_settings(project, view):
    state = _naval_table(_naval_read(_naval_file(project, _NAVAL_STATE)))
    enabled = state.get("enabled") if state else None
    if not isinstance(enabled, list) or "naval_ai_overhaul" not in enabled:
        return
    base = _naval_read(_naval_file(project, _NAVAL_CONFIG))
    seed = base
    if _naval_table(seed) is None:
        seed = _naval_read(_naval_file(project, str(_NAVAL_CONFIG) + ".prev"))
    if _naval_table(seed) is None:
        seed = _naval_read(_naval_file(project, "work/script-mod-runtime/packages/naval_ai_overhaul/config/defaults.json"))
    if _naval_table(seed) is None:
        print("此次海战设置未加载：配置、上次备份和已安装包的默认配置均不可用。", file=sys.stderr)
        return
    _naval_write(_naval_file(view, _NAVAL_CONFIG), seed)
    # Fleet and economy patches read only the enabled list. Do not copy package
    # directories, install records, save data or any other mod's settings.
    _naval_write(_naval_file(view, _NAVAL_STATE), b'{"enabled":["naval_ai_overhaul"]}')
    stamp = {"base": _naval_hash(base), "seed": _naval_hash(seed)}
    _naval_write(_naval_file(view, _NAVAL_STAMP), json.dumps(stamp).encode())


def _retain_naval_settings(project, view):
    stamp = _naval_table(_naval_read(_naval_file(view, _NAVAL_STAMP)))
    if not stamp or "base" not in stamp or "seed" not in stamp:
        return
    local = _naval_read(_naval_file(view, _NAVAL_CONFIG))
    if _naval_hash(local) == stamp["seed"]:
        return
    if _naval_table(local) is None:
        local = _naval_read(_naval_file(view, str(_NAVAL_CONFIG) + ".prev"))
        if _naval_table(local) is None:
            raise ValueError("海战设置和会话内备份均不可读，保留会话供恢复。")
        if _naval_hash(local) == stamp["seed"]:
            return
    target = _naval_file(project, _NAVAL_CONFIG)
    current = _naval_read(target)
    if current == local:
        return
    if _naval_hash(current) != stamp["base"]:
        target = _naval_file(project, _NAVAL_CONFIG.with_suffix("." + view.name + ".json"))
        print("主目录的海战设置也有修改，会话改动另存于：" + str(target), file=sys.stderr)
    elif _naval_table(current) is not None:
        _naval_write(_naval_file(project, str(_NAVAL_CONFIG) + ".prev"), current)
    _naval_write(target, local)


'''


def patched(stock):
    if sha256(stock).hexdigest() != STOCK_SHA:
        raise ValueError("启动脚本与已验证的 0.9.6 原版不同，已保留现有文件。")
    newline = "\r\n" if b"\r\n" in stock else "\n"
    source = stock.decode("utf-8").replace("\r\n", "\n")
    for anchor, replacement in (
        ("def materialize(project, view, replacements):", HOOKS + "def materialize(project, view, replacements):"),
        ("\n\ndef attach_player_dirs(project, view):", "\n    _prepare_naval_settings(project, view)\n\n\ndef attach_player_dirs(project, view):"),
        ("def retain_player_settings(project, view):\n    check_view(project, view)\n",
         "def retain_player_settings(project, view):\n    check_view(project, view)\n    _retain_naval_settings(project, view)\n"),
    ):
        if source.count(anchor) != 1:
            raise ValueError("0.9.6 启动流程定位失败。")
        source = source.replace(anchor, replacement)
    compile(source, str(LAUNCHER), "exec")
    return source.replace("\n", newline).encode("utf-8")


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def update(game_root, restore=False):
    root = Path(game_root).resolve(strict=True)
    target = root / LAUNCHER
    backup = root / BACKUP
    if target.resolve() != target or backup.resolve() != backup:
        raise ValueError("请选择游戏安装主目录。")
    current = target.read_bytes()
    stock = backup.read_bytes() if backup.is_file() else current
    replacement = patched(stock)
    if current not in (stock, replacement):
        raise ValueError("启动脚本已有其他改动，已保留当前版本。")
    expected = stock if restore else replacement
    if current == expected:
        return False
    if not backup.exists():
        atomic_write(backup, stock)
    if backup.read_bytes() != stock or target.read_bytes() != current:
        raise ValueError("备份或启动脚本在操作期间发生变化。")
    atomic_write(target, expected)
    if target.read_bytes() != expected:
        raise OSError("启动脚本写入后的校验失败。")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_root", type=Path)
    parser.add_argument("--restore", action="store_true", help="还原已经备份的启动脚本")
    args = parser.parse_args()
    try:
        changed = update(args.game_root, args.restore)
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + "\n")
    print(("已还原" if args.restore else "已安装") if changed else "当前状态已符合要求")
