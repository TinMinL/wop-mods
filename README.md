# WOP Mods 开源知识库与模组源码仓（War Thunder Offline / WOP 0.9.5 & 0.9.5+ & 0.9.6 & 0.9.6b）

> **作者与版权声明**：主创维护者 **TinMinL**（ https://github.com/TinMinL/wop-mods ）  
> - **全仓原创内容统一协议**：全部原创文档、教程、配图、自研源码、脚本与模型工程均采用 **TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft）**（**必须署名 `TinMinL` 与原仓库链接、严禁任何商业倒卖、任何二改与再分发必须同协议强传染公开全部源码与文档，严禁闭源打包**）  
> - **第三方边界与免责声明**：仅限 **War Thunder Offline（WOP 离线单机环境）** 学习交流，严禁用于官方联机服务器；完整细则、协作者与第三方归属见 [LICENSE](LICENSE) 与 [NOTICE.md](NOTICE.md)。

> **公开范围说明**：  
> - 本公开仓库当前**暂不对外开放成品 `.zip` / `.exe` 安装包下载**（Release 已收为作者私有草稿，仅作者自己可见）。  
> - 本仓库仅作者 **`TinMinL`** 拥有写入、推送与发版权限，面向开发者与模组爱好者公开展示**版本升级排雷、模组管理器架构互鉴、2.61 原创 3D/Blender 动画教程、AI 脚本模组源码与多 AI 协作心法**。

---

## 🤝 共建维护、协作者与社区技术互鉴

- **主创与维护者：`TinMinL`** —— 负责全仓教程体系整理、脚本模组叠加器（`script-mods/`）、ADM-141/PL-15/AIM-9X/Su-47 系列开源源码及 `0.9.5+` / `0.9.6` 适配方案。
- **协作者：`阿末（GSEMS）`** —— 参与多机型/多载具（`T-84`、`T-14`、`FOG-M`、`E 100`、`Su-37 N012`、`F-22A`、`PW-Mk.I` 等）排雷实践与交接标准沉淀，其独立载具成品包与模型工程留存于私人协作区，**脱敏技术经验与公开仓文档检索入口见 → [协作者阿末（GSEMS）贡献与技术检索](docs/guides/协作者阿末-GSEMS-贡献与技术检索.md)**。
- **社区管理器互鉴：`ModCompat` & 统一工坊实践** —— 旁路审查社区新管理器 `ModCompat` 与自研 `0.9.5+` 统一工坊双向沉淀下来的底层解法（`base-aces` 防洗白、`resource-build.lock` 真锁探针、~40x 纯内存 VROMFS 重打包、`wpcost.blk` 按单位块合并、平台独占文件防火墙与 `SLIM_ZST` `nm` 重映射），**完整架构与代码片段见 → [WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md](docs/guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md)**。

---

## 🔥 置顶检索（AI 按需检索总图、版本升级与实战教程直达）

- **【AI 首读总表】WOP Mods AI 按需检索总目录（反全盘扫描 + 按任务路由 + 避坑反查）**  
  → [docs/AI按需检索目录.md](docs/AI按需检索目录.md)
- **【置顶 1 · 最新 `0.9.6`】WOP `0.9.6` 升级与模组安装差异及适配指南**  
  → [docs/guides/WOP-0.9.6-升级与模组安装差异及适配指南.md](docs/guides/WOP-0.9.6-升级与模组安装差异及适配指南.md)  
  *（覆盖 `WTO-Launcher` 模组页与 `data/builtin-vehicles/` 迁移、`overlay/manifest.json` + `nmExtras` + `verify_client --allow-overlay`、`builtIn: true`、`WtSynth` 并存升级与四类 Mod 改动清单）*
- **【置顶 2】WOP `0.9.5` 升级 `0.9.5+`（`WtSynth`）完整指南与常见 Bug 排雷手册**  
  → [docs/guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md](docs/guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md)  
  *（内置顶部「故障症状快速检索表」：覆盖 Bug 1–7——停用 Mod 载具 `KeyError` 锁死登录、`WtSynth` 预演缺 4/3 个小文件（31.11 KB）、`EPERM` 锁、v1.6 边界、`air_wingman_ac8` `.das` 锚点漂移、Bug 7 飞机 BLK 误写进 `units/flightmodels/`、硬链接删旧真相，外加 6 条 `0.9.5+` 工具链避坑建议）*
- **【置顶 3】WOP 模组管理器架构互鉴与排坑参考（`ModCompat` 与统一工坊实践）**  
  → [docs/guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md](docs/guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md)  
  *（专治模组管理器开发四大顽疾：`base-aces` 重建洗白、`msvcrt.locking` 假陈旧锁、2.6 万文件 4 分钟假死重打包、`char/wpcost.blk` 整表互斥；外加 `ModCompat` 的平台防火墙、防嵌套归档/防 `nm` 重排与 `SLIM_ZST` `nm` 重映射精华）*
- **【置顶 4】协作者阿末（`GSEMS`）参与贡献与公开技术检索**  
  → [docs/guides/协作者阿末-GSEMS-贡献与技术检索.md](docs/guides/协作者阿末-GSEMS-贡献与技术检索.md)
- **【置顶 5】给新手人类 & 治嘴犟 AI：零 3ds Max 用 Blender 做战雷可动襟翼与起落架**  
  → [教学合集索引](docs/guides/blender-aircraft-animation/README.md) · [零3dsMax-Blender制作战雷可动襟翼与起落架实战手册.md](docs/guides/blender-aircraft-animation/零3dsMax-Blender制作战雷可动襟翼与起落架实战手册.md)
- **【置顶 6】`2.61.0.11` 原创 3D 模型、PBR 贴图与全动画排雷手册**  
  → [docs/guides/2.61-原创3D模型与动画避坑手册.md](docs/guides/2.61-原创3D模型与动画避坑手册.md)
- **【置顶 7】脚本模组跨版本兼容（`0.9.5` / `0.9.5+` / `0.9.6`）与工具调用避坑指南**  
  → [docs/guides/脚本模组跨版本与工具调用指南.md](docs/guides/脚本模组跨版本与工具调用指南.md)
- **【总枢纽】全模组制作总录 & 多 AI 接力协作规范**  
  → [docs/wtomod开发记录.md](docs/wtomod开发记录.md) · [AGENTS.md](AGENTS.md)

---

## 🗂️ 全仓目录名字与检索地图

> **架构提示**：当前打包体系里提到的 WOP 管理器 `v1.6`（Framework `1.2` / API `1`）仅为**临时过渡期接口方案**，未来可能迁移至新管理器或官方正式接口；本仓源码、BLK/脚本数据与模型工程均尽量保持解耦。

| 仓库目录 / 核心文件 | 目录索引入口 | 中文定位与收录内容 |
| --- | --- | --- |
| **根目录合规与协作入口** | [LICENSE](LICENSE) · [NOTICE.md](NOTICE.md) · [AGENTS.md](AGENTS.md) | **授权声明与多 AI 开发制导**：`TinMinL NC-Copyleft v1.0` 条款、协作者与第三方边界、证据分层与交接协议 |
| **AI 按需检索总目录** | [docs/AI按需检索目录.md](docs/AI按需检索目录.md) | **反全盘扫描首读地图**：统一目录地图、10 类任务路由与跨 AI 历史避坑关键字反查 |
| **文档总枢纽与全局总录（`docs/`）** | [docs/README.md](docs/README.md) · [docs/wtomod开发记录.md](docs/wtomod开发记录.md) | **全仓作战沙盘与文档目录**：各 mod 现状总表、演进编年史、多 AI 分工心法与滚动摘要 |
| **实战教程与避坑手册（`docs/guides/`）** | [docs/guides/README.md](docs/guides/README.md) | **技术指南主库**：含 `0.9.6` 适配、`0.9.5→0.9.5+` 升级排雷、`ModCompat` 架构互鉴、阿末 `GSEMS` 技术检索、Blender 动画合集、2.61 模型避坑、脚本兼容与过渡期 `v1.6` 接口规范 |
| **玩家图文使用说明（`docs/player-guides/`）** | [docs/player-guides/README.md](docs/player-guides/README.md) | **面向玩家的使用教程**：统一模组工坊公开介绍与安全扫描留档、AI 合集包安装步骤与进阶调参 |
| **历史归档区（`docs/archive/`）** | [docs/archive/README.md](docs/archive/README.md) | **已结项阶段存档**：`N012` 交接原档、Su-47 早期白模讨论（5 份）、`空战 0.3.0` 旧规格书与宣传草稿（2 份） |
| **脚本模组叠加器与 AI 模组（`script-mods/`）** | [script-mods/README.md](script-mods/README.md) · [projects/](script-mods/projects/README.md) | **脚本源码与测试区**：内存 VROMFS 叠加器、跨版本体检 `check-compat`、空战编队 AC8（`v0.6.4-mvp`，含敌机仇恨配置与 `0.9.6`/`0.9.6b` 适配）、海战 AI 重构（`0.5.0-rc2`）、ADM-141 诱饵 AI 大脑（`v0.3.2-mvp`） |
| **载具、武器与 3D 模型源码（`mods/`）** | [mods/README.md](mods/README.md) | **七大载具/武器工程源码**：`ariete-c2/`（公羊 C2 `v0.4.0` 陆战 3D）、`adm141-tald/`、`aim9x-block3/`、`pl15-j16/`（含 `audit-tools/` 与 `validation-logs/`）、`su47-s37/`、`su47-original/`、`su47-ace/` |

---
*© 2026 TinMinL · 全仓原创文档、源码与工程统一采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft）。严禁商业倒卖、去署名搬运及二改闭源分发；协作者阿末（`GSEMS`）与第三方归属见 `NOTICE.md`。*
