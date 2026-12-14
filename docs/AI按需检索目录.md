# WOP Mods AI 按需检索总目录（公开仓反全盘扫描指南）

> [按任务找文件](#task-routing) · [按症状排错](troubleshooting/README.md) · [纠错复盘](reviews/README.md)
> **导航更新**：`2026-12-14` ｜ **公开仓**：[TinMinL/wop-mods](https://github.com/TinMinL/wop-mods)（强传染开源 `TinMinL NC-Copyleft v1.0`，不含成品 `.zip` / `.exe` 与私有协作资产）

---

## 一、AI 开局 3 步按需读法（严禁全盘扫 `.md`）

1. 从 [任务表](#task-routing) 选择一行。首次了解项目可先看 [动手入门](动手入门.md)。查当前进度只读 [总录中的对应行](wtomod开发记录.md#current)。
2. 只读目标项目 README、记录开头约 60 行和末尾约 80 行。定位到函数或报错就停，按需查看相邻代码与测试。例如查设置保存，只在 `mod-manager/engine/` 内搜 `enemyPlayerAggro`，再对照 `mod-manager/tests/test_script_session_patch.py`。
3. 遇到明确错误再查 [症状表](troubleshooting/README.md)。若仍无结果，逐步扩展到相关模块。默认跳过归档、素材、日志、缓存和生成物，不递归读取全仓文档或全部源码。

### 🚫 禁止新会话无故全扫的冷区 / 只读区

| 目录 | 性质与边界 | 什么时候才允许碰 |
| --- | --- | --- |
| `<GAME_ROOT>`（`0.9.5` / `0.9.5+` / `0.9.6` / `0.9.6b` 最新主力基线） | **正式游戏本体目录，默认绝对只读** | 仅只读读取 `data/client-base/2.61.0.11/` 底稿、校验或用 `-DataDir` 指向隔离沙箱实机启动时 |
| `docs/archive/` | **已结项历史交接稿 & 早期白模讨论** | 仅考古特定历史阶段（如早期 Su-47 白模或 `N012` 原稿）时 |
| `docs/guides/wop-v1.6-transitional/` | **过渡期 v1.6 管理器接口规范存档** | 仅查阅 `mod.json` / 槽位 / 本地化接口定义时 |

---

## 二、公开仓统一目录地图

| 仓库目录 / 文件 | 定位与收录内容 |
| --- | --- |
| [../AGENTS.md](../AGENTS.md) | **AI 开发制导**（目录边界、证据分层、沙箱/ACL 红线、多 AI 交接协议） |
| [公开仓首页](../README.md) | [TinMinL 和阿末（GSEMS）的代表工作](../README.md#作者与协作者)、置顶教学、近期进展与项目目录 |
| [wtomod开发记录.md](wtomod开发记录.md) | **全模组作战总录**：现状总表、演进编年史、多 AI 协作心法与最新滚动摘要 |
| [guides/README.md](guides/README.md) | **制作教学与技术参考**：`0.9.6` / `0.9.5+` 升级排雷、`ModCompat` 架构互鉴、阿末技术检索、3D/Blender 动画、脚本跨版本指南 |
| [player-guides/README.md](player-guides/README.md) | **面向玩家的使用教程**：`WOPModWorkshop` 公开介绍与扫描留档、`WOP AI Mod Pack` 图文教程 |
| [../script-mods/README.md](../script-mods/README.md) · [../script-mods/projects/README.md](../script-mods/projects/README.md) | **脚本模组叠加器与 3 个 AI 脚本模组源码**：`air_wingman_ac8`（`v0.6.4-mvp`）、`naval_ai_overhaul`（`0.5.0-rc2`）、`adm141_tald_decoy`（`v0.3.2-mvp`） |
| [工坊](../mod-manager/README.md) | 按操作定位桌面界面、Python 引擎和回归测试。 |
| [模组工程](../mods/README.md) | 八个工程，含公羊 C2、苏-57、Su-47 三条线以及三个早期项目。 |

---

<a id="task-routing"></a>
## 三、按任务路由表（“想干什么 → 只读哪些文件”）

**只读学习** · [做一个节点](guides/blender-aircraft-animation/零3dsMax-Blender制作战雷可动襟翼与起落架实战手册.md#one-node) · [跟读工坊的“应用更改”](guides/workshop/README.md) · [核对 AI 说法](reviews/README.md)

需要修改项目时，按下面一行进对应工程。

| 你要做的事 | 源码/工程目录 | 首读文档（按需读头尾） | 配套避坑手册 |
| --- | --- | --- | --- |
| **统一模组工坊** | [引擎](../mod-manager/engine/) · [界面](../mod-manager/shell/) | [工坊地图](../mod-manager/README.md) | [开发记录](../mod-manager/开发记录-统一模组工坊.md) |
| **苏-57 格式转换** | [转换器](../mods/su57-felon/build_workshop.py) | [输入边界](../mods/su57-felon/README.md) | [回读与复测](../mods/su57-felon/开发记录.md) |
| **脚本模组叠加器（`scriptmod.py`）与跨版本体检** | [../script-mods/](../script-mods/) | [开发记录-脚本模组叠加器.md](../script-mods/开发记录-脚本模组叠加器.md)<br>[兼容性与跨版本适配规范.md](../script-mods/兼容性与跨版本适配规范.md) | [脚本模组跨版本与工具调用指南](guides/脚本模组跨版本与工具调用指南.md) |
| **空战编队 & AC8 僚机指令（`v0.6.4-mvp`）** | [../script-mods/projects/air-wingman-ac8-mod/](../script-mods/projects/air-wingman-ac8-mod/) | [开发记录-空战编队与AC8指令.md](../script-mods/projects/air-wingman-ac8-mod/开发记录-空战编队与AC8指令.md)（只读头尾）<br>[空战0.4.0-柔顺伴飞与强重编规格书.md](../script-mods/projects/air-wingman-ac8-mod/空战0.4.0-柔顺伴飞与强重编规格书.md) | [脚本模组跨版本与工具调用指南](guides/脚本模组跨版本与工具调用指南.md) |
| **海战 AI 优化重构（`0.5.0-rc2`）** | [../script-mods/projects/naval-ai-overhaul-mod/](../script-mods/projects/naval-ai-overhaul-mod/) | [开发记录-海战AI优化.md](../script-mods/projects/naval-ai-overhaul-mod/开发记录-海战AI优化.md)（**只读 §0 与文末两轮**） | [ModCompat 架构互鉴 §七](guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md)<br>[0.9.6 适配指南 §二.3](guides/WOP-0.9.6-升级与模组安装差异及适配指南.md) |
| **ADM-141 TALD/ITALD 诱饵弹（武器+模型+脚本大脑）** | 模型：[../mods/adm141-tald/](../mods/adm141-tald/)<br>脚本：[../script-mods/projects/adm141-tald-mod/](../script-mods/projects/adm141-tald-mod/) | [mods/adm141-tald/开发记录.md](../mods/adm141-tald/开发记录.md)（**先读前 25 行 + 第十一~十四节**） | [2.61-原创3D模型与动画避坑手册](guides/2.61-原创3D模型与动画避坑手册.md) |
| **PL-15 / Kh-38 / J-16 挂载与双联架** | [../mods/pl15-j16/](../mods/pl15-j16/) | [mods/pl15-j16/开发记录.md](../mods/pl15-j16/开发记录.md)<br>[wing-twin-test/J-16隐藏翼下双联挂架演变.md](../mods/pl15-j16/wing-twin-test/J-16隐藏翼下双联挂架演变.md) | [WOP-0.9.5-载具模组开发与交接手册](guides/WOP-0.9.5-载具模组开发与交接手册.md) |
| **AIM-9X Block III 移植** | [../mods/aim9x-block3/](../mods/aim9x-block3/) | [mods/aim9x-block3/开发记录.md](../mods/aim9x-block3/开发记录.md) | — |
| **Su-47 / S-37 苏联原型机 & 原创 3D 线** | 主力：[../mods/su47-s37/](../mods/su47-s37/)<br>封存：[../mods/su47-original/](../mods/su47-original/)<br>早期：[../mods/su47-ace/](../mods/su47-ace/) | [mods/su47-s37/开发记录.md](../mods/su47-s37/开发记录.md)<br>[mods/su47-original/开发记录-原创Su47.md](../mods/su47-original/开发记录-原创Su47.md) | [2.61-原创3D模型与动画避坑手册](guides/2.61-原创3D模型与动画避坑手册.md)<br>[Blender 襟翼与起落架合集](guides/blender-aircraft-animation/README.md)<br>[Su37-N012与R27EA技术审查及Su47互鉴报告](guides/Su37-N012与R27EA技术审查及Su47互鉴报告.md) |
| **C2 Ariete（公羊 C2 陆战 3D 主战坦克）** | [../mods/ariete-c2/](../mods/ariete-c2/) | [mods/ariete-c2/README.md](../mods/ariete-c2/README.md)<br>[mods/ariete-c2/开发记录.md](../mods/ariete-c2/开发记录.md) | [2.61-原创3D模型与动画避坑手册 §六](guides/2.61-原创3D模型与动画避坑手册.md)<br>[WOP-0.9.5-载具模组开发与交接手册](guides/WOP-0.9.5-载具模组开发与交接手册.md) |
| **制作独立载具 + 挂架 / 查过渡期 v1.6 清单** | — | [guides/README.md](guides/README.md) | [CFA44_X02A模型导入与挂架开发日志](guides/CFA44_X02A模型导入与挂架开发日志.md)<br>[wop-v1.6-transitional/README.md](guides/wop-v1.6-transitional/README.md) |
| **WOP `0.9.5 → 0.9.5+ → 0.9.6` 升级与管理器架构互鉴** | — | [WOP-0.9.6 适配指南](guides/WOP-0.9.6-升级与模组安装差异及适配指南.md)<br>[0.9.5+ 升级与 Bug 排雷手册](guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) | [ModCompat 架构互鉴](guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **阿末 · 苏-37 座舱闪退、收放穿模、菜单冲突** | — | [按症状复测](troubleshooting/models.md#su37) | [协作者技术索引](guides/协作者阿末-GSEMS-贡献与技术检索.md) |
| **协作者阿末（`GSEMS`）载具排查经验检索** | — | [协作者阿末-GSEMS-贡献与技术检索](guides/协作者阿末-GSEMS-贡献与技术检索.md) | [WOP-0.9.5-载具模组开发与交接手册](guides/WOP-0.9.5-载具模组开发与交接手册.md) |

---

<a id="pitfalls"></a>

## 四、只查与症状相符的一页

[排错总表](troubleshooting/README.md) · [启动与工坊](troubleshooting/startup.md) · [脚本](troubleshooting/scripts.md) · [模型与动画](troubleshooting/models.md) · [载具数据](troubleshooting/vehicles.md) · [Windows](troubleshooting/windows.md)

没有报错时按 [教程](guides/README.md) 学。核对 AI 给出的说法看 [纠错复盘](reviews/README.md)。不要把历史案例直接当作当前版本的诊断。

---

## 五、检查与测试

只有源码时用 [动手入门](动手入门.md) 的 `validate`。以下是 Windows 环境示意，先替换占位符并确认路径。完整回归依赖特定版本的游戏工具、样本和隔离副本。

```powershell
# 1. 脚本模组跨版本只读兼容性体检
py -3.14 -B -X utf8 script-mods/scriptmod.py --root <GAME_ROOT> check-compat <目录或ZIP>

# 2. 0.9.6 官方校验（允许 overlay）
<GAME_ROOT_096>\runtime\python\python.exe -X utf8 <GAME_ROOT_096>\tools\verify_client.py --allow-overlay

# 3. 运行脚本模组叠加器测试
py -3.14 -B -X utf8 -m unittest discover -s script-mods/tests
```

---
*© 2026 TinMinL · 本检索目录采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft）。*
