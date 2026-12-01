# ADM-141 TALD / ITALD 0.2.0 (自定义四态 3D 模型 + 平飞与图标全面修复版)

适用于 WOP 0.9.5、离线客户端 2.61.0.11、WOP 模组管理器 v1.6 和 framework 1.2。

## 0.2.0 升级亮点

1. **原创四态 3D 诱饵模型与海军战术涂装（`GRP2 + DxP2`）**：
   - 使用 Blender 4.5 + `dag4blend` + CDK `daBuild v1.38` 自制 **ADM-141A / ADM-141C** 四态 `dynModel`（`adm141a_folded`、`adm141a_deployed`、`adm141c_folded`、`adm141c_deployed`）及 `1024×1024` 美海军浅海鸥灰 + 国际橙高可视诱饵识别带涂装；
   - 挂载点显示折翼紧凑外挂（翼宽缩收贴体），离架后自动切换为 `1.55 m` 平直展开翼构型；`ADM-141C ITALD` 额外带有标志性的**机腹 J700 涡喷进气道与尾部圆形尾喷口**。
2. **修复 `ADM-141C` 上仰抬头问题**：
   - 将 `ADM-141C` 的自动驾驶高度目标与俯仰限幅从 `(25000 m, [-5.0°, +0.2°])` 校准为 `(10.0 m, [-0.2°, +0.2°])`，彻底消除平飞阶段轻微上仰的问题。
3. **补全 UI 图标与驾驶舱 MFD / ILS 本地化**：
   - 将双联 `ADM-141C` 挂载槽图标从不存在的 `missile_air_to_uni_x2` 替换为原生 `glide_guided_bomb_middle_jdam_group_x2`；
   - 新增 `lang/ui.csv`（F/A-18C MFD `TALD` / `ITALD` 与 ILS 显示键）和 `lang/units.csv`（Phase 2 专用 AI 诱饵单位 `mod_adm141_decoy_a` / `mod_adm141_decoy_c` 名称键）。

## 安装与联动说明

1. 退出游戏；若同时启用了脚本诱饵模组 `adm141_tald_decoy`，请**先在 `ScriptModManager-Admin.cmd` 中停用它并关闭脚本管理器**（两个管理器不可并发，否则会触发 `aces.vromfs.bin` 锁或基准校验冲突）。
2. 启动 `WOPModManager-Admin.cmd`（v1.6），安装并启用 `adm141_tald_wop95_v0.2.0.zip`，等待重打包完成后**关闭 v1.6 管理器**。
3. 再启动 `ScriptModManager-Admin.cmd`，升级并启用 `adm141_tald_decoy_v0.3.0-mvp.zip`（即可让空中刷出的诱饵实体同样使用本包提供的展开 3D 诱饵模型与匹配初速！）。
