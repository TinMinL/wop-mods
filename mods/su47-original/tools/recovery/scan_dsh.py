import json
import os
import subprocess
import sys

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

    types = {}
    tool_names = {}
    interesting_files = {}
    tool_setup = []
    sample_patch_seq = None

    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        ev = json.loads(line)
        t = ev.get("type")
        types[t] = types.get(t, 0) + 1
        if t == "tool/call":
            d = ev.get("data", {})
            name = d.get("name") or d.get("tool")
            tool_names[name] = tool_names.get(name, 0) + 1
            args = d.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    pass
            seq = ev.get("seq")
            if isinstance(args, dict):
                path = (
                    args.get("path")
                    or args.get("file_path")
                    or args.get("target_file")
                    or ""
                )
                if path and any(
                    k in path.lower()
                    for k in (
                        "su47",
                        "su_47",
                        "dag",
                        "cube",
                        "wedge",
                        "probe",
                        "blender",
                        "dabuild",
                        "cdk",
                        "dagormat",
                        "settings.py",
                    )
                ):
                    interesting_files.setdefault(path, []).append((seq, name))
                cmd = args.get("command") or args.get("cmd") or ""
                if cmd and any(
                    k in cmd.lower()
                    for k in (
                        "blender",
                        "dag4blend",
                        "dabuild",
                        "warthundercdk",
                        "cdk",
                        "github.com/gaijin",
                        "download.blender",
                        "dagorengine",
                    )
                ):
                    if any(
                        k in cmd.lower()
                        for k in (
                            "http",
                            "curl",
                            "invoke-webrequest",
                            "git clone",
                            "expand-archive",
                            "tar",
                            "msiexec",
                            "download",
                            "winget",
                            "release",
                            "7z",
                            "inno",
                        )
                    ):
                        tool_setup.append((seq, cmd[:300].replace("\n", " | ")))
            if name in ("edit", "patch", "apply_patch") and sample_patch_seq is None:
                sample_patch_seq = (seq, name, list(args.keys()) if isinstance(args, dict) else type(args).__name__)

    proc.wait()
    print("Event types:", types)
    print("Tool names:", tool_names)
    print("Sample edit/patch:", sample_patch_seq)
    print("\n=== Interesting written/edited files ===")
    for p, evs in sorted(interesting_files.items()):
        # Only show write/edit/patch ops if list is long, or show breakdown
        write_ops = [(s, n) for s, n in evs if n not in ("read", "read_file", "view")]
        if write_ops:
            print(f"  {p}: {len(write_ops)} write/edit ops (total {len(evs)}) -> {write_ops}")
    print("\n=== Tool setup commands ===")
    for seq, c in tool_setup:
        print(f"  seq={seq}: {c}")


if __name__ == "__main__":
    main()
