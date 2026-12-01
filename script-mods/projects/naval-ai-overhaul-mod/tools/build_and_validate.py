"""Validate and package the naval_ai_overhaul script mod into dist/."""
import json
from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parents[1]
LOADER_DIR = PROJECT_DIR.parents[1]
PKG_DIR = PROJECT_DIR / "package/naval_ai_overhaul"
DIST_DIR = PROJECT_DIR / "dist"

sys.path.insert(0, str(LOADER_DIR))
import scriptmod


def main() -> int:
    manifest = json.loads((PKG_DIR / "script_mod.json").read_text(encoding="utf-8-sig"))
    out_zip = DIST_DIR / f"{manifest['id']}_v{manifest['version']}.zip"
    val = scriptmod.validate_command(PKG_DIR)
    packed = scriptmod.pack_mod(PKG_DIR, out_zip)
    val_zip = scriptmod.validate_command(out_zip)
    print(json.dumps({"validateDir": val, "packed": packed, "validateZip": val_zip}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
