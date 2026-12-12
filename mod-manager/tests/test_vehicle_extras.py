"""Regression checks for managed vehicle files and catalog availability."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import overlay_vehicle_extras as layer
from common import WorkshopError


MODEL = "client/content/pkg_local/res/pkg_local_/test_model.grp"
ICON = "client/ui/aircrafts/mod_test.avif"


class VehicleExtrasTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "model"
        self.source.write_bytes(b"model payload")
        self.catalog = self.root / layer.CATALOG
        self.catalog.parent.mkdir()
        self.original = b'{\n  "units": {"stock": {"modules": {}}}\n}\n'
        self.catalog.write_bytes(self.original)
        self.extra = layer.VehicleExtras(
            loose_files={MODEL: self.source},
            catalog_entries={"mod_test": {"modules": {"test_unlock": {}}}},
        )

    def test_roundtrip_preserves_original_catalog_bytes(self):
        self.assertEqual(layer.prepare(self.root, self.extra).apply()["changed"], 2)
        self.assertEqual((self.root / MODEL).read_bytes(), self.source.read_bytes())
        self.assertEqual(set(json.loads(self.catalog.read_bytes())["units"]), {"stock", "mod_test"})
        self.assertEqual(layer.prepare(self.root, self.extra).apply()["changed"], 0)
        self.assertEqual(layer.prepare(self.root, layer.VehicleExtras()).apply()["changed"], 2)
        self.assertFalse((self.root / MODEL).exists())
        self.assertEqual(self.catalog.read_bytes(), self.original)

    def test_legacy_file_and_external_edit_are_preserved(self):
        destination = self.root / MODEL
        destination.parent.mkdir(parents=True)
        destination.write_bytes(self.source.read_bytes())
        with self.assertRaisesRegex(WorkshopError, "修改或占用"):
            layer.prepare(self.root, self.extra)
        self.assertEqual(destination.read_bytes(), self.source.read_bytes())
        self.assertEqual(self.catalog.read_bytes(), self.original)
        destination.unlink()
        layer.prepare(self.root, self.extra).apply()
        destination.write_bytes(b"external edit")
        with self.assertRaisesRegex(WorkshopError, "修改或占用"):
            layer.prepare(self.root, layer.VehicleExtras())
        self.assertEqual(destination.read_bytes(), b"external edit")

    def test_catalog_conflict_stops_before_any_install(self):
        original = b'{"units":{"mod_test":{"modules":{}}}}'
        self.catalog.write_bytes(original)
        with self.assertRaisesRegex(WorkshopError, "同名载具"):
            layer.prepare(self.root, self.extra)
        self.assertEqual(self.catalog.read_bytes(), original)
        self.assertFalse((self.root / MODEL).exists())

    def test_partial_failure_rolls_back_and_can_retry(self):
        self.extra.loose_files[ICON] = self.source
        original = layer._replace

        def fail_icon(path, data):
            if path == self.root / ICON:
                raise PermissionError("simulated locked icon")
            original(path, data)

        with patch.object(layer, "_replace", side_effect=fail_icon):
            with self.assertRaisesRegex(PermissionError, "locked icon"):
                layer.prepare(self.root, self.extra).apply()
        self.assertFalse((self.root / MODEL).exists())
        self.assertEqual(self.catalog.read_bytes(), self.original)
        self.assertEqual(layer.prepare(self.root, self.extra).apply()["changed"], 3)


if __name__ == "__main__":
    unittest.main()
