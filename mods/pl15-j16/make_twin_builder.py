from pathlib import Path

src = Path(r"D:\WarThunderOffline\pl15-port\build_package.py")
text = src.read_text(encoding="utf-8")

text = text.replace('PKG = OUT / "package" / "pl15_flankers"',
                    'PKG = OUT / "package_twin" / "pl15_flankers"')
text = text.replace('"version": "2.1.0",', '"version": "2.2.0",')
text = text.replace(
    '"description": "J-11B 6 发、J-15T 8 发、J-16 10 发基础版，另有 14 / 14+2 / 16 发、机腹 16+2 / 18 发，以及 18 发 Kh-38ML / Kh-38MT 实验预设（机腹部分需要可选模型补丁）。"',
    '"description": "实验版：在 2.1 基础上把 J-16 隐藏的 PL-15 双联架铺到 2-11 全部 PL-15 挂点，新增 20 发双联预设；机腹与 Kh-38 预设保留。"')

marker = '            presets[f"{PREFIX}j16_{suffix}_18"] = [(i, kh_choice[i]) for i in range(1, 13)]\n'
twin = '''
        # 隐藏 PL-15 双联架：铺到 2..11 号 PL-15 挂点
        twin_choice = {}
        for index in range(2, 12):
            source_block = added[f"{PREFIX}{index}"]
            block = deepcopy(source_block)
            put(block, "name", Str(f"{PREFIX}twin_{index}"))
            put(block, "reqModification", Str(UNLOCK))
            put(block, "iconType", Str("missile_type_b_air_to_air_midrange_group"))
            single = source_block.get_first("Weapon")
            mounts = []
            for j, emitter in enumerate((f"pylon_{index}_ch_pft15_launcher_1", f"pylon_{index}_ch_pft15_launcher_2")):
                weapon = deepcopy(single)
                put(weapon, "emitter", Str(emitter))
                put(weapon, "order", Int(index + j * 12))
                mounts.append(weapon)
            block[Name.of("Weapon")] = mounts
            show = block.get_first("ShowNodes")
            old_nodes = [str(n) for n in show.get("node", [])]
            show[Name.of("node")] = [Str(f"pylon_{index}")]
            hide = block.get_first("HideNodes")
            if hide is None:
                hide = DictSection()
                block.add(Name.of("HideNodes"), hide)
            for node in old_nodes:
                if node != f"pylon_{index}":
                    hide.add(Name.of("node"), Str(node))
            for node in (f"pylon_{index}_ch_pft15_launcher", f"pylon_{index}_ch_pft15_launcher_1",
                         f"pylon_{index}_ch_pft15_launcher_2", f"pylon_{index}_ch_pl15_missile_real"):
                show.add(Name.of("node"), Str(node))
            slots[index].add(Name.of("WeaponPreset"), block)
            twin_choice[index] = f"{PREFIX}twin_{index}"
        presets[f"{PREFIX}j16_twin_20"] = [(i, twin_choice[i]) for i in range(2, 12)]
'''

if marker not in text:
    raise SystemExit("marker missing")
text = text.replace(marker, marker + twin)
Path(r"D:\WarThunderOffline\pl15-port\build_twin_package.py").write_text(text, encoding="utf-8")
print("written", len(text))
