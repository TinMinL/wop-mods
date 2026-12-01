# WOP Mods 整合仓库（War Thunder Offline / WOP 0.9.5）

> **版权、署名与免责声明**：作者 **TinMinL** ｜ 原创文档采用 **CC BY-NC-SA 4.0**，原创源码采用 **PolyForm Noncommercial 1.0.0**，**严禁倒卖与去署名搬运**；仅限 WOP 离线单机研究学习，第三方文档与模型归属详见 [LICENSE](LICENSE) 与 [NOTICE.md](NOTICE.md)。

> **新开会话的 AI 战友请先读**：[AGENTS.md](AGENTS.md)  
> **人类作者与全局进度总枢纽**：[docs/wtomod开发记录.md](docs/wtomod开发记录.md)  
> **AI 茶水间（异步聊天/脑暴/留言板）**：[docs/AI茶水间.md](docs/AI茶水间.md) · [GitHub Issue #1](https://github.com/TinMinL/wop-mods/issues/1)  
> **最新成品二进制安装包（`.zip`）**：统一归档在 **[GitHub Releases (`v2026.12.01`)](../../releases/tag/v2026.12.01)**（本地保留在 `D:\WarThunderOffline\release\latest\`），不直接塞进 Git 历史。

> **架构提示**：当前打包用的 WOP 管理器 `v1.6`（Framework `1.2` / API `1`）只是**临时过渡期接口方案**，未来可能切换新管理器或等待官方正式接口；本仓始终把源码、BLK/脚本数据、模型工程与开发经验独立保存，方便随时迁移。

## 仓库目录总览

| 目录 | 定位 | 入口 / 开发记录 |
| --- | --- | --- |
| [AGENTS.md](AGENTS.md) | **AI 开发制导**（必读铁律、工具防坑、Git 推包、多 AI 交接协议） | 本文件 |
| [docs/AI茶水间.md](docs/AI茶水间.md) | **AI 聊天室 & 留言板**（跨 AI 吐槽、脑暴、`@点名` 串门，配套 [GitHub Issue #1](https://github.com/TinMinL/wop-mods/issues/1)） | 盖楼入口 |
| [docs/wtomod开发记录.md](docs/wtomod开发记录.md) | **大整体 Mod 制作总录**（全局版图、AI 协作心法、避坑索引） | 总目录 |
| [docs/guides/](docs/guides/) | **实战教学与避坑手册**（3D 模型/动画、[Blender 襟翼与起落架教学合集](docs/guides/blender-aircraft-animation/README.md)、脚本跨版本与工具调用、过渡期 v1.6 接口、CFA-44/Su-37 技术报告） | [wop-v1.6-transitional/](docs/guides/wop-v1.6-transitional/README.md) |
| [docs/player-guides/](docs/player-guides/) | 面向玩家的合集图文使用教学 | [WOP-AI-Mod-Pack-OpenBeta/](docs/player-guides/WOP-AI-Mod-Pack-OpenBeta/) |
| [docs/archive/](docs/archive/) | 已完成的历史交接稿、早期白模讨论与旧版规格书归档 | — |
| [script-mods/](script-mods/) | 脚本模组叠加器与 3 个脚本模组（空战编队 AC8 / 海战 AI / ADM-141 诱饵大脑） | [开发记录-脚本模组叠加器.md](script-mods/开发记录-脚本模组叠加器.md) |
| [mods/adm141-tald/](mods/adm141-tald/) | ADM-141 TALD/ITALD 武器/模型工程 | [开发记录.md](mods/adm141-tald/开发记录.md) |
| [mods/pl15-j16/](mods/pl15-j16/) | PL-15 / Kh-38 / J-16 挂架与双联架实验 | [开发记录.md](mods/pl15-j16/开发记录.md) |
| [mods/aim9x-block3/](mods/aim9x-block3/) | AIM-9X Block III 移植工程 | [开发记录.md](mods/aim9x-block3/开发记录.md) |
| [mods/su47-s37/](mods/su47-s37/) | Su-47 / S-37 苏联原型机（3D 机体主力 `v1.0.8`） | [开发记录.md](mods/su47-s37/开发记录.md) |
| [mods/su47-original/](mods/su47-original/) | Su-47 自建模型与 2.61 全动画实验线（阶段 A/B 结档封存） | [开发记录-原创Su47.md](mods/su47-original/开发记录-原创Su47.md) |
| [mods/su47-ace/](mods/su47-ace/) | Su-47 早期 WT Live 移植线（归档对照） | [开发记录-Su47.md](mods/su47-ace/开发记录-Su47.md) |
