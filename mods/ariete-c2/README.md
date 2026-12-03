# C2 Ariete（公羊 C2）WOP 0.9.6 陆战模组工程源码

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 `LICENSE` 与 `NOTICE.md`）
> **定位**：面向 WOP `0.9.6`（客户端 `2.61.0.11` / 模组 API `1`）的意大利陆战完全体 **C2 Ariete（`mod_ariete_c2_c2`）** 全套提取、Blender 拼装、CDK 编译与打包源码。

---

## 一、改装特性与规格

- **底盘与动力**：1,500 hp 升级动力包、满配战斗全重 `58,000 kg`、DST 570 P0 加宽履带（`0.61 m`）。
- **火力与全电驱**：炮塔水平 `45°/s`、俯仰 `25°/s`（顶层 + `tank_smoke_screen_system_mod` 双路同步）；移植半人马 II 车顶 `12.7mm M2HB` Hitrole 遥控武器站（400 发、`90°/s`、`emtr_mg_flame_01`）。
- **光电与观瞄**：`Lothar-SD` 炮手护罩 + `Attila-D` 车长周视镜，双三代热像 `1200×800`（`nightVision` 基础 + `night_vision_system` 双路径同步）。
- **复合装甲与 DM**：WAR 炮塔前颊楔形块 + PSO 车体/炮塔厚复合侧裙 + 强化 `hull_spall_liner`（30 mm / 250 HP）+ `gun_barrel_01_dm`。

---

## 二、目录结构与六步复现管线

| 脚本 / 文档 | 职责 |
| --- | --- |
| [`models/extract_donors.py`](models/extract_donors.py) | 通过 `dae_wto` 只读提取 AMV PT1 / WAR / PSO / Centauro II 参考底模与碰撞（含 `fixAssetClasses()` 与 `CollisionGeom` `parentBone=None` 修复） |
| [`models/gen_textures.py`](models/gen_textures.py) | 生成意大利现代橄榄绿 / 枪钢 / 光电 PBR 贴图（严格保持 `_n.tga` 原 `R=Nx, G=Ny, B=Metal, A=Smooth`） |
| [`models/assemble_c2_scene.py`](models/assemble_c2_scene.py) | Blender 5.3 交互/无头拼装 `ariete_c2.blend`，清理 `.001` 重名、统一 `CHANGE @ M` 正缩放骨链与挂载 `DM_Collision` |
| [`models/export_c2_dags.py`](models/export_c2_dags.py) | 便携 Blender 4.5 + `dag4blend 2.13.1` 无头导出 `.lod00..03` / `_dmg` / `_dm` / `_xray.dag`（精确分离 `DynModel` 与 `CollisionGeom` 绕序） |
| [`models/compile_c2_assets.py`](models/compile_c2_assets.py) | WT CDK `daBuild-dev.exe` 编译 11 资源 `.grp` 与 `.dxp.bin`，截取缓存头并执行二进制回读校验 |
| [`build.py`](build.py) | 双路径序列化 `native/mod_ariete_c2_c2.blk`、增量 `loc/units.csv`、封装单层 API 1 ZIP |
| [`开发记录.md`](开发记录.md) | 详尽开发日志、`.clog` 排雷、`wtm`/`vol6` 实测数据与避坑复盘 |

### WOP `0.9.6` 安装重要提醒

- 本模组包含原生 3D `.grp`/`.dxp.bin` 资产（`vehicle.asset`），**切勿直接把 `.zip` 丢进 `Mod\` 目录就开游戏**（会跳过 `grp_hdr.vromfs.bin` 资产注入并导致试驾报 `Undefined res` 无限转圈）。
- 请先移除 `Mod\` 下旧裸包，再打开 **`WOPModWorkshop.exe`** 切换目录至 `WOP 0.9.6`，导入、启用并点击 **【应用更改】** 等 4 步完成。
- 陆战 3D 骨骼矩阵、绕序差异与 WT Live（`pkg_local` + `UserMissions`）迁移方法详见：[../../docs/guides/2.61-原创3D模型与动画避坑手册.md](../../docs/guides/2.61-原创3D模型与动画避坑手册.md)。

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
