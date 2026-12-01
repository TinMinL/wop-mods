from pathlib import Path

src = Path(r"D:\WarThunderOffline\pl15-port\build_package.py")
text = src.read_text(encoding="utf-8")

text = text.replace('PKG = OUT / "package" / "pl15_flankers"',
                    'PKG = OUT / "package_triple" / "pl15_flankers"')
text = text.replace('"version": "2.1.0",', '"version": "2.2.0",')
text = text.replace(
    '"description": "J-11B 6 发、J-15T 8 发、J-16 10 发基础版，另有 14 / 14+2 / 16 发、机腹 16+2 / 18 发，以及 18 发 Kh-38ML / Kh-38MT 实验预设（机腹部分需要可选模型补丁）。"',
    '"description": "实验版：J-16 3/10 号挂点三联（PL-15 与 Kh-38ML/MT），2-11 号双联 20 发预设；保留 2.1 的机腹与 Kh-38 预设。"')

marker = '            presets[f"{PREFIX}j16_{suffix}_18"] = [(i, kh_choice[i]) for i in range(1, 13)]\n'
extra = '''
        # 三联炸弹适配器：3 / 10 号挂点
        triple_blocks = {}
        triple_choice = {}
        for index, pylon, emitters in (
            (3, "pylon_3", ("pylon_3_ch_lgb_gb250_mod_ik_001", "pylon_3_ch_lgb_gb250_mod_ik_002", "pylon_3_ch_lgb_gb250_mod_ik_003")),
            (10, "pylon_4", ("pylon_3_ch_lgb_gb250_mod_ik_004", "pylon_3_ch_lgb_gb250_mod_ik_005", "pylon_3_ch_lgb_gb250_mod_ik_006")),
        ):
            source_block = added[f"{PREFIX}{index}"]
            block = deepcopy(source_block)
            put(block, "name", Str(f"{PREFIX}triple_{index}"))
            put(block, "reqModification", Str(UNLOCK))
            put(block, "iconType", Str("missile_air_to_uni_middle_x3"))
            single = source_block.get_first("Weapon")
            mounts = []
            for j, emitter in enumerate(emitters):
                weapon = deepcopy(single)
                put(weapon, "emitter", Str(emitter))
                put(weapon, "order", Int(index + j * 12))
                mounts.append(weapon)
            block[Name.of("Weapon")] = mounts
            show = block.get_first("ShowNodes")
            old_nodes = [str(n) for n in show.get("node", [])]
            show[Name.of("node")] = [Str(pylon)]
            hide = block.get_first("HideNodes")
            if hide is None:
                hide = DictSection()
                block.add(Name.of("HideNodes"), hide)
            for node in old_nodes:
                if node != pylon:
                    hide.add(Name.of("node"), Str(node))
            for node in (f"{pylon}_ch_triple_bomb_adapter_01", f"{pylon}_ch_triple_bomb_adapter"):
                show.add(Name.of("node"), Str(node))
            slots[index].add(Name.of("WeaponPreset"), block)
            triple_blocks[index] = block
            triple_choice[index] = f"{PREFIX}triple_{index}"

        triple_mounts = [(i, triple_choice.get(i, f"{PREFIX}{i}")) for i in range(2, 12)]
        presets[f"{PREFIX}j16_triple_14"] = triple_mounts
        presets[f"{PREFIX}j16_triple_16"] = triple_mounts + [(i, f"{PREFIX}outer_{i}") for i in (1, 12)]

        # 三联 Kh-38ML / MT：同样的 3/10 适配器，武器换成 Kh-38
        for suffix, (weapon_path, icon) in kh_variants.items():
            kh_triple_choice = {}
            for index in (3, 10):
                block = deepcopy(triple_blocks[index])
                put(block, "name", Str(f"{PREFIX}{suffix}_triple_{index}"))
                block.pop(Name.of("reqModification"), None)
                put(block, "iconType", Str("missile_air_to_uni_middle_x3"))
                for weapon in block["Weapon"]:
                    put(weapon, "blk", Str(weapon_path))
                    put(weapon, "trigger", Str("atgm"))
                    weapon.pop(Name.of("machLimit"), None)
                slots[index].add(Name.of("WeaponPreset"), block)
                kh_triple_choice[index] = f"{PREFIX}{suffix}_triple_{index}"
            kh_mounts = [(i, kh_triple_choice.get(i, f"{PREFIX}{suffix}_{i}")) for i in range(2, 12)]
            presets[f"{PREFIX}j16_{suffix}_triple_14"] = kh_mounts
            presets[f"{PREFIX}j16_{suffix}_triple_16"] = kh_mounts + [(i, f"{PREFIX}{suffix}_outer_{i}") for i in (1, 12)]

        # 2-11 号隐藏双联：20 发预设（外观可能仍是单挂，见 README）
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
            hide = block.get_first("HideNodes")
            if hide is None:
                hide = DictSection()
                block.add(Name.of("HideNodes"), hide)
            for node in old_nodes:
                if node != f"pylon_{index}":
                    hide.add(Name.of("node"), Str(node))
            slots[index].add(Name.of("WeaponPreset"), block)
            twin_choice[index] = f"{PREFIX}twin_{index}"
        presets[f"{PREFIX}j16_twin_20"] = [(i, twin_choice[i]) for i in range(2, 12)]
'''

if marker not in text:
    raise SystemExit("marker missing")
text = text.replace(marker, marker + extra)
Path(r"D:\WarThunderOffline\pl15-port\build_triple_package.py").write_text(text, encoding="utf-8")
print("written", len(text))
