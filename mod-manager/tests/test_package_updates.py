"""Regression tests for package replacement and name-table-only community archives."""
from __future__ import annotations

import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import common
import community_archives as community
import manager
import scriptmod_core as sm
import vehicle_mods


class PackageUpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.version = "2.61.0.11"
        self.build = self.root / "data/client-build.json"
        common.atomic_write_json(self.build, {"clientVersion": self.version})
        (self.root / "backend").mkdir()
        (self.root / "backend/service.py").touch()

    def package(self, kind, marker):
        path = self.root / f"{kind}_pack.zip"
        with zipfile.ZipFile(path, "w") as z:
            if kind == "script":
                manifest = {
                    "schemaVersion": 1, "clientVersion": self.version,
                    "id": "script_pack", "name": "test script", "version": "1.0",
                    "addFiles": [{"archive": "gui", "source": "files/gui/test.nut",
                                  "target": "scripts/offline/test.nut"}],
                }
                z.writestr("script_mod.json", json.dumps(manifest))
                z.writestr("files/gui/test.nut", marker)
            elif kind == "vehicle":
                z.writestr("mod.json", json.dumps({"apiVersion": 1, "id": "vehicle_pack", "version": "1.0"}))
                z.writestr("notes.txt", marker)
            else:
                z.writestr("game/game/test.das", marker)
        return path

    def install(self, kind, marker):
        return manager.import_zips(self.root, [self.package(kind, marker)])["imported"][0]

    def enable_fixture(self, kind, mod_id, legacy=False):
        if kind == "vehicle":
            vehicle_mods.write_mod_config(self.root, {mod_id: True})
            state = common.read_applied_packages(self.root)
            if not legacy:
                state["vehicle"] = {mod_id: state["vehicleImported"][mod_id]}
            common.write_applied_packages(self.root, state)
            common.atomic_write_json(self.root / "work/mod-runtime/registry.json", {"loaded": [mod_id]})
            return
        path = sm._state_path(self.root) if kind == "script" else self.root / community.COMMUNITY_STATE_REL
        state = common.read_json(path)
        state["enabled"] = [mod_id]
        state["lastApplyUTC"] = common.utc_now()
        if not legacy:
            state["appliedPackages"] = {mod_id: state["installed"][mod_id]}
        common.atomic_write_json(path, state)

    def assert_pending(self, kind, marker, expected):
        imported = self.install(kind, marker)
        scanner = {"script": manager.script_bridge.scan_script_mods,
                   "vehicle": vehicle_mods.scan_vehicle_mods, "community": community.scan_community_packs}[kind]
        row = next(row for row in scanner(self.root)["mods"] if row["id"] == imported["id"])
        self.assertTrue(imported["replaced"])
        self.assertIs(imported["needsRebuild"], expected)
        self.assertIs(row["needsRebuild"], expected)

    def test_duplicate_changed_and_reverted_content(self):
        for kind in ("script", "vehicle", "community"):
            with self.subTest(kind=kind):
                first = self.install(kind, "A")
                self.assertFalse(first["needsRebuild"] or first["replaced"])
                self.enable_fixture(kind, first["id"])
                for marker, pending in (("A", False), ("B", True), ("B", True), ("A", False)):
                    self.assert_pending(kind, marker, pending)

    def test_legacy_install_times_survive_identical_reimport(self):
        for kind in ("script", "vehicle", "community"):
            with self.subTest(kind=kind):
                first = self.install(kind, "A")
                self.enable_fixture(kind, first["id"], legacy=True)
                self.assert_pending(kind, "A", False)

    def test_failed_overwrite_keeps_old_files_and_record(self):
        for kind in ("script", "community"):
            first = self.install(kind, "old")
            if kind == "script":
                path = sm._state_path(self.root)
                directory = self.root / sm.RUNTIME_SUBDIR / "packages" / first["id"]
                state_fail = patch.object(sm, "atomic_write_json", side_effect=OSError("state write failed"))
            else:
                path = self.root / community.COMMUNITY_STATE_REL
                directory = self.root / community.COMMUNITY_PACKS_REL / first["id"]
                state_fail = patch.object(community, "_write_state", side_effect=OSError("state write failed"))
            old_hash = common.hash_package_dir(directory)
            old_state = path.read_bytes()
            real_replace = Path.replace

            def fail_promotion(src, dst):
                if src.name == "package" and dst == directory:
                    raise OSError("rename failed")
                return real_replace(src, dst)

            for label, fault in (
                ("unpack", patch.object(Path, "write_bytes", side_effect=OSError("disk full"))),
                ("promote", patch.object(Path, "replace", fail_promotion)),
                ("record", state_fail),
            ):
                with self.subTest(kind=kind, failure=label):
                    with fault, self.assertRaises(OSError):
                        self.install(kind, "new")
                    self.assertEqual(old_hash, common.hash_package_dir(directory))
                    self.assertEqual(old_state, path.read_bytes())
            self.assertTrue(self.install(kind, "new")["replaced"])
            self.assertNotEqual(old_hash, common.hash_package_dir(directory))

    def test_failed_new_vehicle_preserves_original_config(self):
        config = self.root / "Mod/config.json"
        common.atomic_write_json(config, {"apiVersion": 1, "enabled": {"other": True}})
        before = config.read_bytes()
        with patch.object(vehicle_mods, "write_applied_packages", side_effect=OSError("disk full")), self.assertRaises(OSError):
            self.install("vehicle", "A")
        self.assertEqual(config.read_bytes(), before)
        self.assertFalse((self.root / "Mod/vehicle_pack").exists())
        self.assertFalse(common.read_applied_packages(self.root))

    def test_vehicle_switches_skip_legacy_zip_names_and_repair_on_write(self):
        config = self.root / "Mod/config.json"
        legacy = {
            "su57": True, "pl15_flankers": False, "m1agds": True,
            "adm141_tald.zip": False, "旧工坊.zip": False, "bad_value": 1,
        }
        common.atomic_write_json(config, {"apiVersion": 1, "enabled": legacy})
        for name in ("adm141_tald.zip", "旧工坊.zip"):
            (config.parent / name).touch()
        before = config.read_bytes()
        scan = vehicle_mods.scan_vehicle_mods(self.root)
        self.assertEqual(scan["configEnabled"], {"su57": True, "pl15_flankers": False, "m1agds": True})
        self.assertEqual({row["id"] for row in scan["mods"] if row["error"]}, {"adm141_tald.zip", "旧工坊.zip"})
        self.assertEqual(config.read_bytes(), before)

        vehicle_mods.write_mod_config(self.root, legacy)
        self.assertEqual(common.read_json(config), {
            "apiVersion": 1, "enabled": {"su57": True, "pl15_flankers": False},
        })
        self.assertTrue(all((config.parent / name).is_file() for name in ("adm141_tald.zip", "旧工坊.zip")))
        self.assertFalse(self.install("vehicle", "A")["replaced"])

    def test_names_only_archive_is_written_and_read_back(self):
        # Use the game codecs with tiny, independent archives in a temporary game root.
        sm._ensure_sys_libs(sm.DEFAULT_GAME_ROOT)
        import extract_resources  # initializes game codec paths
        from blk.binary import serialize_names
        from blk.binary.constructor import InvNames
        from blk.types import Name
        from vromfs.bin import BinFile, PlatformType
        from zstandard import ZstdCompressor

        def make_arc(path, names):
            names_file = io.BytesIO()
            serialize_names(InvNames([Name.of(name) for name in names]), bytes(32), ZstdCompressor(), names_file)
            raw = sm._pack_vromfs_in_memory({"keep.txt": b"unchanged", "nm": names_file.getvalue()})
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("wb") as f:
                BinFile.pack_into(io.BytesIO(raw), f, PlatformType.PC, (2, 61, 0, 11), True, True, len(raw))
                f.write(bytes(256))

        live = self.root / f"data/client-base/{self.version}/aces.vromfs.bin"
        make_arc(live, ["stock"])
        (self.root / "client").mkdir()
        shutil.copyfile(live, self.root / "client/gui.vromfs.bin")
        empty_base = self.root / "client/game.vromfs.bin"
        make_arc(empty_base, [])
        first_name = self.root / "first-name.bin"
        make_arc(first_name, ["first_name"])
        source = self.root / "updated.bin"
        make_arc(source, ["stock", "only_new_name"])
        path = self.root / "name_table.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.write(source, "client/aces.vromfs.bin")
            z.write(first_name, "client/game.vromfs.bin")
        result = manager.import_zips(self.root, [path])["imported"][0]
        self.assertEqual(result["membersCount"], 2)
        old = live.read_bytes()
        with patch.object(community, "atomic_copy", side_effect=OSError("copy failed")), self.assertRaises(OSError):
            community.apply_community_overlays(self.root, [result["id"]])
        self.assertEqual(live.read_bytes(), old)
        self.assertFalse(community.scan_community_packs(self.root)["mods"][0]["active"])
        applied = community.apply_community_overlays(self.root, [result["id"]])
        self.assertEqual(applied["appliedCounts"], {"aces": 1, "game": 1})
        members, names = community._unpack_arc_members(self.root, live)
        self.assertEqual(members["keep.txt"], b"unchanged")
        self.assertEqual([str(name) for name in names], ["stock", "only_new_name"])
        _, new_names = community._unpack_arc_members(self.root, empty_base)
        self.assertEqual([str(name) for name in new_names], ["first_name"])
        self.assertEqual(common.read_json(self.build)["gameSHA256"], common.sha256_file(empty_base))
        self.assertEqual(common.read_json(self.build)["resourceBuild"]["baseAcesSHA256"], common.sha256_file(live))
        self.assertTrue(community.scan_community_packs(self.root)["mods"][0]["active"])
