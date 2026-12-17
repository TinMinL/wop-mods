# 统一模组工坊拆解 · 点下“应用更改”之后

[教学目录](../README.md) / 工坊专题 · [源码地图](../../../mod-manager/README.md) · [直接做实验](#lab) · [按症状排查](../../troubleshooting/startup.md)

> **本页重点**：用空战编队模组做线索，跟着“应用更改”按钮从 UI 界面一路追进 Python 补丁代码和 VROMFS（虚拟只读文件系统）打包流程，最后用三行菜单亲手做一次增量实验。

假设你在工坊里勾选空战编队，按下“应用更改”。**哪一段代码把你的勾选变成游戏能读到的脚本？** 先认清三个名字，再跟一次调用。最后用一份三行菜单亲手试试补丁。

本文跟读仓内工坊源码和空战 `0.6.4-mvp` 清单，客户端参考版本为 `2.61.0.11`。不要求安装游戏。文中涉及真实客户端的步骤是源码解读，本页实验只在内存中处理文本。

## 1. 两个 aces，三件事

| 看到的名字 | 在这条流程里做什么 | 从哪里确认 |
| --- | --- | --- |
| `client/win64/aces.exe` | 游戏的原生可执行程序。工坊会检查进程，在重建前按清单核对已有的哈希。 | [common.py](../../../mod-manager/engine/common.py) 搜 `ensure_game_closed`，再看 [aces_builder.py](../../../mod-manager/engine/aces_builder.py) 的 `pins`。 |
| `aces.vromfs.bin` | 资源档案。基线副本和客户端最终读取的文件可能同名，所在目录与用途不同。 | [aces_builder.py](../../../mod-manager/engine/aces_builder.py) 搜 `baseAcesArchive` 和 `_commit_aces`。 |
| `.das` | 模组作者写的 daScript 源文件。例如空战项目把它们放进 `game` 档案。 | [空战清单](../../../script-mods/projects/air-wingman-ac8-mod/package/air_wingman_ac8/script_mod.json) 搜 `mod_air_wingman.das`。 |

**那 C++ 在哪里？** [空战开发记录](../../../script-mods/projects/air-wingman-ac8-mod/开发记录-空战编队与AC8指令.md) 描述过作者研究原生客户端行为、再设计脚本的过程。研究一个原生功能和把写好的模组装进游戏是两个阶段。这里的工坊应用流程没有把 `aces.exe` 反汇编、还原成 C++ 再编译为 daScript 的步骤。原生引擎内部如何执行脚本，也超出了这份工坊源码能证明的范围。

## 2. 顺着按钮找到 Python

这张调用链图拆开了从点击按钮到后端落盘的整条路径（UI 通过标准输入交出列表，再用标准错误流实时汇报进度）：

```text
窗口 ApplyBtn
  └─ ApplyChangesAsync 收集三个列表
       └─ RunEngine 通过标准输入发送 JSON
            └─ manager.py → apply_all
                 ├─ 进度 → 标准错误 @PROGRESS → 窗口底栏
                 └─ 结果 → 标准输出 JSON → 窗口处理结果
```

1. **界面做选择。** 在 [Program.cs](../../../mod-manager/shell/Program.cs) 搜 `ApplyChangesAsync`。找到 `vehicleEnabled`、`scriptEnabled` 和 `communityEnabled`。它们是这次想启用的三组 ID。界面不需要把整个资源文件塞进 JSON。
2. **引擎接单。** 同一文件的 `RunEngine` 启动 Python 子进程，给出游戏根目录、`--stdin-json` 和 `apply`。再看 [manager.py](../../../mod-manager/engine/manager.py) 的 `main` 如何把列表交给 `apply_all`。
3. **进度走另一条路。** [common.py](../../../mod-manager/engine/common.py) 的 `emit_progress` 把带前缀的消息写到标准错误。这样窗口能边跑边刷新，最后还能把标准输出整体解析为 JSON。

**为什么一个 EXE 里会有 Python？** [build.ps1](../../../mod-manager/build.ps1) 把 `engine/` 直属的 Python 文件压成 `engine.zip`，再用 .NET 的 C# 编译器将它和 XAML 一起嵌入桌面程序。运行时解出引擎代码，优先调用客户端附带的 Python。这里的“编译”指编译工坊前端。引擎源文件打包与游戏加载脚本是另外两步。

## 3. 一次应用，为什么要等到后面才合成档案？

先看 [manager.py](../../../mod-manager/engine/manager.py) 的 `apply_all`。它先加锁，检查游戏状态、写入条件和冲突，再按需保存上次的启用列表。

| 顺序 | 关键调用 | 要解决的问题 |
| --- | --- | --- |
| ① 留底 | [pin_stock_aces](../../../mod-manager/engine/aces_builder.py) → [ensure_patches](../../../mod-manager/engine/compat_patch.py) | 在叠加前留好原始资源，准备对应版本的兼容改动。 |
| ② 脚本与社区归档 | [apply_script_layer](../../../mod-manager/engine/script_bridge.py) → [apply_community_overlays](../../../mod-manager/engine/community_archives.py) | 先让脚本使用基线生成内容，再处理社区差异。脚本层传入 `skip_v16_rebuild=True`。 |
| ③ 统一合成 | 客户端自带的 `tools/prepare_mods.py` → [rebuild_aces_in_memory](../../../mod-manager/engine/aces_builder.py) | 确认登记结果，拿到这一轮的资源信息，按需生成最终档案，再处理其他资源和本地化。 |
| ④ 核验与收尾 | `verify_all` → `extra_plan.apply()` → `write_applied_packages` | 先核验档案，再应用额外文件计划，最后记录实际应用的包。 |

试着想象脚本刚改完共享数据，载具层又拿最初的原件重新生成一次，前一步就可能白忙。工坊把最终重建留给第三步，让两层共享同一轮结果。**脚本层仍会先保存自己的改动。** 看 [scriptmod_core.py](../../../mod-manager/engine/scriptmod_core.py) 的 `_apply_enabled_set`，留意 `baseAcesArchive`、`scriptmod-pending` 和 `atomic_commit_files` 的先后关系。

重建也有捷径。未强制重建时，如果登记指纹匹配，且适用的原生覆盖层检查通过，`rebuild_aces_in_memory` 可以返回 `rebuilt: false`。单看这个值无法判断应用失败。

## 4. 追一份清单，把文件送到正确的地方

打开 [script_mod.json](../../../script-mods/projects/air-wingman-ac8-mod/package/air_wingman_ac8/script_mod.json)，找下面三项。左列是操作，中间是作者给的指令，右列是 [脚本引擎](../../../mod-manager/engine/scriptmod_core.py) 中 `_pack_vromfs_from_baseline` 的处理方式。

| 操作 | 空战示例 | 在内存里发生了什么 |
| --- | --- | --- |
| `addFiles` | `files/game/mod_air_wingman.das` → `game` 档案里的 `game/es/mod_air_wingman.das` | 新增成员，若目标已经存在则报错。 |
| `textPatches` | `gui` 档案里的 `reactivegui/twsstate.nut` | 读出文本，按目标分组执行补丁，再编码为字节。 |
| `blkAppendBlocks` | `aces` 档案里的 `gamedata/ai/ailist.blk` | 解析有序 BLK 结构，按声明追加块。 |

这里最容易看串的是 `source` 和 `target`。前者相对模组目录，后者相对所选档案。想弄清某个文件去哪了，先查同一项里的 `archive`。

<a id="lab"></a>

## 5. 动手实验 · 给菜单添一行

从仓库根目录运行 [text_patch_demo.py](../../../mod-manager/examples/text_patch_demo.py)。本例在 Python 3.12 下验证，无需第三方包。Windows 可将 `python3` 换成 `py -3`。

```sh
python3 -B -X utf8 mod-manager/examples/text_patch_demo.py
```

示例直接调用工坊的 `_apply_text_patch`，只用一段虚构的菜单文本。原始菜单只有标题和结尾两行。我们希望在结尾前插入 `item: tutorial`。

| 实验 | 预期结果 | 为什么 |
| --- | --- | --- |
| 第一次插入 | `applied`，`anchor index = 1`，菜单变为三行 | 旧版结尾没找到，第二个候选只出现一次。索引从 0 开始。 |
| 对结果再应用一次 | `skipped_if_present` | 已有标记触发 `skipIfPresent`。菜单没有长出第二个同名按钮。 |
| 删掉结尾 | 拒绝，次数为 `[0, 0]` | 两个候选都找不到。 |
| 重复整份原始菜单 | 拒绝，次数为 `[0, 2]` | 第二个候选出现两次，无法确定往哪里插。 |

后两次的 `expected rejection` 是实验预期。脚本也检查了换行符是否保留。这里演示的是必选的定位插入，`append` 和可选补丁另有分支。实验没有加载游戏、修改档案或运行 daScript。

## 6. 读完再回答三个问题

- **勾选后就已经写入了吗？** 先区分窗口里的待应用列表和引擎记录的已应用状态。用 [覆盖升级测试](../../../mod-manager/tests/test_package_updates.py) 对照两者变化。
- **撤销能回到任意历史版本吗？** [undo_last](../../../mod-manager/engine/manager.py) 读取上一次的启用列表，再调用 `apply_all`。它依赖现有包和环境，无法替你找回旧包内容。
- **失败时所有文件都会一起还原吗？** [`_commit_aces`](../../../mod-manager/engine/aces_builder.py) 对最终档案和清单有局部恢复逻辑。`apply_all` 外层捕获异常时记录错误并重新抛出。不能从局部恢复推断整个流程是一笔事务。

继续看 [管理器架构案例](../WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) · [工坊历史验证](../../../mod-manager/开发记录-统一模组工坊.md) · [脚本排错](../../troubleshooting/scripts.md)

© TinMinL · [原仓](https://github.com/TinMinL/wop-mods) · [许可](../../../LICENSE) · [第三方归属](../../../NOTICE.md)
