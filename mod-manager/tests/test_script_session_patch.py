"""0.9.6 script settings bridge exercised through the actual launcher lifecycle."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from common import WorkshopError
import script_session_patch as bridge
import offline_settings

GAME = Path(os.environ.get("WOP_096_ROOT", "D:/WarThunderOffline/WarThunderOffline_096"))
STATE = Path("work/script-mod-runtime/state.json")
CONFIGS = Path("work/mod-runtime/script-mods")
IDS = ("air_wingman_ac8", "naval_ai_overhaul", "adm141_tald_decoy")


@unittest.skipUnless((GAME / bridge.LAUNCHER).is_file(), "requires a WOP 0.9.6 fixture")
class ScriptSessionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.stock = next(p.read_bytes() for rel in (bridge.BACKUP, bridge.LEGACY_BACKUP, bridge.LAUNCHER)
                          if (p := GAME / rel).is_file())
        self.target = self.root / bridge.LAUNCHER
        self.target.parent.mkdir()
        self.target.write_bytes(self.stock)
        for name in ("bin", "client", "backend", "data"):
            (self.root / name).mkdir()
        (self.root / "bin/NetworkGuard.exe").touch()
        self.write(self.root, STATE, {"enabled": list(IDS)})
        for mod in (*IDS, "disabled_mod"):
            pkg = STATE.parent / "packages" / mod
            self.write(self.root, pkg / "script_mod.json", {
                "id": mod, "runtimeConfig": {"source": "config/defaults.json", "targetName": mod + ".json"},
            })
            self.write(self.root, pkg / "config/defaults.json", {"mode": "default"})
        self.config = {mod: CONFIGS / (mod + ".json") for mod in (*IDS, "disabled_mod")}
        self.write(self.root, self.config[IDS[0]], {"formation": "wedge"})
        self.write(self.root, self.config[IDS[1]], {"fleetSize": {"perTeam": 24}})
        self.write(self.root, self.config[IDS[2]], {"autoSpawnOnRelease": False})
        self.write(self.root, self.config["disabled_mod"], {"privatePreference": 1})

    def write(self, root, path, value):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value), encoding="utf-8")

    def read(self, root, path):
        return json.loads((root / path).read_bytes())

    def install(self):
        self.assertEqual(bridge.apply(self.root, bridge.pending(self.root, required=True)), [bridge.LAUNCHER.as_posix()])
        self.assertTrue(bridge.status(self.root)["patched"])
        self.assertIsNone(bridge.pending(self.root, required=True))
        from unittest.mock import patch
        with patch.object(sys, "path", list(sys.path)):
            return runpy.run_path(str(self.target))

    def session(self, host, index):
        view = self.root / host["SESSIONS"] / f"session-{index:032x}"
        host["materialize"](self.root, view, {})
        self.addCleanup(host["remove_view"], self.root, view)
        return view

    def test_active_mods_copy_and_save_across_two_sessions(self):
        host = self.install()
        a = self.session(host, 1)
        self.assertEqual(self.read(a, STATE)["enabled"], list(IDS))
        self.assertEqual(self.read(a, self.config[IDS[2]]), {"autoSpawnOnRelease": False})
        self.assertFalse((a / self.config["disabled_mod"]).exists())
        self.write(a, self.config[IDS[0]], {"formation": "trail"})
        self.write(a, self.config[IDS[1]], {"fleetSize": {"perTeam": 28}})
        self.assertEqual(self.read(self.root, self.config[IDS[0]])["formation"], "wedge")
        host["retain_player_settings"](self.root, a)
        b = self.session(host, 2)
        self.assertEqual(self.read(b, self.config[IDS[0]])["formation"], "trail")
        self.assertEqual(self.read(b, self.config[IDS[1]])["fleetSize"]["perTeam"], 28)
        self.assertEqual(self.read(b, self.config[IDS[2]]), {"autoSpawnOnRelease": False})
        self.assertEqual(self.read(self.root, self.config[IDS[0]].with_suffix(".json.prev"))["formation"], "wedge")

    def test_absent_or_bad_config_and_concurrent_edit(self):
        host = self.install()
        (self.root / self.config[IDS[2]]).unlink()
        (self.root / self.config[IDS[1]]).write_bytes(b"{")
        self.write(self.root, self.config[IDS[1]].with_suffix(".json.prev"), {"fleetSize": {"perTeam": 20}})
        view = self.session(host, 1)
        self.assertEqual(self.read(view, self.config[IDS[1]])["fleetSize"]["perTeam"], 20)
        self.assertEqual(self.read(view, self.config[IDS[2]])["mode"], "default")
        self.write(self.root, self.config[IDS[0]], {"formation": "external"})
        self.write(view, self.config[IDS[0]], {"formation": "session"})
        host["retain_player_settings"](self.root, view)
        self.assertEqual(self.read(self.root, self.config[IDS[0]])["formation"], "external")
        stash = Path("work/mod-runtime/script-settings-conflicts") / view.name / self.config[IDS[0]].name
        self.assertEqual(self.read(self.root, stash)["formation"], "session")

    def test_upgrade_legacy_revert_and_reject_unknown(self):
        project = Path(__file__).resolve().parents[2] / "script-mods/projects/naval-ai-overhaul-mod"
        old = runpy.run_path(str(project / "tools/patch_096_session_settings.py"))
        self.target.write_bytes(old["patched"](self.stock))
        self.write(self.root, bridge.LEGACY_BACKUP, {})
        (self.root / bridge.LEGACY_BACKUP).write_bytes(self.stock)
        self.install()
        bridge.apply(self.root, bridge.pending(self.root, restore=True))
        self.assertEqual(self.target.read_bytes(), self.stock)
        newer = self.stock + b"\n# changed upstream\n"
        self.target.write_bytes(newer)
        self.assertTrue(bridge.status(self.root)["unsupported"])
        with self.assertRaises(WorkshopError):
            bridge.pending(self.root, required=True)
        with self.assertRaises(WorkshopError):
            bridge.pending(self.root, restore=True)
        self.assertEqual(self.target.read_bytes(), newer)

    def test_rejects_collisions_and_cannot_restore_disabled_config(self):
        host = self.install()
        view = self.session(host, 1)
        self.write(view, self.config[IDS[0]], {"formation": "trail"})
        self.write(self.root, STATE, {"enabled": list(IDS[1:])})
        (self.root / self.config[IDS[0]]).unlink()
        host["retain_player_settings"](self.root, view)
        self.assertFalse((self.root / self.config[IDS[0]]).exists())
        stash = Path("work/mod-runtime/script-settings-conflicts") / view.name / self.config[IDS[0]].name
        self.assertEqual(self.read(self.root, stash)["formation"], "trail")
        pkg = STATE.parent / "packages" / IDS[2]
        self.write(self.root, pkg / "script_mod.json", {"id": IDS[2], "runtimeConfig": {
            "targetName": self.config[IDS[1]].name.upper(), "source": "config/defaults.json",
        }})
        with self.assertRaisesRegex(ValueError, "同一个配置文件"):
            host["prepare_script_settings"](self.root, view)


    def test_workshop_changes_read_back_in_game_and_preserve_other_keys(self):
        self.write(self.root, self.config[IDS[0]], {"defaultFormation": "wedge", "advanced": {"retain": True}})
        host = self.install()
        air, naval = offline_settings.load(self.root)["tabs"]
        request = {"id": air["id"], "token": air["token"], "values": {
            "defaultFormation": "trail",
            "enemyPlayerAggro.mode": "aggressive",
            "enemyPlayerAggro.maxChasers": 0,
        }}
        saved_air = offline_settings.save(self.root, request)["tab"]
        with self.assertRaises(WorkshopError):
            offline_settings.save(self.root, request)
        with self.assertRaises(WorkshopError):
            offline_settings.save(self.root, {"id": air["id"], "token": saved_air["token"], "values": {"enemyPlayerAggro.mode": "invalid"}})
        with self.assertRaises(WorkshopError):
            offline_settings.save(self.root, {"id": air["id"], "token": saved_air["token"], "values": {"enemyPlayerAggro.maxChasers": 5}})
        request = {"id": naval["id"], "token": naval["token"], "values": {"roster": "band",
                   "fleetSize.enabled": False, "fleetSize.perTeam": 28}}
        offline_settings.save(self.root, request)
        view = self.session(host, 1)
        self.assertEqual(self.read(view, self.config[IDS[0]]), {
            "defaultFormation": "trail",
            "advanced": {"retain": True},
            "enemyPlayerAggro": {"mode": "aggressive", "maxChasers": 0},
        })
        stored = self.read(view, self.config[IDS[1]])
        self.assertEqual(stored["mixedRoster"],
                         {"enabled": True, "ignoreBattleRatingLimit": False, "matchBattleRatingBand": True})
        self.assertEqual(stored["fleetSize"], {"enabled": False, "perTeam": 28})
        with self.assertRaises(WorkshopError):
            offline_settings.save(self.root, {**request, "values": {"fleetSize.perTeam": 29}})


    def test_ingame_dialog_class_opens_and_saves(self):
        runner = os.environ.get("QUIRREL_WASM_RUNNER")
        if not runner or not shutil.which("node"):
            self.skipTest("requires Node and QUIRREL_WASM_RUNNER")
        test = Path(__file__).with_name("script_settings_dialogs_vm.cjs")
        projects = test.parents[2] / "script-mods/projects"
        naval = projects / "naval-ai-overhaul-mod/package/naval_ai_overhaul/files/gui/mod_naval_settings_window.nut"
        air = projects / "air-wingman-ac8-mod/package/air_wingman_ac8/files/gui/mod_air_wingman_settings_window.nut"
        proc = subprocess.run(["node", str(test), runner, str(naval), str(air)],
                              capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("DIALOGS_OK", proc.stdout)
