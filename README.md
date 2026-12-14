# WOP Mods · 离线模组开发知识库

这里记录 War Thunder Offline（WOP）模组的开发过程。你可以从一个能跑的 Python 示例开始，顺着配置找到源码，再对照作者的测试记录看改动如何生效。

**只提供技术参考、源码和教学资料，不提供模组成品、安装器或下载链接。** 文档中的文件名和校验值用于辨认历史版本。第三方模型、游戏本体和个人存档需自行合法取得。

## 作者与协作者

- **TinMinL** 是本仓主创和维护者。他开发了[统一模组工坊](mod-manager/README.md)、脚本加载器、空战编队和海战 AI，也写了从襟翼节点到整套起落架的 [Blender 动画教程](docs/guides/blender-aircraft-animation/README.md)。
- **阿末（GSEMS）** 参与 F-22A、Su-37、T-14 等载具模组开发。为什么机库里看着正常，一开动轮子就卡住了？他的[实测案例与交接手册](docs/guides/协作者阿末-GSEMS-贡献与技术检索.md)记录了这类动画问题怎么复测、换版本时怎么核对。

## 置顶 · 两条动手路线

**从这里开始**　[第一次动手](docs/动手入门.md) · [系统教学](docs/guides/README.md) · [按症状排错](docs/troubleshooting/README.md) · [AI 纠错复盘](docs/reviews/README.md) · [项目进度](docs/wtomod开发记录.md#current)

> **AI 开工**　先读 [AGENTS.md](AGENTS.md) 和 [任务表](docs/AI按需检索目录.md#task-routing) 中对应的一行。只看目标工程的状态卡和最近两轮记录。遇到明确报错再查 [症状索引](docs/troubleshooting/README.md)，不要递归读取全仓。

| 想学什么 | 第一步 | 怎么知道做对了 |
| --- | --- | --- |
| [统一工坊为什么能同时装这么多模组？](docs/guides/workshop/README.md) | 从“应用更改”跟到 Python 引擎，分清游戏程序、资源档案和脚本。 | [用三行菜单试一次](docs/guides/workshop/README.md#lab)。重复执行，菜单仍只有一个新增项。 |
| [在 Blender 里做一个襟翼节点](docs/guides/blender-aircraft-animation/零3dsMax-Blender制作战雷可动襟翼与起落架实战手册.md#one-node) | 先拿两个长方体练父子层级和铰链。 | 转襟翼时机身不动，移动机身时襟翼跟着走。[转歪了看这里](docs/troubleshooting/models.md#nodes)。 |

## 近期进展

**2026-12-14 更新** · 阿末的苏-37 记录来自 WOP `0.9.5+`。其余项目按 12 月 7 日的记录整理，主力环境为 WOP `0.9.6b`。两边客户端均为 `2.61.0.11`。

| 项目 | 最近一次变化 | 查证 |
| --- | --- | --- |
| [阿末 · 苏-37](docs/guides/协作者阿末-GSEMS-贡献与技术检索.md) | `1.1.39` 更新翼尖外观，完整试飞待确认。回看座舱闪退、收放中途穿模和菜单冲突的排查过程。 | [三个复测案例](docs/troubleshooting/models.md#su37) |
| [空战编队 AC8](script-mods/projects/air-wingman-ac8-mod/package/air_wingman_ac8/README.md) | `0.6.4-mvp` 新增敌机进攻倾向和追击数量设置，工坊与游戏设置窗口同步。 | [版本与测试](script-mods/projects/air-wingman-ac8-mod/开发记录-空战编队与AC8指令.md) |
| [统一模组工坊](mod-manager/README.md) | 跟进脚本设置，修正旧 ZIP 文件名混入开关的问题。[苏-57 转换器](mods/su57-felon/README.md) 已接入作者飞行模型，待实机复测。 | [工坊记录](mod-manager/开发记录-统一模组工坊.md) · [适配记录](mods/su57-felon/开发记录.md) |
| [公羊 C2](mods/ariete-c2/README.md) | `0.4.0` 更新材质与模型，已有离线回读和 Blender 检查，游戏内表现另验。 | [模型记录](mods/ariete-c2/开发记录.md) |
| [海战 AI](script-mods/projects/naval-ai-overhaul-mod/package/naval_ai_overhaul/README.md) | `0.5.0-rc2` 独立设置窗口，记录了 0.9.6 会话退出后如何保存配置。 | [保存与还原](script-mods/projects/naval-ai-overhaul-mod/开发记录-海战AI优化.md#session-settings-096) |

## 项目与参考资料

| 我想做什么 | 先看 | 接着看 |
| --- | --- | --- |
| 没有游戏，先跑一次检查 | [动手入门](docs/动手入门.md) | [脚本加载器和命令行](script-mods/README.md) |
| 了解工坊界面和早期 AI 合集 | [玩家图文](docs/player-guides/README.md) | [工坊使用教程](mod-manager/使用教程.md) |
| 升级 WOP，排查旧模组兼容性 | [0.9.6 升级差异](docs/guides/WOP-0.9.6-升级与模组安装差异及适配指南.md) | [0.9.5 → 0.9.5+ 常见问题](docs/guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) |
| 对照空战、海战和 ADM-141 三个脚本项目 | [源码、设计与测试目录](script-mods/projects/README.md) | [跨版本工具指南](docs/guides/脚本模组跨版本与工具调用指南.md) |
| 看桌面工具怎样合并、回滚模组 | [工坊引擎、界面与测试](mod-manager/README.md) | [ModCompat 与统一工坊实践](docs/guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| 从 Blender 动画学到游戏模型 | [襟翼与起落架系列](docs/guides/blender-aircraft-animation/README.md) | [2.61 模型、材质与动画手册](docs/guides/2.61-原创3D模型与动画避坑手册.md) |
| 找载具项目或对照旧实现 | [`mods/` 下的八个工程与开发记录](mods/README.md) | [Su-47 自建](mods/su47-original/README.md) · [S-37 适配](mods/su47-s37/README.md) |
| 查第三方接口和早期设计 | [v1.6 过渡接口](docs/guides/wop-v1.6-transitional/README.md) | [历史归档](docs/archive/README.md) · [全部文档](docs/README.md) |

## 使用与署名

仅限 WOP 单机离线学习，请勿用于官方联机服务器。实验请使用独立副本，保护正式 `Save/`。静态检查、沙盒回读和实机验证分开记录。

主创 [TinMinL](https://github.com/TinMinL/wop-mods) · 协作者阿末（GSEMS）。原创内容遵循 [TinMinL NC-Copyleft v1.0](LICENSE)，须保留署名与原仓链接，严禁商用倒卖，二改再分发须以相同协议公开完整源码与文档。第三方权属见 [NOTICE](NOTICE.md)。
