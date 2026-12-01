# WOP Mods 整合仓库（War Thunder Offline / WOP 0.9.5）

本仓库整合了围绕 **War Thunder Offline (WOP 0.9.5 / 客户端 2.61.0.11)** 开发的全部模组源码、脚本加载器、构建/校验工具、Blender 模型工程与开发日志。

> **成品二进制安装包（`.zip`）** 不直接提交到 Git 历史中，而是统一归档在右侧 **[GitHub Releases (`v2026.12.01`)](../../releases/tag/v2026.12.01)**。

## 目录结构

| 目录 | 模块 | 说明 | 最新成品包（见 Releases） |
| --- | --- | --- | --- |
| [`script-mods/`](script-mods/) | 脚本模组加载器与 3 个脚本模组 | `wop-script-mod-loader`、`air-wingman-ac8-mod`（空战编队/AC8 指令）、`naval-ai-overhaul-mod`（海战 AI 优化）、`adm141-tald-mod`（诱饵弹脚本侧） | `wop-script-mod-loader.zip`、`WOP-AI-Mod-Pack-2026-11-29-OpenBeta.zip`、`air_wingman_ac8_v0.4.16-mvp.zip`、`naval_ai_overhaul_v0.2.7-mvp.zip`、`adm141_tald_decoy_v0.3.0-mvp.zip` |
| [`mods/adm141-tald/`](mods/adm141-tald/) | ADM-141 TALD 武器/模型包 | 含 Blender 工程、贴图源码、导出 DAG 与 WOP 0.9.5 打包脚本 | `adm141_tald_wop95_v0.2.0.zip` |
| [`mods/pl15-j16/`](mods/pl15-j16/) | PL-15 / J-16 挂架与武器包 | 含 Flanker 系列挂架重构、机腹/翼下双联架实验、wpcost 生成器与审计脚本 | `pl15_flankers_wop95_v2.1.0.zip`、`J16_20发pl15和kh38_v2.3.1.zip`、`J16_PL15可见翼下双联架_实验版_v2.4.0.zip` |
| [`mods/aim9x-block3/`](mods/aim9x-block3/) | AIM-9X Block III 移植 | WOP 0.9.5 适配与校验脚本 | `aim9x_block3_wop95_v1.1.0.zip` |
| [`mods/su47-s37/`](mods/su47-s37/) | Su-47 / S-37 苏联原型机（主力） | 含自定义雷达/传感器、涂装重绘、DaBuild 打包脚本与实机预览图 | `su47_s37_苏联原型机_内测版_v1.0.8.zip` |
| [`mods/su47-original/`](mods/su47-original/) | Su-47 自建模型实验线 | 从立方体探针（Stage A）到 V4 自建机体/座舱 `.blend` 与恢复的 DSH 工具链 | `su47orig_b-0.4.0.zip` |
| [`mods/su47-ace/`](mods/su47-ace/) | Su-47 早期 Ace 移植线 | 早期构建脚本、反编译样本与交接复核文档 | `su47_ace-1.3.0.zip` |
| [`docs/`](docs/) | 开发记录与发布文档 | 各条模组线的开发日志、技术审查报告、交接说明及 OpenBeta 宣传图与教学 | — |

## 开发文档索引

- [docs/wtomod开发记录.md](docs/wtomod开发记录.md)
- [docs/J16pl15开发记录.md](docs/J16pl15开发记录.md)
- [docs/CFA44_X02A模型导入与挂架开发日志.md](docs/CFA44_X02A模型导入与挂架开发日志.md)
- [docs/Su37-N012与R27EA技术审查及Su47互鉴报告.md](docs/Su37-N012与R27EA技术审查及Su47互鉴报告.md)
- [docs/N012-交接说明.md](docs/N012-交接说明.md)
- [script-mods/开发记录-脚本模组叠加器.md](script-mods/开发记录-脚本模组叠加器.md)
- [mods/adm141-tald/开发记录.md](mods/adm141-tald/开发记录.md)
- [mods/aim9x-block3/开发记录.md](mods/aim9x-block3/开发记录.md)
- [mods/su47-original/开发记录-原创Su47.md](mods/su47-original/开发记录-原创Su47.md)
- [mods/su47-ace/开发记录-Su47.md](mods/su47-ace/开发记录-Su47.md)
