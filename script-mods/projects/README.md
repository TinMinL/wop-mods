# 脚本模组独立工程总览（`script-mods/projects/`）

> **所属底座**：[../README.md](../README.md) ｜ **跨版本规范**：[../兼容性与跨版本适配规范.md](../兼容性与跨版本适配规范.md)

每个项目的 `package/<id>/` 是源码入口，`script_mod.json` 给出版本。先读该层的说明，再查设计、测试和 [只读验证例子](../../docs/动手入门.md)。本地生成的 `dist/` 不属于源码。

| 工程目录 | 模组 ID / 最新版本 | 核心源码与配置 | 设计规格与开发记录 | 自动化测试 |
| --- | --- | --- | --- | --- |
| **空战编队 & AC8 僚机指令**<br>`air-wingman-ac8-mod/` | `air_wingman_ac8`<br>**`0.6.4-mvp`**（`0.9.5` / `0.9.5+` / `0.9.6` / `0.9.6b`） | [package/air_wingman_ac8/README.md](air-wingman-ac8-mod/package/air_wingman_ac8/README.md) | [开发记录-空战编队与AC8指令.md](air-wingman-ac8-mod/开发记录-空战编队与AC8指令.md)<br>[空战0.4.0-柔顺伴飞与强重编规格书.md](air-wingman-ac8-mod/空战0.4.0-柔顺伴飞与强重编规格书.md)<br>[总体设计与实机探针清单.md](air-wingman-ac8-mod/design/总体设计与实机探针清单.md) | [测试](air-wingman-ac8-mod/tests/test_air_wingman_mod.py) |
| **海战 AI 优化重构**<br>`naval-ai-overhaul-mod/` | `naval_ai_overhaul`<br>**`0.5.0-rc2`**（`0.9.5` / `0.9.5+` / `0.9.6`） | [package/naval_ai_overhaul/README.md](naval-ai-overhaul-mod/package/naval_ai_overhaul/README.md) | [开发记录-海战AI优化.md](naval-ai-overhaul-mod/开发记录-海战AI优化.md)<br>[总体设计与实机探针清单.md](naval-ai-overhaul-mod/design/总体设计与实机探针清单.md) | [测试](naval-ai-overhaul-mod/tests/test_naval_ai_overhaul.py) |
| **ADM-141 TALD 诱饵 AI 大脑**<br>`adm141-tald-mod/` | `adm141_tald_decoy`<br>**`v0.3.2-mvp`**（配套模型端 `v0.2.2`） | [package/adm141_tald_decoy/README.md](adm141-tald-mod/package/adm141_tald_decoy/README.md) | [模型+双端总开发记录](../../mods/adm141-tald/开发记录.md) | [测试](adm141-tald-mod/tests/test_adm141_decoy_mod.py) |

## 从项目清单到测试

| 项目 | 清单 | 构建辅助脚本 | 测试目录 |
| --- | --- | --- | --- |
| 空战 | [script_mod.json](air-wingman-ac8-mod/package/air_wingman_ac8/script_mod.json) | [tools](air-wingman-ac8-mod/tools/) | [tests](air-wingman-ac8-mod/tests/) |
| 海战 | [script_mod.json](naval-ai-overhaul-mod/package/naval_ai_overhaul/script_mod.json) | [tools](naval-ai-overhaul-mod/tools/) | [tests](naval-ai-overhaul-mod/tests/) · [0.9.6 会话](naval-ai-overhaul-mod/tests/test_096_session_settings.py) |
| ADM-141 | [script_mod.json](adm141-tald-mod/package/adm141_tald_decoy/script_mod.json) | [tools](adm141-tald-mod/tools/) | [tests](adm141-tald-mod/tests/) |

---
*© 2026 TinMinL · 本目录全部原创源码与文档采用 TinMinL NC-Copyleft v1.0。*
