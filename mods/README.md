# 载具、武器与 3D 模型模组源码目录（`mods/`）

> **维护者**：TinMinL ｜ **官方仓**：https://github.com/TinMinL/wop-mods  
> **说明**：本目录按 **kebab-case 英文目录名** 组织各个载具/武器/自建模型模组的构建脚本、`.blend`/贴图工程、验证脚本与开发记录（公开仓仅开放源码与文档，不含成品 `.zip`）。

| 目录名（点击看子索引） | 中文主题与定位 | 当前阶段 | 开发记录入口 |
| --- | --- | --- | --- |
| [adm141-tald/](adm141-tald/README.md) | **ADM-141 TALD / ITALD 诱饵弹（武器与自建四态模型）**<br>配套 Blender 工程、四态构型导出、`v0.2.0` 构建与回读验证（与 `script-mods/projects/adm141-tald-mod/` 协同） | 沙盒与双基线只读过检，待实机试飞 | [开发记录.md](adm141-tald/开发记录.md) |
| [aim9x-block3/](aim9x-block3/README.md) | **AIM-9X Block III 跨版本移植适配**<br>`0.9.0 -> 0.9.5` 挂载与单 ZIP 生命周期验证脚本 | `v1.1.0` 已过沙盒生命周期与回读 | [开发记录.md](aim9x-block3/开发记录.md) |
| [pl15-j16/](pl15-j16/README.md) | **PL-15 / Kh-38 / J-16 系列挂架与双联架研究**<br>构建器、`audit-tools/`、`validation-logs/` 与翼下双联实验演变 | `v2.1.0` / `v2.3.1` 稳定，双联架研究完毕 | [开发记录.md](pl15-j16/开发记录.md) |
| [su47-s37/](su47-s37/README.md) | **Su-47 / S-37 苏联原型机炭黑 `"01"` 与传感器**<br>4K PBR 重绘脚本、实骨校准、自定义雷达传感器与外壳审计 | `v1.0.8` 机体主力（无第三方外壳二进制） | [开发记录.md](su47-s37/开发记录.md) |
| [su47-original/](su47-original/README.md) | **Su-47 完全原创自建模型与 2.61 全动画管线实验**<br>Stage A/B 白模与座舱、2.61 骨骼/AnimTree 实证工程 | `0.4.0` 打通管线后结档封存 | [开发记录-原创Su47.md](su47-original/开发记录-原创Su47.md) |
| [su47-ace/](su47-ace/README.md) | **Su-47 早期移植参考线（Avarik 外壳适配记录）**<br>早期 PowerShell/Python 装卸与 34120 日志审计对照 | 早期参考线（已由 `su47-s37` 接棒） | [开发记录-Su47.md](su47-ace/开发记录-Su47.md) |
| [ariete-c2/](ariete-c2/README.md) | **C2 Ariete（公羊 C2 陆战主战坦克）**<br>`dae_wto` 底模提取、Blender 拼装、`dag4blend` 导出、CDK 编译与双路 BLK 打包（WOP `0.9.6`） | `v0.2.1` 已修骨骼矩阵与法线，待实机试驾 | [开发记录.md](ariete-c2/开发记录.md) |

- 返回全仓总录：[../docs/wtomod开发记录.md](../docs/wtomod开发记录.md)
- 返回脚本模组底座：[../script-mods/README.md](../script-mods/README.md)

---
*© 2026 TinMinL · 本目录自研源码与文档采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），第三方外壳边界见 `NOTICE.md`。*
