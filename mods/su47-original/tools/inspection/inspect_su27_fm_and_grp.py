import re
from pathlib import Path

ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
STOCK_DIR = ROOT / "work" / "su47-original" / "stage-b-blockout" / "stock"

for f in sorted(STOCK_DIR.glob("*")):
    print(f"=== Stock file: {f.name} ({f.stat().st_size} B) ===")
    txt = f.read_text(encoding="utf-8", errors="replace")
    for i, line in enumerate(txt.splitlines(), 1):
        if any(k in line.lower() for k in ("gear", "wheel", "clip", "sink", "height", "strut", "nose", "ground", "skeleton", "model", "damage")):
            print(f"  L{i:4d}: {line}")

print("\n=== Checking GRP resource strings ===")
for p in [
    ROOT / "work" / "su47-original" / "stage-b-blockout" / "mod-pkg" / "assets" / "su47_orig.grp",
    ROOT / "work" / "su47-original" / "tooling" / "cdk" / "content" / "pkg_local" / "res" / "sample_i_185.grp",
    ROOT / "client" / "content" / "base" / "res" / "mod_su47_ace_logic.grp",
]:
    if not p.exists():
        print("Missing:", p)
        continue
    raw = p.read_bytes()
    clips = sorted(set(m.decode("ascii") for m in re.findall(rb"_Clip[A-Za-z0-9_]*", raw)))
    dms = sorted(set(m.decode("ascii") for m in re.findall(rb"[a-zA-Z0-9_]+_dm", raw)))
    print(f"\nGRP: {p.name} ({len(raw)} B)")
    print("  _Clip* strings:", clips[:25])
    print(f"  *_dm strings ({len(dms)}):", dms[:20])
