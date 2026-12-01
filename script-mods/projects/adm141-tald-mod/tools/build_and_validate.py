"""Validate, check cross-version compatibility, and package adm141_tald_decoy into dist/."""
import json
from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parents[1]
LOADER_DIR = PROJECT_DIR.parents[1]
PKG_DIR = PROJECT_DIR / "package/adm141_tald_decoy"
DIST_DIR = PROJECT_DIR / "dist"

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(LOADER_DIR))
import scriptmod  # noqa: E402
from generate_decoy_flightmodels import generate_all  # noqa: E402


GAME_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")


def main() -> int:
    generate_all()
    manifest = json.loads((PKG_DIR / "script_mod.json").read_text(encoding="utf-8-sig"))
    out_zip = DIST_DIR / f"{manifest['id']}_v{manifest['version']}.zip"
    val = scriptmod.validate_command(PKG_DIR)
    packed = scriptmod.pack_mod(PKG_DIR, out_zip)
    val_zip = scriptmod.validate_command(out_zip)
    compat = scriptmod.check_compat(GAME_ROOT, PKG_DIR)
    print(json.dumps({
        "validateDir": val,
        "packed": packed,
        "validateZip": val_zip,
        "checkCompat": compat,
    }, ensure_ascii=False, indent=2))
    assert compat["compatible"] is True, f"check-compat failed: {compat}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
