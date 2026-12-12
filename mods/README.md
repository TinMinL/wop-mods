# 载具、武器与 3D 模型模组源码目录（`mods/`）

> **维护者**：TinMinL ｜ **官方仓**：https://github.com/TinMinL/wop-mods  
> **说明**：本目录按 **kebab-case 英文目录名** 组织各个载具/武器/自建模型模组的构建脚本、`.blend`/贴图工程、验证脚本与开发记录（公开仓仅开放源码与文档，不含成品 `.zip`）。

[学节点](../docs/guides/blender-aircraft-animation/README.md) · [查模型报错](../docs/troubleshooting/models.md) · [Su-47 工具分类](su47-original/tools/README.md) · [历史校验记录](pl15-j16/validation-logs/)

| 目录名（点击看子索引） | 中文主题与定位 | 当前阶段 | 开发记录入口 |
| --- | --- | --- | --- |
| [ariete-c2/](ariete-c2/README.md) | 公羊 C2，陆战模型和材质案例 | `0.4.0` 离线回读与 Blender 检查，待实机 | [开发记录](ariete-c2/开发记录.md) |
| [su57-felon/](su57-felon/README.md) | 苏-57，第三方原包与工坊格式转换 | `1.0.2-workshop` 隔离副本已回读，待实机 | [开发记录](su57-felon/开发记录.md) |
| [adm141-tald/](adm141-tald/README.md) | ADM-141 双工程，模型和 [脚本](../script-mods/projects/adm141-tald-mod/package/adm141_tald_decoy/README.md) 共用一份记录 | 模型 `0.2.2`、脚本 `0.3.2-mvp`，待复飞 | [开发记录](adm141-tald/开发记录.md) |
| [aim9x-block3/](aim9x-block3/README.md) | **AIM-9X Block III 跨版本移植适配**<br>`0.9.0 -> 0.9.5` 挂载与单 ZIP 生命周期验证脚本 | `v1.1.0` 已过沙盒生命周期与回读 | [开发记录.md](aim9x-block3/开发记录.md) |
| [pl15-j16/](pl15-j16/README.md) | **PL-15 / Kh-38 / J-16 系列挂架与双联架研究**<br>构建器、`audit-tools/`、`validation-logs/` 与翼下双联实验演变 | `v2.1.0` / `v2.3.1` 稳定，双联架研究完毕 | [开发记录.md](pl15-j16/开发记录.md) |
| [su47-s37/](su47-s37/README.md) | **Su-47 / S-37 苏联原型机炭黑 `"01"` 与传感器**<br>4K PBR 重绘脚本、实骨校准、自定义雷达传感器与外壳审计 | `v1.0.8` 机体主力（无第三方外壳二进制） | [开发记录.md](su47-s37/开发记录.md) |
| [su47-original/](su47-original/README.md) | **Su-47 完全原创自建模型与 2.61 全动画管线实验**<br>Stage A/B 白模与座舱、2.61 骨骼/AnimTree 实证工程 | `0.4.0` 打通管线后结档封存 | [开发记录-原创Su47.md](su47-original/开发记录-原创Su47.md) |
| [su47-ace/](su47-ace/README.md) | **Su-47 早期移植参考线（Avarik 外壳适配记录）**<br>早期 PowerShell/Python 装卸与 34120 日志审计对照 | 早期参考线（已由 `su47-s37` 接棒） | [开发记录-Su47.md](su47-ace/开发记录-Su47.md) |

- 返回全仓总录：[../docs/wtomod开发记录.md](../docs/wtomod开发记录.md)
- 返回脚本模组底座：[../script-mods/README.md](../script-mods/README.md)

---
*© 2026 TinMinL · 本目录自研源码与文档采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），第三方外壳边界见 `NOTICE.md`。*
