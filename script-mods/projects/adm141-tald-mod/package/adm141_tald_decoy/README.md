# ADM-141 TALD / ITALD 脚本诱饵大脑 (`adm141_tald_decoy` v0.3.2-mvp)

> 适用版本：WOP 0.9.5 / 客户端 `>=2.61.0.0 <3.0.0`  
> 需配合 `adm141_tald` (`v0.2.2`) 2.61 PBR 模型与完整 DM 碰撞资产包使用  
> 装载工具：`D:\WarThunderOffline\wop-script-mod-loader\ScriptModManager-Admin.cmd`

## 0.3.2-mvp 升级亮点

1. **回归完整 `a_4b` 原生损伤架构，根除 `v0.3.1-mvp` 仍在发生的 4 秒跳伞自毁（`REASON_BAILOUT`）**：
   - `v0.3.1-mvp` 的伪单节点方案（`thisIsFakeDM` + 仅留 `fuse_dm`）在配 `fm/a_4b.blk` 时仍会被 `FlightModelWrap` 判残触发 4 秒跳伞；
   - 本版保留 `a_4b` 原生 `DamageParts`、`DamageEffects`、`MetaPartsBlk` 与 `bailout` 参数，直接对接 `adm141_tald v0.2.2` `_dm.dag` 中齐备的 59 个居中 `a_4b *_dm` 零件节点 + 3 个 `_Clip*Gear`，保证结构 100% 完好、不再自毁。
2. **保留高拟真雷达截面积倍率与匹配初速巡航**：
   - A 型 `25×`、C 型 `50×` 雷达截面放大，零扣票 + 发射匹配初速 + `/decoy` 局内探针指令。
