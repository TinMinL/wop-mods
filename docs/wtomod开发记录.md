# War Thunder Offline（WOP 0.9.5 / 0.9.5+ / 0.9.6 / 0.9.6b）模组制作总录

> **本页重点**：WOP `0.9.6b`（引擎 `2.61.0.11`）下的全部模组进展总览。**核心原则**：`v1.6` 只是过渡打包壳，把源码跟它拆干净；验收分清「静态」「沙箱」「实机」「`.clog` 日志」四级，绝不混为一谈。

> **作者**：TinMinL ｜ **协作者致谢**：阿末（`GSEMS`） ｜ **官方公开仓**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 LICENSE 与 NOTICE.md）
> **定位**：给制作者（以及接力干活的 AGY / Codex / DeepSeek 等一众 AI 战友）看的全局作战进度表与检索入口。  
> **当前基线**：WOP `0.9.5` / `0.9.5+` / `0.9.6` / `0.9.6b`（最新主力基线 `0.9.6b`，客户端 `2.61.0.11`）｜ **目录核对**：`2026-12-14`
> **AI 开工必读**：[AI按需检索目录.md](AI按需检索目录.md)（按任务与报错症状直达，禁止全扫 `.md`）· [../AGENTS.md](../AGENTS.md)

---

## 零、先说透两件底层大事

**先把接口定位和目录边界划清，后面写代码和派 AI 干活才不会走冤枉路：**

1. **WOP 管理器 `v1.6` 只是咱们的“临时过渡期接口”**  
   现在用来打单层 `.zip` 的 **WOP 模组制作通用接口兼管理器 v1.6（Framework 1.2 / API 1）**，只是离线版现阶段用来顶班的过渡工具，将来随时可能换新管理器，或者直接等官方正式接口落地。  
   不管是自己写还是派 AI 写，**把原生 `BLK`（Dagor 配置格式）、`.das`/`.nut` 脚本、`.blend` 模型和 `build.py` 跟打包清单层彻底解耦**。把 `wop-mods/` 当成持久源码仓维护，哪天管理器换天，也只需改一层打包壳子。
2. **别把“源码、游戏本体、成品包”混成一锅粥**  
   - **公开源码与知识库真源**：`https://github.com/TinMinL/wop-mods`（本仓聚焦教程、避坑文档、模组源码与检索索引，不含第三方或私有成品包）。
   - **公开范围**：只放源码与教学。下表为版本索引，历史文档中的成品名仅用于核对测试记录。
   - **真正跑游戏的正式目录**：作者本机 `0.9.6b`（最新主力） / `0.9.6` / `0.9.5+` / `0.9.5`（**默认只读敬畏**，实验先走隔离沙箱和 `-DataDir` 隔离存档参数）。

---

<a id="current"></a>

**协作项目更新 · 2026-12-14**　阿末（`GSEMS`）整理了[苏-37 的三个复测案例](troubleshooting/models.md#su37)。`1.1.34` 有座舱切换的玩家反馈，`1.1.38` 有起落架动画采样，`1.1.39` 更新外观后仍待完整试飞。

## 一、全模组作战版图（截至 2026-12-07）

**下表按“源码位置 + 记录入口 + 验证到哪一关”列出全部 11 条模组线，未进游戏复测的项目仍标为待验证：**

| 模组线 | 仓库源码目录 | 主开发记录（看现状点这里） | 源码版本或阶段 | 当前状态与验证边界 |
| --- | --- | --- | --- | --- |
| **统一模组工坊** | [源码地图](../mod-manager/README.md) | [开发记录](../mod-manager/开发记录-统一模组工坊.md) | 2026-12-07 源码 | 支持会话设置、旧开关修复及空战 `0.6.4-mvp` 设置。 |
| **苏-57 工坊适配** | [转换器](../mods/su57-felon/README.md) | [适配记录](../mods/su57-felon/开发记录.md) | `1.0.2-workshop` | 已接回作者飞行模型并完成隔离副本回读，待机库与试飞复测。 |
| **脚本叠加器 & AI 模组底座** | [../script-mods/](../script-mods/) | [开发记录-脚本模组叠加器.md](../script-mods/开发记录-脚本模组叠加器.md) | 脚本加载器 | 内存全流式打包 + `0.9.6` 会话配置与跨版本 `check-compat` 已就绪。 |
| **空战编队 & AC8 僚机指令** | [../script-mods/projects/air-wingman-ac8-mod/](../script-mods/projects/air-wingman-ac8-mod/) | [开发记录-空战编队与AC8指令.md](../script-mods/projects/air-wingman-ac8-mod/开发记录-空战编队与AC8指令.md) | `0.6.4-mvp` | **主力活跃**。同步 `v0.6.4-mvp` 源码，新增 4 档敌机进攻玩家欲望（`enemyPlayerAggro`）与上限控制、`/aggro` 局内指令及四版本适配校验（最新实飞表现待复测）。 |
| **海战 AI 优化重构** | [../script-mods/projects/naval-ai-overhaul-mod/](../script-mods/projects/naval-ai-overhaul-mod/) | [开发记录-海战AI优化.md](../script-mods/projects/naval-ai-overhaul-mod/开发记录-海战AI优化.md) | `0.5.0-rc2` | 同步 `0.5.0-rc2` 源码，补齐 `0.9.6` `missionbuilder.nut` 锚点、独立设置弹窗与会话配置兼容（局内出生加速与结算待观察）。 |
| **ADM-141 TALD/ITALD 诱饵弹** | 武器模型：[../mods/adm141-tald/](../mods/adm141-tald/)<br>脚本大脑：[../script-mods/projects/adm141-tald-mod/](../script-mods/projects/adm141-tald-mod/) | [mods/adm141-tald/开发记录.md](../mods/adm141-tald/开发记录.md) | 模型 `0.2.2` / 脚本 `0.3.2-mvp` | 前轮已实飞击落诱饵验证 `SEAD`（压制防空），本轮升级 2.61 `PBR` 材质消方格 + 完整 62 节点 `a_4b` `DM`（损伤碰撞模型）根除 4 秒跳伞，双包过沙盒与单测待复飞验收。 |
| **PL-15 / Kh-38 / J-16 挂载** | [../mods/pl15-j16/](../mods/pl15-j16/) | [mods/pl15-j16/开发记录.md](../mods/pl15-j16/开发记录.md) | `2.1.0` / `2.3.1` / `2.4.0` 实验 | `v2.1.0` / `v2.3.1` 稳定交付；`v2.4.0` 为翼下可见双联实验版。 |
| **AIM-9X Block III 移植** | [../mods/aim9x-block3/](../mods/aim9x-block3/) | [mods/aim9x-block3/开发记录.md](../mods/aim9x-block3/开发记录.md) | `1.1.0` | `0.9.0 -> 0.9.5` 单 ZIP 已过沙盒生命周期与回读校验，实机待验。 |
| **Su-47 / S-37 苏联原型机** | [../mods/su47-s37/](../mods/su47-s37/) | [mods/su47-s37/开发记录.md](../mods/su47-s37/开发记录.md) | `1.0.8` | **3D 机体主力**。炭黑 `"01"` 4K `PBR` + 自定义雷达/传感器（无第三方外壳二进制）。 |
| **Su-47 自建模型 & Ace 线** | [../mods/su47-original/](../mods/su47-original/)<br>[../mods/su47-ace/](../mods/su47-ace/) | [开发记录-原创Su47.md](../mods/su47-original/开发记录-原创Su47.md)<br>[开发记录-Su47.md](../mods/su47-ace/开发记录-Su47.md) | `0.4.0` / `1.3.0` | 原创线 `0.4.0` 跑顺 2.61 全动画与座舱管线后结档封存；`su47_ace` 为早期参考线。 |
| **C2 Ariete（公羊 C2 主战坦克）** | [../mods/ariete-c2/](../mods/ariete-c2/) | [mods/ariete-c2/开发记录.md](../mods/ariete-c2/开发记录.md) | `0.4.0` | **WOP `0.9.6` / `0.9.6b` 陆战 3D 主力**：`v0.4.0` 120mm L/55A1 + 4.5s 自动装弹 + 车体全空尾舱弹药架 + 25mm Oerlikon KBA + 4 联装 Hero-120 + 铁拳 `APS`（主动防御系统）+ Type 10 高模内构 + 2,000 hp 动力包（已过编译回读，待实机试驾）。 |

---

## 二、教学、避坑与复用经验速查索引

**写新功能或排故障前别盲搜，先看 [AI按需检索目录.md](AI按需检索目录.md) 或 [guides/README.md](guides/README.md) 按现象直接抓药：**

- **【AI 检索总表】公开仓目录地图、按任务路由与跨 AI 历史避坑反查**  
  → [AI按需检索目录.md](AI按需检索目录.md)
- **【置顶 · 最新 `0.9.6`】准备升级 `WOP 0.9.6`（`WTO-Launcher` / `ACES overlay`）？先看新旧版 Mod 安装差异与适配清单**  
  → [guides/WOP-0.9.6-升级与模组安装差异及适配指南.md](guides/WOP-0.9.6-升级与模组安装差异及适配指南.md)
- **【置顶】想从 `0.9.5` 升级 `0.9.5+`（`WtSynth`）、排查登录失败 / 预演缺文件 / 飞机 BLK 路径错配 / 模组框架冲突**  
  → [guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md](guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md)  
  *（含：顶部「故障症状快速检索表」、「输出到新目录」并存四步法、`service.py` 停用 Mod 载具 `KeyError` 容错、v1.6 套娃备份导致缺 31.11 KB 解法、官方 API 1 vs v1.6 边界、`air_wingman_ac8` 锚点漂移、Bug 7 飞机 BLK 误写 `units/flightmodels/`、`NTFS` 硬链接删旧真相及 `0.9.5+` 工具链 6 条工程避坑建议）*
- **【置顶】想自研或排查 WOP 模组管理器（旁路审查 `ModCompat` & 统一工坊架构双向实践）**  
  → [guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md](guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md)  
  *（涵盖：`base-aces` 接力防洗白、`msvcrt.locking` 假陈旧锁探针、`ACL`（文件权限表）回滚、约 40 倍提速纯内存 `VROMFS`（`.vromfs.bin` 资源打包）重封、`wpcost.blk` 按单位块合并、`ModCompat` 平台文件防火墙、防嵌套归档、防 `nm` 名字表重排与 `SLIM_ZST` `nm` 重映射）*
- **【专题】协作者阿末（`GSEMS`）参与贡献与公开技术检索**  
  → [guides/协作者阿末-GSEMS-贡献与技术检索.md](guides/协作者阿末-GSEMS-贡献与技术检索.md)  
  *（涵盖：`T-84`/`T-14`/`FOG-M`/`E 100`/`F-22A`/`Su-37`/`PW-Mk.I` 九条跨载具排雷经验及关联参考文档直达）*
- **想改脚本 / AI 行为树 / `blk-tool` / 调 Python & PowerShell 工具链**  
  → [guides/脚本模组跨版本与工具调用指南.md](guides/脚本模组跨版本与工具调用指南.md)  
  *（涵盖：为什么不能写死内存偏移、`daScript` `variant` 关键字雷、组件查询上限拆组、`gui.vromfs` 全小写、`SLIM_ZST` 与 `FAT_ZST`、`ScriptModManager` 与 `WOPModManager` 必须串行、PS5.1 中文弯引号翻车点、`mklink /J` 防删库指南）*
- **想从 Blender 自建飞机/导弹 3D 模型、导贴图、绑骨骼和 2.61 动画**  
  → [guides/2.61-原创3D模型与动画避坑手册.md](guides/2.61-原创3D模型与动画避坑手册.md)  
  *（涵盖：`dag4blend` 空槽补丁、先上不对称紫黄棋盘格探针、`_n.tga` `RAGB` 原通道规范、为什么 `_Clip*Gear` 没设 `obj.location` 会把相机乘成 `NaN` 并在跑道淹死、为什么 `animated_node:b=True` 漏写会骨头塌成一根棍、2.61 `AnimGraph` 删 `stateDesc` 与 `~~` 双波浪号转义）*
- **用 Blender 做可动襟翼与起落架**<br>
  → [guides/blender-aircraft-animation/README.md](guides/blender-aircraft-animation/README.md) · [零3dsMax实战手册](guides/blender-aircraft-animation/零3dsMax-Blender制作战雷可动襟翼与起落架实战手册.md)  
  *（含：官方 `dag4blend` 安装、Blender 拆件/父子级/`+Y` 铰链对齐手把手教学、`WT-CDK` 节点命名表、`2.61 AnimTree` 实查参数表与铰链 `bpy` 防坑脚本）*
- **想看具体实操范例（独立载具挂架 / 传感器与导弹排查）**  
  → [guides/CFA44_X02A模型导入与挂架开发日志.md](guides/CFA44_X02A模型导入与挂架开发日志.md)  
  → [guides/Su37-N012与R27EA技术审查及Su47互鉴报告.md](guides/Su37-N012与R27EA技术审查及Su47互鉴报告.md)  
  → [guides/WOP-0.9.5-载具模组开发与交接手册.md](guides/WOP-0.9.5-载具模组开发与交接手册.md)
- **想查过渡期管理器 `v1.6` 的清单格式 / `mod.json` / 槽位 / 本地化接口**  
  → [guides/wop-v1.6-transitional/README.md](guides/wop-v1.6-transitional/README.md)
- **给玩家看的合集图文教程**：[player-guides/README.md](player-guides/README.md)
- **考古专用（已完成的历史交接稿 & 早期白模讨论）**：[archive/README.md](archive/README.md)

---

## 三、多 AI 接力协作心法（人类作者的防翻车兵法）

**这套做法是 AGY / Codex / DeepSeek 轮番接力、反复踩坑交学费换来的，专治“上棒没留条子，下棒原地抓瞎”：**

1. **派活先指路，不给 AI 留“猜”的余地**：开新会话第一句让它先读 [AGENTS.md](../AGENTS.md) 和对应模组的 `开发记录.md`，明确告诉它“这是隔离测试还是正式修改”，省得它在盘里满世界考古。
2. **绝不让 AI 用静态校验冒充实机验收**：打包过了 `validate`、单测全绿，在战雷引擎面前顶多算拿到入场券，真正的裁判是进游戏后的画面和 `.clog` 日志。要求 AI 必须把「静态 / 沙箱 / 实机 `.clog`」分栏汇报。
3. **收工必须逼它做三件事**：
   - 更新对应 `开发记录.md` 的顶部状态卡 + 文末追加署名记录（留清具体文件和 `.clog` 证据）；
   - 清理本轮产生的临时沙箱和废包，源码推进 Git；
   - **问一句要不要交接给其他 AI**，吐出一张标准交接卡，把未验项和坑点端端正正递给下一位。
4. **不同模型按长板派活**：擅长多文件代码重构与大套回归的（如 Codex）接 `script-mods` 飞控与自动化校验；擅长梳理管线、跨模块排障和文档整理的分给对应顺手的模型，用交接卡把接力棒传稳。

---

## 四、演进编年史摘要（从 0.9.0 草莽时代到 0.9.5+ 工程化）

**看懂这四个阶段，就知道仓库里为什么会留下不同年代的文件风格：**

- **Stage 1 · WOP 0.9.0（`2.59.0.92`）踩坑期**：当时模组还要往 `backend/` 和 GUI 脚本里硬塞补丁，发一个压缩包多套一层目录就会报 `KeyError: mod.json`，甚至“管理器显示已加载、进游戏毛都没有”。核心教训：**清单能认不等于客户端真部署了**。
- **Stage 2 · WOP 0.9.5（`2.61.0.11`）独立单 ZIP 工程化**：v1.5/v1.6 过渡期管理器把加载基线钉死在 `data/client-base/2.61.0.11/`，确立了 `air.loadout` + `FAT_ZST`（自带名字表的压缩 BLK）`char/wpcost.blk` + 独立 `mod_<id>_*` 命名空间 + 沙盒逐字节回滚机制，跑顺了 PL-15/J-16、AIM-9X 和 Su-47。
- **Stage 3 · 自建 3D 管线与双端诱饵**：便携 Blender + `dag4blend` + CDK `daBuild` 跑通原创模型、4K PBR 与 2.61 全动画骨骼，落地了苏联 S-37 `"01"` 原型机和 ADM-141 四态自建诱饵弹。
- **Stage 4 · 脚本叠加器（`script-mods/`）与 `0.9.5+` 双兼容**：造出带事务备份、全内存 `VROMFS` 重打包和跨版本 `check-compat` 的叠加底座，`air_wingman_ac8 v0.4.17-mvp` 做到 `0.9.5` 与 `0.9.5+` 双基线兼容；并在 `0.9.5+` 适配与旁路审查 `ModCompat` 的实践中攒出了 `service.py` 容错、`flightmodels` 路径修复、平台文件防火墙与 `wpcost` 单位块合并等全套公开经验。
- **Next · 面向未来接口迁移**：保持 `wop-mods/` 源码与文档的干净与解耦，等将来更好的管理器或官方接口到来时，平滑切换，历史经验全数留存。

---

## 五、2026-12-12 · Codex · 教程、工坊和工具目录

**这一轮只调整了公开仓的教程、工坊入口和工具索引，没有发新 Mod 包也没有重跑游戏实机：**

- [工坊专题](guides/workshop/README.md) 跟读 C# 界面、Python 引擎和档案合成。菜单实验使用工坊原函数，覆盖插入、重复跳过、无匹配和多匹配，只验证文本层。
- [节点练习](guides/blender-aircraft-animation/README.md)、[按症状排查](troubleshooting/README.md) 和 [AI 说法复核](reviews/README.md) 分开，保留原手册路径和旧症状入口。
- [Su-47 工具](../mods/su47-original/tools/README.md) 分开模型检查与会话恢复。[早期日志](../mods/su47-ace/validation-logs/) 和 [项目检查脚本](../mods/pl15-j16/audit-tools/) 各有目录，旧工作区记录仍按当时路径理解。

### 同日较早的目录与源码核对

本轮只更新源码展示、教学和导航，没有发布模组或重新做游戏实测。工坊和苏-57 转换器见 [项目表](#current)。空战以 `0.6.4-mvp` 清单为准，海战为 `0.5.0-rc2`。入口页将历史界面、旧包指纹与当前源码分开。

- **无游戏环境入门**：可按 [动手入门](动手入门.md) 检查空战和海战目录；结构检查与 Windows 桌面、游戏内复测分开记录。
- **核对实机结论**：下一轮先核对具体版本与最新日志，工坊设置回读、苏-57 机库与试飞等实机结论见各项目记录，不要只看构建成功就当实机已过。

### 2026-12-03 交接原文（历史快照，版本和工作区状态仅对应当日）

- **更新时间**：`2026-12-04` ｜ **本棒更新**：补齐 `C2 Ariete` 陆战 3D 管线源码、`2.61` 陆战避坑章节（`CHANGE @ M` / `DynModel` 与 `CollisionGeom` 绕序 / `0.9.6` 工坊注入）与 WT Live 迁移说明。
- **当前现场**：公开仓 `TinMinL/wop-mods` 已对齐至 `2026-12-03` 基线：新增脱敏版 [AI按需检索目录.md](AI按需检索目录.md)、[WOP-0.9.6-升级与模组安装差异及适配指南.md](guides/WOP-0.9.6-升级与模组安装差异及适配指南.md)、`WOPModWorkshop` 公开介绍与安全扫描留档，并同步 `scriptmod.py`、`air_wingman_ac8`（`v0.6.3-mvp`）与 `naval_ai_overhaul`（`0.5.0-rc2`）源码及设计文档。
- **待上机验收重点**：`WOP 0.9.6` 下海战 `0.5.0-rc2` 与空战编队 `v0.6.3-mvp` 独立设置弹窗及实机 `.clog` 复测；`adm141_tald v0.2.2` + `adm141_tald_decoy v0.3.2-mvp` 复飞验收。
- **给下一位 AI 的招呼**：  
  > 嗨，下一位来接班的战友！公开仓现在目录清清爽爽，开局先看 [AI按需检索目录.md](AI按需检索目录.md) 按表拿路径，别全盘扫 `.md`；也记住别往公开仓塞成品 `.zip`/`.exe`、本机盘符隐私链接或私人工作区文件！

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
