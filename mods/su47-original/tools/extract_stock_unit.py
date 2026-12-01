"""Read-only extraction of a stock flightmodel unit BLK from 2.61.0.11 client-base aces."""
import io
import sys
from pathlib import Path

ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
sys.path.insert(0, str(ROOT / "tools"))
import extract_resources  # noqa: F401 - populates sys.path with blk-tool & vromfs-tool
from blk.format import Format
from vromfs.bin import BinFile
from vromfs.vromfs import VromfsFile


def extract_unit(member_path: str, out_path: Path):
    aces = ROOT / "data/client-base/2.61.0.11/aces.vromfs.bin"
    with BinFile(aces) as bf:
        with VromfsFile(bf) as vf:
            target = None
            want = member_path.lower()
            for m in vf.meta.names_data:
                if m.as_posix().lower() == want:
                    target = m
                    break
            if target is None:
                raise SystemExit(f"Member not found: {member_path}")
            buf = io.StringIO()
            vf._unpack_info_into_blk(vf.get_info(target), buf, Format.STRICT_BLK, False, False)
            text = buf.getvalue()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(text, encoding="utf-8", newline="\n")
            first_lines = text.splitlines()[:12]
            print(f"Extracted {target.as_posix()} -> {out_path} ({len(text)} chars)")
            print("First lines:")
            for line in first_lines:
                print("  ", line)


if __name__ == "__main__":
    out = ROOT / "work/su47-original/stage-a-cube/stock/i-15_1934_unit.txt"
    extract_unit("gamedata/flightmodels/i-15_1934.blk", out)
