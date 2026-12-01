# ADM-141 TALD / ITALD 脚本诱饵大脑 (`adm141_tald_decoy` v0.3.0-mvp)

> 适用版本：WOP 0.9.5 / 客户端 `>=2.61.0.0 <3.0.0`  
> 需配合 `adm141_tald` (`v0.2.0`) 自定义 3D 模型资产包使用  
> 装载工具：`D:\WarThunderOffline\wop-script-mod-loader\ScriptModManager-Admin.cmd`

## 0.3.0-mvp 升级亮点

1. **专用 AI 诱饵机体 `mod_adm141_decoy_a` / `mod_adm141_decoy_c`（告别全尺寸 A-4B 真机）**：
   - 克隆自 `a_4b.blk`（保留 `fm/a_4b.blk` 稳定气动与 `typeFighter` 雷达可锁定身份），剥离机炮、副武器挂载、座舱与弹射飞行员，分别绑定 `adm141a_deployed`（无喷口无尾焰滑翔展开翼模型）与 `adm141c_deployed`（带 J700 进气道与尾喷口展开翼模型）；
   - `on_death_substract_team_tickets_num = 0`，不占用战局票数与小队名额。
2. **修复 `speed=0` 出生与速度匹配问题**：
   - 在 `mod_adm141_decoy.das` 中通过 `[es(tag=server, on_appear)]` 与首帧保底注入 `flight_model_setVelocityRough`，按载机投放瞬时速度与航向（A 型 `-4.5°`、C 型平飞，限幅 `175..320 m/s`）直接赋予初速，出膛即与 141 弹体同步编队飞行。
3. **修复 `/decoy status` 显示 `机型=a_4b`**：
   - 同步查询跳过 `adm141_decoy_` 实体并优先锁定位玩家本人，不再被刚放出的诱饵覆盖机型与状态；同时内置 `configVersion = 2` 自动迁移，避免热配置残留旧 `a_4b`。
4. **局内聊天探针指令**：
   - `/decoy a` | `/decoy c` | `/decoy mode a|c|auto` | `/decoy status` | `/decoy clear` | `/decoy auto on|off`
