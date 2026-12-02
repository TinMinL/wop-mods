"""Generate unarmed AI decoy flightmodel BLKs from 2.61.0.11 baseline a_4b.blk.

Keeps a_4b's real DamageParts / DamageEffects / MetaPartsBlk / bailout intact so it pairs
with our complete a_4b-matched *_dm.dag collision nodes (preventing 4s REASON_BAILOUT).
"""

import io
from pathlib import Path
import sys

GAME_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
PROJECT_DIR = Path(__file__).resolve().parents[1]
PKG_ACES_DIR = PROJECT_DIR / "package/adm141_tald_decoy/files/aces"
BASE_ACES = GAME_ROOT / "data/client-base/2.61.0.11/aces.vromfs.bin"

STRIP_COMMON = (
    "commonWeapons",
    "weapon_presets",
    "WeaponSlots",
    "cockpit",
    "ikPilot",
    "user_skin",
    "default_skin_tomoe",
)
STRIP_GLIDER = (
    "engineFx",
    "engineFxMap0",
    "engineFxMap1",
    "engineFxMap2",
)


def _load_tools():
    tools_dir = str(GAME_ROOT / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import extract_resources  # noqa: F401
    from blk.binary.constructor import compose_partial_fat_zst, compose_slim_zst, compose_slim_zst_dict
    from blk.text import serialize as serialize_text
    from blk.types import Bool, Float, Name, Str
    from vromfs.bin import BinFile
    from vromfs.vromfs import VromfsFile

    return {
        "compose_partial_fat_zst": compose_partial_fat_zst,
        "compose_slim_zst": compose_slim_zst,
        "compose_slim_zst_dict": compose_slim_zst_dict,
        "serialize_text": serialize_text,
        "Bool": Bool,
        "Float": Float,
        "Name": Name,
        "Str": Str,
        "BinFile": BinFile,
        "VromfsFile": VromfsFile,
    }


def _decode_a4b(m):
    with m["BinFile"](BASE_ACES) as packed, m["VromfsFile"](packed) as aces:
        raw = aces.unpack_into(Path("gamedata/flightmodels/a_4b.blk")).getvalue()
        if raw[0] == 2:
            return m["compose_partial_fat_zst"](io.BytesIO(raw[1:]), aces.dctx)
        decoder = {4: m["compose_slim_zst"], 5: m["compose_slim_zst_dict"]}[raw[0]]
        return decoder(aces.nm, io.BytesIO(raw), aces.dctx)


def _build_decoy_blk(m, model_name: str, strip_jet_fx: bool, rcs_mult: float) -> str:
    sec = _decode_a4b(m)
    Name = m["Name"]
    Bool, Float, Str = m["Bool"], m["Float"], m["Str"]
    for key in STRIP_COMMON:
        sec.pop(Name.of(key), None)
    if strip_jet_fx:
        for key in STRIP_GLIDER:
            sec.pop(Name.of(key), None)
    sec[Name.of("model")] = [Str(model_name)]
    sec[Name.of("mustHaveCockpit")] = [Bool(False)]
    sec[Name.of("disableAerobaticsSmoke")] = [Bool(True)]
    sec[Name.of("radarCrossSectionAspectMultFront")] = [Float(rcs_mult)]
    sec[Name.of("radarCrossSectionAspectMultSide")] = [Float(rcs_mult)]
    sec[Name.of("radarCrossSectionAspectMultRear")] = [Float(rcs_mult)]

    out = io.StringIO()
    m["serialize_text"](sec, out)
    return out.getvalue()


def generate_all() -> dict[str, Path]:
    m = _load_tools()
    PKG_ACES_DIR.mkdir(parents=True, exist_ok=True)
    specs = (
        ("mod_adm141_decoy_a.blk", "adm141a_deployed", True, 25.0),
        ("mod_adm141_decoy_c.blk", "adm141c_deployed", False, 50.0),
    )
    written = {}
    for fname, model_name, strip_fx, rcs_mult in specs:
        dest = PKG_ACES_DIR / fname
        dest.write_text(_build_decoy_blk(m, model_name, strip_fx, rcs_mult), encoding="utf-8", newline="\n")
        written[fname] = dest
    return written


if __name__ == "__main__":
    results = generate_all()
    for name, path in results.items():
        print(f"GENERATED {name}  {path.stat().st_size} B")
