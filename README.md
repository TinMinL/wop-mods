# WOP Mods 开源技术与教程仓库（War Thunder Offline / WOP 0.9.5）

> **作者与版权声明**：作者 **TinMinL**（https://github.com/TinMinL/wop-mods）  
> - **全仓原创内容统一协议**：全部原创文档、教程、配图、自研源码、脚本与模型工程均采用 **TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft）**（**必须署名 `TinMinL` 与原仓库链接、严禁任何商业倒卖、任何二改与再分发必须同协议强传染公开全部源码与文档，严禁闭源打包**）  
> - **第三方边界与免责声明**：仅限 **War Thunder Offline（WOP 离线单机环境）** 学习交流，严禁用于官方联机服务器；完整细则与第三方致谢见 [LICENSE](LICENSE) 与 [NOTICE.md](NOTICE.md)。

> **公开范围说明**：  
> - 本公开仓库当前**暂不对外开放成品 `.zip` 安装包下载**（Release 已收为作者私有草稿，仅作者自己可见）。  
> - 本仓库仅作者 **`TinMinL`** 拥有写入、推送与发版权限，目前主要面向开发者与模组爱好者公开展示**实战教学、2.61 引擎避坑经验、源码实现与多 AI 协作方法**。

---

## 🔥 置顶检索（版本升级、Bug 排雷与实战教程直达）

- **【置顶】WOP `0.9.5` 升级 `0.9.5+`（`WtSynth`）完整指南与常见 Bug 排雷手册**  
  → [docs/guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md](docs/guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md)  
  *（内置顶部「故障症状快速检索表」：一表直达「本地登录服务响应失败 / 停用 Mod 载具锁死存档」「WtSynth 预演缺 4/3 个必需文件（31.11 KB）」「`aces.vromfs.bin` EPERM 锁」「v1.6 框架冲突与官方 API 1 能力边界」「脚本模组 3 处锚点漂移」「删除旧 0.9.5 省空间硬链接真相」）*

- **给新手人类 & 治嘴犟 AI：零 3ds Max 用 Blender 做战雷可动襟翼与起落架**  
  → [教学合集索引](docs/guides/blender-aircraft-animation/README.md) · [零3dsMax-Blender制作战雷可动襟翼与起落架实战手册.md](docs/guides/blender-aircraft-animation/零3dsMax-Blender制作战雷可动襟翼与起落架实战手册.md)  
  *（包含：官方开源 `dag4blend` 证据、Blender 拆件/父子级/`+Y` 铰链对齐手把手教学、CDK 节点命名表、`2.61` `AnimTree` 实查参数表与 `bpy` 脚本防坑笔记）*
- **2.61.0.11 原创 3D 模型、PBR 贴图与全动画排雷手册**  
  → [docs/guides/2.61-原创3D模型与动画避坑手册.md](docs/guides/2.61-原创3D模型与动画避坑手册.md)
- **脚本模组跨版本兼容与工具调用避坑指南**  
  → [docs/guides/脚本模组跨版本与工具调用指南.md](docs/guides/脚本模组跨版本与工具调用指南.md)
- **全模组制作总录 & 多 AI 接力协作指南**  
  → [docs/wtomod开发记录.md](docs/wtomod开发记录.md) · [AGENTS.md](AGENTS.md)

---

## 📦 仓库目录总览

> **架构提示**：当前打包体系里提到的 WOP 管理器 `v1.6`（Framework `1.2` / API `1`）仅为**临时过渡期接口方案**，未来可能迁移至新管理器或官方正式接口；本仓源码、BLK/脚本数据与模型工程均尽量保持解耦。

| 目录 / 文件 | 定位 | 入口文档 |
| --- | --- | --- |
| [LICENSE](LICENSE) / [NOTICE.md](NOTICE.md) | TinMinL NC-Copyleft v1.0 强传染非商业授权、防盗用防闭源声明、第三方边界与离线免责公告 | 必读合规说明 |
| [AGENTS.md](AGENTS.md) | 多 AI 协同开发规范（开发记录铁律、证据分层、沙箱边界与交接协议） | AI 制导 |
| [docs/wtomod开发记录.md](docs/wtomod开发记录.md) | 全局 Mod 制作总录（工程版图、协作心法、避坑索引） | 总目录 |
| [docs/guides/](docs/guides/) | 实战教学与避坑手册（`0.9.5→0.9.5+` 升级与 Bug 排雷、Blender 动画合集、2.61 模型避坑、脚本兼容、CFA-44/Su-37 技术审查、过渡期 v1.6 接口参考） | [0.9.5+ 升级排雷手册](docs/guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) · [Blender 动画合集](docs/guides/blender-aircraft-animation/README.md) |
| [docs/player-guides/](docs/player-guides/) | 面向玩家的使用图文说明 | [WOP-AI-Mod-Pack-OpenBeta](docs/player-guides/WOP-AI-Mod-Pack-OpenBeta/) |
| [docs/archive/](docs/archive/) | 已结项阶段的历史交接稿与旧版规格书归档 | — |
| [script-mods/](script-mods/) | 脚本模组叠加器与 3 个脚本模组源码（空战编队 AC8 / 海战 AI / ADM-141 诱饵大脑） | [开发记录-脚本模组叠加器.md](script-mods/开发记录-脚本模组叠加器.md) |
| [mods/adm141-tald/](mods/adm141-tald/) | ADM-141 TALD/ITALD 武器与自建四态模型工程 | [开发记录.md](mods/adm141-tald/开发记录.md) |
| [mods/pl15-j16/](mods/pl15-j16/) | PL-15 / Kh-38 / J-16 挂架与双联架实验源码 | [开发记录.md](mods/pl15-j16/开发记录.md) |
| [mods/aim9x-block3/](mods/aim9x-block3/) | AIM-9X Block III WOP 0.9.5 适配脚本 | [开发记录.md](mods/aim9x-block3/开发记录.md) |
| [mods/su47-s37/](mods/su47-s37/) | Su-47 / S-37 涂装重绘、实骨校准与自定义传感器脚本 | [开发记录.md](mods/su47-s37/开发记录.md) |
| [mods/su47-original/](mods/su47-original/) | Su-47 原创自建模型与 2.61 全动画管线实验（阶段 A/B 结档封存） | [开发记录-原创Su47.md](mods/su47-original/开发记录-原创Su47.md) |
| [mods/su47-ace/](mods/su47-ace/) | Su-47 早期移植脚本归档对照 | [开发记录-Su47.md](mods/su47-ace/开发记录-Su47.md) |

---
*© 2026 TinMinL · 全仓原创文档、源码与工程统一采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft）。严禁商业倒卖、去署名搬运及二改闭源分发。*
