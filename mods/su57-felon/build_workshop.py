"""Repackage the supplied Su-57 1.0 distribution for WOP 0.9.6 Workshop."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ORIGINAL_SHA256 = "22a7fd1eaa6240c752f122d43063c71ea8a35d1fe77e8a3a6d8b153143ed9560"
FLIGHT_MODEL_SHA256 = "0edd676ec336079c20cadef6651f2031e87ee8237cbff38bf3d43638a8aa8b1f"
ROOT = "SU57_Felon_v1.0/"
MOD = ROOT + "Mod/su57/"
VERSION = "1.0.2-workshop"
UNIT_FILE = "native/su57.blk"
ORIGINAL_FM_REFERENCE = b'fmFile:t="fm/su57_own_fm.blk"'
FM_FILENAME = "mod_su57_own_fm.blk"
FM_SOURCE = f"native/fm/{FM_FILENAME}"
CLIENT_FILES = (
    "client/content/pkg_local/gameData/flightModels/dm/su57_metaparts.blk",
    "client/content/pkg_local/gameData/sensors/su57_n036.blk",
    "client/content/pkg_local/gameData/sensors/su57_rwr.blk",
    "client/content/pkg_local/res/pkg_local_/su57.dxp.bin",
    "client/content/pkg_local/res/pkg_local_/su57_own.grp",
    "client/ui/aircrafts/mod_su57_test.avif",
    "client/ui/units/mod_su57_test.ddsx",
)
LOCALIZATION = {
    "lang/units_modifications.csv": "payload/units_modifications_rows.csv",
    "lang/units_weaponry.csv": "payload/units_weaponry_rows.csv",
}


def build(source: Path, output: Path, *, flight_model: Path) -> None:
    if output.resolve() in {source.resolve(), flight_model.resolve()} or output.exists():
        raise ValueError("请选择一个尚不存在的输出 ZIP。")
    original = source.read_bytes()
    if hashlib.sha256(original).hexdigest() != ORIGINAL_SHA256:
        raise ValueError("原始 ZIP 的 SHA-256 不匹配，此转换器针对提供的 Su-57 v1.0。")
    original_fm = flight_model.read_bytes()
    if hashlib.sha256(original_fm).hexdigest() != FLIGHT_MODEL_SHA256:
        raise ValueError("飞行模型 SHA-256 不匹配，请使用用户确认的作者最终版 su57_own_fm.blk。")

    with ZipFile(io.BytesIO(original)) as incoming:
        files = {
            entry.filename.removeprefix(MOD): incoming.read(entry)
            for entry in incoming.infolist()
            if entry.filename.startswith(MOD) and not entry.is_dir()
        }
        # API 1 registers custom FM files under the package's namespace.
        unit = files[UNIT_FILE]
        if unit.count(ORIGINAL_FM_REFERENCE) != 1:
            raise ValueError("苏-57 原始飞行模型引用与已核对的 v1.0 不一致。")
        files[UNIT_FILE] = unit.replace(ORIGINAL_FM_REFERENCE, f'fmFile:t="fm/{FM_FILENAME}"'.encode("ascii"), 1)
        files[FM_SOURCE] = original_fm
        vehicles = json.loads(files["vehicles.json"])
        vehicle = next(vehicle for vehicle in vehicles if vehicle["id"] == "mod_su57_test")
        vehicle["fm"] = FM_SOURCE
        files["vehicles.json"] = (json.dumps(vehicles, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

        manifest = json.loads(files["mod.json"])
        manifest.update(version=VERSION, defaultEnabled=False, requires={"clientVersion": "2.61.0.11"})
        manifest["description"] += " 此版使用原作者最终版飞行模型。"
        manifest["localization"] = [{"path": target, "source": relative} for target, relative in LOCALIZATION.items()]
        catalog = "payload/catalog_entry.json"
        wpcost = "payload/wpcost_block.blk"
        modifications = "payload/modifications_block.blk"
        loose = {target: f"payload/{target}" for target in CLIENT_FILES}
        manifest["workshop"] = {
            "schemaVersion": 1,
            "clientFiles": loose,
            "catalog": {"mod_su57_test": catalog},
            "wpcost": wpcost,
            "modifications": modifications,
        }
        for relative in (catalog, wpcost, modifications, *LOCALIZATION.values()):
            files[relative] = incoming.read(ROOT + relative)
        for target, relative in loose.items():
            files[relative] = incoming.read(ROOT + target)
        files["mod.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="su57-build-", dir=output.parent) as stage:
        staged = Path(stage) / output.name
        with ZipFile(staged, "w", compression=ZIP_DEFLATED) as archive:
            for relative, data in sorted(files.items()):
                info = ZipInfo(relative)
                info.compress_type = ZIP_DEFLATED
                archive.writestr(info, data)
        staged.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="SU57_Felon_v1.0.zip")
    parser.add_argument("output", type=Path, help="path for the Workshop ZIP")
    parser.add_argument("--flight-model", type=Path, required=True, help="author's final su57_own_fm.blk")
    args = parser.parse_args()
    build(args.source, args.output, flight_model=args.flight_model)
