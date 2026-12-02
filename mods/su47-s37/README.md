# Su-47 / S-37 苏联原型机（`"01"` 炭黑涂装与自定义传感器，`mods/su47-s37/`）

> **维护者**：TinMinL ｜ **模组 ID**：`su47_s37`  
> **详细开发记录**：[开发记录.md](开发记录.md) ｜ **上级目录**：[../README.md](../README.md) ｜ **版权边界**：[../../NOTICE.md](../../NOTICE.md)  
> *(注意：公开仓仅保留自研重绘/骨骼/传感器构建脚本与审计结果，不包含外部 3D 外壳模型二进制包。)*

| 文件 / 目录 | 说明 |
| --- | --- |
| [开发记录.md](开发记录.md) | 状态卡、瘦身重绘思路、自定义传感器与关联 3D 手册入口 |
| `build_s37_data.py` · `build_s37_custom_sensors.py` | `S-37` 机体数据、`headPos`/挂架骨骼校准与自研雷达/传感器配置生成脚本 |
| `repaint_s37_soviet_textures.py` | 炭黑 `"01"` 4K PBR 涂装重绘脚本 |
| `compile_and_pack_s37.py` · `build_test_release_zip.py` · `Run-S37SovietTest.ps1` | 模型编译打包与本地独立测试启动脚本 |
| `extract_and_audit_shell.py` · `shell_audit.json` | 外壳网格/材质/节点结构审计脚本与清单 |
| `native/` · `preview/` · `stock/` · `dabuild.log` | BLK/传感器原生配置、涂装预览图、对照基线与 `daBuild` 编译日志 |

---
*© 2026 TinMinL · 本目录自研源码与文档采用 TinMinL NC-Copyleft v1.0，外部外壳边界详见 `../../NOTICE.md`。*
