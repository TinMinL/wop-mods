# WOP 可逆脚本与 AI 模组叠加器 (`wop-script-mod-loader`)

> 适用版本：WOP `0.9.5` / `0.9.5+`（客户端 `2.61.0.11`）  
> 定位：独立于游戏本体之外的可逆脚本模组管理器与源码仓，用于载入、多模组叠加、按需开关和无损复原 `.das` / `.nut` / `ailist.blk` / `units.blk` 级 AI 与玩法模组。

---

## 为什么需要它？

WOP 模组管理器 v1.6 面向载具、武器、挂载、经济与战前 `aiHooks`（5 个静态点，不含 per-tick 控制），不负责替换 `client/game.vromfs.bin`（daScript 实时循环）、`client/gui.vromfs.bin`（Quirrel 调度与轮盘）以及 `aces.vromfs.bin` 中的核心共享行为树 `gamedata/ai/ailist.blk` / 模板 `wtlibs/templates/units.blk`。

`wop-script-mod-loader` 补齐了这一层，同时遵守三项死规矩：
1. **只读基线永不破坏**：首次启用时把干净的 `game` / `gui` / `base-aces` 档案与 SHA256 快照进 `work/script-mod-runtime/baseline/2.61.0.11/`；每次开关永远从干净基线现算叠加。
2. **多模组声明式共存**：空战、海战模组各自新增独立文件（`addFiles`），仅在入口处使用带唯一精确锚点的补丁（`textPatches`）和顺序保持的二进制 BLK 块追加（`blkAppendBlocks`），互不整文件覆盖。
3. **与 v1.6 模组体系对齐**：
   - 自动更新 `data/client-build.json` 的 `gameSHA256` / `guiSHA256`；
   - 若修改了 `aces`（如 `ailist.blk` / `units.blk`），更新 `data/client-base/2.61.0.11/aces.vromfs.bin` 后自动调用 `tools/rebuild_mod_resources.py`，让 PL-15、Su-47 等 v1.6 载具挂载模组自动叠加在其上；
   - 每次打包 `gui.vromfs.bin` 自动执行 `tools/free_notice_policy.py` 校验。

---

## 目录结构

```text
script-mods/
├── ScriptModManager-Admin.cmd   # 图形界面管理器（管理员模式，推荐：支持安装/启用/停用/复原）
├── ScriptModManager.cmd         # 图形界面管理器（普通权限：适合只读体检、状态查看与默认配置预览）
├── ScriptModManager.ps1         # WinForms GUI 主界面（UTF-8 with BOM，兼容 PowerShell 5.1）
├── scriptmod.py                 # 核心 CLI 管理器（含只读 inventory / check-compat / verify）
├── scriptmod_status.cmd         # 查看状态与校验（双击/终端可用，ASCII + CRLF）
├── scriptmod_enable.cmd         # 安装并启用模组
├── scriptmod_disable.cmd        # 停用指定模组
├── scriptmod_restore_all.cmd    # 一键停用全部并无损复原原版档案
├── 开发记录-脚本模组叠加器.md       # 叠加器架构设计与跨版本升级总账
├── 兼容性与跨版本适配规范.md         # 所有脚本模组长期免重做的 6 条核心规范
├── tests/
│   └── test_scriptmod.py        # 自动化回归测试套件（临时合成客户端 + PS AST 语法校验）
└── projects/
    ├── air-wingman-ac8-mod/     # 独立项目 1：空战 AI 编队与 AC8 友军指令（v0.4.17-mvp，0.9.5/0.9.5+ 双兼容）
    ├── naval-ai-overhaul-mod/   # 独立项目 2：海战 AI 优化重构（v0.2.7-mvp）
    └── adm141-tald-mod/         # 独立项目 3：ADM-141 TALD 诱饵 AI 大脑（v0.3.0-mvp）
```

- **直达文档**：[projects/README.md](projects/README.md)（独立工程总览） · [开发记录-脚本模组叠加器.md](开发记录-脚本模组叠加器.md) · [兼容性与跨版本适配规范.md](兼容性与跨版本适配规范.md) · [空战编队开发记录](projects/air-wingman-ac8-mod/开发记录-空战编队与AC8指令.md) · [海战 AI 开发记录](projects/naval-ai-overhaul-mod/开发记录-海战AI优化.md) · [ADM-141 诱饵开发记录](../mods/adm141-tald/开发记录.md)

---

## 图形界面（推荐）

双击即可使用，无需手动敲命令行：

- **日常启停与安装**：双击 [ScriptModManager-Admin.cmd](ScriptModManager-Admin.cmd)（会弹出 UAC 请求管理员权限，以满足 `client\aces.vromfs.bin` 读写与重建所需权限）。
- **只读查看与预检**：双击 [ScriptModManager.cmd](ScriptModManager.cmd)（普通用户权限打开，适合查看状态、运行只读 `跨版本体检`、以及预览默认配置）。
- **核心界面功能**：
  1. 自动聚合已安装模组与 `projects\*\package\*` 本地项目包（开箱直接看到 `air_wingman_ac8` 与 `naval_ai_overhaul`），支持一键从本地安装并启用、版本更新提示；
  2. 支持导入外部 `.zip` 或模组目录（含 `script_mod.json`）、单独停用、强制/普通卸载、`全量无损复原`；
  3. 支持一键只读 `跨版本体检`（`check-compat`）与 `完整性校验`（`verify`）；
  4. 内置模态 JSON 热配置编辑器（未启用时只读预览 `defaults.json`，启用后实时编辑 `work\mod-runtime\script-mods\<id>.json`，保存前先做 JSON 语法校验并支持恢复默认模板）。

---

## 常用命令行（CLI）

使用游戏自带 Python 运行（若遇到 `client/aces.vromfs.bin` 管理员 ACL 权限错误，请使用管理员终端或对应 `.cmd`）：

```powershell
$PY = "D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe"
$SM = "D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py"

# 1. 校验模组包 & 跨版本只读体检（游戏更新后优先跑这一步）
& $PY -X utf8 $SM validate "D:\WarThunderOffline\wop-script-mod-loader\projects\air-wingman-ac8-mod\package\air_wingman_ac8"
& $PY -X utf8 $SM check-compat "D:\WarThunderOffline\wop-script-mod-loader\projects\air-wingman-ac8-mod\package\air_wingman_ac8"

# 2. 只读聚合盘点 / 状态 / 完整性校验
& $PY -X utf8 $SM inventory
& $PY -X utf8 $SM status
& $PY -X utf8 $SM verify

# 3. 安装并启用
& $PY -X utf8 $SM install "D:\WarThunderOffline\wop-script-mod-loader\projects\air-wingman-ac8-mod\package\air_wingman_ac8" --enable

# 4. 单独停用某个模组（自动从基线重算剩余已启用模组）
& $PY -X utf8 $SM disable air_wingman_ac8

# 5. 一键全量无损复原到初始基线
& $PY -X utf8 $SM restore-all
```
