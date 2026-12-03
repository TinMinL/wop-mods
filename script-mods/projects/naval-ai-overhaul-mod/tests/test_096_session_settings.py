"""Exercise the official 0.9.6 session lifecycle on a private miniature installation."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
GAME = Path(os.environ.get("WOP_096_ROOT", "D:/WarThunderOffline/WarThunderOffline_096"))
sys.path.insert(0, str(PROJECT / "tools"))
import patch_096_session_settings as fix

CONFIG = Path("work/mod-runtime/script-mods/naval_ai_overhaul.json")
STATE = Path("work/script-mod-runtime/state.json")


@unittest.skipUnless((GAME / fix.LAUNCHER).is_file(), "requires the WOP 0.9.6 launcher")
class NavalSessionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        stock = GAME / fix.BACKUP
        if not stock.is_file():
            stock = GAME / fix.LAUNCHER
        launcher = self.root / fix.LAUNCHER
        launcher.parent.mkdir()
        shutil.copyfile(stock, launcher)
        self.stock = launcher.read_bytes()
        for name in ("bin", "client", "backend", "data"):
            (self.root / name).mkdir()
        (self.root / "bin/NetworkGuard.exe").touch()
        self.write(STATE, {"enabled": ["naval_ai_overhaul", "other_mod"]})
        defaults = PROJECT / "package/naval_ai_overhaul/config/defaults.json"
        self.write(CONFIG, json.loads(defaults.read_bytes()))
        self.original = (self.root / CONFIG).read_bytes()
        self.assertTrue(fix.update(self.root))
        self.assertFalse(fix.update(self.root))
        with patch.object(sys, "path", list(sys.path)):
            self.host = runpy.run_path(str(launcher))

    def write(self, rel, obj):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

    def session(self, number):
        view = self.root / self.host["SESSIONS"] / f"session-{number:032x}"
        self.host["materialize"](self.root, view, {})
        self.addCleanup(self.host["remove_view"], self.root, view)
        return view

    def test_real_save_and_next_session(self):
        runner = os.environ.get("QUIRREL_WASM_RUNNER")
        if not runner or not shutil.which("node"):
            self.skipTest("requires Node and QUIRREL_WASM_RUNNER")
        with patch.object(sys, "path", [str(PROJECT.parents[1]), *sys.path]):
            import scriptmod
        BinFile, _, VromfsFile = scriptmod._load_codecs(GAME)
        module = self.root / "json.nut"
        with BinFile(GAME / "client/gui.vromfs.bin") as f, VromfsFile(f) as archive:
            module.write_bytes(archive.unpack_into(Path("std/json.nut")).getvalue())
        view = self.session(1)
        self.assertEqual((view / CONFIG).read_bytes(), self.original)
        self.assertEqual(json.loads((view / STATE).read_bytes())["enabled"], ["naval_ai_overhaul"])
        result = subprocess.run(["node", str(PROJECT / "tests/naval_settings_vm.cjs"),
                                 runner, str(module), str(view / CONFIG)], capture_output=True,
                                encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("SETTINGS_OK", result.stdout)
        self.assertEqual((self.root / CONFIG).read_bytes(), self.original)
        self.host["retain_player_settings"](self.root, view)
        stored = (self.root / CONFIG).read_bytes()
        self.assertEqual((self.root / (str(CONFIG) + ".prev")).read_bytes(), self.original)
        next_view = self.session(2)
        self.assertEqual((next_view / CONFIG).read_bytes(), stored)
        cfg = json.loads(stored)
        self.assertEqual(cfg["fleetSize"]["perTeam"], 28)
        self.assertEqual(cfg["navalAiDifficulty"]["enemy"]["preset"], "nightmare")
        self.assertEqual(cfg["navalAiDifficulty"]["ally"]["preset"], "easy")
        self.assertEqual(cfg["damageControlPolicy"], json.loads(self.original)["damageControlPolicy"])

    def test_conflict_and_unchanged_exit(self):
        view = self.session(1)
        self.host["retain_player_settings"](self.root, view)
        self.assertEqual((self.root / CONFIG).read_bytes(), self.original)
        self.assertFalse((self.root / (str(CONFIG) + ".prev")).exists())
        self.write(CONFIG, {"externalChange": True})
        (view / CONFIG).write_text('{"sessionChange":true}', encoding="utf-8")
        self.host["retain_player_settings"](self.root, view)
        self.assertEqual(json.loads((self.root / CONFIG).read_bytes()), {"externalChange": True})
        alt = self.root / CONFIG.with_suffix("." + view.name + ".json")
        self.assertEqual(json.loads(alt.read_bytes()), {"sessionChange": True})

    def test_disabled_and_damaged_config(self):
        self.write(STATE, {"enabled": []})
        view = self.session(1)
        self.assertFalse((view / CONFIG).exists())
        self.host["retain_player_settings"](self.root, view)
        self.write(STATE, {"enabled": ["naval_ai_overhaul"]})
        (self.root / CONFIG).write_bytes(b"{")
        self.write(str(CONFIG) + ".prev", {"restored": True})
        recovered = self.session(2)
        self.assertEqual(json.loads((recovered / CONFIG).read_bytes()), {"restored": True})
        self.host["retain_player_settings"](self.root, recovered)
        self.assertEqual((self.root / CONFIG).read_bytes(), b"{")

    def test_restore_and_foreign_changes(self):
        path = self.root / fix.LAUNCHER
        expected = path.read_bytes()
        self.assertEqual((self.root / fix.BACKUP).read_bytes(), self.stock)
        self.assertTrue(fix.update(self.root, restore=True))
        self.assertEqual(path.read_bytes(), self.stock)
        self.assertFalse(fix.update(self.root, restore=True))
        self.assertTrue(fix.update(self.root))
        other = expected + b"\n# another launcher update\n"
        path.write_bytes(other)
        with self.assertRaises(ValueError):
            fix.update(self.root, restore=True)
        self.assertEqual(path.read_bytes(), other)
