"""Step 4: Build ground-truth mod_su47_s37_fm.blk & su47_s37.blk from 2.61.0.11 su_30sm2 baselines + shell_audit."""
import json
import re
from pathlib import Path

ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
WORK_DIR = ROOT / "work/su47-soviet"
STOCK_DIR = WORK_DIR / "stock"
NATIVE_DIR = WORK_DIR / "native"


def validate_blk_syntax(path: Path):
    text = path.read_text(encoding="utf-8")
    depth = 0
    stmt_re = re.compile(r'^[A-Za-z0-9_.\-]+:(t|i|r|b|p2|p3|p4|ip2|ip3|c|m)=.+$')
    block_open_re = re.compile(r'^[A-Za-z0-9_.\-]+\{$')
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
    print(f"BLK_PARSE_OK: {path.name} ({len(text)} chars, {len(text.splitlines())} lines, depth=0)")


def build_s37_fm() -> Path:
    """Derive authentic Soviet S-37 / D-30F6 + FSW flight model from stock 2.61.0.11 su_30sm2_fm.txt."""
    text = (STOCK_DIR / "su_30sm2_fm.txt").read_text(encoding="utf-8")

    # Apply calibrated S-37 physical & propulsion parameters cleanly over genuine 2.61 Flanker aerodynamics
    replacements = {
        # Forward-swept wing span (16.7 m) & wing area (~61.88 m2) + canard lift efficiency
        "Span:r=14.7": ("wingSpan", "Span:r=16.7", 1),
        "SweptAngle:r=40.0": ("sweptAngle", "SweptAngle:r=21.5", 1),
        "LeftIn:r=10.33": ("areaInL", "LeftIn:r=9.8", 1),
        "LeftMid:r=10.33": ("areaMidL", "LeftMid:r=10.3", 1),
        "LeftOut:r=12.33": ("areaOutL", "LeftOut:r=10.84", 1),
        "RightIn:r=10.33": ("areaInR", "RightIn:r=9.8", 1),
        "RightMid:r=10.33": ("areaMidR", "RightMid:r=10.3", 1),
        "RightOut:r=12.33": ("areaOutR", "RightOut:r=10.84", 1),
        "OswaldsEfficiencyNumber:r=0.53": ("oswald0", "OswaldsEfficiencyNumber:r=0.62", 1),
        "alphaCritHigh:r=32.0": ("aoaCrit", "alphaCritHigh:r=35.0", 1),
        # Dual Aviadvigatel D-30F6 engines (~9,500 kgf dry, ~14,700-15,500 kgf afterburner)
        "AfterburnerBoost:r=1.15": ("abBoost", "AfterburnerBoost:r=1.42", 1),
        "ThrustMax0:r=8800.0": ("thrustMax0", "ThrustMax0:r=9500.0", 1),
        # S-37 Berkut empty mass (16,375 kg) & internal fuel (9,400 kg)
        "EmptyMass:r=18800.0": ("emptyMass", "EmptyMass:r=16375.0", 1),
        "Takeoff:r=195750.0": ("takeoff", "Takeoff:r=256700.0", 1),
        # Gear geometry calibrated to physical su_47.grp / su_47_logic.grp sink travel & 16,375 kg mass
        "GearOffset:r=-0.0": ("gearOffset", "GearOffset:r=-1.6", 1),
        "UseCenterOfGravity:b=yes": ("useCG", "UseCenterOfGravity:b=no", 1),
        "SpringHeight:r=0.38": ("springLR", "SpringHeight:r=0.333", 2),
        "SpringCoeff:r=320000.0": ("springCoeffLR", "SpringCoeff:r=255000.0", 2),
        "SpringHeight:r=0.22": ("springC", "SpringHeight:r=0.182", 1),
        "SpringCoeff:r=305000.0": ("springCoeffC", "SpringCoeff:r=220000.0", 1),
        # Align thrust vector nozzle origins directly onto su_47_skeleton jet_flame / jet_flame1 (-4.72, -0.07, +-0.72)
        "Position:p3=-5.7, -0.55, 1.25": ("nozzlePosL", "Position:p3=-4.72, -0.07, 0.72", 1),
        "Position:p3=-5.7, -0.55, -1.25": ("nozzlePosR", "Position:p3=-4.72, -0.07, -0.72", 1),
    }

    counts = {tag: 0 for tag, _, _ in replacements.values()}
    lines = text.splitlines(keepends=True)
    for idx, line in enumerate(lines):
        s = line.strip()
        if s in replacements:
            tag, new_stmt, _ = replacements[s]
            indent = line[: len(line) - len(line.lstrip())]
            lines[idx] = f"{indent}{new_stmt}\n"
            counts[tag] += 1

    for src, (tag, _, expected) in replacements.items():
        if counts[tag] < expected:
            raise SystemExit(f"FM replacement '{src}' matched {counts[tag]} < expected {expected}")

    # Increase G limit ceiling slightly to 12.5G for forward-swept composite structure
    out_text = "".join(lines).replace("loadFactorLimit:p2=-5.0, 12.0", "loadFactorLimit:p2=-5.5, 12.5")

    NATIVE_DIR.mkdir(parents=True, exist_ok=True)
    out_fm = NATIVE_DIR / "mod_su47_s37_fm.blk"
    out_fm.write_text(out_text, encoding="utf-8", newline="\n")
    validate_blk_syntax(out_fm)
    return out_fm


def remove_second_ikpilot_block(text: str) -> str:
    """Convert 2-seat su_30sm2 unit BLK to 1-seat S-37 by dropping the 2nd ikPilot (suffix:t=\"2\") + attach pilot2."""
    pattern = re.compile(r"\nikPilot\{\s*\n\s*model:t=\"su_pilot_late_zsh_7ap_no_nvu_char\".*?\n\}\n", re.DOTALL)
    new_text, n = pattern.subn("\n", text, count=1)
    if n != 1:
        raise SystemExit(f"Expected 1 second-seat ikPilot block, matched {n}")
    new_text = new_text.replace('  pilot2:t="pilot_su_500"\n', "")
    return new_text


def patch_sidestick_ikpilot(text: str) -> str:
    """Fold pilot elbows cleanly backward along armrests on sidestick/throttle and tighten pedal knee splay."""
    repls = [
        ("flexionDir:p3=0.0, -1.0, 0.2", "flexionDir:p3=-0.85, -0.50, 0.12"),
        ("flexionDir:p3=0.0, -1.0, -0.5", "flexionDir:p3=-0.85, -0.50, -0.12"),
        ("flexionDir:p3=0.3, 1.0, 0.0", "flexionDir:p3=0.15, 1.0, 0.0"),
        ("flexionDir:p3=-0.3, 1.0, 0.0", "flexionDir:p3=-0.15, 1.0, 0.0"),
    ]
    for old_line, new_line in repls:
        cnt = text.count(old_line)
        if cnt != 1:
            raise SystemExit(f"Expected 1 match for ikPilot '{old_line}', got {cnt}")
        text = text.replace(old_line, new_line, 1)
    return text


def find_block_end(text: str, open_brace_idx: int) -> int:
    """Return index immediately after the closing brace matching text[open_brace_idx] == '{'."""
    depth = 0
    for i in range(open_brace_idx, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i + 1
    raise SystemExit(f"Unclosed block starting at offset {open_brace_idx}")


def extract_child_blocks(block_text: str, child_prefix: str) -> list[tuple[int, int, str]]:
    """Find all top-level child blocks starting with `child_prefix` inside `block_text`."""
    results = []
    pos = 0
    while True:
        idx = block_text.find(child_prefix, pos)
        if idx == -1:
            break
        open_idx = block_text.find("{", idx)
        end_idx = find_block_end(block_text, open_idx)
        results.append((idx, end_idx, block_text[idx:end_idx]))
        pos = end_idx
    return results


def curate_weapon_presets(text: str) -> str:
    """Retain 15 wpcost['su_30sm2']-verified presets (100% immune to unpurchased preset bug)."""
    keep_presets = {
        "su_30sm2_default",
        "su_30sm2_r73",
        "su_30sm2_r27er",
        "su_30sm2_r77",
        "su_30sm2_kh_29l",
        "su_30sm2_kh_29t",
        "su_30sm2_kh_38l",
        "su_30sm2_kh_38mt",
        "su_30sm2_grom_2",   # fires 3x 120km Grom-1
        "su_30sm2_kh_59m",   # fires 2x Grom-2
        "su_30sm2_kh_58",    # fires 2x 180-deg R-27ET
        "su_30sm2_kab_250lg",
        "su_30sm2_kab_500kr",
        "su_30sm2_kab_500lg",
        "su_30sm2_upab_500",
    }
    wp_pos = text.find("weapon_presets{")
    if wp_pos == -1:
        raise SystemExit("weapon_presets{ not found")
    wp_end = find_block_end(text, wp_pos + len("weapon_presets"))
    wp_block = text[wp_pos:wp_end]

    kept_blocks = []
    for _, _, blk in extract_child_blocks(wp_block, "  preset{"):
        m = re.search(r'name:t="([^"]+)"', blk)
        if m and m.group(1) in keep_presets:
            kept_blocks.append(blk)

    assert len(kept_blocks) == len(keep_presets), (
        f"Expected {len(keep_presets)} curated weapon_presets, got {len(kept_blocks)}"
    )
    new_wp = "weapon_presets{\n\n" + "\n\n".join(kept_blocks) + "\n}"
    return text[:wp_pos] + new_wp + text[wp_end:]


STOCK_TO_CUSTOM_MISSILE = {
    "gamedata/weapons/rocketGuns/su_r_77_1.blk": "gamedata/weapons/mod_su47_s37/su47_r77_1.blk",
    "gamedata/weapons/rocketGuns/su_r_77_1_default.blk": "gamedata/weapons/mod_su47_s37/su47_r77_1.blk",
    "gamedata/weapons/rocketGuns/su_rvv_ae.blk": "gamedata/weapons/mod_su47_s37/su47_r77_1.blk",
    "gamedata/weapons/rocketGuns/su_r_73.blk": "gamedata/weapons/mod_su47_s37/su47_r73.blk",
    "gamedata/weapons/rocketGuns/su_r_73_default.blk": "gamedata/weapons/mod_su47_s37/su47_r73.blk",
    "gamedata/weapons/rocketGuns/su_r_73e_default.blk": "gamedata/weapons/mod_su47_s37/su47_r73.blk",
    "gamedata/weapons/rocketGuns/su_r_27er.blk": "gamedata/weapons/mod_su47_s37/su47_r27er.blk",
    "gamedata/weapons/rocketGuns/su_r_27er1.blk": "gamedata/weapons/mod_su47_s37/su47_r27er.blk",
    "gamedata/weapons/rocketGuns/su_r_27et.blk": "gamedata/weapons/mod_su47_s37/su47_r27et.blk",
    "gamedata/weapons/rocketGuns/su_kh_38mt.blk": "gamedata/weapons/mod_su47_s37/su47_kh38mt.blk",
    "gamedata/weapons/rocketGuns/su_kh_38ml.blk": "gamedata/weapons/mod_su47_s37/su47_kh38ml.blk",
    "gamedata/weapons/rocketGuns/su_kh_29l.blk": "gamedata/weapons/mod_su47_s37/su47_kh29l.blk",
    "gamedata/weapons/rocketGuns/su_kh_29te.blk": "gamedata/weapons/mod_su47_s37/su47_kh29te.blk",
    "gamedata/weapons/rocketGuns/su_kh_29td.blk": "gamedata/weapons/mod_su47_s37/su47_kh29te.blk",
    "gamedata/weapons/rocketGuns/su_grom_1.blk": "gamedata/weapons/mod_su47_s37/su47_grom_1.blk",
}


def apply_drop_launch_and_custom_missiles(
    pblk: str,
    *,
    blk_override: str | None = None,
    trigger_override: str | None = None,
    icon_override: str | None = None,
    ej_vel: str = "0.0, -12.0, 0.0",
    bullets_10x: bool = False,
) -> str:
    """Apply custom 180-deg/drop-launch missile BLKs, pylonEjectionVel, and optional 10x ammo on Weapon{} blocks."""
    out = pblk
    if icon_override:
        out, n_ic = re.subn(r'^(\s*iconType:t=)"[^"]+"', rf'\1"{icon_override}"', out, count=1, flags=re.M)
        assert n_ic == 1, f"Missing iconType in preset:\n{pblk}"

    parts = []
    pos = 0
    token = "      Weapon{"
    while True:
        idx = out.find(token, pos)
        if idx == -1:
            parts.append(out[pos:])
            break
        open_idx = out.find("{", idx)
        end_idx = find_block_end(out, open_idx)
        wblk = out[idx:end_idx]

        if trigger_override:
            wblk, n_tr = re.subn(r'^(\s*trigger:t=)"[^"]+"', rf'\1"{trigger_override}"', wblk, count=1, flags=re.M)
            assert n_tr == 1, f"Missing trigger in Weapon block:\n{wblk}"

        if blk_override:
            wblk, n_bk = re.subn(r'^(\s*blk:t=)"[^"]+"', rf'\1"{blk_override}"', wblk, count=1, flags=re.M)
            assert n_bk == 1, f"Missing blk in Weapon block:\n{wblk}"
        else:
            m_b = re.search(r'^\s*blk:t="([^"]+)"', wblk, re.M)
            if m_b and m_b.group(1) in STOCK_TO_CUSTOM_MISSILE:
                wblk = wblk.replace(m_b.group(1), STOCK_TO_CUSTOM_MISSILE[m_b.group(1)], 1)

        is_missile = 'trigger:t="aam"' in wblk or 'trigger:t="atgm"' in wblk
        if is_missile:
            if "pylonEjectionVel:p3=" in wblk:
                wblk = re.sub(r'^(\s*pylonEjectionVel:p3=).*$', rf"\g<1>{ej_vel}", wblk, flags=re.M)
            else:
                assert wblk.endswith("\n      }"), f"Unexpected Weapon block ending:\n{wblk}"
                wblk = wblk[: -len("\n      }")] + f"\n        pylonEjectionVel:p3={ej_vel}\n      }}"
            if bullets_10x:
                wblk, n_bu = re.subn(r"(\bbullets:i=)1\b", r"\g<1>10", wblk, count=1)
                assert n_bu == 1, f"Expected bullets:i=1 in missile Weapon block:\n{wblk}"

        parts.append(out[pos:idx])
        parts.append(wblk)
        pos = end_idx

    return "".join(parts)


def assert_wpcost_parity(unit_text: str, stock_unit_id: str) -> None:
    """Verify every weapon_preset and every (slot, preset) exists verbatim in char/wpcost.blk for zero '购买' bugs."""
    wpcost_path = ROOT / "work/economy-source/char.vromfs.bin/config/wpcost.blk"
    wpcost = json.loads(wpcost_path.read_text(encoding="utf-8"))
    weapons = wpcost[stock_unit_id]["weapons"]
    top_valid = {k for k in weapons if k != "custom_presets"}
    slot_valid = {s["index"]: {k for k in s if k != "index"} for s in weapons["custom_presets"]["slot"]}

    wp_pos = unit_text.find("weapon_presets{")
    wp_end = find_block_end(unit_text, wp_pos + len("weapon_presets"))
    wp_names = [re.search(r'name:t="([^"]+)"', b).group(1) for _, _, b in extract_child_blocks(unit_text[wp_pos:wp_end], "  preset{")]
    bad_top = sorted(set(wp_names) - top_valid)
    assert not bad_top, f"{stock_unit_id}: unregistered weapon_presets in wpcost: {bad_top}"

    ws_pos = unit_text.find("WeaponSlots{")
    ws_end = find_block_end(unit_text, ws_pos + len("WeaponSlots"))
    for _, _, sblk in extract_child_blocks(unit_text[ws_pos:ws_end], "  WeaponSlot{"):
        idx = int(re.search(r"index:i=(\d+)", sblk).group(1))
        if idx == 0:
            continue
        pnames = {re.search(r'name:t="([^"]+)"', p).group(1) for _, _, p in extract_child_blocks(sblk, "    WeaponPreset{")}
        bad_slot = sorted(pnames - slot_valid.get(idx, set()))
        assert not bad_slot, f"{stock_unit_id} slot {idx}: unregistered presets in wpcost: {bad_slot}"
    print(f"WPCOST_PARITY_OK: {stock_unit_id} ({len(wp_names)} presets, 0 unregistered slots/presets)")


def remap_emitters_to_shell(text: str, shell_audit: dict) -> str:
    """Clean 6-slot internal stealth belly bay (1,4,6,7,9,12) + wpcost-clean Grom-1 + 180-deg drop-launch + chin TGP + 360 radar."""
    real_nodes = set(shell_audit["ext_bones"])
    required = {
        "flare1", "emtr_chute0", "jet_flame", "jet_flame1",
        "rocket1", "rocket2", "rocket3", "rocket4",
    }
    missing = required - real_nodes
    if missing:
        raise SystemExit(f"Missing expected su_47_skeleton bones: {missing}")

    # 1. Split 98 flares into wide-cone symmetric left/right tailcone dispensers (jet_flame / jet_flame1)
    old_cm = """      Weapon{
        trigger:t="countermeasures"
        blk:t="gamedata/weapons/rocketGuns/countermeasure_large_split_launcher_jet.blk"
        emitter:t="emtr_flare2"
        bullets:i=98
        bulletsCartridge:i=1
        external:b=yes
        separate:b=yes
      }"""
    new_cm = """      Weapon{
        trigger:t="countermeasures"
        blk:t="gamedata/weapons/mod_su47_s37/su47_flares.blk"
        emitter:t="jet_flame"
        bullets:i=49
        bulletsCartridge:i=1
        external:b=no
        separate:b=yes
      }

      Weapon{
        trigger:t="countermeasures"
        blk:t="gamedata/weapons/mod_su47_s37/su47_flares.blk"
        emitter:t="jet_flame1"
        bullets:i=49
        bulletsCartridge:i=1
        external:b=no
        separate:b=yes
      }"""
    assert text.count(old_cm) == 1, f"Expected 1 countermeasures block, got {text.count(old_cm)}"
    text = text.replace(old_cm, new_cm, 1)

    # 2. Keep native virtual optic1_*/optic3_* turret/gun nodes intact; remap fuel dumps onto jet_flame / jet_flame1
    text = text.replace('emitter:t="emtr_fuel_dump1"', 'emitter:t="jet_flame"')
    text = text.replace('emitter:t="emtr_fuel_dump2"', 'emitter:t="jet_flame1"')

    # 3. Position built-in TV / thermal TGP optics on unobstructed lower chin (forward of nose gear)
    gof_pos = text.find("\ngunnerOpticFps{")
    if gof_pos == -1:
        raise SystemExit("gunnerOpticFps{ not found")
    gof_end = find_block_end(text, gof_pos + len("\ngunnerOpticFps"))
    gof_block = text[gof_pos:gof_end]
    gof_new, n_opt = re.subn(r'^(\s*pos:p3=).*$', r"\g<1>8.8, -0.95, 0.0", gof_block, flags=re.M)
    assert n_opt >= 5, f"Expected >=5 gunnerOpticFps pos:p3 lines, got {n_opt}"
    text = text[:gof_pos] + gof_new + text[gof_end:]

    # 4. Wire derived 360-deg lock/track N035/N012 radar + built-in ir_tracker_tgp thermal sensor
    old_radar = 'blk:t="gamedata/sensors/su_n_035e.blk"'
    new_radar = 'blk:t="gamedata/weapons/mod_su47_s37/su47_n035_360.blk"'
    assert text.count(old_radar) == 1, f"Expected 1 {old_radar}, got {text.count(old_radar)}"
    text = text.replace(old_radar, new_radar, 1)

    old_laser = """  sensor{
    blk:t="gamedata/sensors/LaserDesignatorSensor.blk"
    node:t="optic3_gun"
  }"""
    new_laser_tgp = """  sensor{
    blk:t="gamedata/sensors/LaserDesignatorSensor.blk"
    node:t="optic3_gun"
  }

  sensor{
    blk:t="gamedata/sensors/ir_tracker_tgp.blk"
  }"""
    assert text.count(old_laser) == 1, f"Expected 1 LaserDesignatorSensor block, got {text.count(old_laser)}"
    text = text.replace(old_laser, new_laser_tgp, 1)

    # 5. Zero-overlap 8-slot WeaponSlots (0 + 1,3,4,6,7,9,10,12)
    ws_pos = text.find("WeaponSlots{")
    if ws_pos == -1:
        raise SystemExit("WeaponSlots{ not found")
    ws_end = find_block_end(text, ws_pos + len("WeaponSlots"))
    ws_block = text[ws_pos:ws_end]

    slots = extract_child_blocks(ws_block, "  WeaponSlot{")
    assert len(slots) == 13, f"Expected 13 WeaponSlot blocks, got {len(slots)}"
    ws_prefix = ws_block[: slots[0][0]]

    slot_by_idx: dict[int, str] = {}
    for _, _, sblk in slots:
        m = re.search(r"index:i=(\d+)", sblk)
        if not m:
            raise SystemExit("WeaponSlot missing index:i=")
        slot_by_idx[int(m.group(1))] = sblk

    # Repurpose wpcost-clean slots for Grom-1 (grom2_slot4/7/9), Grom-2 (kh_59m_slot4/9), R-27ET (kh_58_slot4/9)
    slot_allowlist = {
        1: {"r73_slot1_default"},
        4: {
            "r77_slot4_default", "r27er_slot4", "kh_58_slot4",
            "kh_29l_slot4", "kh_29te_slot4", "kh_38_slot4", "kh_38mt_slot4",
            "grom2_slot4", "kh_59m_slot4", "kab_500kr_slot4", "kab_500lg_slot4",
        },
        6: {"r77_fuse_x2_slot6", "r77_slot6", "kab_250lg_slot6", "upab_500b_slot6"},
        7: {
            "r77_fuse_x2_slot7", "r77_fuse_slot6", "grom2_slot7", "kab_250lg_slot7", "upab_500b_slot7",
        },
        9: {
            "r77_slot9_default", "r27er_slot9", "kh_58_slot9",
            "kh_29l_slot9", "kh_29te_slot9", "kh_38_slot9", "kh_38mt_slot9",
            "grom2_slot9", "kh_59m_slot9", "kab_500kr_slot9", "kab_500lg_slot9",
        },
        12: {"r73_slot12_default"},
    }
    bone_map = {
        1: "rocket2",
        4: "rocket3",
        6: "rocket2",
        7: "rocket1",
        9: "rocket4",
        12: "rocket1",
    }

    def split_twin_emitters(pblk: str, targets: list[str]) -> str:
        it = iter(targets)
        out = re.sub(r'emitter:t="([^"]+)"', lambda _m: f'emitter:t="{next(it)}"', pblk)
        assert next(it, None) is None, f"Twin preset had fewer emitters than {targets}"
        return out

    curated_slots = [slot_by_idx[0]]
    for sidx in (1, 4, 6, 7, 9, 12):
        sblk = slot_by_idx[sidx]
        pblocks = extract_child_blocks(sblk, "    WeaponPreset{")
        slot_head = sblk[: pblocks[0][0]]
        kept_presets = []

        for _, _, pblk in pblocks:
            m = re.search(r'name:t="([^"]+)"', pblk)
            pname = m.group(1) if m else ""
            if pname not in slot_allowlist[sidx]:
                continue

            if pname == "r77_fuse_x2_slot6":
                pblk = split_twin_emitters(pblk, ["rocket2", "rocket4"])
            elif pname == "r77_fuse_x2_slot7":
                pblk = split_twin_emitters(pblk, ["rocket1", "rocket3"])
            else:
                pblk = re.sub(r'emitter:t="([^"]+)"', f'emitter:t="{bone_map[sidx]}"', pblk)
            pblk = pblk.replace("external:b=yes", "external:b=no")

            if pname in ("grom2_slot4", "grom2_slot7", "grom2_slot9"):
                pblk = apply_drop_launch_and_custom_missiles(
                    pblk,
                    blk_override="gamedata/weapons/mod_su47_s37/su47_grom_1.blk",
                    trigger_override="atgm",
                    icon_override="missile_air_to_uni_middle",
                    ej_vel="0.0, -10.0, 0.0",
                )
            elif pname in ("kh_59m_slot4", "kh_59m_slot9"):
                pblk = apply_drop_launch_and_custom_missiles(
                    pblk,
                    blk_override="gamedata/weapons/bombguns/su_grom_2.blk",
                    trigger_override="guided bombs",
                    icon_override="glide_bombs_middle",
                    ej_vel="0.0, -5.0, 0.0",
                )
            elif pname in ("kh_58_slot4", "kh_58_slot9"):
                pblk = apply_drop_launch_and_custom_missiles(
                    pblk,
                    blk_override="gamedata/weapons/mod_su47_s37/su47_r27et.blk",
                    trigger_override="aam",
                    icon_override="missile_air_to_air_ir_large_special",
                    ej_vel="0.0, -12.0, 0.0",
                )
            elif pname.startswith(("kh_29", "kh_38")):
                pblk = apply_drop_launch_and_custom_missiles(pblk, ej_vel="0.0, -10.0, 0.0")
            else:
                pblk = apply_drop_launch_and_custom_missiles(pblk, ej_vel="0.0, -12.0, 0.0")

            kept_presets.append(pblk)

        kept_names = {re.search(r'name:t="([^"]+)"', p).group(1) for p in kept_presets}
        assert kept_names == slot_allowlist[sidx], (
            f"Slot {sidx} preset mismatch! got={kept_names}, expected={slot_allowlist[sidx]}"
        )
        curated_slots.append(slot_head + "\n\n".join(kept_presets) + "\n  }")

    ws_new = ws_prefix + "\n\n".join(curated_slots) + "\n}"
    # Unlock all test ordnance immediately by stripping reqModification inside WeaponSlots{}
    ws_new = re.sub(r'^\s*reqModification:t="[^"]*"\n', "", ws_new, flags=re.M)
    ws_ordnance = re.sub(r'^\s*reqModification:t="[^"]*"\n', "", "\n".join(curated_slots[1:]), flags=re.M)
    assert "reqModification:" not in ws_new, "reqModification still present in WeaponSlots{}"
    assert ws_ordnance.count("external:b=yes") == 0, "Ordnance slots must stay 100% internal (external:b=no)"
    assert 'name:t="r27er_slot6"' not in ws_new and 'name:t="r27er_slot7"' not in ws_new, (
        "R-27ER leaked into short front Slots 6/7"
    )
    for bad in (
        "hatch", "emtr_break_wing", "rocket1_real", "rocket2_real", "rocket3_real", "rocket4_real",
        "fab_1500", "kab_1500", "upab_1500", "s_8ko", "s13", "s_25", "su_r_77_1", "su_r_73_default", "su_r_27er.blk",
    ):
        assert bad not in ws_ordnance, f"Forbidden token '{bad}' remained in clean 6-slot belly bay"
    assert ws_new.count("su47_grom_1.blk") == 3, f"Expected 3 su47_grom_1.blk mounts, got {ws_new.count('su47_grom_1.blk')}"

    new_text = text[:ws_pos] + ws_new + text[ws_end:]

    # Full-file skeleton & sensor & wpcost parity audit
    allowed_virtual = {"gun_default", "optic1_turret", "optic1_gun", "optic3_turret", "optic3_gun"}
    all_refs = set(re.findall(r'(?:emitter|head|gun):t="([^"]+)"', new_text))
    missing_refs = sorted(r for r in all_refs if r not in real_nodes and r not in allowed_virtual)
    if missing_refs:
        raise SystemExit(f"AUDIT FAILED: missing su_47_skeleton bones in su47_s37.blk: {missing_refs}")
    assert "emtr_flare2" not in new_text, "emtr_flare2 must not remain"
    assert "hatch14" not in gof_new and "hatch17" not in gof_new, "Bay hatches must not be bound to optics"
    for req_tok in ("su47_n035_360.blk", "su47_flares.blk", "ir_tracker_tgp.blk", "su47_grom_1.blk", "su47_r77_1.blk"):
        assert req_tok in new_text, f"Missing wired token: {req_tok}"
    assert_wpcost_parity(new_text, "su_30sm2")

    kept_idx = [int(x) for x in re.findall(r"  WeaponSlot\{\n    index:i=(\d+)", ws_new)]
    print(f"AUDIT_V108_OK: slots={kept_idx}, presets_in_slots={sum(len(v) for v in slot_allowlist.values())}, grom1=3, 0 missing bones")
    return new_text


def replace_top_block(text: str, block_header: str, new_block: str) -> str:
    pos = text.find(block_header)
    if pos == -1:
        raise SystemExit(f"Block header not found: {block_header}")
    end = find_block_end(text, pos + len(block_header) - 1)
    return text[:pos] + new_block + text[end:]


def patch_s37_vapors(text: str) -> str:
    """Calibrate lerxVapors and forward-swept wingVapors strictly to real su_47_skeleton coordinates."""
    s37_lerx = """lerxVapors{

  lerxVapor{
    entryPoint:p3=7.6, 0.18, 0.95
    exitPoint:p3=-3.6, 0.35, 2.55
    entryTangent:p3=5.1, 0.22, 1.85
    exitTangent:p3=0.0, 0.45, 2.40
    exitTangentHeight:p2=0.4, 0.0
    exitTangentWidth:p2=-0.2, 0.2
    exitPointHeight:p2=0.0, 2.0
    exitPointWidth:p2=-1.0, 1.0
    maxRadius:p2=0.05, 0.85
    minRadius:p2=0.05, 0.45
    noiseParms:p2=0.2, 1.0
    smoothIntensityParams:p3=0.37, 1.5, 0.237
    density:r=1.0
    intensityMult:r=3.5
    criticalAOA:p4=7.0, 25.0, 30.0, 40.0
    absoluteCriticalAOS:p2=0.0, 20.0
    absoluteCriticalAOA:p2=5.0, 40.0
  }

  lerxVapor{
    entryPoint:p3=7.6, 0.18, -0.95
    exitPoint:p3=-3.6, 0.35, -2.55
    entryTangent:p3=5.1, 0.22, -1.85
    exitTangent:p3=0.0, 0.45, -2.40
    exitTangentHeight:p2=0.4, 0.0
    exitTangentWidth:p2=-0.2, 0.2
    exitPointHeight:p2=0.0, 2.0
    exitPointWidth:p2=-1.0, 1.0
    maxRadius:p2=0.05, 0.85
    minRadius:p2=0.05, 0.45
    noiseParms:p2=0.2, 1.0
    smoothIntensityParams:p3=0.37, 1.5, 0.237
    density:r=1.0
    intensityMult:r=3.5
    criticalAOA:p4=7.0, 25.0, 30.0, 40.0
    absoluteCriticalAOS:p2=0.0, 20.0
    absoluteCriticalAOA:p2=5.0, 40.0
  }

  lerxVapor{
    entryPoint:p3=3.85, 0.06, 3.35
    exitPoint:p3=-3.6, 0.48, 3.10
    entryTangent:p3=1.8, 0.18, 3.35
    exitTangent:p3=-0.8, 0.38, 3.20
    exitTangentHeight:p2=1.2, 0.0
    exitTangentWidth:p2=-0.6, 0.6
    exitPointHeight:p2=0.0, 2.5
    exitPointWidth:p2=-1.4, 1.4
    radius:p2=0.05, 0.65
    noiseParms:p2=0.4, 0.5
    smoothIntensityParams:p3=1.0, 1.5, 0.402
    density:r=1.0
    intensityMult:r=3.2
    criticalAOA:p4=7.0, 25.0, 40.0, 50.0
    absoluteCriticalAOS:p2=0.0, 20.0
    absoluteCriticalAOA:p2=7.0, 40.0
  }

  lerxVapor{
    entryPoint:p3=3.85, 0.06, -3.35
    exitPoint:p3=-3.6, 0.48, -3.10
    entryTangent:p3=1.8, 0.18, -3.35
    exitTangent:p3=-0.8, 0.38, -3.20
    exitTangentHeight:p2=1.2, 0.0
    exitTangentWidth:p2=0.6, -0.6
    exitPointHeight:p2=0.0, 2.5
    exitPointWidth:p2=1.4, -1.4
    radius:p2=0.05, 0.65
    noiseParms:p2=0.4, 0.5
    smoothIntensityParams:p3=1.0, 1.5, 0.402
    density:r=1.0
    intensityMult:r=3.2
    criticalAOA:p4=7.0, 25.0, 40.0, 50.0
    absoluteCriticalAOS:p2=0.0, 20.0
    absoluteCriticalAOA:p2=7.0, 40.0
  }
}"""
    text = replace_top_block(text, "lerxVapors{", s37_lerx)

    # Forward-swept 24-vertex vapor prism matching slat_l/r (1.66,+-4.62), aileron (1.23,+-6.94), tip (3.26,+-8.34)
    s37_wing_vertices = """    Vertex{
      vertex:p3=-2.2, 0.08, -2.0
      vertex:p3=1.25, 0.02, -8.2
      vertex:p3=3.25, 0.02, -8.2
      vertex:p3=2.1, 0.06, -4.6
      vertex:p3=2.8, 0.10, -2.0
      vertex:p3=-3.2, 0.12, -1.6
      vertex:p3=-1.2, 1.45, -2.2
      vertex:p3=1.5, 1.15, -6.6
      vertex:p3=2.7, 0.95, -6.6
      vertex:p3=1.9, 1.15, -4.2
      vertex:p3=2.4, 1.20, -2.0
      vertex:p3=-2.0, 1.40, -1.6
      vertex:p3=-2.2, 0.08, 2.0
      vertex:p3=1.25, 0.02, 8.2
      vertex:p3=3.25, 0.02, 8.2
      vertex:p3=2.1, 0.06, 4.6
      vertex:p3=2.8, 0.10, 2.0
      vertex:p3=-3.2, 0.12, 1.6
      vertex:p3=-1.2, 1.45, 2.2
      vertex:p3=1.5, 1.15, 6.6
      vertex:p3=2.7, 0.95, 6.6
      vertex:p3=1.9, 1.15, 4.2
      vertex:p3=2.4, 1.20, 2.0
      vertex:p3=-2.0, 1.40, 1.6
    }"""

    wv_pos = text.find("wingVapors{")
    if wv_pos == -1:
        raise SystemExit("wingVapors{ not found")
    wv_tail = text[wv_pos:]
    # Replace both Vertex{ ... } blocks inside wingVapors cleanly
    v_pat = re.compile(r"    Vertex\{\n(?:      vertex:p3=[^\n]+\n)+    \}")
    matches = list(v_pat.finditer(wv_tail))
    if len(matches) != 2:
        raise SystemExit(f"Expected 2 Vertex blocks inside wingVapors, got {len(matches)}")
    wv_tail_new = v_pat.sub(s37_wing_vertices, wv_tail)
    return text[:wv_pos] + wv_tail_new


def build_s37_unit() -> Path:
    shell_audit = json.loads((WORK_DIR / "shell_audit.json").read_text(encoding="utf-8"))
    text = (STOCK_DIR / "su_30sm2_unit.txt").read_text(encoding="utf-8")

    # 1. Model, semi-stealth RCS, built-in TGP, FM, Gear sink matching S-37 shell struts + pure Russian ILS-31 HUD
    text = text.replace(
        'model:t="su_30sm2"',
        'model:t="su_47"\nhasTargetingPod:b=yes\nradarCrossSectionAspectMultFront:r=0.18\nradarCrossSectionAspectMultSide:r=0.35\nradarCrossSectionAspectMultRear:r=0.50',
        1,
    )
    text = text.replace('fmFile:t="fm/su_30sm2.blk"', 'fmFile:t="fm/mod_su47_s37_fm.blk"', 1)
    text = text.replace("gearSinkRangeLR:r=0.386", "gearSinkRangeLR:r=0.333", 1)
    text = text.replace("gearSinkRangeC:r=0.314", "gearSinkRangeC:r=0.182", 1)
    assert text.count("ilsCth3022Su30:b=yes") == 1, "Expected 1 ilsCth3022Su30:b=yes"
    text = text.replace("ilsCth3022Su30:b=yes", "ils31:b=yes", 1)
    assert text.count("ilsSize:p2=0.29, 0.29") == 1, "Expected 1 ilsSize:p2=0.29, 0.29"
    text = text.replace("ilsSize:p2=0.29, 0.29", "ilsSize:p2=0.24, 0.24", 1)

    # 2. Single-seat ikPilot + sidestick arm posture
    text = remove_second_ikpilot_block(text)
    text = patch_sidestick_ikpilot(text)

    # 3. Align cockpit camera / HUD / lights / real mirrors to su_47_cockpit_skeleton
    # Bip01 Pelvis01=(9.867, 0.111, 0), Bip01 Head01=(9.746, 0.810, -0.001), mirror_c=(10.362, 0.970, 0)
    cockpit_replacements = {
        "headPos:p3=7.88, 1.097, 0.0": "headPos:p3=9.77, 0.745, 0.0",
        "headPosOnShooting:p3=7.98, 1.097, 0.0": "headPosOnShooting:p3=9.85, 0.745, 0.0",
        "mirrorPos:p3=8.321, 1.08, 0.0": "mirrorPos:p3=10.36, 0.97, 0.0",
        'mirrorNode:t="blister4"': 'mirrorNode:t="mirror_c"',
        'mirrorNode:t="blister5"': 'mirrorNode:t="mirror_l"',
        'mirrorNode:t="blister6"': 'mirrorNode:t="mirror_r"',
        "lightPos:p3=8.31, 0.681, 0.0": "lightPos:p3=10.4, 0.55, 0.0",
        "lightPos1:p3=8.252, 0.507, 0.395": "lightPos1:p3=10.1, 0.45, 0.395",
        "lightPos2:p3=8.252, 0.507, -0.395": "lightPos2:p3=10.1, 0.45, -0.395",
        "pos:p3=8.88, 1.08, 0.0": "pos:p3=10.77, 0.745, 0.0",
        "rad:r=0.15": "rad:r=0.14",
        "pos:p3=8.431, 0.55, -0.01": "pos:p3=10.32, 0.42, 0.0",
    }
    for old_k, new_v in cockpit_replacements.items():
        if old_k not in text:
            raise SystemExit(f"Expected cockpit line not found: {old_k}")
        text = text.replace(old_k, new_v, 1)

    # Bailout: real node 'blister' instead of nonexistent 'blister1'/'seat_01'/'seat_02'
    old_bailout = """bailout{
  buttonHoldTime:r=1.0
  wreckSpeed:r=10.0
  wreckDir:p3=-1.0, 1.0, 0.0
  seatEjectDelay:r=0.5
  seatVel:p3=-10.0, 20.0, 0.0
  minHeight:r=0.0
  minSpeed:r=0.0
  hasSafeExit:b=yes
  wreck:t="blister1"
  seat:t="seat_01"
  seat:t="seat_02"
  fxEmitter:t="blister1"
  fxType:t="catapult_expl_ejection"
}"""
    new_bailout = """bailout{
  buttonHoldTime:r=1.0
  wreckSpeed:r=10.0
  wreckDir:p3=-1.0, 1.0, 0.0
  seatEjectDelay:r=0.5
  seatVel:p3=-10.0, 20.0, 0.0
  minHeight:r=0.0
  minSpeed:r=0.0
  hasSafeExit:b=yes
  wreck:t="blister"
  fxEmitter:t="blister"
  fxType:t="catapult_expl_ejection"
}"""
    if old_bailout not in text:
        raise SystemExit("Expected bailout block not found in su_30sm2_unit.txt")
    text = text.replace(old_bailout, new_bailout, 1)

    # 4. Fix user_skin to match actual su_47 shell texture slots
    old_skin = """user_skin{
  name:t="su_30sm2"

  replace_tex{
    from:t="su_30sm2_c*"
  }

  replace_tex{
    from:t="su_30sm2_n*"
  }
}"""
    new_skin = """user_skin{
  name:t="su_47"

  replace_tex{
    from:t="su_47_gault_a*"
  }

  replace_tex{
    from:t="su_47_n*"
  }
}"""
    if old_skin not in text:
        raise SystemExit("Expected user_skin block not found in su_30sm2_unit.txt")
    text = text.replace(old_skin, new_skin, 1)

    # 5. Curate weapon_presets + Plan B 6-slot belly bay + symmetric flares + unobstructed chin optics
    text = curate_weapon_presets(text)
    text = remap_emitters_to_shell(text, shell_audit)

    # 6. Calibrate lerxVapors & forward-swept wingVapors to su_47.grp geometry
    text = patch_s37_vapors(text)

    out_unit = NATIVE_DIR / "su47_s37.blk"
    out_unit.write_text(text, encoding="utf-8", newline="\n")
    validate_blk_syntax(out_unit)
    return out_unit


def build_s37_ace_fm(std_fm_path: Path) -> Path:
    """Derive Ace Combat 10x Gold Edition FM with high payload ceiling, reinforced springs & uprated thrust."""
    text = std_fm_path.read_text(encoding="utf-8")
    repls = [
        ("Takeoff:r=256700.0", "Takeoff:r=450000.0", 1),
        ("SpringCoeff:r=255000.0", "SpringCoeff:r=360000.0", 2),
        ("SpringCoeff:r=220000.0", "SpringCoeff:r=310000.0", 1),
        ("ThrustMax0:r=9500.0", "ThrustMax0:r=13500.0", 1),
        ("AfterburnerBoost:r=1.42", "AfterburnerBoost:r=1.50", 1),
        ("loadFactorLimit:p2=-5.5, 12.5", "loadFactorLimit:p2=-6.0, 14.0", 1),
    ]
    for old_s, new_s, expected in repls:
        cnt = text.count(old_s)
        assert cnt == expected, f"Ace FM expected {expected}x '{old_s}', got {cnt}"
        text = text.replace(old_s, new_s)

    out_fm = NATIVE_DIR / "mod_su47_s37_ace_fm.blk"
    out_fm.write_text(text, encoding="utf-8", newline="\n")
    validate_blk_syntax(out_fm)
    return out_fm


def build_s37_ace_unit(std_unit_path: Path) -> Path:
    """Derive Gold Premium Ace Combat 10x Edition unit BLK (base su_30mk2v_venezuela, wpcost-clean, 10x missiles)."""
    text = std_unit_path.read_text(encoding="utf-8")
    old_fm = 'fmFile:t="fm/mod_su47_s37_fm.blk"'
    new_fm = 'fmFile:t="fm/mod_su47_s37_ace_fm.blk"'
    assert text.count(old_fm) == 1, f"Expected 1 {old_fm}"
    text = text.replace(old_fm, new_fm, 1)

    mk2v_txt = (STOCK_DIR / "su_30mk2v_venezuela_unit.txt").read_text(encoding="utf-8")

    # 1. Replace weapon_presets{} with 9 wpcost['su_30mk2v_venezuela']-verified presets
    keep_mk2v_presets = {
        "su_30mk2v_venezuela_default",
        "su_30mk2v_venezuela_r73",
        "su_30mk2v_venezuela_r77",
        "su_30mk2v_venezuela_r27er",
        "su_30mk2v_venezuela_kh_59m",   # fires 10x Grom-1 on Slots 4+9!
        "su_30mk2v_venezuela_kh_31a",   # fires 10x Kh-38MT on Slots 4,5,8,9!
        "su_30mk2v_venezuela_kh_29l",
        "su_30mk2v_venezuela_kh_29t",
        "su_30mk2v_venezuela_kab_500kr",
    }
    mk2v_wp_pos = mk2v_txt.find("weapon_presets{")
    mk2v_wp_end = find_block_end(mk2v_txt, mk2v_wp_pos + len("weapon_presets"))
    kept_wp = [
        b
        for _, _, b in extract_child_blocks(mk2v_txt[mk2v_wp_pos:mk2v_wp_end], "  preset{")
        if re.search(r'name:t="([^"]+)"', b).group(1) in keep_mk2v_presets
    ]
    assert len(kept_wp) == len(keep_mk2v_presets), f"Expected {len(keep_mk2v_presets)} mk2v presets, got {len(kept_wp)}"
    text = replace_top_block(text, "weapon_presets{", "weapon_presets{\n\n" + "\n\n".join(kept_wp) + "\n}")

    # 2. Extract calibrated Slot 0 (30mm flare1 + 49+49 flares) from std_unit, and Slots 1,4,5,6,7,8,9,12 from su_30mk2v_venezuela
    std_ws_pos = text.find("WeaponSlots{")
    std_ws_end = find_block_end(text, std_ws_pos + len("WeaponSlots"))
    std_slots = extract_child_blocks(text[std_ws_pos:std_ws_end], "  WeaponSlot{")
    std_slot0 = std_slots[0][2]

    mk2v_ws_pos = mk2v_txt.find("WeaponSlots{")
    mk2v_ws_end = find_block_end(mk2v_txt, mk2v_ws_pos + len("WeaponSlots"))
    mk2v_ws = mk2v_txt[mk2v_ws_pos:mk2v_ws_end]
    mk2v_slots = extract_child_blocks(mk2v_ws, "  WeaponSlot{")
    assert len(mk2v_slots) == 13, f"Expected 13 mk2v WeaponSlots, got {len(mk2v_slots)}"
    ws_prefix = mk2v_ws[: mk2v_slots[0][0]]
    for old_m, new_m in (
        ("maxloadMass:r=8040.0", "maxloadMass:r=200000.0"),
        ("maxloadMassLeftConsoles:r=3100.0", "maxloadMassLeftConsoles:r=100000.0"),
        ("maxloadMassRightConsoles:r=3100.0", "maxloadMassRightConsoles:r=100000.0"),
        ("maxDisbalance:r=1500.0", "maxDisbalance:r=50000.0"),
    ):
        assert ws_prefix.count(old_m) == 1, f"Expected 1 {old_m} in mk2v ws_prefix"
        ws_prefix = ws_prefix.replace(old_m, new_m, 1)

    mk2v_slot_by_idx = {int(re.search(r"index:i=(\d+)", s).group(1)): s for _, _, s in mk2v_slots}

    mk2v_allowlist = {
        1: {"r73_slot1_default"},
        4: {"kh_59m_slot4", "kh_29l_slot4", "kh_29te_slot4", "kh_31a_slot4", "kab_500kr_slot4"},
        5: {"r77_slot5", "r27er_slot5", "kh_29l_slot5", "kh_29te_slot5", "kh_31a_slot5", "kh_31p_l_111_slot5"},
        6: {"r77_slot6"},
        7: {"r77_slot7"},
        8: {"r77_slot8", "r27er_slot8", "kh_29l_slot8", "kh_29te_slot8", "kh_31a_slot8", "kh_31p_l_111_slot8"},
        9: {"kh_59m_slot9", "kh_29l_slot9", "kh_29te_slot9", "kh_31a_slot9", "kab_500kr_slot9"},
        12: {"r73_slot12_default"},
    }
    mk2v_bones = {1: "rocket2", 4: "rocket3", 5: "rocket3", 6: "rocket2", 7: "rocket1", 8: "rocket4", 9: "rocket4", 12: "rocket1"}

    curated = [std_slot0]
    for sidx in (1, 4, 5, 6, 7, 8, 9, 12):
        sblk = mk2v_slot_by_idx[sidx]
        pblocks = extract_child_blocks(sblk, "    WeaponPreset{")
        slot_head = sblk[: pblocks[0][0]]
        kept = []
        for _, _, pblk in pblocks:
            pname = re.search(r'name:t="([^"]+)"', pblk).group(1)
            if pname not in mk2v_allowlist[sidx]:
                continue
            pblk = re.sub(r'emitter:t="([^"]+)"', f'emitter:t="{mk2v_bones[sidx]}"', pblk)
            pblk = pblk.replace("external:b=yes", "external:b=no")

            if pname in ("kh_59m_slot4", "kh_59m_slot9"):
                pblk = apply_drop_launch_and_custom_missiles(
                    pblk,
                    blk_override="gamedata/weapons/mod_su47_s37/su47_grom_1.blk",
                    trigger_override="atgm",
                    icon_override="missile_air_to_uni_middle",
                    ej_vel="0.0, -10.0, 0.0",
                    bullets_10x=True,
                )
            elif pname in ("kh_31a_slot4", "kh_31a_slot5", "kh_31a_slot8", "kh_31a_slot9"):
                pblk = apply_drop_launch_and_custom_missiles(
                    pblk,
                    blk_override="gamedata/weapons/mod_su47_s37/su47_kh38mt.blk",
                    trigger_override="atgm",
                    icon_override="missile_air_to_uni_large",
                    ej_vel="0.0, -10.0, 0.0",
                    bullets_10x=True,
                )
            elif pname in ("kh_31p_l_111_slot5", "kh_31p_l_111_slot8"):
                pblk = apply_drop_launch_and_custom_missiles(
                    pblk,
                    blk_override="gamedata/weapons/mod_su47_s37/su47_r27et.blk",
                    trigger_override="aam",
                    icon_override="missile_air_to_air_ir_large_special",
                    ej_vel="0.0, -12.0, 0.0",
                    bullets_10x=True,
                )
            elif pname.startswith(("kh_29",)):
                pblk = apply_drop_launch_and_custom_missiles(pblk, ej_vel="0.0, -10.0, 0.0", bullets_10x=True)
            else:
                pblk = apply_drop_launch_and_custom_missiles(pblk, ej_vel="0.0, -12.0, 0.0", bullets_10x=True)
            kept.append(pblk)

        kept_names = {re.search(r'name:t="([^"]+)"', p).group(1) for p in kept}
        assert kept_names == mk2v_allowlist[sidx], f"Ace slot {sidx} mismatch: {kept_names} vs {mk2v_allowlist[sidx]}"
        curated.append(slot_head + "\n\n".join(kept) + "\n  }")

    ws_new = ws_prefix + "\n\n".join(curated) + "\n}"
    ws_new = re.sub(r'^\s*reqModification:t="[^"]*"\n', "", ws_new, flags=re.M)
    ws_ordnance = "\n".join(curated[1:])
    assert ws_ordnance.count("external:b=yes") == 0, "Ace edition must keep 100% internal bay"
    assert "reqModification:" not in ws_new
    boosted_count = ws_ordnance.count("bullets:i=10")
    assert boosted_count == 24, f"Expected 24 10x missile weapons, got {boosted_count}"

    text = text[:std_ws_pos] + ws_new + text[std_ws_end:]

    shell_audit = json.loads((WORK_DIR / "shell_audit.json").read_text(encoding="utf-8"))
    real_nodes = set(shell_audit["ext_bones"])
    allowed_virtual = {"gun_default", "optic1_turret", "optic1_gun", "optic3_turret", "optic3_gun"}
    all_refs = set(re.findall(r'(?:emitter|head|gun):t="([^"]+)"', text))
    missing_refs = sorted(r for r in all_refs if r not in real_nodes and r not in allowed_virtual)
    assert not missing_refs, f"Ace missing bones: {missing_refs}"

    assert_wpcost_parity(text, "su_30mk2v_venezuela")

    out_ace = NATIVE_DIR / "su47_s37_ace.blk"
    out_ace.write_text(text, encoding="utf-8", newline="\n")
    validate_blk_syntax(out_ace)
    print(f"AUDIT_ACE_GOLD_V108_OK: base=su_30mk2v_venezuela, boosted_10x={boosted_count}, grom1=2x10, 0 missing bones")
    return out_ace


def main():
    fm = build_s37_fm()
    ace_fm = build_s37_ace_fm(fm)
    unit = build_s37_unit()
    ace_unit = build_s37_ace_unit(unit)
    print(
        "Built Soviet S-37 & Gold Ace 10x data:\n"
        f"  FM:       {fm}\n"
        f"  Ace FM:   {ace_fm}\n"
        f"  Unit:     {unit}\n"
        f"  Ace Unit: {ace_unit}"
    )


if __name__ == "__main__":
    main()
