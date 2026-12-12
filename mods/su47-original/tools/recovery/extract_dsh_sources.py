import json
import os
import subprocess
from pathlib import Path

ZST_PATH = os.path.expandvars(
    r"%USERPROFILE%\.dsh\sessions\--D-WarThunderOffline--\session-f1ba49f7-afd2-424f-b679-ebdf4f107ef5\session.v4.jsonl.zstd"
)
OUT_DIR = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\recovered-dsh")
OUT_DIR.mkdir(parents=True, exist_ok=True)
(OUT_DIR / "first-writes").mkdir(exist_ok=True)
(OUT_DIR / "patches").mkdir(exist_ok=True)

WANT_SEQS = {
    287, 295, 326, 349, 361, 369, 377, 385, 393, 401, 409,
    1905, 1913, 1929, 1937, 1945, 1967, 1981, 2030,
    2067, 2081, 2087, 2103, 2145, 2175, 2226, 2242, 2287,
    2309, 2315, 2345, 2386, 2394, 2480, 2518, 2532, 2546,
    2554, 2562, 2570, 2578, 2582, 2604, 2620, 2644, 2695,
    2709, 2725, 2741, 2749, 2830, 2846, 2958, 3023, 3053,
    3061, 3069, 3077, 3652, 3666, 3856, 3864, 3878, 3892,
    4010, 4018, 4034, 4080, 4102, 4141, 4149, 4157, 4197,
}


def main():
    proc = subprocess.Popen(
        ["zstd", "-dc", ZST_PATH],
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    captured = {}
    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        ev = json.loads(line)
        seq = ev.get("seq")
        if seq in WANT_SEQS and ev.get("type") == "tool/call":
            d = ev.get("data", {})
            args = d.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    pass
            captured[seq] = {
                "seq": seq,
                "name": d.get("name") or d.get("tool"),
                "args": args,
            }
    proc.wait()

    # Save first writes directly
    for seq in (295, 1945, 1967, 2067, 2081, 2145, 2309, 2582, 3023):
        item = captured.get(seq)
        if not item:
            continue
        args = item["args"]
        fp = args.get("file_path") or args.get("path") or f"seq_{seq}"
        base = os.path.basename(fp)
        content = args.get("content") or ""
        out_name = f"seq{seq}_{base}"
        (OUT_DIR / "first-writes" / out_name).write_text(content, encoding="utf-8")
        print(f"Saved first-write: {out_name} ({len(content)} chars)")

    # Save tooling & dag4blend notes
    tooling_lines = []
    for seq in (287, 326, 349, 361, 369, 377, 385, 393, 401, 409, 1905, 1913, 1929, 1937, 1981, 2030):
        item = captured.get(seq)
        if not item:
            continue
        tooling_lines.append(f"===== seq={seq} [{item['name']}] =====")
        if item["name"] == "pwsh":
            tooling_lines.append(item["args"].get("command", ""))
        else:
            tooling_lines.append(json.dumps(item["args"], ensure_ascii=False, indent=2))
        tooling_lines.append("")
    (OUT_DIR / "patches" / "tooling_and_dag4blend.txt").write_text(
        "\n".join(tooling_lines), encoding="utf-8"
    )

    # Save all edit/pwsh patch events as structured json for deterministic replay
    patch_records = []
    for seq in sorted(captured):
        if seq in (287, 295, 326, 349, 361, 369, 377, 385, 393, 401, 409, 1905, 1913, 1929, 1937, 1981, 2030):
            continue
        patch_records.append(captured[seq])
    (OUT_DIR / "patches" / "script_patch_chain.json").write_text(
        json.dumps(patch_records, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Saved {len(patch_records)} script events to script_patch_chain.json")


if __name__ == "__main__":
    main()
