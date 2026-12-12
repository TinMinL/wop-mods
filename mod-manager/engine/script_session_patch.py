"""Install the generic script settings bridge into the verified WOP 0.9.6 launcher."""
from pathlib import Path

from common import WorkshopError, atomic_write_bytes, sha256_bytes

LAUNCHER = Path("tools/community_mod_session.py")
BACKUP = Path("work/unified-manager/stock-backups/0.9.6-script-settings/community_mod_session.py")
LEGACY_BACKUP = Path("work/unified-manager/stock-backups/0.9.6-naval-settings/community_mod_session.py")
STOCK_SHA = "1f300a56510de43875944782ab7f56c960fc1ff9cf854e4dc6e49f811a5fada7"
LEGACY_SHA = "a81a35c48ec3a336835d79a584b9ac468f77c72bd04bd65473226a3a89c3abff"


def patched(stock):
    if sha256_bytes(stock) != STOCK_SHA:
        raise WorkshopError("0.9.6 临时会话启动脚本的原版备份校验失败。")
    source = stock.decode("utf-8").replace("\r\n", "\n")
    hooks = Path(__file__).with_name("script_session_runtime.py").read_text(encoding="utf-8")
    for anchor, replacement in (
        ("def materialize(project, view, replacements):",
         hooks.rstrip() + "\n\n\ndef materialize(project, view, replacements):"),
        ("\n\ndef attach_player_dirs(project, view):",
         "\n    prepare_script_settings(project, view)\n\n\ndef attach_player_dirs(project, view):"),
        ("def retain_player_settings(project, view):\n    check_view(project, view)\n",
         "def retain_player_settings(project, view):\n    check_view(project, view)\n    retain_script_settings(project, view)\n"),
    ):
        if source.count(anchor) != 1:
            raise WorkshopError("0.9.6 临时会话启动脚本定位失败。")
        source = source.replace(anchor, replacement)
    compile(source, str(LAUNCHER), "exec")
    return source.replace("\n", "\r\n" if b"\r\n" in stock else "\n").encode("utf-8")


def _file(root, relative):
    path = root / relative
    if path.resolve() != path:
        raise WorkshopError(f"启动脚本或备份通过目录链接指向其他位置：{relative}")
    return path


def _inspect(root):
    launcher = _file(root, LAUNCHER)
    current = launcher.read_bytes()
    if sha256_bytes(current) == STOCK_SHA:
        stock = current
    else:
        stock = next((path.read_bytes() for rel in (BACKUP, LEGACY_BACKUP)
                      if (path := _file(root, rel)).is_file()), None)
        if stock is not None and sha256_bytes(stock) != STOCK_SHA:
            return current, None, None
    return current, stock, patched(stock) if stock is not None else None


def status(root):
    if not (root / LAUNCHER).is_file():
        return None
    current, stock, desired = _inspect(root)
    known = current in (stock, desired) or sha256_bytes(current) == LEGACY_SHA and stock is not None
    return {
        "path": LAUNCHER.as_posix(), "applicable": True, "patched": current == desired,
        "matchesStock": current == stock, "hasStockBackup": stock is not None and
        any((root / rel).is_file() for rel in (BACKUP, LEGACY_BACKUP)),
        "currentSHA256": sha256_bytes(current), "stockSHA256": STOCK_SHA if stock else "",
        "unsupported": not known,
    }


def pending(root, *, restore=False, required=False):
    if not (root / LAUNCHER).is_file():
        return None
    current, stock, desired = _inspect(root)
    if current == (stock if restore else desired):
        return None
    known = stock is not None and (current in (stock, desired) or sha256_bytes(current) == LEGACY_SHA)
    if not known:
        if required or (restore and (root / BACKUP).is_file()):
            raise WorkshopError("临时会话启动脚本或备份与已核对版本不同，保留现有文件。")
        return None
    return current, stock, stock if restore else desired


def apply(root, change):
    if change is None:
        return []
    current, stock, desired = change
    target = _file(root, LAUNCHER)
    backup = _file(root, BACKUP)
    if target.read_bytes() != current or (backup.is_file() and backup.read_bytes() != stock):
        raise WorkshopError("启动脚本或备份在操作期间发生变化，请重试。")
    if not backup.is_file():
        atomic_write_bytes(backup, stock)
    atomic_write_bytes(target, desired)
    return [LAUNCHER.as_posix()]
