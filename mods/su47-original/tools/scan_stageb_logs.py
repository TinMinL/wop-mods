from pathlib import Path

for name, start_hint in [
    ("2026_11_23_02_16_57__4960.log", 12700),
    ("2026_11_23_02_19_32__36268.log", 18300),
]:
    p = Path(r"D:\WarThunderOffline\WarThunderOffline\work\logs") / name
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    print(f"\n================ {name} (from L{start_hint}) ================")
    for idx, line in enumerate(lines[start_hint - 1 :], start_hint):
        low = line.lower()
        if any(k in low for k in ("su47orig", "su47_orig", "-nan", "drown", "_clip", "[e]", "[w]", "error", "respawn", "gear", "not found", "collision", "skeleton", "guihangar::load_model")):
            if "dx12: pipeline" in low or "su47_ace" in low:
                continue
            print(f"  L{idx:5d}: {line[:220]}")
