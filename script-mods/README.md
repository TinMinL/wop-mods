# WOP 可逆脚本与 AI 模组叠加器 (`wop-script-mod-loader`)

[首页](../README.md) / 脚本加载器 · [第一次动手](../docs/动手入门.md) · [三个脚本工程](projects/README.md) · [桌面工坊](../mod-manager/README.md)

> **本页重点**：这是外挂于游戏本体之外的可逆脚本模组加载器，把多个 `.das`（Dagor 脚本）/ `.nut`（Quirrel 界面脚本）/ `.blk` 玩法包按优先级叠进运行目录，不满意可无损一键还原。  
> 适配范围按项目核对。WOP 0.9.5、0.9.5+、0.9.6 和 0.9.6b 可使用同一客户端构建号 `2.61.0.11`，补丁位置仍可能不同。
> 定位：独立于游戏本体之外的可逆脚本模组管理器与源码仓，用于载入、多模组叠加、按需开关和无损复原 `.das` / `.nut` / `ailist.blk` / `units.blk` 级 AI 与玩法模组。

---

[加载器遇到报错](../docs/troubleshooting/scripts.md) · [工坊怎样调用同一套脚本引擎](../docs/guides/workshop/README.md) · [动手验证文本补丁](../docs/guides/workshop/README.md#lab)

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

下面树状图列出加载器核心脚本（GUI、CLI、`compat` 检查器）与三个独立脚本模组子工程在仓库里的位置：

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
    ├── air-wingman-ac8-mod/     # 独立项目 1：空战 AI 编队与 AC8 友军指令
    ├── naval-ai-overhaul-mod/   # 独立项目 2：海战 AI 优化重构
    └── adm141-tald-mod/         # 独立项目 3：ADM-141 TALD 诱饵 AI 大脑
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

没有游戏时先做 [只读校验](../docs/动手入门.md)。以下为 Windows PowerShell 示例，从仓库根目录运行，把路径改为自己的**隔离游戏副本**。测试前保留原始备份，关闭游戏及其他管理器。

```powershell
$GameRoot = 'C:\WOP-Sandbox'
$PY = Join-Path $GameRoot 'runtime\python\python.exe'
$SM = 'script-mods/scriptmod.py'
$Source = 'script-mods/projects/air-wingman-ac8-mod/package/air_wingman_ac8'

# 仅检查结构、兼容性和状态
& $PY -B -X utf8 $SM validate $Source
& $PY -B -X utf8 $SM --root $GameRoot check-compat $Source
& $PY -B -X utf8 $SM --root $GameRoot inventory
& $PY -B -X utf8 $SM --root $GameRoot status
& $PY -B -X utf8 $SM --root $GameRoot verify
```

需要改变副本状态时，一次只选一条。先确认检查通过，目标路径正确，并了解 [兼容与还原规则](兼容性与跨版本适配规范.md)。

| 目的 | 在同一 PowerShell 窗口运行 |
| --- | --- |
| 安装并启用 | `& $PY -B -X utf8 $SM --root $GameRoot install $Source --enable` |
| 只停用本例 | `& $PY -B -X utf8 $SM --root $GameRoot disable air_wingman_ac8` |
| 停用全部脚本并还原基线 | `& $PY -B -X utf8 $SM --root $GameRoot restore-all` |

[加载器测试](tests/test_scriptmod.py) 会读取游戏工具 `tools/free_notice_policy.py`，部分用例还要求 Windows PowerShell 或游戏档案。仅有源码时先用 `validate`。
