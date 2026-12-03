"""Exercise the release against a stock WOP baseline and its actual v1.6 rebuild tool."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile
import zipfile

PROJECT = Path(__file__).resolve().parents[1]
LOADER = PROJECT.parents[1]
sys.path.insert(0, str(LOADER))
import scriptmod

PACKAGE = PROJECT / "package/naval_ai_overhaul"
MOD_ID = "naval_ai_overhaul"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run_cli(*args):
    proc = subprocess.run([sys.executable, "-B", "-X", "utf8", *map(str, args)],
                          capture_output=True, encoding="utf-8", check=False,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    if proc.returncode:
        raise RuntimeError(proc.stderr + proc.stdout)
    return json.loads(proc.stdout)


def verify_release(game, archive):
    game = game.resolve()
    manifest = json.loads((PACKAGE / "script_mod.json").read_text("utf-8"))
    with zipfile.ZipFile(archive) as dist:
        sources = {f.relative_to(PACKAGE).as_posix(): f.read_bytes()
                   for f in PACKAGE.rglob("*") if f.is_file()}
        assert len(dist.namelist()) == len(sources)
        assert {n: dist.read(n) for n in dist.namelist()} == sources

    result = {"game": str(game), "zipSha256": digest(archive), "compat": {}, "cycles": []}
    for source in (PACKAGE, archive):
        check = run_cli(LOADER / "scriptmod.py", "--root", game, "check-compat", source)
        assert check["compatible"] and all(p["status"] == "applied" for p in check["textPatches"])
        result["compat"][source.name] = {
            "anchors": [p["matchedAnchorIndex"] for p in check["textPatches"]],
            "addFiles": len(check["addFiles"]), "blkAppendBlocks": len(check["blkAppendBlocks"])}

    cb = json.loads((game / "data/client-build.json").read_text("utf-8-sig"))
    version = cb["clientVersion"]
    base = scriptmod._baseline_dir(game, version)
    aces = cb["resourceBuild"]["baseAcesArchive"]
    members = {"game": "client/game.vromfs.bin", "gui": "client/gui.vromfs.bin", "aces": aces}
    live = "client/aces.vromfs.bin"
    paths = [*members.values(), live]

    # Load native codecs from the read-only installation before adding the temporary
    # copy to sys.path. Windows cannot delete a DLL still mapped by this process.
    BinFile, _, VromfsFile = scriptmod._load_codecs(game)
    with tempfile.TemporaryDirectory(prefix="naval-030-release-") as temp:
        sandbox = Path(temp).resolve()
        # All target files are private copies, including the pinned executable files.
        def copy(src, relative):
            target = sandbox / relative
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(src, target)

        for arc, rel in members.items():
            snapshot = base / ("base-aces.vromfs.bin" if arc == "aces" else f"{arc}.vromfs.bin")
            copy(snapshot if snapshot.is_file() else game / rel, rel)
        copy(sandbox / aces, live)
        for rel in ("client/win64/aces.exe", "client/win64/cefprocess.exe", "tools/free_notice_policy.py",
                    "tools/rebuild_mod_resources.py", "tools/prepare_mods.py", "tools/extract_resources.py",
                    "backend/mod_resource_base.py", "backend/mod_loader.py", "data/unit-catalog.json"):
            copy(game / rel, rel)
        for rel in ("work/python-libs", "work/vromfs-tool/src", "work/blk-tool/src"):
            shutil.copytree(game / rel, sandbox / rel, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        before = {rel: digest(sandbox / rel) for rel in paths}
        cb["gameSHA256"] = before[members["game"]]
        cb["guiSHA256"] = before[members["gui"]]
        cb["resourceBuild"]["baseAcesSHA256"] = cb["acesSHA256"] = before[aces]
        cb["modsFingerprint"] = "none"
        (sandbox / "data/client-build.json").write_text(json.dumps(cb), encoding="utf-8")
        prepared = run_cli(sandbox / "tools/prepare_mods.py")
        assert prepared["fingerprint"] == "none"
        scriptmod.init_baseline(sandbox)
        result["baseline"] = before
        enabled_hashes = None
        for source in (PACKAGE, archive):
            scriptmod.install_mod(sandbox, source)
            applied = scriptmod.enable_mod(sandbox, MOD_ID, no_process_check=True)
            assert not applied["v16RebuildPending"]
            assert scriptmod.verify_installation(sandbox)["verified"]
            after = {rel: digest(sandbox / rel) for rel in paths}
            assert all(after[rel] != before[rel] for rel in paths)
            assert after[live] == after[aces]
            assert enabled_hashes is None or enabled_hashes == after
            enabled_hashes = after
            for entry in manifest["addFiles"]:
                with BinFile(sandbox / members[entry["archive"]]) as packed, VromfsFile(packed) as vrom:
                    buf = io.BytesIO()
                    vrom.unpack_into(PurePosixPath(entry["target"]), buf)
                    assert buf.getvalue() == sources[entry["source"]]
            runtime = sandbox / "work/mod-runtime/script-mods/naval_ai_overhaul.json"
            assert json.loads(runtime.read_bytes()) == json.loads(sources["config/defaults.json"])
            scriptmod.disable_mod(sandbox, MOD_ID, no_process_check=True)
            scriptmod.remove_mod(sandbox, MOD_ID)
            restored = {rel: digest(sandbox / rel) for rel in paths}
            assert restored == before
            assert not runtime.exists() and not (sandbox / scriptmod.RUNTIME_SUBDIR / "packages" / MOD_ID).exists()
            assert scriptmod.verify_installation(sandbox)["enabled"] == []
            result["cycles"].append({"source": source.name, "enabled": after, "restored": restored})
    assert not sandbox.exists()
    result["sandboxRemoved"] = True
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_root", type=Path)
    parser.add_argument("zip", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify_release(args.game_root, args.zip), ensure_ascii=False, indent=2))
