"""Comprehensive isolated-sandbox verification suite for WOP Unified Mod Workshop."""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
import zipfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
MOD_MANAGER_ROOT = TESTS_DIR.parent
ENGINE_DIR = MOD_MANAGER_ROOT / "engine"
REPO_ROOT = MOD_MANAGER_ROOT.parent
REAL_095P = Path(r"D:\WarThunderOffline\WarThunderOffline_095+")
REAL_095 = Path(r"D:\WarThunderOffline\WarThunderOffline")
RELEASE_LATEST = Path(r"D:\WarThunderOffline\release\latest")

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import common
import community_archives
import compat_patch
import diagnostics
import manager
import overlay_char
import scriptmod_core as sm
from common import sha256_file


def _copy_if_exists(src: Path, dst: Path) -> None:
    if not src.exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        shutil.copy2(src, dst)


def _create_isolated_095p_sandbox(tmp_root: Path) -> Path:
    """Create a complete, clean, isolated WOP 0.9.5+ sandbox without touching real game dirs."""
    sb = tmp_root / "wop_095p_sandbox"
    sb.mkdir(parents=True, exist_ok=True)

    # Read-only code & data foundations
    for rel in (
        "backend",
        "tools",
        "work/python-libs",
        "work/vromfs-tool/src",
        "work/blk-tool/src",
        "data/squadron-rosters",
        "Mod/m1agds",
        "Mod/zbd100",
    ):
        _copy_if_exists(REAL_095P / rel, sb / rel)

    # Stock unpatched service.py comparison baseline (0.9.5+ has service.py already patched in user's folder;
    # keep the copied version AND verify compat_patch handles pre-patched service.py cleanly)
    for json_file in (REAL_095P / "data").glob("*.json"):
        _copy_if_exists(json_file, sb / "data" / json_file.name)

    for rel in (
        "data/client-base/2.61.0.11/aces.vromfs.bin",
        "client/aces.vromfs.bin",
        "client/char.vromfs.bin",
        "client/lang.vromfs.bin",
        "client/game.vromfs.bin",
        "client/gui.vromfs.bin",
        "client/win64/aces.exe",
        "client/win64/cefprocess.exe",
        "client/content/base/res/grp_hdr.vromfs.bin",
        "client/content/base/res/dynModelDesc.bin",
    ):
        _copy_if_exists(REAL_095P / rel, sb / rel)

    # Exact 39-byte LF stock Mod/config.json (SHA-256: afacdcdb...)
    (sb / "Mod/config.json").write_bytes(b'{\n  "apiVersion": 1,\n  "enabled": {}\n}\n')

    # If REAL_095P currently has active workshop overlays, restore pristine pinned originals into the sandbox
    um = REAL_095P / "work/unified-manager"
    sb_bak = um / "stock-backups/2.61.0.11"
    if sb_bak.is_dir():
        for fname, dst_rel in (
            ("mod_loader.py", "backend/mod_loader.py"),
            ("rebuild_mod_resources.py", "tools/rebuild_mod_resources.py"),
            ("weapon_entitlements.py", "backend/weapon_entitlements.py"),
            ("bots.py", "backend/bots.py"),
            ("rewards.py", "backend/rewards.py"),
            ("service.py", "backend/service.py"),
        ):
            if (sb_bak / fname).is_file():
                _copy_if_exists(sb_bak / fname, sb / dst_rel)

    stock_aces_meta = um / "stock-aces/2.61.0.11/meta.json"
    stock_aces_arc = um / "stock-aces/2.61.0.11/aces.vromfs.bin"
    cb_path = sb / "data/client-build.json"
    cb = json.loads(cb_path.read_text("utf-8-sig"))
    if stock_aces_arc.is_file() and stock_aces_meta.is_file():
        meta = json.loads(stock_aces_meta.read_text("utf-8-sig"))
        _copy_if_exists(stock_aces_arc, sb / "client/aces.vromfs.bin")
        cb["acesSHA256"] = meta["acesSHA256"]
        cb["modsFingerprint"] = meta["modsFingerprint"]
    base_char = REAL_095P / "data/client-base/2.61.0.11/char.vromfs.bin"
    if base_char.is_file():
        _copy_if_exists(base_char, sb / "client/char.vromfs.bin")
        cb["charSHA256"] = sha256_file(base_char)
    lang_base = um / "lang-base/2.61.0.11/lang.vromfs.bin"
    if lang_base.is_file():
        _copy_if_exists(lang_base, sb / "client/lang.vromfs.bin")
        cb["langSHA256"] = sha256_file(lang_base)
    asset_base = um / "asset-base/2.61.0.11"
    if (asset_base / "grp_hdr.vromfs.bin").is_file() and (asset_base / "dynModelDesc.bin").is_file():
        _copy_if_exists(asset_base / "grp_hdr.vromfs.bin", sb / "client/content/base/res/grp_hdr.vromfs.bin")
        _copy_if_exists(asset_base / "dynModelDesc.bin", sb / "client/content/base/res/dynModelDesc.bin")
    sm_base = REAL_095P / "work/script-mod-runtime/baseline/2.61.0.11"
    if sm_base.is_dir():
        if (sm_base / "base-aces.vromfs.bin").is_file():
            _copy_if_exists(sm_base / "base-aces.vromfs.bin", sb / "data/client-base/2.61.0.11/aces.vromfs.bin")
            cb.setdefault("resourceBuild", {})["baseAcesSHA256"] = sha256_file(sm_base / "base-aces.vromfs.bin")
        if (sm_base / "game.vromfs.bin").is_file():
            _copy_if_exists(sm_base / "game.vromfs.bin", sb / "client/game.vromfs.bin")
            cb["gameSHA256"] = sha256_file(sm_base / "game.vromfs.bin")
        if (sm_base / "gui.vromfs.bin").is_file():
            _copy_if_exists(sm_base / "gui.vromfs.bin", sb / "client/gui.vromfs.bin")
            cb["guiSHA256"] = sha256_file(sm_base / "gui.vromfs.bin")
    cb_path.write_text(json.dumps(cb, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return sb


def _parse_vromfs_members(game_root: Path, archive_path: Path) -> set[str]:
    tools_dir = str(game_root / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import extract_resources  # noqa: F401
    from vromfs.bin import BinFile
    from vromfs.vromfs import VromfsFile

    with BinFile(archive_path) as packed:
        with VromfsFile(packed) as arc:
            return {m.as_posix() for m in arc.meta.names_data}


def _read_char_wpcost_map(game_root: Path, archive_path: Path) -> dict[str, object]:
    tools_dir = str(game_root / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import extract_resources  # noqa: F401
    from vromfs.bin import BinFile
    from vromfs.vromfs import VromfsFile

    m = overlay_char._codecs(game_root)
    with BinFile(archive_path) as packed:
        with VromfsFile(packed) as arc:
            raw = arc.unpack_into(Path("config/wpcost.blk")).getvalue()
            sec = overlay_char._parse_char_blk(m, raw, arc.nm, arc.dctx)
    return {str(k): sec[k] for k in sec.keys()}


def _read_aces_slim_blk_text(game_root: Path, archive_path: Path, member_rel: str) -> str:
    tools_dir = str(game_root / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import extract_resources  # noqa: F401
    from blk.binary import compose_names, compose_partial_slim_zst
    from blk.text import StrictDialect, serialize as serialize_text
    from vromfs.bin import BinFile
    from vromfs.vromfs import VromfsFile
    from zstandard import ZstdDecompressor

    with BinFile(archive_path) as packed:
        with VromfsFile(packed) as arc:
            nf = compose_names(io.BytesIO(arc.unpack_into(Path("nm")).getvalue()), arc.dctx)
            raw = arc.unpack_into(Path(member_rel)).getvalue()
            if not raw:
                return ""
            if raw[0] in (4, 5):
                dctx = arc.dctx if raw[0] == 5 else ZstdDecompressor()
                sec = compose_partial_slim_zst(nf.names, io.BytesIO(raw[1:]), dctx)
                out = io.StringIO()
                serialize_text(sec, out, dialect=StrictDialect)
                return out.getvalue()
            return raw.decode("utf-8", errors="replace")


class UnifiedManagerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not REAL_095P.is_dir():
            raise unittest.SkipTest("Missing D:\\WarThunderOffline\\WarThunderOffline_095+")
        cls.tmp = tempfile.TemporaryDirectory(prefix="wop-unified-test-", ignore_cleanup_errors=True)
        cls.sandbox = _create_isolated_095p_sandbox(Path(cls.tmp.name))
        cls.stock_hashes = {
            rel: sha256_file(cls.sandbox / rel)
            for rel in (
                "client/aces.vromfs.bin",
                "data/client-base/2.61.0.11/aces.vromfs.bin",
                "client/char.vromfs.bin",
                "client/lang.vromfs.bin",
                "client/game.vromfs.bin",
                "client/gui.vromfs.bin",
                "client/content/base/res/grp_hdr.vromfs.bin",
                "client/content/base/res/dynModelDesc.bin",
                "backend/mod_loader.py",
                "tools/rebuild_mod_resources.py",
                "backend/weapon_entitlements.py",
                "Mod/config.json",
            )
        }

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_01_scriptmod_core_synced_verbatim(self) -> None:
        canonical = (REPO_ROOT / "script-mods/scriptmod.py").read_bytes()
        bundled = (ENGINE_DIR / "scriptmod_core.py").read_bytes()
        self.assertEqual(canonical, bundled, "scriptmod_core.py drifted from script-mods/scriptmod.py")

    def test_02_compat_patch_idempotent_and_stock_fingerprint_preserved(self) -> None:
        sb = self.sandbox
        # Run prepare_mods stock BEFORE patch
        res_before = manager._run_game_script(sb, "tools/prepare_mods.py")
        # Patch
        p1 = compat_patch.ensure_patches(sb)
        self.assertTrue(p1["allPatched"])
        # Re-applying must be no-op
        p2 = compat_patch.ensure_patches(sb)
        self.assertEqual(p2["changed"], [])
        # Stock prepare_mods with only builtin m1agds+zbd100 must yield IDENTICAL fingerprint
        res_after = manager._run_game_script(sb, "tools/prepare_mods.py")
        self.assertEqual(res_before["loaded"], res_after["loaded"])
        self.assertEqual(res_before["fingerprint"], res_after["fingerprint"])
        # Also verify seamless v1 -> v2 upgrade from pinned stock backup
        ml_path = sb / "backend/mod_loader.py"
        ml_orig_patched = ml_path.read_text("utf-8")
        ml_path.write_text(
            ml_orig_patched.replace(compat_patch.MOD_LOADER_MARKER, compat_patch.LEGACY_MOD_LOADER_MARKERS[0]),
            encoding="utf-8",
        )
        p3 = compat_patch.ensure_patches(sb)
        self.assertTrue(p3["allPatched"])
        self.assertIn("backend/mod_loader.py", p3["changed"])
        # Verify backend/weapon_entitlements.py allows mod_* presets while keeping stock tests 100% green
        we_res = subprocess.run(
            [sys.executable, "-m", "unittest", "test_weapon_entitlements", "-v"],
            cwd=str(sb / "backend"),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(we_res.returncode, 0, we_res.stdout + "\n" + we_res.stderr)
        we_mod_check = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import weapon_entitlements as w; "
                    "w.validate({}, 'j_16', {'weapon': 'mod_pl15_flankers_j16_pl15_visible_twin_20'}); "
                    "w.validate({}, 'j_16', {'weapon': 'custom_0', 'custom': {'mod_dummy': 1}, "
                    "'customSlots': [{'slot': 1, 'preset': 'mod_pl15_slot_x2'}]})"
                ),
            ],
            cwd=str(sb / "backend"),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(we_mod_check.returncode, 0, we_mod_check.stdout + "\n" + we_mod_check.stderr)
        # Revert mod_loader + rebuild + weapon_entitlements while keeping service guard, then verify all stock
        compat_patch.restore_patches(sb, keep_service_guard=True)
        st = compat_patch.patch_status(sb)
        self.assertTrue(st["items"]["modLoader"]["matchesStock"])
        self.assertTrue(st["items"]["rebuildResources"]["matchesStock"])
        self.assertTrue(st["items"]["weaponEntitlements"]["matchesStock"])
        self.assertTrue(st["items"]["serviceGuard"]["patched"])

    def test_03_mega_import_simultaneous_apply_wpcost_merge_undo_conflict_and_full_stock_restore(self) -> None:
        sb = self.sandbox
        zips = [
            RELEASE_LATEST / "su47_s37_苏联原型机_内测版_v1.0.8.zip",
            RELEASE_LATEST / "su47orig_b-0.4.0.zip",
            RELEASE_LATEST / "su47_ace-1.3.0.zip",
            RELEASE_LATEST / "adm141_tald_wop95_v0.2.2.zip",
            RELEASE_LATEST / "aim9x_block3_wop95_v1.1.0.zip",
            RELEASE_LATEST / "J16_PL15可见翼下双联架_实验版_v2.4.0.zip",
            RELEASE_LATEST / "air_wingman_ac8_v0.4.18-mvp.zip",
            REPO_ROOT / "script-mods/projects/naval-ai-overhaul-mod/dist/naval_ai_overhaul-0.5.0-rc1.zip",
            RELEASE_LATEST / "adm141_tald_decoy_v0.3.2-mvp.zip",
        ]
        for z in zips:
            self.assertTrue(z.is_file(), f"Missing release zip: {z}")

        imp = manager.import_zips(sb, zips)
        self.assertEqual(len(imp["imported"]), len(zips))

        # Verify scan sees all 6 user vehicle mods + 2 builtins + 3 script mods
        sc = manager.scan(sb)
        self.assertTrue(sc["build"]["is095Plus"])
        v_ids = {m["id"]: m for m in sc["vehicleMods"]}
        s_ids = {m["id"]: m for m in sc["scriptMods"]}
        for k in ("m1agds", "zbd100", "su47_s37", "su47orig_b", "su47_ace", "adm141_tald", "aim9x_block3", "pl15_flankers"):
            self.assertIn(k, v_ids)
        for k in ("air_wingman_ac8", "naval_ai_overhaul", "adm141_tald_decoy"):
            self.assertIn(k, s_ids)

        # Internal DDSx / GRP texture+model collision guard must block su47_s37 + su47_ace together
        plan_tex_bad = manager.plan_apply(sb, ["su47_s37", "su47_ace"], [])
        self.assertFalse(plan_tex_bad["ok"])
        self.assertTrue(any("贴图" in e or "模型" in e for e in plan_tex_bad["errors"]))
        with self.assertRaises(manager.WorkshopError):
            manager.apply_all(sb, ["su47_s37", "su47_ace"], [], no_process_check=True)

        # Simultaneous mega-apply of clean non-conflicting vehicle/weapon/asset/wpcost mods + ALL 3 script mods!
        all_veh = ["su47_s37", "su47orig_b", "adm141_tald", "aim9x_block3", "pl15_flankers"]
        all_scr = ["air_wingman_ac8", "naval_ai_overhaul", "adm141_tald_decoy"]
        applied = manager.apply_all(sb, all_veh, all_scr, no_process_check=True)
        self.assertTrue(applied["applied"])
        self.assertEqual(applied["char"]["mode"], "merged")
        self.assertEqual(set(applied["prepare"]["loaded"]), set(all_veh) | {"m1agds", "zbd100"})
        self.assertGreater(applied["rebuild"]["remappedSlimFiles"], 0)
        self.assertTrue(applied["verify"]["verified"])

        # Inspect rebuilt aces.vromfs.bin, game.vromfs.bin, gui.vromfs.bin for BOTH script mods & vehicle/weapon/builtin payloads
        aces_members = _parse_vromfs_members(sb, sb / "client/aces.vromfs.bin")
        game_members = _parse_vromfs_members(sb, sb / "client/game.vromfs.bin")
        gui_members = _parse_vromfs_members(sb, sb / "client/gui.vromfs.bin")
        for expected_member in (
            "gamedata/units/tankmodels/mod_m1agds_m1agds.blk",
            "gamedata/units/tankmodels/mod_zbd100_zbd100.blk",
            "gamedata/flightmodels/mod_su47_s37_berkut.blk",
            "gamedata/flightmodels/mod_su47orig_b_su47.blk",
            "gamedata/flightmodels/j_16.blk",
            "gamedata/flightmodels/f_14b.blk",
            "gamedata/flightmodels/f_16c_block_50.blk",
            "gamedata/flightmodels/mod_adm141_decoy_a.blk",
            "gamedata/flightmodels/mod_adm141_decoy_c.blk",
        ):
            self.assertTrue(expected_member in aces_members, f"Missing in aces.vromfs.bin: {expected_member}")
        self.assertFalse("gamedata/units/flightmodels/mod_su47_s37_berkut.blk" in aces_members)
        self.assertFalse("gamedata/units/flightmodels/mod_su47_ace_su_47.blk" in aces_members)
        self.assertTrue("game/es/mod_air_wingman.das" in game_members)
        self.assertTrue("game/es/mod_naval_ai.das" in game_members)
        self.assertTrue("game/es/mod_adm141_decoy.das" in game_members)
        self.assertTrue("scripts/offline/mod_air_wingman_orders.nut" in gui_members)
        self.assertGreater(applied["lang"]["rows"], 0)

        # Verify SLIM_ZST nm index remapping preserved ALL multi-mod preset names inside live aces.vromfs.bin
        j16_txt = _read_aces_slim_blk_text(sb, sb / "client/aces.vromfs.bin", "gamedata/flightmodels/j_16.blk")
        self.assertIn("mod_pl15_flankers_j16_pl15_visible_twin_20", j16_txt)
        f16_txt = _read_aces_slim_blk_text(sb, sb / "client/aces.vromfs.bin", "gamedata/flightmodels/f_16c_block_50.blk")
        self.assertIn("mod_aim9x_block3_f_16c_block_50_aim_9x_block_3", f16_txt)
        fa18_txt = _read_aces_slim_blk_text(sb, sb / "client/aces.vromfs.bin", "gamedata/flightmodels/fa_18c_late.blk")
        self.assertTrue("mod_adm141_tald" in fa18_txt or "adm141" in fa18_txt)

        # Verify grp_hdr.vromfs.bin has valid *.dxp.bincache.bin names (never *.dxp.dxp.bincache.bin)
        grp_members = _parse_vromfs_members(sb, sb / "client/content/base/res/grp_hdr.vromfs.bin")
        self.assertIn("mod_su47_s37_texture.dxp.bincache.bin", grp_members)
        self.assertIn("mod_adm141_tald_texture.dxp.bincache.bin", grp_members)
        self.assertFalse(any(n.endswith(".dxp.dxp.bincache.bin") for n in grp_members))

        # Inspect merged char.vromfs.bin -> wpcost.blk has ALL 3 mods' unit changes preserved!
        live_wp = _read_char_wpcost_map(sb, sb / "client/char.vromfs.bin")
        stock_wp = _read_char_wpcost_map(sb, Path(overlay_char.ensure_base(sb)[0]))
        self.assertEqual(len(live_wp), len(stock_wp))
        for changed_unit in ("f_14b", "fa_18c_late", "f_16c_block_50", "f_16c_block_52_aesa", "j_16", "j_11b", "j_15t"):
            self.assertNotEqual(live_wp[changed_unit], stock_wp[changed_unit], f"{changed_unit} missing mod delta")
        # Untouched unit stays identical
        self.assertEqual(live_wp["i-15_1934"], stock_wp["i-15_1934"])

        # Inspect 3D model files deployed in client/content/base/res/
        res_dir = sb / "client/content/base/res"
        deployed_mods_res = {p.name for p in res_dir.glob("mod_*")}
        self.assertGreaterEqual(len(deployed_mods_res), 5)
        self.assertTrue(any(n.startswith("mod_su47_s37_") for n in deployed_mods_res))
        self.assertTrue(any(n.startswith("mod_adm141_tald_") for n in deployed_mods_res))

        # Check-compat on all 3 script mods passes on 0.9.5+
        cc = manager.script_bridge.check_compat_all(sb)
        self.assertTrue(cc["allCompatible"])

        # Test upgrading/switching pl15_flankers to J16_20发 v2.3.1
        manager.import_zips(sb, [RELEASE_LATEST / "J16_20发pl15和kh38_v2.3.1.zip"])
        sc_up = manager.scan(sb)
        self.assertEqual(
            next(m["version"] for m in sc_up["vehicleMods"] if m["id"] == "pl15_flankers"),
            "2.3.1",
        )

        # Partial disable: drop su47_s37 & aim9x_block3 -> verify orphan cleanup & wpcost shrinks cleanly
        partial = manager.apply_all(
            sb,
            ["su47orig_b", "su47_ace", "adm141_tald", "pl15_flankers"],
            ["air_wingman_ac8"],
            no_process_check=True,
        )
        self.assertTrue(partial["verify"]["verified"])
        self.assertFalse(any(p.name.startswith("mod_su47_s37_") for p in res_dir.glob("mod_*")))
        partial_wp = _read_char_wpcost_map(sb, sb / "client/char.vromfs.bin")
        self.assertEqual(partial_wp["f_16c_block_50"], stock_wp["f_16c_block_50"])
        self.assertNotEqual(partial_wp["j_16"], stock_wp["j_16"])
        self.assertNotEqual(partial_wp["f_14b"], stock_wp["f_14b"])

        # Undo must restore full mega set cleanly
        undone = manager.undo_last(sb, no_process_check=True)
        self.assertTrue(undone["undone"])
        self.assertEqual(set(undone["vehicleEnabled"]), set(all_veh))
        self.assertEqual(set(undone["scriptEnabled"]), set(all_scr))
        self.assertTrue(any(p.name.startswith("mod_su47_s37_") for p in res_dir.glob("mod_*")))

        # Conflict test: synthetic conflicting mod touching j_16 loadout must be blocked BEFORE touching disk
        conflict_dir = sb / "Mod/test_j16_conflict"
        conflict_dir.mkdir(parents=True, exist_ok=True)
        (conflict_dir / "mod.json").write_text(
            json.dumps({
                "apiVersion": 1,
                "id": "test_j16_conflict",
                "name": "J16 conflict test",
                "version": "0.1.0",
                "loadouts": {"units": {"j_16": {"nativeFile": "j_16.blk"}}},
            }),
            encoding="utf-8",
        )
        (conflict_dir / "j_16.blk").write_bytes(b"{}")
        plan_bad = manager.plan_apply(sb, ["pl15_flankers", "test_j16_conflict"], [])
        self.assertFalse(plan_bad["ok"])
        self.assertTrue(any("j_16" in err for err in plan_bad["errors"]))
        with self.assertRaises(manager.WorkshopError):
            manager.apply_all(sb, ["pl15_flankers", "test_j16_conflict"], [], no_process_check=True)
        shutil.rmtree(conflict_dir)

        # Test disable-all: preserves user Mod folders & serviceGuard while reverting archives
        dis = manager.restore_clean(sb, mode="disable-all", no_process_check=True)
        self.assertTrue(dis["verify"]["verified"])
        self.assertTrue(dis["patches"]["items"]["serviceGuard"]["patched"])
        self.assertTrue((sb / "Mod/su47_s37/mod.json").is_file())
        self.assertEqual(sha256_file(sb / "client/char.vromfs.bin"), self.stock_hashes["client/char.vromfs.bin"])
        self.assertEqual(sha256_file(sb / "client/lang.vromfs.bin"), self.stock_hashes["client/lang.vromfs.bin"])

        # Test full-stock: archives user Mod/ folders, restores 39B LF Mod/config.json, reverts ALL 3 patches + ALL archives!
        full = manager.restore_clean(sb, mode="full-stock", no_process_check=True)
        self.assertTrue(full["verify"]["verified"])
        self.assertEqual(set(full["archivedMods"]), {"su47_s37", "su47orig_b", "su47_ace", "adm141_tald", "aim9x_block3", "pl15_flankers"})
        for rel, expected_sha in self.stock_hashes.items():
            actual_sha = sha256_file(sb / rel)
            self.assertEqual(actual_sha, expected_sha, f"Stock parity mismatch after full-stock restore: {rel}")

        # Verify built-in m1agds + zbd100 STILL load cleanly
        self.assertEqual(set(full["verify"]["loadedPackages"]), {"m1agds", "zbd100"})
        # Also verify service.py was reverted to exact unpatched stock 3-line pattern (relative to pre-patched state)
        self.assertTrue(compat_patch.is_service_stock((sb / "backend/service.py").read_text("utf-8")))

    def test_04_exe_built_and_smoke_test_readonly(self) -> None:
        exe = MOD_MANAGER_ROOT / "dist/WOPModWorkshop.exe"
        self.assertTrue(exe.is_file())
        self.assertLess(exe.stat().st_size, 1024 * 1024)
        self.assertEqual(exe.read_bytes(), (Path(os.environ.get("WOP_WORKSHOP_RELEASE_ROOT", REPO_ROOT.parent)) / "WOPModWorkshop.exe").read_bytes())
        res = subprocess.run(
            [str(exe), "--smoke-test", "--game-root", str(self.sandbox)],
            capture_output=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0)

    def test_05_modcompat_safeguards_firewall_lock_and_community_archive(self) -> None:
        sb = self.sandbox
        with tempfile.TemporaryDirectory(prefix="wop-comm-safeguard-") as tmp_str:
            td = Path(tmp_str)

            # 1. Firewall hard-blocks platform-exclusive files (backend/service.py, data/match-maps/*)
            bad_srv_zip = td / "bad_service.zip"
            with zipfile.ZipFile(bad_srv_zip, "w") as zf:
                zf.writestr("backend/service.py", "print('hijack')")
                zf.writestr("gamedata/test.blk", "a:i=1")
            with self.assertRaises(manager.WorkshopError) as ctx1:
                manager.import_zips(sb, [bad_srv_zip])
            self.assertIn("backend/service.py", str(ctx1.exception))

            bad_map_zip = td / "bad_maps.zip"
            with zipfile.ZipFile(bad_map_zip, "w") as zf:
                zf.writestr("data/match-maps/foo.json", "{}")
            with self.assertRaises(manager.WorkshopError) as ctx2:
                manager.import_zips(sb, [bad_map_zip])
            self.assertIn("match-maps", str(ctx2.exception))

            bad_ann_zip = td / "bad_announcement.zip"
            with zipfile.ZipFile(bad_ann_zip, "w") as zf:
                zf.writestr("scripts/offline/versionannouncement.nut", "// tampered")
            with self.assertRaises(manager.WorkshopError) as ctx3:
                manager.import_zips(sb, [bad_ann_zip])
            self.assertIn("versionannouncement.nut", str(ctx3.exception))

            # 2. Stale lock probe + repair_permissions clears unlocked lock cleanly
            lock_file = sb / common.RESOURCE_LOCK_REL
            lock_file.parent.mkdir(parents=True, exist_ok=True)
            lock_file.write_bytes(b"0")
            st_before = common.probe_resource_lock(sb)
            self.assertEqual(st_before, {"exists": True, "locked": False, "staleFile": True})
            rep = common.repair_permissions(sb)
            self.assertTrue(rep["clearedStaleLock"])
            self.assertFalse(rep["lockAfter"]["exists"])

            # 3. Safe community archive: strips benign data/client-build.json, overlays game member, cleans up cleanly
            comm_zip = td / "community_smoke_das.zip"
            with zipfile.ZipFile(comm_zip, "w") as zf:
                zf.writestr("data/client-build.json", '{"clientVersion": "0.0.0.0"}')
                zf.writestr("game/es/mod_test_comm_smoke.das", "// smoke test das")
            imp = manager.import_zips(sb, [comm_zip])
            self.assertEqual(len(imp["imported"]), 1)
            comm_entry = imp["imported"][0]
            self.assertEqual(comm_entry["kind"], "community")
            self.assertIn("data/client-build.json", comm_entry["ignoredManifests"])
            comm_id = comm_entry["id"]

            res_on = manager.apply_all(sb, [], [], [comm_id], no_process_check=True)
            self.assertTrue(res_on["verify"]["verified"])
            self.assertIn("game/es/mod_test_comm_smoke.das", _parse_vromfs_members(sb, sb / "client/game.vromfs.bin"))

            res_off = manager.apply_all(sb, [], [], [], no_process_check=True)
            self.assertTrue(res_off["verify"]["verified"])
            self.assertNotIn("game/es/mod_test_comm_smoke.das", _parse_vromfs_members(sb, sb / "client/game.vromfs.bin"))
            community_archives.remove_community_pack(sb, comm_id)

            # 4. Nested .vromfs.bin structural verifier guard
            tools_dir = str(sb / "tools")
            if tools_dir not in sys.path:
                sys.path.insert(0, tools_dir)
            from vromfs.bin import BinFile, PlatformType

            nested_arc = td / "nested.vromfs.bin"
            raw_nested = sm._pack_vromfs_in_memory({"nested.vromfs.bin": b"abc"})
            with nested_arc.open("wb") as s:
                BinFile.pack_into(io.BytesIO(raw_nested), s, PlatformType.PC, (2, 61, 0, 11), True, True, len(raw_nested))
            with self.assertRaises(manager.WorkshopError):
                common.verify_vromfs_structure(sb, nested_arc)

            # 5. Full community gui.vromfs.bin tampering versionannouncement.nut is stripped on import and still passes 0.9.5+ notice+announcement check
            base_gui_members = community_archives._unpack_arc_members(sb, sb / "client/gui.vromfs.bin")[0]
            tampered_members = dict(base_gui_members)
            tampered_members["scripts/offline/versionannouncement.nut"] = b"// old 0.9.5 removed announcement\n"
            tampered_members["scripts/offline/mod_comm_safe_gui.nut"] = b"// safe community gui helper\n"
            tampered_gui_arc = td / "gui.vromfs.bin"
            raw_gui = sm._pack_vromfs_in_memory(tampered_members)
            with tampered_gui_arc.open("wb") as s:
                BinFile.pack_into(io.BytesIO(raw_gui), s, PlatformType.PC, (2, 61, 0, 11), True, True, len(raw_gui))
            comm_gui_zip = td / "community_old_gui.zip"
            with zipfile.ZipFile(comm_gui_zip, "w") as zf:
                zf.write(tampered_gui_arc, "client/gui.vromfs.bin")
            imp_gui = manager.import_zips(sb, [comm_gui_zip])["imported"][0]
            self.assertTrue(any("受保护" in w or "versionannouncement" in w for w in imp_gui["warnings"]), imp_gui["warnings"])
            res_gui_on = manager.apply_all(sb, [], [], [imp_gui["id"]], no_process_check=True)
            self.assertTrue(res_gui_on["verify"]["verified"])
            self.assertIn("scripts/offline/mod_comm_safe_gui.nut", _parse_vromfs_members(sb, sb / "client/gui.vromfs.bin"))
            manager.apply_all(sb, [], [], [], no_process_check=True)
            community_archives.remove_community_pack(sb, imp_gui["id"])

        manager.restore_clean(sb, mode="full-stock", no_process_check=True)

    @unittest.mock.patch.object(common, "_backend_port_open", return_value=True)
    def test_06_doctor_auto_repair_and_privacy_report(self, port_probe) -> None:
        # The sandbox has no listener of its own. Model both states independently
        # of an unrelated game service on the developer's shared localhost port.
        sb = self.sandbox
        # Ensure baseline backups exist first via one quick apply_all(empty)
        manager.apply_all(sb, [], [], [], no_process_check=True)

        # Inject synthetic pitfalls without harming permanent fixture structure
        save_dir = sb / "Save/SecretPlayer123"
        save_dir.mkdir(parents=True, exist_ok=True)
        save_prof = save_dir / "profile.json"
        save_bytes = json.dumps({"profile": {"ownedUnits": ["mod_su47_s37_berkut"]}}, indent=2).encode("utf-8")
        save_prof.write_bytes(save_bytes)

        lock_file = sb / common.RESOURCE_LOCK_REL
        lock_file.parent.mkdir(parents=True, exist_ok=True)
        lock_file.write_bytes(b"0")

        compat_patch.restore_patches(sb, keep_service_guard=False)
        (sb / "Mod/config.json").write_bytes(b'{\n  "apiVersion": 1,\n  "enabled": {"fake_mod": false}\n}\n')

        cb_path = sb / common.CLIENT_BUILD_REL
        cb_doc = json.loads(cb_path.read_text("utf-8-sig"))
        cb_doc["modsFingerprint"] = "scriptmod-pending"
        cb_path.write_text(json.dumps(cb_doc, indent=2) + "\n", encoding="utf-8")

        orphan_res = sb / "client/content/base/res/mod_orphan_dummy.grp"
        orphan_res.parent.mkdir(parents=True, exist_ok=True)
        orphan_res.write_bytes(b"dummy")

        log_dir = sb / "client/.game_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        clog_file = log_dir / "2026_12_02_test_diag.clog"
        early_faults = (
            "FATAL ERROR: BLK not found: 'gamedata/flightModels/mod_su47_s37_berkut.blk'\n"
            "texname conflict on mod_su47_s37_texture.dxp.bin\n"
            "Weapon preset 'mod_test' not found\n"
            "SQRL WTOFFLINE initial deployment rejected unit=j_16 reason=无效的载具挂载预设。\n"
            "SQRL GuiManager: load msgbox = offline_deployment_failed\n"
            "AN ERROR HAS OCCURRED [the index 'isMyself' (type='string') does not exist]\n"
            "101.00 [E] System commit pressure is high: PANIC (1022 MiB/31.24 GiB)\n"
            "102.00 [E] DXGI_ERROR_DEVICE_REMOVED, resetting device...\n"
            "103.00 [E] [WeaponSlots] WeaponSlot index 2 does not exist\n"
        )
        # Push early faults >300 matched lines before EOF so full-file scan must catch them (120-line tail would miss)
        filler_lines = "\n".join(f"200.{i:03d} [D] mod_filler_heartbeat_{i}" for i in range(320))
        clog_file.write_text(early_faults + filler_lines + "\n", encoding="utf-8")

        cfg_blk = sb / "client/config.blk"
        cfg_blk.write_text('driver:t="dx12"\nvideo{\n  enableRTSM:t="sun_and_dynamic"\n  RTAOQuality:t="high"\n}\n', encoding="utf-8")

        # Keep clog >= latest build mtime during doctor, then let repair happen >2s later
        build_t = max((sb / "client/aces.vromfs.bin").stat().st_mtime, cb_path.stat().st_mtime)
        os.utime(clog_file, (build_t, build_t))

        try:
            doc = diagnostics.run_doctor(sb)
            by_id = {c["id"]: c for c in doc["checks"]}
            self.assertEqual(by_id["process_busy"]["status"], "error")
            port_probe.return_value = False
            self.assertEqual(doc["summary"]["total"], 14)
            self.assertEqual(doc["overall"], "error")
            self.assertEqual(by_id["acl_and_lock"]["status"], "ok")
            self.assertTrue(by_id["acl_and_lock"]["repairable"])
            self.assertEqual(by_id["service_login_guard"]["status"], "error")
            self.assertEqual(by_id["weapon_entitlements_patch"]["status"], "warn")
            self.assertTrue(by_id["weapon_entitlements_patch"]["repairable"])
            self.assertEqual(by_id["legacy_v16_contamination"]["status"], "warn")
            self.assertEqual(by_id["archive_integrity_and_nested"]["status"], "error")
            self.assertEqual(by_id["grp_hdr_dxp_naming_and_orphans"]["status"], "warn")
            self.assertEqual(by_id["save_orphaned_units"]["status"], "error")
            self.assertEqual(by_id["clog_runtime_scan"]["status"], "error")
            self.assertEqual(by_id["dx12_rt_stability"]["status"], "warn")
            for expected_cat in (
                "blk_not_found",
                "deployment_rejected",
                "squirrel_error",
                "dx12_device_lost",
                "weapon_slot_error",
            ):
                self.assertIn(expected_cat, doc["clogAnalysis"]["categories"])
            # Confirm doctor is strictly read-only
            self.assertTrue(lock_file.is_file())
            self.assertTrue(orphan_res.is_file())
            self.assertEqual(save_prof.read_bytes(), save_bytes)

            with tempfile.TemporaryDirectory(prefix="wop-report-out-") as td:
                out_md = Path(td) / "diag_report.md"
                rep_meta = diagnostics.export_report(sb, out_md)
                self.assertTrue(out_md.is_file())
                self.assertGreater(rep_meta["sizeBytes"], 500)
                md_text = out_md.read_text("utf-8")
                self.assertNotIn("SecretPlayer123", md_text)
                self.assertNotIn(str(sb), md_text)
                self.assertIn("<GAME_ROOT>", md_text)
                self.assertIn("存档 #1", md_text)
                self.assertIn("BLK not found", md_text)
                self.assertIn("全量特征分类命中", md_text)
                self.assertIn("offline_deployment_failed", md_text)

            time.sleep(2.2)
            repaired = diagnostics.run_auto_repair(sb, no_process_check=True)
            self.assertTrue(repaired["repaired"])
            self.assertEqual(repaired["skipped"], [])
            self.assertFalse(lock_file.exists())
            self.assertFalse(orphan_res.exists())
            self.assertEqual((sb / "Mod/config.json").read_bytes(), diagnostics.MOD_CONFIG_STOCK_BYTES)
            self.assertTrue(compat_patch.patch_status(sb)["allPatched"])
            self.assertEqual(save_prof.read_bytes(), save_bytes)
            self.assertEqual(repaired["afterSummary"]["error"], 0)
            after_by_id = {c["id"]: c for c in repaired["report"]["checks"]}
            self.assertEqual(after_by_id["process_busy"]["status"], "ok")
            self.assertEqual(after_by_id["weapon_entitlements_patch"]["status"], "ok")
            self.assertEqual(after_by_id["clog_runtime_scan"]["status"], "info")
            self.assertTrue(repaired["report"]["clogAnalysis"]["isStale"])

            # Verify XOR-encrypted .clog decryption works WITHOUT local clog-decrypter-reference.py
            xor_key = manager._DEFAULT_WT_CLOG_XOR_KEY
            plain_xor_src = (
                "10.00 [E] offline_deployment_failed mod_pl15_flankers\n"
                "11.00 [E] AN ERROR HAS OCCURRED [the index 'isMyself' (type='string') does not exist]\n"
            ).encode("utf-8")
            clog_file.write_bytes(bytes(b ^ xor_key[i % len(xor_key)] for i, b in enumerate(plain_xor_src)))
            xor_dec = manager.decode_latest_clog(sb)
            self.assertEqual(xor_dec["decodedVia"], "xor-key (in-memory)")
            self.assertIn("offline_deployment_failed", xor_dec["text"])

            # Verify broken community mod during auto-repair NEVER leaves "repair-pending"
            # and surfaces registryReportErrors + lastError clearly in doctor & export_report
            bad_mod_dir = sb / "Mod/test_bad_mod"
            bad_mod_dir.mkdir(parents=True, exist_ok=True)
            (bad_mod_dir / "mod.json").write_text(
                json.dumps({"apiVersion": 1, "id": "test_bad_mod", "name": "Bad Mod", "version": "0.1.0", "vehicles": "vehicles.json"}),
                encoding="utf-8",
            )
            (bad_mod_dir / "vehicles.json").write_text(
                json.dumps([{"id": "mod_test_bad_mod_u1", "base": "su_27sm", "badField": 123}]),
                encoding="utf-8",
            )
            (sb / "Mod/config.json").write_text(json.dumps({"apiVersion": 1, "enabled": {"test_bad_mod": True}}), encoding="utf-8")
            cb_doc2 = json.loads(cb_path.read_text("utf-8-sig"))
            cb_doc2["modsFingerprint"] = "stale-before-bad-repair"
            cb_path.write_text(json.dumps(cb_doc2, indent=2) + "\n", encoding="utf-8")

            bad_rep = diagnostics.run_auto_repair(sb, no_process_check=True)
            cb_after_bad = json.loads(cb_path.read_text("utf-8-sig"))
            self.assertNotEqual(cb_after_bad.get("modsFingerprint"), "repair-pending")
            self.assertTrue(any("test_bad_mod" in s for s in bad_rep["skipped"]), bad_rep["skipped"])
            bad_doc = bad_rep["report"]
            bad_by_id = {c["id"]: c for c in bad_doc["checks"]}
            self.assertEqual(bad_by_id["mod_conflicts_and_textures"]["status"], "error")
            self.assertFalse(bad_by_id["mod_conflicts_and_textures"]["repairable"])
            self.assertTrue(any("test_bad_mod" in d for d in bad_by_id["mod_conflicts_and_textures"]["details"]))
            with tempfile.TemporaryDirectory(prefix="wop-bad-report-") as td2:
                out_md2 = Path(td2) / "bad_report.md"
                diagnostics.export_report(sb, out_md2)
                md2 = out_md2.read_text("utf-8")
                self.assertIn("mod_loader 拒载", md2)
                self.assertIn("test_bad_mod", md2)
        finally:
            shutil.rmtree(sb / "Mod/test_bad_mod", ignore_errors=True)
            shutil.rmtree(save_dir, ignore_errors=True)
            clog_file.unlink(missing_ok=True)
            cfg_blk.unlink(missing_ok=True)
            orphan_res.unlink(missing_ok=True)
            manager.restore_clean(sb, mode="full-stock", no_process_check=True)

    def test_07_overwrite_upgrade_marks_needs_rebuild(self) -> None:
        sb = self.sandbox
        with tempfile.TemporaryDirectory(prefix="wop-upgrade-test-") as tmp_str:
            td = Path(tmp_str)

            # 1. Script mod overwrite upgrade while already enabled
            def _make_script_zip(name: str, version: str, marker: str) -> Path:
                zp = td / name
                manifest = {
                    "schemaVersion": 1,
                    "id": "test_upgrade_scr",
                    "name": "测试覆盖升级脚本",
                    "version": version,
                    "clientVersion": ">=2.61.0.0 <3.0.0",
                    "description": "upgrade test",
                    "priority": 150,
                    "addFiles": [
                        {
                            "archive": "gui",
                            "source": "files/gui/mod_upgrade_marker.nut",
                            "target": "scripts/offline/mod_upgrade_marker.nut",
                        }
                    ],
                }
                with zipfile.ZipFile(zp, "w") as zf:
                    zf.writestr("script_mod.json", json.dumps(manifest, ensure_ascii=False, indent=2))
                    zf.writestr("files/gui/mod_upgrade_marker.nut", f'return {{ marker = "{marker}" }}\n')
                return zp

            scr_v1 = _make_script_zip("scr_v1.zip", "0.1.0", "V1_MARKER")
            scr_v2 = _make_script_zip("scr_v2.zip", "0.2.0", "V2_MARKER")

            imp1 = manager.import_zips(sb, [scr_v1])["imported"][0]
            self.assertFalse(imp1["needsRebuild"])
            manager.apply_all(sb, [], ["test_upgrade_scr"], [], no_process_check=True)

            scan_v1 = manager.scan(sb)
            row_v1 = next(m for m in scan_v1["scriptMods"] if m["id"] == "test_upgrade_scr")
            self.assertTrue(row_v1["enabled"])
            self.assertTrue(row_v1["active"])
            self.assertFalse(row_v1["needsRebuild"])

            # An old workshop can leave an otherwise current mod active with only
            # the naval patch missing. Reapplying unchanged IDs must install it.
            bdir = sb / common.WORKSHOP_REL / "stock-backups/2.61.0.11"
            shutil.copyfile(bdir / "bots.py", sb / "backend/bots.py")
            service = sb / "backend/service.py"
            service.write_text(compat_patch.revert_naval_service_hook(service.read_text("utf-8")), encoding="utf-8")
            scan_missing = manager.scan(sb)
            self.assertFalse(scan_missing["patches"]["allPatched"])
            self.assertFalse(scan_missing["patches"]["items"]["navalFleet"]["patched"])
            row_missing = next(m for m in scan_missing["scriptMods"] if m["id"] == "test_upgrade_scr")
            self.assertTrue(row_missing["enabled"] and row_missing["active"])
            self.assertFalse(row_missing["needsRebuild"])
            manager.apply_all(sb, [], ["test_upgrade_scr"], [], no_process_check=True)
            self.assertTrue(manager.scan(sb)["patches"]["items"]["navalFleet"]["patched"])

            # Overwrite import v2 while keeping test_upgrade_scr enabled
            imp2 = manager.import_zips(sb, [scr_v2])["imported"][0]
            self.assertTrue(imp2["replaced"])
            self.assertTrue(imp2["needsRebuild"])

            scan_pending = manager.scan(sb)
            row_pending = next(m for m in scan_pending["scriptMods"] if m["id"] == "test_upgrade_scr")
            self.assertTrue(row_pending["enabled"])
            self.assertFalse(row_pending["active"])
            self.assertTrue(row_pending["needsRebuild"])
            self.assertIn("0.2.0", row_pending["rebuildReason"])

            # Apply with the same enabled ID list -> v2 must actually be packed into client/gui.vromfs.bin
            manager.apply_all(sb, [], ["test_upgrade_scr"], [], no_process_check=True)
            scan_v2 = manager.scan(sb)
            row_v2 = next(m for m in scan_v2["scriptMods"] if m["id"] == "test_upgrade_scr")
            self.assertTrue(row_v2["active"])
            self.assertFalse(row_v2["needsRebuild"])

            tools_dir = str(sb / "tools")
            if tools_dir not in sys.path:
                sys.path.insert(0, tools_dir)
            import extract_resources  # noqa: F401
            from vromfs.bin import BinFile
            from vromfs.vromfs import VromfsFile

            with BinFile(sb / "client/gui.vromfs.bin") as packed:
                with VromfsFile(packed) as arc:
                    nut_text = arc.unpack_into(Path("scripts/offline/mod_upgrade_marker.nut")).getvalue().decode("utf-8")
            self.assertIn("V2_MARKER", nut_text)

            # 2. Legacy state.json fallback (no appliedPackages, installedUTC > lastApplyUTC)
            state_path = sb / "work/script-mod-runtime/state.json"
            legacy_state = json.loads(state_path.read_text("utf-8"))
            legacy_state.pop("appliedPackages", None)
            legacy_state["lastApplyUTC"] = "2026-12-02T10:00:00+00:00"
            legacy_state["installed"]["test_upgrade_scr"]["installedUTC"] = "2026-12-02T14:00:00+00:00"
            state_path.write_text(json.dumps(legacy_state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            scan_legacy = manager.scan(sb)
            row_legacy = next(m for m in scan_legacy["scriptMods"] if m["id"] == "test_upgrade_scr")
            self.assertTrue(row_legacy["enabled"])
            self.assertFalse(row_legacy["active"])
            self.assertTrue(row_legacy["needsRebuild"])

            # Clean script mod
            manager.apply_all(sb, [], [], [], no_process_check=True)
            manager.script_bridge.remove_script_mod(sb, "test_upgrade_scr")

            # 3. Vehicle mod overwrite upgrade while already enabled (same id, modified content)
            def _make_vehicle_zip(name: str, version: str, note: str) -> Path:
                zp = td / name
                manifest = {
                    "apiVersion": 1,
                    "id": "test_upgrade_veh",
                    "name": "测试覆盖升级载具",
                    "version": version,
                    "description": note,
                    "loadouts": {"units": {"f_14b": {"nativeFile": "f_14b.blk"}}},
                }
                with zipfile.ZipFile(zp, "w") as zf:
                    zf.writestr("mod.json", json.dumps(manifest, ensure_ascii=False, indent=2))
                    zf.writestr("f_14b.blk", f"// {note}\n")
                return zp

            veh_v1 = _make_vehicle_zip("veh_v1.zip", "1.0.0", "VEH_V1")
            veh_v2 = _make_vehicle_zip("veh_v2.zip", "1.1.0", "VEH_V2")

            imp_v1 = manager.import_zips(sb, [veh_v1])["imported"][0]
            self.assertFalse(imp_v1["needsRebuild"])
            manager.apply_all(sb, ["test_upgrade_veh"], [], [], no_process_check=True)

            scan_veh1 = manager.scan(sb)
            row_veh1 = next(m for m in scan_veh1["vehicleMods"] if m["id"] == "test_upgrade_veh")
            self.assertTrue(row_veh1["enabled"])
            self.assertTrue(row_veh1["active"])
            self.assertFalse(row_veh1["needsRebuild"])

            imp_v2 = manager.import_zips(sb, [veh_v2])["imported"][0]
            self.assertTrue(imp_v2["replaced"])
            self.assertTrue(imp_v2["needsRebuild"])

            scan_veh_pending = manager.scan(sb)
            row_veh_pending = next(m for m in scan_veh_pending["vehicleMods"] if m["id"] == "test_upgrade_veh")
            self.assertTrue(row_veh_pending["enabled"])
            self.assertFalse(row_veh_pending["active"])
            self.assertTrue(row_veh_pending["needsRebuild"])

            manager.apply_all(sb, ["test_upgrade_veh"], [], [], no_process_check=True)
            scan_veh2 = manager.scan(sb)
            row_veh2 = next(m for m in scan_veh2["vehicleMods"] if m["id"] == "test_upgrade_veh")
            self.assertTrue(row_veh2["active"])
            self.assertFalse(row_veh2["needsRebuild"])

            manager.restore_clean(sb, mode="full-stock", no_process_check=True)



class NavalFleetPatchTests(unittest.TestCase):
    def test_08_both_versions_naval_patch_and_native_service(self):
        probe = r"""
import json, tempfile
from pathlib import Path
from unittest.mock import patch
import bots, service, spawn_layouts

root = Path.cwd()
catalog = json.loads((root / 'data/unit-catalog.json').read_bytes())['units']
layouts = spawn_layouts.native_layouts()
worlds = json.loads((root / 'data/mode-worlds/catalog.json').read_bytes())['maps']
assert bots.INTERFACE['navalFleetSize'] == 1
candidates = []
for world in worlds:
    if world['group'] != 'fleet' or world['difficulty'] != 'arcade':
        continue
    points = layouts.get(world['id'], {})
    if not points or any('boats' not in side for side in points.values()):
        continue
    limit = min(len({spawn_layouts.position_key(p) for p in points[army]['boats']})
                for army in ('1', '2'))
    candidates.append((limit, world))
large = next(world for limit, world in candidates if limit >= 28)
small = next(world for limit, world in candidates if limit == 16)
state = root / 'work/script-mod-runtime/state.json'
cfg = root / 'work/mod-runtime/script-mods/naval_ai_overhaul.json'
for path in (state, cfg):
    path.parent.mkdir(parents=True, exist_ok=True)
state.write_text('{"enabled":["naval_ai_overhaul"]}', encoding='utf-8')
seq = 0
def command(store, action, payload):
    global seq
    seq += 1
    return store.apply({'action': action, 'revision': store.read()['revision'],
                        'operationId': f'naval-probe-{seq}', 'payload': payload})['profile']

def battle(world, requested, expect, enabled=True, mode='offline_fleet_arcade', on_disk=True, config_enabled=True, size_enabled=True):
    state.write_text(json.dumps({'enabled': ['naval_ai_overhaul'] if enabled else []}), encoding='utf-8')
    if on_disk:
        cfg.write_text(json.dumps({'enabled': config_enabled, 'fleetSize': {'perTeam': requested, 'enabled': size_enabled}}), encoding='utf-8')
    else:
        cfg.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as td:
        store = service.ProfileStore(Path(td), catalog)
        try:
            unit = 'us_pt6' if mode == 'offline_fleet_arcade' else 'p-26a_34_m2'
            command(store, 'set_options', {'group': 'fleet' if mode == 'offline_fleet_arcade' else 'aviation'})
            req = {'modeId': mode, 'unit': unit}
            if mode == 'offline_fleet_arcade':
                req['nativeWorlds'] = True
            with patch.object(service.maps, 'choose', side_effect=lambda *a, **kw: dict(world)):
                profile = command(store, 'begin_battle', req)
            active = profile['activeBattle']
            assert active['participantCount'] in expect, active['participantCount']
            teams = active['botPlan']['teams']
            players = [bot for team in teams for bot in team['players']]
            assert len(players) + 1 == active['participantCount']
            for field in ('actor', 'id', 'localUserId', 'name'):
                assert len({bot[field] for bot in players}) == len(players)
            for team in teams:
                assert team['count'] == len(team['players'])
                if mode != 'offline_fleet_arcade':
                    continue
                assert len(team['players']) + (team['army'] == 1) == active['participantCount'] // 2
                xy = [spawn_layouts.position_key({'tm': row['spawnTm']}) for row in team['players']]
                assert len(xy) == len(set(xy))
                world_out = active['modeRules']['map']
                if team['army'] == 1:
                    reserved = {spawn_layouts.position_key(p) for rows in world_out['playerNativeSpawnPoints'].values() for p in rows}
                    assert not set(xy) & reserved
            if enabled and requested == 24 and active['participantCount'] == 48:
                bot = next(bot for bot in reversed(players) if len(bot['lineup']) > 1)
                profile = command(store, 'advance_bot', {'battleId': active['id'], 'botId': bot['id'], 'lifeIndex': 0})
                rows = [p for team in profile['activeBattle']['botPlan']['teams'] for p in team['players']]
                next_bot = next(row for row in rows if row['id'] == bot['id'])
                assert next_bot['lifeIndex'] == 1 and not next_bot.get('departed')
                participants = [{'id': p['id'], 'team': team['army'], 'isLocal': False, 'alive': True}
                                for team in teams for p in team['players']]
                participants.append({'id':'player', 'team':1, 'isLocal':True, 'alive':True})
                payload = {'battleId':active['id'], 'participants':participants,
                           'won':True, 'missionTime':120, 'matchCompleted':True}
                if hasattr(store, 'rejoined_battles'):
                    payload['matchCompleted'] = False
                    profile = command(store, 'defer_battle', payload)
                    assert profile['activeBattle'] is None
                    row = store.db.execute('SELECT snapshot FROM pending_battles WHERE id=?', (active['id'],)).fetchone()
                    assert json.loads(row[0])['active']['participantCount'] == 48
                    store.rejoined_battles.add(active['id'])
                    profile = command(store, 'settle_pending_battle', {'battleId':active['id']})
                else:
                    profile = command(store, 'record_battle', payload)
                assert profile['activeBattle'] is None and profile['battleHistory'][-1]['id'] == active['id']
        finally:
            store.db.close()

battle(large, 24, {48})
battle(small, 24, {32})
battle(large, 100, {56})
battle(large, 24, {24,32}, enabled=False)
battle(large, 24, {24,32}, on_disk=False)
battle(large, 24, {24,32}, config_enabled=False)
battle(large, 24, {24,32}, size_enabled=False)
battle(large, 24, {24,32}, mode='offline_aviation_arcade')
import rewards
unit = 'uk_destroyer_tribal'
cls = catalog[unit]['class']
def snapshot(group):
    return {'modeRules': {'group': group}, 'lives': [{'unit': unit}], 'difficulty': 'realistic'}
def quote(active, kind, points, **extra):
    return rewards.quote(active, dict(unit=unit, target=unit, kind=kind, score=points, **extra), catalog)
cfg.write_text('{"enabled":true}')
active = snapshot('fleet')
preview = rewards.hud_quotes(active, catalog)[unit]
cfg.write_text('{"enabled":false}')
for kind, points, expected in [('kill', 30, (2420, 212)), ('severe', 15, (1210, 106))]:
    result = quote(active, kind, points)
    assert result['score'] == points
    assert (result['silver'],result['experience']) == expected, result
    assert preview[kind][cls] == {'silver':expected[0], 'experience':expected[1]}
assert quote(active, 'kill', 15)['silver'] == 1210
assert quote(active, 'kill', 0, severeKillCompletion=True)['experience'] == 0
for group in ('fleet', 'aviation', 'army'):
    stock = snapshot(group)
    hud = rewards.hud_quotes(stock, catalog)[unit]['kill'][cls]
    assert hud == {'silver':161,'experience':35} and hud['silver'] == quote(stock,'kill',30)['silver']
cfg.write_text('{"enabled":true}')
state.write_text('{"enabled":[]}')
disabled = snapshot('fleet')
assert rewards.hud_quotes(disabled, catalog)[unit]['kill'][cls]['silver'] == 161
assert not disabled['navalRewardV1']
print("NAVAL_FLEET_NATIVE_OK")
"""
        for game in (REAL_095, REAL_095P):
            with self.subTest(game=game.name), tempfile.TemporaryDirectory(prefix="wop-naval-fleet-") as td:
                root = Path(td)
                for rel in ("backend", "tools"):
                    shutil.copytree(game / rel, root / rel, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
                (root / "data").mkdir()
                for file in (game / "data").glob("*.json"):
                    shutil.copyfile(file, root / "data" / file.name)
                for rel in ("data/mode-worlds", "data/squadron-rosters"):
                    _copy_if_exists(game / rel, root / rel)
                # Current installations may already have the previous four-file
                # patch. Start from their pinned originals where available.
                backup = game / "work/unified-manager/stock-backups/2.61.0.11"
                for key, rel in compat_patch.FILES.items():
                    if (backup / Path(rel).name).is_file():
                        shutil.copyfile(backup / Path(rel).name, root / rel)
                original_rewards = (root / "backend/rewards.py").read_bytes()
                original_bots = (root / "backend/bots.py").read_bytes()
                original_service = (root / "backend/service.py").read_bytes()
                status = compat_patch.ensure_patches(root)
                self.assertTrue(status["allPatched"])
                self.assertTrue(status["items"]["navalFleet"]["patched"])
                self.assertEqual(compat_patch.ensure_patches(root)["changed"], [])
                result = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c",
                                         "import sys;sys.path.insert(0,'backend');\n" + probe],
                                        cwd=root, capture_output=True, encoding="utf-8", timeout=90)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("NAVAL_FLEET_NATIVE_OK", result.stdout)
                regression = subprocess.run(
                    [sys.executable, "-B", "-X", "utf8", "-m", "unittest",
                     "test_air_bots", "test_spawn_points", "test_battle_awards",
                     "test_reward_multiplier", "test_naval_skill_bonus", "test_talisman", "test_world_target_rewards"],
                    cwd=root / "backend", capture_output=True, encoding="utf-8", timeout=90,
                )
                self.assertEqual(regression.returncode, 0, regression.stdout + regression.stderr)
                reward_path = root / "backend/rewards.py"
                applied_rewards = reward_path.read_bytes()
                reward_path.write_bytes(applied_rewards + b"\n# independent change\n")
                with self.assertRaisesRegex(common.WorkshopError, "其他修改"):
                    compat_patch.restore_patches(root, keep_service_guard=True)
                self.assertTrue(reward_path.read_bytes().endswith(b"# independent change\n"))
                self.assertIn(compat_patch.NAVAL_MARKER.encode(), (root / "backend/bots.py").read_bytes())
                reward_path.write_bytes(applied_rewards)
                compat_patch.restore_patches(root, keep_service_guard=True)
                self.assertEqual((root / "backend/bots.py").read_bytes(), original_bots)
                self.assertTrue(compat_patch.is_service_patched((root / "backend/service.py").read_text("utf-8")))
                self.assertNotIn(compat_patch.NAVAL_MARKER, (root / "backend/service.py").read_text("utf-8"))
                self.assertFalse(compat_patch.patch_status(root)["items"]["navalFleet"]["patched"])
                self.assertTrue(compat_patch.ensure_patches(root)["allPatched"])
                compat_patch.restore_patches(root, keep_service_guard=False)
                self.assertEqual((root / "backend/bots.py").read_bytes(), original_bots)
                self.assertEqual((root / "backend/rewards.py").read_bytes(), original_rewards)
                original_text = original_service.decode("utf-8")
                stock = (original_service if compat_patch.is_service_stock(original_text) else
                         compat_patch.revert_service_patch_text(original_text).replace(
                             "\n", compat_patch._detect_newline(original_service)).encode("utf-8"))
                self.assertEqual((root / "backend/service.py").read_bytes(), stock)

if __name__ == "__main__":
    unittest.main(verbosity=2)
