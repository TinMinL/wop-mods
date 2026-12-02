"""Automated end-to-end tests for wop-script-mod-loader on synthetic 2.61 archives."""
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

LOADER_DIR = Path(__file__).resolve().parents[1]
REAL_GAME_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
sys.path.insert(0, str(LOADER_DIR))

import scriptmod  # noqa: E402


FREE_NOTICE_TPL = """textareaNoTab{
  id:t='offline_free_notice'
  position:t='absolute'
  pos:t='pw-w-2@blockInterval, ph-h-1@buttonHeight-3@blockInterval'
  width:t='0.72pw'
  text-align:t='right'
  text:t='本游戏完全免费，如果你付费了，那么就是你被骗了。'
}
"""

SETTINGS_NUT = """// synthetic settings.nut
let tpl = "%gui/offline/free_notice.tpl"
let obj = findObject("wnd_frame")
notice.show(true)
"""


def _build_vromfs(root: Path, files: dict[str, bytes], out_path: Path, trailer: bytes, version=(2, 61, 0, 11)):
    BinFile, PlatformType, VromfsFile = scriptmod._load_codecs(root)
    with tempfile.TemporaryDirectory(prefix="sm-test-vrom-") as tmp:
        src = Path(tmp) / "src"
        src.mkdir()
        for rel, data in files.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        raw = io.BytesIO()
        VromfsFile.pack_into(src, raw)
        size = raw.tell()
        raw.seek(0)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("wb") as stream:
            BinFile.pack_into(raw, stream, PlatformType.PC, version, True, True, size)
            stream.write(trailer)


def _unpack_vromfs_member(root: Path, archive_path: Path, member_posix: str) -> bytes | None:
    BinFile, _, VromfsFile = scriptmod._load_codecs(root)
    with BinFile(archive_path) as packed:
        with VromfsFile(packed) as arc:
            for m in arc.meta.names_data:
                if m.as_posix() == member_posix:
                    buf = io.BytesIO()
                    arc.unpack_into(m, buf)
                    return buf.getvalue()
    return None


def _make_sample_ailist(game_root: Path) -> bytes:
    text = """
selector{
  name:t="missionFighter"
  selectStrategy:t="ordered"
  reaction{
    event:t="groundAhead"
    turnToEvasiveDir{
    }
  }
  selector{
    selectStrategy:t="ordered"
    name:t="inner_a"
  }
  reaction{
    event:t="regularCheck"
  }
  selector{
    selectStrategy:t="ordered"
    name:t="inner_b"
  }
}
parallel{
  name:t="shipBot"
  shipSail{
  }
}
"""
    root_node = scriptmod.parse_blk_text(text)
    return scriptmod.serialize_ordered_blk(root_node, 1, game_root)


class ScriptModLoaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wop_sm_test_"))
        self.game_root = self.tmp / "game_root"
        (self.game_root / "client").mkdir(parents=True)
        (self.game_root / "data/client-base/2.61.0.11").mkdir(parents=True)
        (self.game_root / "tools").mkdir(parents=True)

        shutil.copyfile(
            REAL_GAME_ROOT / "tools/free_notice_policy.py",
            self.game_root / "tools/free_notice_policy.py",
        )

        self.trailer_game = b"GAME_TRAILER_" + bytes(range(243))
        self.trailer_gui = b"GUI_TRAILER__" + bytes(range(243))
        self.trailer_aces = b"ACES_TRAILER_" + bytes(range(243))

        self.orig_wt_init = b"options no_aot\nrequire %appGame.es.unit_spawn_and_route\n"
        self.orig_aidir = b"// aidirector\nfunction tick() {\n  return\n}\n"
        self.orig_units_blk = b'import:t="%wtlibs/templates/essentials.blk"\nbase_unit{\n  wtoffline_ai__enabled:b=no\n}\n'
        self.orig_ailist = _make_sample_ailist(REAL_GAME_ROOT)

        _build_vromfs(
            REAL_GAME_ROOT,
            {"game/wt_init.das": self.orig_wt_init},
            self.game_root / "client/game.vromfs.bin",
            self.trailer_game,
        )
        _build_vromfs(
            REAL_GAME_ROOT,
            {
                "gui/offline/free_notice.tpl": FREE_NOTICE_TPL.encode("utf-8"),
                "scripts/offline/settings.nut": SETTINGS_NUT.encode("utf-8"),
                "scripts/offline/aidirector.nut": self.orig_aidir,
            },
            self.game_root / "client/gui.vromfs.bin",
            self.trailer_gui,
        )
        _build_vromfs(
            REAL_GAME_ROOT,
            {
                "wtlibs/templates/units.blk": self.orig_units_blk,
                "gamedata/ai/ailist.blk": self.orig_ailist,
            },
            self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin",
            self.trailer_aces,
        )
        shutil.copyfile(
            self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin",
            self.game_root / "client/aces.vromfs.bin",
        )

        self.orig_game_sha = scriptmod.sha256_file(self.game_root / "client/game.vromfs.bin")
        self.orig_gui_sha = scriptmod.sha256_file(self.game_root / "client/gui.vromfs.bin")
        self.orig_base_aces_sha = scriptmod.sha256_file(
            self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin"
        )
        cb = {
            "clientVersion": "2.61.0.11",
            "gameSHA256": self.orig_game_sha,
            "guiSHA256": self.orig_gui_sha,
            "acesSHA256": self.orig_base_aces_sha,
            "modsFingerprint": "clean-test",
            "resourceBuild": {
                "schemaVersion": 1,
                "clientVersion": "2.61.0.11",
                "baseAcesArchive": "data/client-base/2.61.0.11/aces.vromfs.bin",
                "baseAcesSHA256": self.orig_base_aces_sha,
            },
        }
        scriptmod.atomic_write_json(self.game_root / "data/client-build.json", cb)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _create_test_mod(
        self,
        mod_id: str,
        *,
        priority: int,
        das_name: str,
        nut_name: str,
        unit_comp: str,
        tree_name: str,
        extra_add: list | None = None,
        extra_patches: list | None = None,
    ) -> Path:
        mod_dir = self.tmp / f"src_{mod_id}"
        (mod_dir / "config").mkdir(parents=True)
        (mod_dir / "files/game").mkdir(parents=True)
        (mod_dir / "files/gui").mkdir(parents=True)
        (mod_dir / "files/aces").mkdir(parents=True)

        (mod_dir / "config/defaults.json").write_text(
            json.dumps({"enabled": True, "mod": mod_id}, indent=2), encoding="utf-8"
        )
        (mod_dir / f"files/game/{das_name}.das").write_text(
            f"// {mod_id} das\n", encoding="utf-8"
        )
        (mod_dir / f"files/gui/{nut_name}.nut").write_text(
            f"// {mod_id} nut\n", encoding="utf-8"
        )
        (mod_dir / f"files/aces/{tree_name}.blk").write_text(
            f'selector{{\n  name:t="{tree_name}"\n  selectStrategy:t="ordered"\n  flyToPos{{\n    speed:r=300.0\n  }}\n}}\n',
            encoding="utf-8",
        )

        manifest = {
            "schemaVersion": 1,
            "id": mod_id,
            "name": f"Test {mod_id}",
            "version": "1.0.0",
            "clientVersion": "2.61.0.11",
            "priority": priority,
            "runtimeConfig": {"source": "config/defaults.json", "targetName": f"{mod_id}.json"},
            "addFiles": [
                {
                    "archive": "game",
                    "source": f"files/game/{das_name}.das",
                    "target": f"game/es/{das_name}.das",
                },
                {
                    "archive": "gui",
                    "source": f"files/gui/{nut_name}.nut",
                    "target": f"scripts/offline/{nut_name}.nut",
                },
            ]
            + (extra_add or []),
            "textPatches": [
                {
                    "archive": "game",
                    "target": "game/wt_init.das",
                    "mode": "append",
                    "content": f"require %appGame.es.{das_name}\n",
                },
                {
                    "archive": "gui",
                    "target": "scripts/offline/aidirector.nut",
                    "mode": "insert_after",
                    "anchor": "function tick() {\n",
                    "content": f"  // hook {mod_id}\n",
                },
                {
                    "archive": "aces",
                    "target": "wtlibs/templates/units.blk",
                    "mode": "insert_after",
                    "anchor": "  wtoffline_ai__enabled:b=no\n",
                    "content": f"  {unit_comp}:b=no\n",
                },
            ]
            + (extra_patches or []),
            "blkAppendBlocks": [
                {
                    "archive": "aces",
                    "target": "gamedata/ai/ailist.blk",
                    "source": f"files/aces/{tree_name}.blk",
                }
            ],
        }
        (mod_dir / "script_mod.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return mod_dir

    def test_1_baseline_init_and_idempotence(self):
        first = scriptmod.init_baseline(self.game_root)
        self.assertTrue(first["initialized"])
        second = scriptmod.init_baseline(self.game_root)
        self.assertFalse(second["initialized"])
        self.assertTrue(second["alreadyExists"])
        self.assertEqual(second["baseline"]["gameSHA256"], self.orig_game_sha)
        self.assertEqual(second["baseline"]["guiSHA256"], self.orig_gui_sha)
        self.assertEqual(second["baseline"]["baseAcesSHA256"], self.orig_base_aces_sha)

    def test_2_validate_project_skeletons(self):
        for rel in (
            "projects/air-wingman-ac8-mod/package/air_wingman_ac8",
            "projects/naval-ai-overhaul-mod/package/naval_ai_overhaul",
        ):
            res = scriptmod.validate_command(LOADER_DIR / rel)
            self.assertTrue(res["valid"])

    def test_3_multi_mod_stacking_selective_disable_and_restore_all(self):
        air_dir = self._create_test_mod(
            "test_air",
            priority=100,
            das_name="mod_air_wingman",
            nut_name="mod_air_wingman",
            unit_comp="wtoffline_wingman__active",
            tree_name="offlineAirWingmanFormation",
        )
        naval_dir = self._create_test_mod(
            "test_naval",
            priority=110,
            das_name="mod_naval_ai",
            nut_name="mod_naval_ai",
            unit_comp="wtoffline_naval_ai__active",
            tree_name="offlineShipBot",
        )
        scriptmod.install_mod(self.game_root, air_dir)
        scriptmod.install_mod(self.game_root, naval_dir)
        scriptmod.enable_mod(self.game_root, "test_air", no_process_check=True, skip_v16_rebuild=True)
        scriptmod.enable_mod(self.game_root, "test_naval", no_process_check=True, skip_v16_rebuild=True)

        # Verify both mods exist across game, gui, aces, and runtime configs
        self.assertTrue((self.game_root / "work/mod-runtime/script-mods/test_air.json").is_file())
        self.assertTrue((self.game_root / "work/mod-runtime/script-mods/test_naval.json").is_file())

        wt_init = _unpack_vromfs_member(REAL_GAME_ROOT, self.game_root / "client/game.vromfs.bin", "game/wt_init.das").decode("utf-8")
        self.assertIn("require %appGame.es.mod_air_wingman", wt_init)
        self.assertIn("require %appGame.es.mod_naval_ai", wt_init)
        self.assertIsNotNone(_unpack_vromfs_member(REAL_GAME_ROOT, self.game_root / "client/game.vromfs.bin", "game/es/mod_air_wingman.das"))
        self.assertIsNotNone(_unpack_vromfs_member(REAL_GAME_ROOT, self.game_root / "client/game.vromfs.bin", "game/es/mod_naval_ai.das"))

        aidir = _unpack_vromfs_member(REAL_GAME_ROOT, self.game_root / "client/gui.vromfs.bin", "scripts/offline/aidirector.nut").decode("utf-8")
        self.assertIn("// hook test_air", aidir)
        self.assertIn("// hook test_naval", aidir)

        base_aces = self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin"
        units_blk = _unpack_vromfs_member(REAL_GAME_ROOT, base_aces, "wtlibs/templates/units.blk").decode("utf-8")
        self.assertIn("wtoffline_wingman__active:b=no", units_blk)
        self.assertIn("wtoffline_naval_ai__active:b=no", units_blk)

        ailist_raw = _unpack_vromfs_member(REAL_GAME_ROOT, base_aces, "gamedata/ai/ailist.blk")
        _, ailist_tree = scriptmod.parse_ordered_blk(ailist_raw, REAL_GAME_ROOT)
        labels = [c.label() for c in ailist_tree.children]
        self.assertEqual(labels, ["selector:missionFighter", "parallel:shipBot", "selector:offlineAirWingmanFormation", "selector:offlineShipBot"])

        verified = scriptmod.verify_installation(self.game_root)
        self.assertTrue(verified["verified"])

        # Selective disable of test_air preserves test_naval cleanly
        scriptmod.disable_mod(self.game_root, "test_air", no_process_check=True, skip_v16_rebuild=True)
        self.assertFalse((self.game_root / "work/mod-runtime/script-mods/test_air.json").exists())
        self.assertTrue((self.game_root / "work/mod-runtime/script-mods/test_naval.json").is_file())
        wt_init_after = _unpack_vromfs_member(REAL_GAME_ROOT, self.game_root / "client/game.vromfs.bin", "game/wt_init.das").decode("utf-8")
        self.assertNotIn("mod_air_wingman", wt_init_after)
        self.assertIn("mod_naval_ai", wt_init_after)
        ailist_after = _unpack_vromfs_member(REAL_GAME_ROOT, base_aces, "gamedata/ai/ailist.blk")
        _, tree_after = scriptmod.parse_ordered_blk(ailist_after, REAL_GAME_ROOT)
        self.assertEqual([c.label() for c in tree_after.children], ["selector:missionFighter", "parallel:shipBot", "selector:offlineShipBot"])

        # Restore all restores exact byte-for-byte SHA256 hashes
        scriptmod.restore_all(self.game_root, no_process_check=True, skip_v16_rebuild=True)
        self.assertEqual(scriptmod.sha256_file(self.game_root / "client/game.vromfs.bin"), self.orig_game_sha)
        self.assertEqual(scriptmod.sha256_file(self.game_root / "client/gui.vromfs.bin"), self.orig_gui_sha)
        self.assertEqual(scriptmod.sha256_file(base_aces), self.orig_base_aces_sha)
        self.assertFalse((self.game_root / "work/mod-runtime/script-mods/test_naval.json").exists())
        cb_after = json.loads((self.game_root / "data/client-build.json").read_text("utf-8"))
        self.assertEqual(cb_after["gameSHA256"], self.orig_game_sha)
        self.assertEqual(cb_after["guiSHA256"], self.orig_gui_sha)
        self.assertEqual(cb_after["resourceBuild"]["baseAcesSHA256"], self.orig_base_aces_sha)
        self.assertTrue(scriptmod.verify_installation(self.game_root)["verified"])

    def test_4_safety_rejections(self):
        # Protected free-notice file rejection
        bad_notice = self.tmp / "bad_notice"
        bad_notice.mkdir()
        (bad_notice / "script_mod.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "id": "bad_notice",
                    "name": "Bad",
                    "version": "1.0",
                    "clientVersion": "2.61.0.11",
                    "textPatches": [
                        {
                            "archive": "gui",
                            "target": "gui/offline/free_notice.tpl",
                            "mode": "append",
                            "content": "// nope",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        with self.assertRaises(scriptmod.ScriptModError):
            scriptmod.validate_command(bad_notice)

        # Uppercase / path traversal rejection
        bad_path = self.tmp / "bad_path"
        (bad_path / "files").mkdir(parents=True)
        (bad_path / "files/a.das").write_text("x", encoding="utf-8")
        for target in ("game/UpperCase.das", "../escape.das"):
            (bad_path / "script_mod.json").write_text(
                json.dumps(
                    {
                        "schemaVersion": 1,
                        "id": "bad_path",
                        "name": "BadPath",
                        "version": "1.0",
                        "clientVersion": "2.61.0.11",
                        "addFiles": [{"archive": "game", "source": "files/a.das", "target": target}],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(scriptmod.ScriptModError):
                scriptmod.validate_command(bad_path)

        # Missing anchor & duplicate addFiles rejection without mutating baseline
        m1 = self._create_test_mod(
            "mod_one",
            priority=10,
            das_name="shared_one",
            nut_name="shared_one",
            unit_comp="comp_one",
            tree_name="treeOne",
            extra_add=[{"archive": "game", "source": "files/game/shared_one.das", "target": "game/es/collide.das"}],
        )
        m2 = self._create_test_mod(
            "mod_two",
            priority=20,
            das_name="shared_two",
            nut_name="shared_two",
            unit_comp="comp_two",
            tree_name="treeTwo",
            extra_add=[{"archive": "game", "source": "files/game/shared_two.das", "target": "game/es/collide.das"}],
        )
        scriptmod.install_mod(self.game_root, m1)
        scriptmod.install_mod(self.game_root, m2)
        scriptmod.enable_mod(self.game_root, "mod_one", no_process_check=True, skip_v16_rebuild=True)
        with self.assertRaises(scriptmod.ScriptModError):
            scriptmod.enable_mod(self.game_root, "mod_two", no_process_check=True, skip_v16_rebuild=True)

        bad_anchor = self._create_test_mod(
            "bad_anchor",
            priority=30,
            das_name="bad_anc",
            nut_name="bad_anc",
            unit_comp="comp_bad",
            tree_name="treeBad",
            extra_patches=[
                {
                    "archive": "game",
                    "target": "game/wt_init.das",
                    "mode": "insert_after",
                    "anchor": "THIS_ANCHOR_DOES_NOT_EXIST",
                    "content": "// x\n",
                }
            ],
        )
        scriptmod.install_mod(self.game_root, bad_anchor)
        with self.assertRaises(scriptmod.ScriptModError):
            scriptmod.enable_mod(self.game_root, "bad_anchor", no_process_check=True, skip_v16_rebuild=True)

    def test_5_pack_zip_single_layer(self):
        pkg = LOADER_DIR / "projects/air-wingman-ac8-mod/package/air_wingman_ac8"
        out_zip = self.tmp / "air_wingman_ac8.zip"
        res = scriptmod.pack_mod(pkg, out_zip)
        self.assertTrue(out_zip.is_file())
        self.assertGreater(res["files"], 0)
        with zipfile.ZipFile(out_zip, "r") as zf:
            self.assertIn("script_mod.json", zf.namelist())
        self.assertTrue(scriptmod.validate_command(out_zip)["valid"])

    def test_6_cmd_wrappers_crlf_and_ascii(self):
        cmds = list(LOADER_DIR.glob("*.cmd"))
        expected = {
            "scriptmod_status.cmd",
            "scriptmod_enable.cmd",
            "scriptmod_disable.cmd",
            "scriptmod_restore_all.cmd",
            "ScriptModManager-Admin.cmd",
            "ScriptModManager.cmd",
        }
        self.assertEqual({c.name for c in cmds}, expected)
        for cmd in cmds:
            self.assertTrue(cmd.name.isascii(), f"Non-ASCII filename: {cmd.name}")
            raw = cmd.read_bytes()
            raw.decode("ascii")  # must be pure ASCII
            self.assertIn(b"\r\n", raw, f"{cmd.name} missing CRLF")
            stripped = raw.replace(b"\r\n", b"")
            self.assertNotIn(b"\n", stripped, f"{cmd.name} has bare LF")
            self.assertNotIn(b"\r", stripped, f"{cmd.name} has bare CR")

    def test_7_readonly_real_261_ailist_blk_roundtrip(self):
        base_aces = REAL_GAME_ROOT / "data/client-base/2.61.0.11/aces.vromfs.bin"
        if not base_aces.is_file():
            self.skipTest("Real base aces archive missing")
        raw = _unpack_vromfs_member(REAL_GAME_ROOT, base_aces, "gamedata/ai/ailist.blk")
        self.assertIsNotNone(raw)
        kind, orig_tree = scriptmod.parse_ordered_blk(raw, REAL_GAME_ROOT)
        self.assertEqual(kind, 1)  # FAT BLK 0x01
        snippet = scriptmod.parse_blk_text(
            'selector{\n  name:t="offlineAirWingmanFormation"\n  selectStrategy:t="ordered"\n  flyToPos{\n    speed:r=350.0\n  }\n}\n'
            'parallel{\n  name:t="offlineShipBot"\n  shipSail{\n  }\n}\n'
        )
        merged = scriptmod.OrderedNode(
            orig_tree.block_type,
            orig_tree.parameters,
            orig_tree.children + snippet.children,
        )
        encoded = scriptmod.serialize_ordered_blk(merged, kind, REAL_GAME_ROOT)
        kind2, roundtrip = scriptmod.parse_ordered_blk(encoded, REAL_GAME_ROOT)
        self.assertEqual(kind2, 1)
        self.assertEqual(len(roundtrip.children), len(orig_tree.children) + 2)
        self.assertEqual(roundtrip.children[: len(orig_tree.children)], orig_tree.children)
        self.assertEqual(roundtrip.children[-2].label(), "selector:offlineAirWingmanFormation")
        self.assertEqual(roundtrip.children[-1].label(), "parallel:offlineShipBot")

    def test_8_version_ranges_fallback_anchors_and_check_compat(self):
        # 1. Version range / wildcard matching
        self.assertTrue(scriptmod.version_matches("2.61.0.11", "2.61.0.11"))
        self.assertTrue(scriptmod.version_matches("2.61.*", "2.61.0.11"))
        self.assertTrue(scriptmod.version_matches("2.*", "2.63.1.0"))
        self.assertTrue(scriptmod.version_matches("*", "3.0.0.1"))
        self.assertTrue(scriptmod.version_matches(">=2.61.0.0 <3.0.0", "2.61.0.11"))
        self.assertTrue(scriptmod.version_matches(">=2.61.0.0 <3.0.0", "2.70.0.5"))
        self.assertFalse(scriptmod.version_matches(">=2.61.0.0 <2.62.0.0", "2.62.0.0"))
        self.assertFalse(scriptmod.version_matches("2.61.*", "2.62.0.1"))

        # 2. Fallback anchors + skipIfPresent + optional + check-compat dry-run
        resilient = self.tmp / "resilient_mod"
        (resilient / "files/game").mkdir(parents=True)
        (resilient / "files/game/mod_resilient.das").write_text("// resilient\n", encoding="utf-8")
        manifest = {
            "schemaVersion": 1,
            "id": "resilient_mod",
            "name": "Resilient Mod",
            "version": "1.0.0",
            "clientVersion": ">=2.61.0.0 <3.0.0",
            "addFiles": [
                {
                    "archive": "game",
                    "source": "files/game/mod_resilient.das",
                    "target": "game/es/mod_resilient.das",
                }
            ],
            "textPatches": [
                {
                    "archive": "game",
                    "target": "game/wt_init.das",
                    "mode": "insert_after",
                    "anchors": [
                        "nonexistent_future_anchor\n",
                        "require %appGame.es.unit_spawn_and_route\n",
                    ],
                    "skipIfPresent": "mod_resilient",
                    "content": "require %appGame.es.mod_resilient\n",
                },
                {
                    "archive": "gui",
                    "target": "scripts/offline/aidirector.nut",
                    "mode": "insert_after",
                    "anchor": "MISSING_OPTIONAL_HOOK",
                    "optional": True,
                    "content": "// optional\n",
                },
            ],
        }
        (resilient / "script_mod.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        compat = scriptmod.check_compat(self.game_root, resilient)
        self.assertTrue(compat["compatible"])
        self.assertTrue(compat["versionCompatible"])
        self.assertEqual(compat["textPatches"][0]["matchedAnchorIndex"], 1)
        self.assertEqual(compat["textPatches"][1]["status"], "skipped_optional")
        # check-compat must remain strictly read-only
        self.assertFalse((self.game_root / "work/script-mod-runtime").exists())

        scriptmod.install_mod(self.game_root, resilient)
        scriptmod.enable_mod(self.game_root, "resilient_mod", no_process_check=True, skip_v16_rebuild=True)
        wt_init = _unpack_vromfs_member(REAL_GAME_ROOT, self.game_root / "client/game.vromfs.bin", "game/wt_init.das").decode("utf-8")
        self.assertIn("require %appGame.es.mod_resilient", wt_init)

        # Broken required anchor reports compatible=False cleanly
        broken = self.tmp / "broken_mod"
        broken.mkdir()
        (broken / "script_mod.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "id": "broken_mod",
                    "name": "Broken",
                    "version": "1.0.0",
                    "clientVersion": "2.61.*",
                    "textPatches": [
                        {
                            "archive": "game",
                            "target": "game/wt_init.das",
                            "mode": "insert_after",
                            "anchors": ["NEVER_MATCH_A", "NEVER_MATCH_B"],
                            "content": "// x\n",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        bad_compat = scriptmod.check_compat(self.game_root, broken)
        self.assertFalse(bad_compat["compatible"])
        self.assertFalse(bad_compat["textPatches"][0]["ok"])

    def test_9_inventory_and_project_discovery(self):
        projects_dir = self.tmp / "projects"
        pkg_dir = projects_dir / "demo-project" / "package" / "local_demo"
        (pkg_dir / "config").mkdir(parents=True)
        (pkg_dir / "files/game").mkdir(parents=True)
        (pkg_dir / "config/defaults.json").write_text('{"enabled": true, "mode": 1}\n', encoding="utf-8")
        (pkg_dir / "files/game/mod_local_demo.das").write_text("// local demo\n", encoding="utf-8")
        manifest = {
            "schemaVersion": 1,
            "id": "local_demo",
            "name": "Local Demo Mod",
            "version": "1.0.0",
            "clientVersion": "2.61.*",
            "priority": 120,
            "description": "Demo description",
            "runtimeConfig": {"source": "config/defaults.json", "targetName": "local_demo.json"},
            "addFiles": [
                {
                    "archive": "game",
                    "source": "files/game/mod_local_demo.das",
                    "target": "game/es/mod_local_demo.das",
                }
            ],
            "textPatches": [
                {
                    "archive": "game",
                    "target": "game/wt_init.das",
                    "mode": "append",
                    "content": "require %appGame.es.mod_local_demo\n",
                }
            ],
        }
        manifest_path = pkg_dir / "script_mod.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        dist_zip = projects_dir / "demo-project" / "dist" / "local_demo_v1.0.0.zip"
        scriptmod.pack_mod(pkg_dir, dist_zip)

        # 1. Read-only discovery before install
        inv0 = scriptmod.inventory_report(self.game_root, projects_dir=projects_dir)
        self.assertFalse(inv0["baselineInitialized"])
        self.assertEqual(inv0["enabledCount"], 0)
        self.assertEqual(inv0["installedCount"], 0)
        self.assertEqual(len(inv0["mods"]), 1)
        m0 = inv0["mods"][0]
        self.assertEqual(m0["id"], "local_demo")
        self.assertFalse(m0["installed"])
        self.assertFalse(m0["enabled"])
        self.assertEqual(m0["statusText"], "本地项目(未安装)")
        self.assertEqual(Path(m0["localZipPath"]).resolve(), dist_zip.resolve())
        self.assertTrue(m0["versionCompatible"])
        self.assertTrue(m0["hasRuntimeConfig"])
        self.assertFalse(m0["runtimeConfigExists"])
        self.assertFalse((self.game_root / "work/script-mod-runtime").exists())

        # 2. Install & enable
        scriptmod.install_mod(self.game_root, pkg_dir)
        scriptmod.enable_mod(self.game_root, "local_demo", no_process_check=True, skip_v16_rebuild=True)
        inv1 = scriptmod.inventory_report(self.game_root, projects_dir=projects_dir)
        m1 = inv1["mods"][0]
        self.assertTrue(inv1["baselineInitialized"])
        self.assertEqual(inv1["enabledCount"], 1)
        self.assertTrue(m1["installed"])
        self.assertTrue(m1["enabled"])
        self.assertEqual(m1["statusText"], "已启用")
        self.assertTrue(m1["runtimeConfigExists"])
        self.assertFalse(m1["hasLocalUpdate"])

        # 3. Bump local project version -> hasLocalUpdate=True
        manifest["version"] = "1.1.0"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        inv2 = scriptmod.inventory_report(self.game_root, projects_dir=projects_dir)
        m2 = inv2["mods"][0]
        self.assertTrue(m2["hasLocalUpdate"])
        self.assertEqual(m2["installedVersion"], "1.0.0")
        self.assertEqual(m2["localVersion"], "1.1.0")

        # 4. CLI subprocess invocation
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(LOADER_DIR / "scriptmod.py"),
                "--root",
                str(self.game_root),
                "inventory",
                "--projects-dir",
                str(projects_dir),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        cli_inv = json.loads(proc.stdout)
        self.assertEqual(cli_inv["mods"][0]["id"], "local_demo")

    def test_10_gui_ps1_bom_and_powershell_ast_parse(self):
        ps1 = LOADER_DIR / "ScriptModManager.ps1"
        self.assertTrue(ps1.is_file())
        raw = ps1.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "ScriptModManager.ps1 must have UTF-8 BOM for PS 5.1")
        raw.decode("utf-8-sig")

        ps_cmd = (
            "$tokens = $null; $errors = $null; "
            "$null = [System.Management.Automation.Language.Parser]::ParseFile("
            f"'{str(ps1)}', [ref]$tokens, [ref]$errors); "
            "if ($errors.Count -gt 0) { "
            "$errors | ForEach-Object { Write-Error ($_.Extent.StartLineNumber.ToString() + ': ' + $_.Message) }; "
            "exit 1 }"
        )
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"PowerShell AST parse failed:\n{proc.stdout}\n{proc.stderr}")

    def test_11_in_memory_vromfs_byte_parity(self):
        import os

        _, _, VromfsFile = scriptmod._load_codecs(REAL_GAME_ROOT)
        sample_members = {
            "nm": b"\x00\x01\x02\x03nm_dummy",
            "a.txt": b"",
            "dir/b.das": b"1234567890abcdef",  # exact 16 bytes
            "dir/c.nut": b"1234567890abcdefX",  # 17 bytes -> alignment pad
            "dir/sub/d.blk": b"block{\n  x:i=1\n}\n",
            "file.ext": b"overlap-name-order-check",
            "file/child.txt": b"sub-child",
        }
        src_dir = self.tmp / "parity_src"
        for rel, data in sample_members.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)

        ref_buf = io.BytesIO()
        VromfsFile.pack_into(src_dir, ref_buf)
        mem_bytes = scriptmod._pack_vromfs_in_memory(sample_members)
        self.assertEqual(mem_bytes, ref_buf.getvalue())

        # Also check non-16-byte last member and empty-dir edge
        extra_members = dict(sample_members)
        extra_members["zzz_odd.bin"] = b"12345"
        p_odd = src_dir / "zzz_odd.bin"
        p_odd.write_bytes(b"12345")
        ref_buf2 = io.BytesIO()
        VromfsFile.pack_into(src_dir, ref_buf2)
        self.assertEqual(scriptmod._pack_vromfs_in_memory(extra_members), ref_buf2.getvalue())

    def test_12_batch_enable_disable_and_progress_stream(self):
        import os

        m1 = self._create_test_mod(
            "batch_a",
            priority=10,
            das_name="mod_batch_a",
            nut_name="mod_batch_a",
            unit_comp="comp_batch_a",
            tree_name="treeBatchA",
        )
        m2 = self._create_test_mod(
            "batch_b",
            priority=20,
            das_name="mod_batch_b",
            nut_name="mod_batch_b",
            unit_comp="comp_batch_b",
            tree_name="treeBatchB",
        )
        env = dict(os.environ)
        env["SCRIPTMOD_PROGRESS"] = "1"
        p_inst = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(LOADER_DIR / "scriptmod.py"),
                "--root",
                str(self.game_root),
                "install",
                str(m1),
                str(m2),
                "--enable",
                "--no-process-check",
                "--skip-v16-rebuild",
            ],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(p_inst.returncode, 0, p_inst.stderr)
        self.assertIn("[progress]", p_inst.stderr)
        res_inst = json.loads(p_inst.stdout)
        self.assertEqual(res_inst["applied"]["enabled"], ["batch_a", "batch_b"])

        p_dis = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(LOADER_DIR / "scriptmod.py"),
                "--root",
                str(self.game_root),
                "disable",
                "batch_a",
                "batch_b",
                "--no-process-check",
                "--skip-v16-rebuild",
            ],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(p_dis.returncode, 0, p_dis.stderr)
        self.assertIn("[progress]", p_dis.stderr)
        res_dis = json.loads(p_dis.stdout)
        self.assertEqual(res_dis["enabled"], [])
        self.assertEqual(scriptmod.sha256_file(self.game_root / "client/game.vromfs.bin"), self.orig_game_sha)
        self.assertEqual(scriptmod.sha256_file(self.game_root / "client/gui.vromfs.bin"), self.orig_gui_sha)

    def test_13_v16_rebuild_failure_retry_and_verify_guard(self):
        counter_path = self.tmp / "rebuild_calls.txt"
        rebuild_script = self.game_root / "tools/rebuild_mod_resources.py"
        rebuild_script.write_text(
            f"""import hashlib, json, shutil, sys
from pathlib import Path
counter = Path({repr(str(counter_path))})
count = int(counter.read_text("utf-8")) + 1 if counter.is_file() else 1
counter.write_text(str(count), encoding="utf-8")
if count == 1:
    sys.stderr.write("simulated v1.6 rebuild failure\\n")
    raise SystemExit(1)
root = Path(__file__).resolve().parents[1]
cb_path = root / "data/client-build.json"
cb = json.loads(cb_path.read_text("utf-8"))
base_aces = root / cb["resourceBuild"]["baseAcesArchive"]
live_aces = root / "client/aces.vromfs.bin"
shutil.copyfile(base_aces, live_aces)
cb["acesSHA256"] = hashlib.sha256(live_aces.read_bytes()).hexdigest()
cb["modsFingerprint"] = f"rebuilt-pass-{{count}}"
cb_path.write_text(json.dumps(cb, indent=2) + "\\n", encoding="utf-8")
print(json.dumps({{"rebuilt": True, "calls": count}}))
""",
            encoding="utf-8",
        )

        mod_dir = self._create_test_mod(
            "retry_aces",
            priority=100,
            das_name="mod_retry_aces",
            nut_name="mod_retry_aces",
            unit_comp="wtoffline_retry__enabled",
            tree_name="offlineRetryTree",
        )
        scriptmod.install_mod(self.game_root, mod_dir)

        # 1st attempt: v1.6 rebuild fails -> must raise, leave scriptmod-pending, and block verify
        with self.assertRaises(scriptmod.ScriptModError):
            scriptmod.enable_mod(self.game_root, "retry_aces", no_process_check=True, skip_v16_rebuild=False)
        self.assertEqual(counter_path.read_text("utf-8"), "1")
        cb_mid = json.loads((self.game_root / "data/client-build.json").read_text("utf-8"))
        self.assertEqual(cb_mid["modsFingerprint"], "scriptmod-pending")
        self.assertEqual(scriptmod.sha256_file(self.game_root / "client/aces.vromfs.bin"), self.orig_base_aces_sha)
        with self.assertRaises(scriptmod.ScriptModError):
            scriptmod.verify_installation(self.game_root)

        # 2nd attempt (retry): must NOT skip v1.6 rebuild!
        res = scriptmod.enable_mod(self.game_root, "retry_aces", no_process_check=True, skip_v16_rebuild=False)
        self.assertEqual(counter_path.read_text("utf-8"), "2")
        self.assertEqual(res["enabled"], ["retry_aces"])
        self.assertTrue(res["v16Rebuild"]["rebuilt"])

        # Live client/aces.vromfs.bin now reflects mod changes and matches client-build.json
        live_aces = self.game_root / "client/aces.vromfs.bin"
        self.assertNotEqual(scriptmod.sha256_file(live_aces), self.orig_base_aces_sha)
        ailist_raw = _unpack_vromfs_member(REAL_GAME_ROOT, live_aces, "gamedata/ai/ailist.blk")
        _, ailist_tree = scriptmod.parse_ordered_blk(ailist_raw, REAL_GAME_ROOT)
        self.assertIn("selector:offlineRetryTree", [c.label() for c in ailist_tree.children])

        verified = scriptmod.verify_installation(self.game_root)
        self.assertTrue(verified["verified"])
        self.assertTrue(verified["acesVerified"])

    def test_14_defer_then_apply_retries_rebuild(self):
        pkg = self._create_test_mod("deferred_aces", priority=100, das_name="mod_defer",
                                    nut_name="mod_defer", unit_comp="defer__enabled", tree_name="deferTree")
        scriptmod.install_mod(self.game_root, pkg)
        tool = self.game_root / "tools/rebuild_mod_resources.py"
        tool.write_text("raise SystemExit(17)\n", encoding="utf-8")
        result = scriptmod.enable_mod(self.game_root, "deferred_aces", skip_v16_rebuild=True)
        self.assertTrue(result["v16RebuildPending"])
        with self.assertRaisesRegex(scriptmod.ScriptModError, "scriptmod-pending"):
            scriptmod.verify_installation(self.game_root)
        with self.assertRaisesRegex(scriptmod.ScriptModError, "exit=17"):
            scriptmod.enable_mod(self.game_root, "deferred_aces")

    def test_15_verify_rejects_missing_live_archive(self):
        (self.game_root / "client/aces.vromfs.bin").unlink()
        with self.assertRaisesRegex(scriptmod.ScriptModError, "client/aces.vromfs.bin"):
            scriptmod.verify_installation(self.game_root)

    def test_16_upgrade_fills_only_missing_configuration_keys(self):
        pkg = self.tmp / "cfg_pkg"
        pkg.mkdir()
        manifest = {"id": "cfg", "runtimeConfig": {"source": "defaults.json"}}
        template = {"rally": {"enableSafeTeleport": True, "cooldown": 12}, "count": 3, "new": 42}
        scriptmod.atomic_write_json(pkg / "defaults.json", template)
        dest = self.game_root / scriptmod.RUNTIME_CONFIG_DIR / "cfg.json"
        scriptmod.atomic_write_json(dest, {"rally": {"enableSafeTeleport": False}, "count": 1, "custom": []})
        scriptmod._sync_runtime_configs(self.game_root, [(manifest, pkg)])
        preserved = {"rally": {"enableSafeTeleport": False, "cooldown": 12}, "count": 1, "new": 42, "custom": []}
        self.assertEqual(json.loads(dest.read_text("utf-8")), preserved)
        stamp = dest.stat().st_mtime_ns
        scriptmod._sync_runtime_configs(self.game_root, [(manifest, pkg)])
        self.assertEqual(dest.stat().st_mtime_ns, stamp)

    def test_17_optional_missing_target_skips_cleanly_in_compat_and_apply(self):
        pkg_opt = self._create_test_mod(
            "opt_missing",
            priority=100,
            das_name="mod_opt_m",
            nut_name="mod_opt_m",
            unit_comp="optm__enabled",
            tree_name="optMissingTree",
            extra_patches=[
                {
                    "archive": "game",
                    "target": "game/es/does_not_exist.das",
                    "mode": "replace_exact",
                    "anchors": ["foo", "bar"],
                    "skipIfPresent": "baz",
                    "optional": True,
                    "content": "baz",
                }
            ],
        )
        compat = scriptmod.check_compat(self.game_root, pkg_opt)
        self.assertTrue(compat["compatible"])
        missing_opt = [p for p in compat["textPatches"] if p["target"] == "game/es/does_not_exist.das"][0]
        self.assertTrue(missing_opt["ok"])
        self.assertEqual(missing_opt["status"], "missing_target_optional")

        scriptmod.install_mod(self.game_root, pkg_opt)
        res = scriptmod.enable_mod(self.game_root, "opt_missing", skip_v16_rebuild=True)
        self.assertEqual(res["enabled"], ["opt_missing"])
        self.assertTrue(scriptmod.verify_installation(self.game_root)["verified"])
        scriptmod.restore_all(self.game_root, skip_v16_rebuild=True)

        pkg_req = self._create_test_mod(
            "req_missing",
            priority=100,
            das_name="mod_req_m",
            nut_name="mod_req_m",
            unit_comp="reqm__enabled",
            tree_name="reqMissingTree",
            extra_patches=[
                {
                    "archive": "game",
                    "target": "game/es/does_not_exist.das",
                    "mode": "replace_exact",
                    "anchors": ["foo", "bar"],
                    "skipIfPresent": "baz",
                    "content": "baz",
                }
            ],
        )
        scriptmod.install_mod(self.game_root, pkg_req)
        with self.assertRaisesRegex(scriptmod.ScriptModError, "不存在于基线中"):
            scriptmod.enable_mod(self.game_root, "req_missing", skip_v16_rebuild=True)


if __name__ == "__main__":
    unittest.main()
