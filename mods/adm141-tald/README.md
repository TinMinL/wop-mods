# ADM-141 TALD / ITALD 诱饵弹源码与模型工程（`mods/adm141-tald/`）

> **维护者**：TinMinL ｜ **模组 ID**：`adm141_tald`（配套脚本大脑：[adm141_tald_decoy](../../script-mods/projects/adm141-tald-mod/package/adm141_tald_decoy/README.md)）  
> **详细开发记录**：[开发记录.md](开发记录.md) ｜ **上级目录**：[../README.md](../README.md)

| 文件 / 目录 | 说明 |
| --- | --- |
| [开发记录.md](开发记录.md) | 从路线决策到 Phase 1 自建四态真实截面 PBR 3D 模型（`v0.2.2`）+ Phase 2 完整 DM AI 诱饵大脑（`v0.3.2-mvp`）的完整排雷记录 |
| `build.py` | 武器弹药/挂载/本地化包构建脚本（输出 `v0.2.2` 结构，公开仓不含 `.zip`） |
| `verify.py` · `smoke_test_v021.py` | 安装后 VROMFS 档案逆向解码回读校验与隔离沙盒全生命周期测试脚本 |
| [package-readme.md](package-readme.md) | 单包安装说明与载机适配提示 |
| `installed-readback.json` · `manager-final.log` | 沙盒安装验证日志与回读快照 |
| `models/` | Blender 源码 `adm141_tald_mcp.blend` / `adm141_tald.blend`、`build_adm141_models.py`、`generate_atlas.py`、`export_objs_to_dag.py`、`compile_adm141_assets.py`、`obj/`、`tex/`（`_c` + `_n` PBR）、`export/`、`preview/`、`dabuild.log` |

---
*© 2026 TinMinL · 本目录源码与原创模型工程采用 TinMinL NC-Copyleft v1.0。*
