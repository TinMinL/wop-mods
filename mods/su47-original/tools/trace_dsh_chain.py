import json
import os
import subprocess

ZST_PATH = os.path.expandvars(
    r"%USERPROFILE%\.dsh\sessions\--D-WarThunderOffline--\session-f1ba49f7-afd2-424f-b679-ebdf4f107ef5\session.v4.jsonl.zstd"
)

TARGET_SCRIPTS = [
    "build_su47_blockout.py",
    "build_su47_model_package.py",
    "make_su47_texture.py",
    "render_su47_preview.py",
    "inspect_dag.py",
    "blender_export_test.py",
    "MODEL-TOOLCHAIN-PLAN.md",
]


def main():
    proc = subprocess.Popen(
        ["zstd", "-dc", ZST_PATH],
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    script_events = {name: [] for name in TARGET_SCRIPTS}
    dag4blend_patches = []
    download_cmds = []

    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        ev = json.loads(line)
        if ev.get("type") != "tool/call":
            continue
        seq = ev.get("seq")
        d = ev.get("data", {})
        tname = d.get("name") or d.get("tool")
        args = d.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                continue
        if not isinstance(args, dict):
            continue

        if tname in ("write", "edit"):
            fp = args.get("file_path") or args.get("path") or ""
            base = os.path.basename(fp)
            if base in script_events:
                script_events[base].append((seq, tname, fp))
            if "dag4blend" in fp.lower() or "dagormat" in fp.lower():
                dag4blend_patches.append((seq, tname, fp, args))
        elif tname == "pwsh":
            cmd = args.get("command") or ""
            low = cmd.lower()
            # Check downloads/installs of blender, dag4blend, cdk
            if seq < 600 and any(k in low for k in ("http", "git ", "download", "cdk", "blender", "dag4blend", "inno", "7z", "tar.exe")):
                download_cmds.append((seq, cmd))
            # Check patches to dag4blend
            if "dag4blend" in low and any(k in low for k in ("set-content", "write_text", "replace(", "isdigit", "project_active", "settings.py", "build_node_tree")):
                dag4blend_patches.append((seq, "pwsh", "dag4blend", cmd))
            # Check modifications to target scripts via pwsh
            for sname in TARGET_SCRIPTS:
                if sname.lower() in low:
                    if any(k in low for k in ("set-content", "write_text", "out-file", "replace(", "open(", "> ", ">>")):
                        script_events[sname].append((seq, "pwsh", cmd[:160].replace("\n", " | ")))

    proc.wait()

    print("=== EARLY DOWNLOAD / SETUP COMMANDS (seq < 600) ===")
    for seq, cmd in download_cmds:
        first_lines = " | ".join(l.strip() for l in cmd.splitlines()[:4])
        print(f"seq={seq}: {first_lines[:240]}")

    print("\n=== DAG4BLEND PATCHES ===")
    for item in dag4blend_patches:
        print(f"seq={item[0]} [{item[1]}] {item[2]}")

    print("\n=== ALL WRITE/EDIT/PWSH-MOD EVENTS FOR TARGET SCRIPTS ===")
    for sname, evs in script_events.items():
        print(f"\n--- {sname} ({len(evs)} events) ---")
        for seq, tname, info in evs:
            print(f"  seq={seq} [{tname}] {info}")


if __name__ == "__main__":
    main()
