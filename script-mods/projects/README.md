# 脚本模组独立工程总览（`script-mods/projects/`）

> **所属底座**：[../README.md](../README.md) ｜ **跨版本规范**：[../兼容性与跨版本适配规范.md](../兼容性与跨版本适配规范.md)

| 工程目录 | 模组 ID / 最新版本 | 核心源码与配置 | 设计规格与开发记录 | 自动化测试 |
| --- | --- | --- | --- | --- |
| **空战编队 & AC8 僚机指令**<br>`air-wingman-ac8-mod/` | `air_wingman_ac8`<br>**`v0.6.3-mvp`**（`0.9.5` / `0.9.5+` / `0.9.6`） | [package/air_wingman_ac8/README.md](air-wingman-ac8-mod/package/air_wingman_ac8/README.md) | [开发记录-空战编队与AC8指令.md](air-wingman-ac8-mod/开发记录-空战编队与AC8指令.md)<br>[空战0.4.0-柔顺伴飞与强重编规格书.md](air-wingman-ac8-mod/空战0.4.0-柔顺伴飞与强重编规格书.md)<br>[总体设计与实机探针清单.md](air-wingman-ac8-mod/design/总体设计与实机探针清单.md) | `air-wingman-ac8-mod/tests/test_air_wingman_mod.py` |
| **海战 AI 优化重构**<br>`naval-ai-overhaul-mod/` | `naval_ai_overhaul`<br>**`0.5.0-rc2`**（`0.9.5` / `0.9.5+` / `0.9.6`） | [package/naval_ai_overhaul/README.md](naval-ai-overhaul-mod/package/naval_ai_overhaul/README.md) | [开发记录-海战AI优化.md](naval-ai-overhaul-mod/开发记录-海战AI优化.md)<br>[总体设计与实机探针清单.md](naval-ai-overhaul-mod/design/总体设计与实机探针清单.md) | `naval-ai-overhaul-mod/tests/test_naval_ai_overhaul.py` |
| **ADM-141 TALD 诱饵 AI 大脑**<br>`adm141-tald-mod/` | `adm141_tald_decoy`<br>**`v0.3.2-mvp`**（配套模型端 `v0.2.2`） | [package/adm141_tald_decoy/README.md](adm141-tald-mod/package/adm141_tald_decoy/README.md) | [模型+双端总开发记录](../../mods/adm141-tald/开发记录.md) | `adm141-tald-mod/tests/test_adm141_decoy_mod.py` |

---
*© 2026 TinMinL · 本目录全部原创源码与文档采用 TinMinL NC-Copyleft v1.0。*
