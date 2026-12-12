import json
from pathlib import Path

P = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\recovered-dsh\patches\script_patch_chain.json")
OUT = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\recovered-dsh\patches\patch_audit.txt")
records = json.loads(P.read_text(encoding="utf-8"))

lines = []
for rec in records:
    seq = rec["seq"]
    name = rec["name"]
    args = rec["args"]
    if name == "write":
        lines.append(f"=== seq={seq} [write] {args.get('file_path') or args.get('path')} (chars={len(args.get('content',''))}) ===\n")
    elif name == "edit":
        lines.append(f"=== seq={seq} [edit] {args.get('file_path') or args.get('path')} ===")
        lines.append("--- OLD ---")
        lines.append(args.get("old_string", ""))
        lines.append("--- NEW ---")
        lines.append(args.get("new_string", ""))
        lines.append("")
    elif name == "pwsh":
        cmd = args.get("command", "")
        lines.append(f"=== seq={seq} [pwsh] ===")
        lines.append(cmd)
        lines.append("")

OUT.write_text("\n".join(lines), encoding="utf-8")
print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")
