# C2 Ariete（公羊 C2）WOP 0.9.6 陆战模组工程源码

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 `LICENSE` 与 `NOTICE.md`）  
> **定位**：面向 WOP `0.9.6`（客户端 `2.61.0.11` / 模组 API `1`）的意大利陆战完全体 **C2 Ariete（`mod_ariete_c2_c2`）** 全套提取、Blender 拼装、CDK 编译与打包源码。  
> **本页重点**：基于多参考车型资产混装和 CDK 重编打造 `v0.4.0` 完全体公羊 C2：涵盖原厂 `mat_ranges` 迷彩着色还原、120/55 主炮与 4.5s 尾舱自动装弹、清空车体全弹药架、25mm KBA 武器站、四联 Hero-120 FPV（人在回路遥控巡飞弹）、铁拳 APS 与 2,000 hp 动力包。

---

## 一、改装特性与规格（`v0.4.0` 完全体）

**把多车精模组件、`dynModelDesc` 原厂材质槽、尾舱泄压自动装弹与四联 FPV 巡飞弹合装进 `v0.4.0`，做到外观、碰撞、`X-Ray` 内构和武器机制四层统一。**

- **原厂级 PBR（基于物理的渲染）战车涂装**：
  - 按 `dynModelDesc.bin` 原版多材质槽（`mat_ranges`）还原 `dynamic_masked_tank` + `it_camo_olive_green*` 迷彩遮罩、`dynamic_tank_atest`（`texcoord_anim=±1` 履带滚动）、`dynamic_masked_track`、`dynamic_pbr_glass`、`hatching`（X-Ray 射线）等原厂着色器；
  - 经 `stock_stubs` 引用原厂 2K/4K 烘焙 `_c/_n/_ao` 贴图与 `mod_ariete_c2_desc.bin`（66 张贴图、28 材质槽），随包仅带 8 张自制增改贴图；导出时按 `>= 36°` 二面角标锐边切分平滑组（`SG`），消除平面装甲反光鼓包感。
- **120/55 主炮 + 4.5s 尾舱自动装弹 + 车体全空弹药架**：
  - 换装 **`120mm Rh120 L/55A1`** 主炮（`120mm_DM_APDS_FS` DM53 `1750 m/s` / DM43 / DM11 可编程 HE-TF），外观、碰撞与 X-Ray 炮管同步加长 `+1.32 m`（炮口 `X=7.262 m`）；
  - **`4.5 s`** 固定循环尾舱自动装弹机（`autoLoader=true` + 泄压防爆仓 + Type 10 高模 4,715 顶点 `autoloader_xray` / `autoloader_dm`），全电驱炮塔转率 `50°/s`、`30°/s`；
  - 移除 `ammoStowages`、`DamageParts.ammo`、`_dm.dag` 与 `_xray.dag` 中全部 27 组车体 `ammo_body_*`，将 30 发主炮弹药（`15 × 2`）全部移进尾舱泄压防爆架，杜绝车体殉爆。
- **25mm 厄利孔 KBA 遥控武器站**：从 `20mm Rh-202` 升级为 **`25mm Oerlikon KBA B02`**（`560 rpm`、`600` 发、`25mm_M242_APDS_FS` 1385 m/s / `APDS` / `HEI-T`），混装 Leopard 2K 武器站基座 + Freccia 25mm 膛线炮管 + Leopard 2K 高模 X-Ray（2,885 顶点）。
- **4 联装 Hero-120 MITL FPV 巡飞弹**：
  - 炮塔尾舱顶加装可独立俯仰的四联发射箱（`gunner5` / `triggerGroup="special"` / `loiter_pod_01_dm` + 4 枚折叠翼 X-Ray）；
  - 基于原厂 `110mm_spike_freccia` + `spike_nlos` 打造 `gamedata/weapons/mod_ariete_c2/120mm_hero_120_loitering_launcher.blk`，支持 `LOBL`（发射前锁定）+ `LOAL`（发射后锁定）及 `shellFpv` `MITL`（人在回路手操制导），`12 km` / `120 s` 续航、`2.2 kg lx14` / `1,000 mm` 串联破甲部，经 `weapon.native` 与 `loc/units_weaponry.csv` 注入。
- **Challenger 2 BN 高模铁拳 APS + 常驻 12 发烟雾弹**：完整移植 Challenger 2 Black Night 双联 **Iron Fist** 硬杀伤发射器外模与 X-Ray（`8` 发、`0.2 s` 反应）及 4 面 AESA 相控阵天线；在基础 `commonWeapons` 与烟雾改装中**双路常驻 `12` 发 `76mm` 烟雾弹**（`salvo=4`）。
- **实心复合装甲与 2,000 hp 高机动动力包**：全车消除 `spaced_armor_air` 换装 `leopard_2a5_turret_nera`（`NERA` 非爆炸反应装甲）+ 40 mm 内衬、`Lothar-SD` + `Attila-D` 双 `1200×800` 三代热像、`IRST + RALM-101`、`ESS` 热烟，升级 **`2,000 hp @ 2,600 rpm`** 动力包、8 前 4 倒密齿比变速箱与 14 轮液气悬挂。

---

## 二、目录结构与六步复现管线

| 脚本 / 文档 | 职责 |
| --- | --- |
| [`models/extract_donors.py`](models/extract_donors.py) | 通过 `dae_wto` 只读提取 AMV PT1 / WAR / PSO / Centauro II 参考底模与碰撞（含 `fixAssetClasses()` 与 `CollisionGeom` `parentBone=None` 修复） |
| [`models/gen_textures.py`](models/gen_textures.py) | 生成意大利现代橄榄绿 / 枪钢 / 光电 PBR 贴图（严格保持 `_n.tga` 原 `R=Nx, G=Ny, B=Metal, A=Smooth`） |
| [`models/assemble_c2_scene.py`](models/assemble_c2_scene.py) | Blender 5.3 交互/无头拼装 `ariete_c2.blend`，清理 `.001` 重名、统一 `CHANGE @ M` 正缩放骨链与挂载 `DM_Collision` |
| [`models/export_c2_dags.py`](models/export_c2_dags.py) | 便携 Blender 4.5 + `dag4blend 2.13.1` 无头导出 `.lod00..03` / `_dmg` / `_dm` / `_xray.dag`（精确分离 `DynModel` 与 `CollisionGeom` 绕序） |
| [`models/compile_c2_assets.py`](models/compile_c2_assets.py) | WT CDK `daBuild-dev.exe` 编译 11 资源 `.grp` 与 `.dxp.bin`，截取缓存头并执行二进制回读校验 |
| [`build.py`](build.py) | 双路径序列化 `native/mod_ariete_c2_c2.blk` 与 `120mm_hero_120_loitering_launcher.blk`、增量 `loc/units.csv` + `units_weaponry.csv`、封装单层 API 1 ZIP |
| [`开发记录.md`](开发记录.md) | 详尽开发日志、`.clog` 排雷、`wtm`/`vol6` 实测数据与避坑复盘 |

### WOP `0.9.6` 安装重要提醒

- 本模组包含原生 3D `.grp`/`.dxp.bin` 资产（`vehicle.asset`），**切勿直接把 `.zip` 丢进 `Mod\` 目录就开游戏**（会跳过 `grp_hdr.vromfs.bin` 资产注入并导致试驾报 `Undefined res` 无限转圈）。
- 请先移除 `Mod\` 下旧裸包，再打开 **`WOPModWorkshop.exe`** 切换目录至 `WOP 0.9.6`，导入、启用并点击 **【应用更改】** 等 4 步完成。
- 陆战 3D 骨骼矩阵、绕序差异与 WT Live（`pkg_local` + `UserMissions`）迁移方法详见：[../../docs/guides/2.61-原创3D模型与动画避坑手册.md](../../docs/guides/2.61-原创3D模型与动画避坑手册.md)。

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
