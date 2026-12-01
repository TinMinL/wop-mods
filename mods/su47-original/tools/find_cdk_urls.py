import json
import os
import re
import subprocess
from pathlib import Path

ZST_PATH = os.path.expandvars(
    r"%USERPROFILE%\.dsh\sessions\--D-WarThunderOffline--\session-f1ba49f7-afd2-424f-b679-ebdf4f107ef5\session.v4.jsonl.zstd"
)


def main():
    proc = subprocess.Popen(
        ["zstd", "-dc", ZST_PATH],
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    urls = set()
    sources_content = []
    for line in proc.stdout:
        if "WarThunderCDK" in line or "innoextract" in line or "SOURCES.md" in line:
            for m in re.findall(r"https?://[^\s\"'\\<>]+", line):
                if any(k in m.lower() for k in ("cdk", "gaijin", "warthunder", "innoextract", "blender")):
                    urls.add(m)
            if "SOURCES.md" in line and len(sources_content) < 5:
                ev = json.loads(line)
                if ev.get("type") == "tool/result":
                    sources_content.append((ev.get("seq"), str(ev.get("data", ""))[:2000]))
    proc.wait()
    print("=== Found relevant URLs in DSH session ===")
    for u in sorted(urls):
        print(" ", u)
    print("\n=== SOURCES.md excerpts ===")
    for seq, txt in sources_content:
        print(f"seq={seq}:\n{txt}\n---")


if __name__ == "__main__":
    main()
