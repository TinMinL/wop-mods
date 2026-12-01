"""Build custom S-37 native sensor (360-deg lock/track N035) and wide-cone flares BLK files in Dagor StrictDialect."""
import io
import re
import sys
from pathlib import Path

WOP = Path(r"D:\WarThunderOffline\WarThunderOffline")
WORK_DIR = WOP / "work/su47-soviet"
STOCK_DIR = WORK_DIR / "stock"
NATIVE_DIR = WORK_DIR / "native"
VROM = WOP / "data/client-base/2.61.0.11/aces.vromfs.bin"

sys.path.insert(0, str(WOP / "tools"))
sys.path.insert(0, str(WOP / "backend"))
import extract_resources  # noqa: F401 - wires python-libs & vromfs-tool/src
from mod_resource_base import codecs
import blk.binary as bmod
import blk.text as bt

LOCK_TRACK_PATTERNS = {
    "radarBvrLockSearch",
    "radarBvrLockTws",
    "radarVerticalLock",
    "radarHmdLock",
    "radarBoresightLock",
    "radarHudLock",
    "radarTrack",
    "radarHmdTrack",
}


def unpack_vrom_blk_text(arc, key_map: dict, rel_path: str) -> str:
    norm = rel_path.lower()
    if norm not in key_map:
        raise SystemExit(f"Missing in aces.vromfs.bin: {rel_path}")
    raw = arc.unpack_into(key_map[norm]).getvalue()
    if raw and raw[0] == 5:
        root = bmod.compose_slim_zst_dict(arc.nm, io.BytesIO(raw), arc.dctx)
        buf = io.StringIO()
        bt.serialize(root, buf, dialect=bt.StrictDialect)
        return buf.getvalue()
    return raw.decode("utf-8", errors="replace")


def build_360_radar(raw_radar: str) -> str:
    out, n_name = re.subn(
        r'^name:t="N035"$',
        'name:t="N035/N012-360"',
        raw_radar,
        count=1,
        flags=re.M,
    )
    assert n_name == 1, f"Expected 1 radar name line, got {n_name}"

    lines = out.splitlines()
    new_lines = []
    in_scan_patterns = False
    cur_pattern = None
    updated_patterns: set[str] = set()

    for line in lines:
        stripped = line.strip()
        if not in_scan_patterns and stripped == "scanPatterns{":
            in_scan_patterns = True
            new_lines.append(line)
            continue

        if in_scan_patterns:
            if line == "}":
                in_scan_patterns = False
                cur_pattern = None
                new_lines.append(line)
                continue

            m_pat = re.match(r"^  ([A-Za-z0-9_.\-]+)\{$", line)
            if m_pat:
                cur_pattern = m_pat.group(1)
                new_lines.append(line)
                continue

            if line == "  }":
                cur_pattern = None
                new_lines.append(line)
                continue

            if cur_pattern in LOCK_TRACK_PATTERNS:
                if line.lstrip().startswith("azimuthLimits:p2="):
                    indent = line[: len(line) - len(line.lstrip())]
                    new_lines.append(f"{indent}azimuthLimits:p2=-180.0, 180.0")
                    updated_patterns.add(cur_pattern)
                    continue
                if line.lstrip().startswith("elevationLimits:p2="):
                    indent = line[: len(line) - len(line.lstrip())]
                    new_lines.append(f"{indent}elevationLimits:p2=-75.0, 75.0")
                    continue

        new_lines.append(line)

    missing = LOCK_TRACK_PATTERNS - updated_patterns
    assert not missing, f"Failed to widen lock/track scanPatterns: {missing}"
    return "\n".join(new_lines) + "\n"


def build_wide_flares(raw_cm: str) -> str:
    # Widen rocket-stage flare/chaff ejection cones & flare burn time (leave launcher top maxDeltaAngle:r=0.1 intact)
    out, n_az = re.subn(r'^(\s*maxDeltaAngle:r=)25(?:\.0)?$', r"\g<1>52.0", raw_cm, flags=re.M)
    out, n_el = re.subn(r'^(\s*maxDeltaAngleVertical:r=)5(?:\.0)?$', r"\g<1>40.0", out, flags=re.M)
    out, n_spd = re.subn(r'^(\s*startSpeed:r=)70(?:\.0)?$', r"\g<1>65.0", out, flags=re.M)
    out, n_tf = re.subn(r'^(\s*timeFire:r=)4\.4$', r"\g<1>5.5", out, flags=re.M)
    out, n_tl = re.subn(r'^(\s*timeLife:r=)4\.5$', r"\g<1>5.6", out, flags=re.M)

    assert n_az == 2 and n_el == 2 and n_spd == 2, (
        f"Expected 2 flare+chaff ejection cones, got az={n_az}, el={n_el}, spd={n_spd}"
    )
    assert n_tf == 1 and n_tl == 1, f"Expected 1 flare burn time/life, got tf={n_tf}, tl={n_tl}"
    return out


def verify_blk_parse(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    depth = 0
    stmt_re = re.compile(r"^[A-Za-z0-9_.\-]+:(t|i|r|b|p2|p3|p4|ip2|ip3|c|m)=.*$")
    block_open_re = re.compile(r"^[A-Za-z0-9_.\-]+\{$")
    for lineno, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("//"):
            continue
        if s == "}":
            depth -= 1
            if depth < 0:
                raise SystemExit(f"BLK syntax error {path.name}:{lineno}: unmatched '}}'")
        elif block_open_re.match(s):
            depth += 1
        elif stmt_re.match(s):
            if s.count('"') % 2 != 0:
                raise SystemExit(f"BLK syntax error {path.name}:{lineno}: unclosed quote: {s}")
        else:
            raise SystemExit(f"BLK syntax error {path.name}:{lineno}: unexpected line: {s}")
    if depth != 0:
        raise SystemExit(f"BLK syntax error {path.name}: unclosed braces depth={depth}")


MISSILE_SPECS = [
    (
        "gamedata/weapons/rocketguns/su_r_77_1.blk",
        "su47_r77_1.blk",
        [
            (r"^(\s*fireDelay:r=)[0-9.]+$", r"\g<1>0.55", 1),
            (r"^(\s*launchAngleMax:p2=)[0-9.\-, ]+$", r"\g<1>180.0, 180.0", 1),
            (r"^(\s*lockAngleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*angleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*rateMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*angleGateRate:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*angleHalfSens:r=)[0-9.]+$", r"\g<1>90.0", 2),
            (r"^(\s*loadFactorMax:r=)[0-9.]+$", r"\g<1>65.0", 1),
            (r"^(\s*preset_cost:i=)\d+$", r"\g<1>0", 1),
            (r"^(\s*price:r=)[0-9.]+$", r"\g<1>0.0", 1),
        ],
    ),
    (
        "gamedata/weapons/rocketguns/su_r_73.blk",
        "su47_r73.blk",
        [
            (r"^(\s*fireDelay:r=)[0-9.]+$", r"\g<1>0.50", 1),
            (r"^(\s*lockAngleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*angleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*rateMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*fov:r=)[0-9.]+$", r"\g<1>8.0", 1),
            (r"^(\s*thrustVectoringAngle:r=)[0-9.]+$", r"\g<1>0.08", 1),
            (r"^(\s*loadFactorMax:r=)[0-9.]+$", r"\g<1>80.0", 1),
            (r"^(\s*preset_cost:i=)\d+$", r"\g<1>0", 1),
            (r"^(\s*price:r=)[0-9.]+$", r"\g<1>0.0", 1),
        ],
    ),
    (
        "gamedata/weapons/rocketguns/su_r_27er.blk",
        "su47_r27er.blk",
        [
            (r"^(\s*fireDelay:r=)[0-9.]+$", r"\g<1>0.55", 1),
            (r"^(\s*lockAngleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*angleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*rateMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*angleGateRate:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*angleHalfSens:r=)[0-9.]+$", r"\g<1>90.0", 2),
            (r"^(\s*loadFactorMax:r=)[0-9.]+$", r"\g<1>55.0", 1),
            (r"^(\s*preset_cost:i=)\d+$", r"\g<1>0", 1),
            (r"^(\s*price:r=)[0-9.]+$", r"\g<1>0.0", 1),
        ],
    ),
    (
        "gamedata/weapons/rocketguns/su_r_27et.blk",
        "su47_r27et.blk",
        [
            (r"^(\s*fireDelay:r=)[0-9.]+$", r"\g<1>0.55", 1),
            (r"^(\s*lockAngleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*angleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*rateMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*fov:r=)[0-9.]+$", r"\g<1>6.0", 1),
            (r"^(\s*loadFactorMax:r=)[0-9.]+$", r"\g<1>55.0", 1),
            (r"^(\s*preset_cost:i=)\d+$", r"\g<1>0", 1),
            (r"^(\s*price:r=)[0-9.]+$", r"\g<1>0.0", 1),
        ],
    ),
    (
        "gamedata/weapons/rocketguns/su_kh_38mt.blk",
        "su47_kh38mt.blk",
        [
            (r"^(\s*fireDelay:r=)[0-9.]+$", r"\g<1>0.60", 1),
            (r"^(\s*lockAngleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*angleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*rateMax:r=)[0-9.]+$", r"\g<1>60.0", 1),
            (r"^(\s*preset_cost:i=)\d+$", r"\g<1>0", 1),
            (r"^(\s*price:r=)[0-9.]+$", r"\g<1>0.0", 1),
        ],
    ),
    (
        "gamedata/weapons/rocketguns/su_kh_38ml.blk",
        "su47_kh38ml.blk",
        [
            (r"^(\s*fireDelay:r=)[0-9.]+$", r"\g<1>0.60", 1),
            (r"^(\s*launchAngleMax:p2=)[0-9.\-, ]+$", r"\g<1>180.0, 180.0", 1),
            (r"^(\s*lockAngleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*angleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*rateMax:r=)[0-9.]+$", r"\g<1>60.0", 1),
            (r"^(\s*preset_cost:i=)\d+$", r"\g<1>0", 1),
            (r"^(\s*price:r=)[0-9.]+$", r"\g<1>0.0", 1),
        ],
    ),
    (
        "gamedata/weapons/rocketguns/su_kh_29l.blk",
        "su47_kh29l.blk",
        [
            (r"^(\s*fireDelay:r=)[0-9.]+$", r"\g<1>0.60", 1),
            (r"^(\s*launchAngleMax:p2=)[0-9.\-, ]+$", r"\g<1>180.0, 180.0", 1),
            (r"^(\s*lockAngleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*angleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*rateMax:r=)[0-9.]+$", r"\g<1>60.0", 1),
            (r"^(\s*preset_cost:i=)\d+$", r"\g<1>0", 1),
            (r"^(\s*price:r=)[0-9.]+$", r"\g<1>0.0", 1),
        ],
    ),
    (
        "gamedata/weapons/rocketguns/su_kh_29te.blk",
        "su47_kh29te.blk",
        [
            (r"^(\s*fireDelay:r=)[0-9.]+$", r"\g<1>0.60", 1),
            (r"^(\s*lockAngleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*angleMax:r=)[0-9.]+$", r"\g<1>180.0", 1),
            (r"^(\s*rateMax:r=)[0-9.]+$", r"\g<1>60.0", 1),
            (r"^(\s*preset_cost:i=)\d+$", r"\g<1>0", 1),
            (r"^(\s*price:r=)[0-9.]+$", r"\g<1>0.0", 1),
        ],
    ),
    (
        "gamedata/weapons/rocketguns/su_grom_1.blk",
        "su47_grom_1.blk",
        [
            (r"^(\s*fireDelay:r=)[0-9.]+$", r"\g<1>0.75", 1),
            (r"^(\s*preset_cost:i=)\d+$", r"\g<1>0", 1),
            (r"^(\s*price:r=)[0-9.]+$", r"\g<1>0.0", 1),
        ],
    ),
]


def build_custom_missile(raw_blk: str, out_name: str, rules: list[tuple[str, str, int]]) -> str:
    text = raw_blk
    for pat, repl, min_cnt in rules:
        text, cnt = re.subn(pat, repl, text, flags=re.M)
        assert cnt >= min_cnt, f"{out_name}: pattern {pat!r} matched {cnt} < {min_cnt}"
    return text


def main():
    STOCK_DIR.mkdir(parents=True, exist_ok=True)
    NATIVE_DIR.mkdir(parents=True, exist_ok=True)
    BinFile, _, VromfsFile = codecs(WOP)
    arc = VromfsFile(BinFile(io.BytesIO(VROM.read_bytes())))
    key_map = {n.as_posix().lower(): n for n in arc.name_list}

    radar_src = unpack_vrom_blk_text(arc, key_map, "gamedata/sensors/su_n_035e.blk")
    radar_360 = build_360_radar(radar_src)
    radar_out = NATIVE_DIR / "su47_n035_360.blk"
    radar_out.write_text(radar_360, encoding="utf-8", newline="\n")
    verify_blk_parse(radar_out)

    cm_src = unpack_vrom_blk_text(arc, key_map, "gamedata/weapons/rocketguns/countermeasure_large_split_launcher_jet.blk")
    cm_wide = build_wide_flares(cm_src)
    cm_out = NATIVE_DIR / "su47_flares.blk"
    cm_out.write_text(cm_wide, encoding="utf-8", newline="\n")
    verify_blk_parse(cm_out)

    built_missiles = []
    for stock_rel, out_name, rules in MISSILE_SPECS:
        msl_src = unpack_vrom_blk_text(arc, key_map, stock_rel)
        msl_mod = build_custom_missile(msl_src, out_name, rules)
        msl_out = NATIVE_DIR / out_name
        msl_out.write_text(msl_mod, encoding="utf-8", newline="\n")
        verify_blk_parse(msl_out)
        built_missiles.append(out_name)

    mk2v_txt = unpack_vrom_blk_text(arc, key_map, "gamedata/flightmodels/su_30mk2v_venezuela.blk")
    mk2v_out = STOCK_DIR / "su_30mk2v_venezuela_unit.txt"
    mk2v_out.write_text(mk2v_txt, encoding="utf-8", newline="\n")
    verify_blk_parse(mk2v_out)

    print(
        f"CUSTOM_SENSORS_AND_MISSILES_OK: {radar_out.name}, {cm_out.name}, "
        f"{len(built_missiles)} missiles {built_missiles}, {mk2v_out.name}"
    )


if __name__ == "__main__":
    main()
