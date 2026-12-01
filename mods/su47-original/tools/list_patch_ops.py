import json
from pathlib import Path

P = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\recovered-dsh\patches\script_patch_chain.json")
records = json.loads(P.read_text(encoding="utf-8"))

# Group by target script mentioned in patch
for rec in records:
    seq = rec["seq"]
    name = rec["name"]
    args = rec["args"]
    if name in ("write", "edit"):
        fp = args.get("file_path") or args.get("path")
        print(f"seq={seq:4d} [{name:5s}] {fp}")
    elif name == "pwsh":
        cmd = args.get("command", "")
        # detect which file is modified
        targets = []
        for fn in (
            "build_su47_blockout.py",
            "build_su47_model_package.py",
            "make_su47_texture.py",
            "render_su47_preview.py",
            "inspect_dag.py",
        ):
            if fn in cmd:
                targets.append(fn)
        is_mod = any(
            k in cmd.lower()
            for k in ("set-content", "write_text", "out-file")
        )
        print(f"seq={seq:4d} [pwsh ] mod={is_mod} targets={targets} len={len(cmd)}")
