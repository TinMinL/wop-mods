import subprocess
from pathlib import Path

ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\tooling")
inno = ROOT / "innoextract" / "innoextract.exe"
installer = ROOT / "downloads" / "WarThunderCDK_2026_09_17.exe"
cdk_dir = ROOT / "cdk"

cmd = [
    str(inno),
    "-e",
    "-I", r"app\develop\assets\gameres\.folder.blk",
    "-d", str(cdk_dir),
    str(installer),
]
subprocess.run(cmd, check=True)
p = cdk_dir / "app" / "develop" / "assets" / "gameres" / ".folder.blk"
if p.exists():
    print(p.read_text(encoding="utf-8", errors="replace"))
