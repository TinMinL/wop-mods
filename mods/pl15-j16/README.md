# PL-15 / Kh-38 / J-16 系列挂架与双联架研究（`mods/pl15-j16/`）

> **维护者**：TinMinL ｜ **模组 ID**：`pl15_flankers`  
> **详细开发记录**：[开发记录.md](开发记录.md) ｜ **上级目录**：[../README.md](../README.md)

| 目录 / 脚本组 | 说明 |
| --- | --- |
| [开发记录.md](开发记录.md) | 主开发账本（覆盖 `v2.1.0`、`v2.3.1` 20 发稳定版与 `v2.4.0` 翼下双联研究全历程） |
| `build_package.py` · `build_wpcost.py`（及 `build_*` / `make_*` 构建器共 10 个） | 生成 `aces` 单位/预设与 `FAT_ZST` `char/wpcost.blk` 的系列打包构建脚本 |
| [audit-tools](audit-tools/)（15 个只读审计脚本） | `audit_*.py`、`dump_*.py`、`scan_*.py`、`count_names.py`、`belly_audit.py`、`inventory.py`、`roundtrip.py` |
| [validation-logs](validation-logs/)（6 份校验留档） | `validate*.json` 校验输出与 `install.log` |
| [package_v23/pl15_flankers](package_v23/pl15_flankers/) | `v2.3.x` 解构清单与 `char/wpcost.blk` 源码参考 |
| [wing-twin-test/J-16隐藏翼下双联挂架演变.md](wing-twin-test/J-16隐藏翼下双联挂架演变.md) | 翼下隐藏/可见双联挂架演进专题（含 `package-readme.md` 与 `model-*.json`） |
| [review-20261121/审核与学习记录.md](review-20261121/审核与学习记录.md) | 独立复核学习记录 |
| [belly_tool](belly_tool/) | `v2.3.x` 阶段机腹挂架补丁辅助脚本与 `说明.txt` |

---
*© 2026 TinMinL · 本目录源码与文档采用 TinMinL NC-Copyleft v1.0。*
