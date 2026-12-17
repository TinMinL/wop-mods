# WOP `0.9.6` 模组机制变化、安装差异与现有模组适配指南

> **适用版本**：`War Thunder Offline (WOP) 0.9.6`（客户端 `2.61.0.11`）对比 `0.9.5` / `0.9.5+`  
> **配套工具**：`WOPModWorkshop v1.1.0-beta` · `WtSynth V1.2.3-r2` · `WTO-Launcher.exe`  
> **作者**：TinMinL ｜ **最后核实**：`2026-12-03`  
> **本页重点**：`WOP 0.9.6` 的底层游戏核心仍是 `2.61.0.11`，但启动器改走了社区模组页与 `Overlay`（覆盖叠加层：不修改原始大包文件，而是按目录叠加载具/脚本与 `aces` 资源并做完整性校验）。现有载具包和多数脚本模组不用重写，重点只需跟进 `WOPModWorkshop v1.1.0-beta` 的新安装链路及海战脚本两处上游接口改名。

`WOP 0.9.6` 正式重构了启动器模组入口与 `aces` 资源叠加机制。好消息是现有载具/武器 ZIP 和多数脚本 Mod 本体无需推翻重写；真正要适配的是多模组如何写进 `0.9.6` 新校验链路，以及 `naval_ai_overhaul` 遇到的几处上游脚本与后端改名，这轮已经集成进 `WOPModWorkshop v1.1.0-beta` 与新版安装包里。

---

## 一、`0.9.6` 与 `0.9.5 / 0.9.5+` 模组机制核心差异

**`0.9.6` 把内置载具挪出用户 `Mod/` 并原生接管了 `Overlay`（覆盖叠加层）校验，不过多模组 `wpcost` 合并与多脚本叠包依旧要靠统一工坊。**

| 维度 | WOP `0.9.5` / `0.9.5+` | WOP `0.9.6` 新架构 | 对玩家/作者的实际影响 |
| --- | --- | --- | --- |
| **官方模组入口** | 独立过渡界面 / 手动跑脚本，`Mod/README.md` 为早期接口说明 | **`WTO-Launcher.exe` 顶部「模组」标签页**直管；官方 `Mod/README.md` 已正式收录 **WOP 统一模组工坊** | 底层仍沿用 `Mod/config.json`（`apiVersion: 1`）、`work/mod-runtime/registry.json` 与 ZIP 顶层 `mod.json`，接口向下兼容 |
| **官方内置载具位置** | `m1agds` / `zbd100` 裸放在 `Mod/` 目录下 | 迁入 **`data/builtin-vehicles/`**（`Mod/` 默认只保留用户模组） | 玩家自己往 `Mod/` 拖包时目录更清爽；启动后 `registry.json["loaded"]` 依然自动载入这两台内置载具 |
| **ACES 叠加方式** | 早期靠整包替换或重建 `aces.vromfs.bin`，启动器和工坊容易互相覆盖 | 原生引入 **`ACES 归档 overlay` 协议**：`tools/mod_resource_overlay.py` + `data/client-base/2.61.0.11/overlay/manifest.json`（`schemaVersion: 1`、`archives.aces.members` 与 `nmExtras`） | 归档重建时可保留外部或官方声明的 `aces` 叠加成员及扩展名表（`nmExtras`），进度落在 `work/mod-runtime/rebuild-state.json` |
| **资源重建与防重封** | 旧工具链拆解 2.6 万个小文件，易与外部改动冲突 | `tools/rebuild_mod_resources.py` 新增 `--preserve-overlay`、`--overlay-hash`、`--no-overlay`、`--lock-status`、`--clear-stale-lock` | 工坊同步写出规范 `overlay/manifest.json` 与匹配的 `overlaySHA256` 后，启动自检会立刻命中 `rebuilt: false`，不再误覆盖或反复重封 |
| **客户端校验参数** | `tools/verify_client.py` 按纯原版文件哈希死检 | 新增 **`tools/verify_client.py --allow-overlay`**，启动链路 `Prepare` → `Sync-ModResources.ps1` → `verify_client --allow-overlay` 自动运行 | 只要 `overlay/manifest.json` 与 `data/client-build.json` 一致，官方校验就会顺畅返回 `verified: true, overlayIncluded: true` |
| **社区包试玩方式** | 硬覆盖 `client/` 极易污染原版或撞坏 8 个免费声明校验文件 | 官方新增 `tools/community_mod_session.py` 临时会话入口 | 若用工坊集中混装社区散包，仍由工坊自动隔离 `gui.vromfs.bin` 内的 8 份免费声明/公告校验文件，避免触发 `WOP_FREE_NOTICE_INVALID` |
| **多模组与脚本支持边界** | 仅靠官方原生单模组注册无法多机同改 `wpcost.blk` 或叠加多个 AI 脚本 | **`0.9.6` 官方仍未原生提供**：`char/wpcost.blk` 按载具块合并、`lang.vromfs.bin` 叠加、`game/gui` 多脚本热叠加、`.grp/.dxp` 冲突拦截 | **结论：单装一两个简单载具可用 Launcher；要开作者全系载具 + 武器 + 3 个脚本/AI Mod 并存，依然通过 `WOPModWorkshop` 一次生效** |

---

## 二、安装我们现有的 Mod，有没有额外需要改动？

**绝大多数现有载具与空战脚本 ZIP 零修改即可沿用，唯有海战 AI 与后端防爆补丁需要同步升到兼容 `0.9.6` 的新版。** 按模组大类逐一核实结论如下：

### 1. 载具 / 武器类模组 ZIP（**模组包本身 0 改动**）
涉及：`adm141_tald v0.2.2`、`pl15_flankers v2.4.0`、`su47_s37 v1.0.8`、`aim9x_block3 v1.1.0` 等。

- **要不要改载具 ZIP？** **不需要**。现有单层 `mod.json`（API 1）包按原样导入就能启用。
- **工坊替它们做了哪些 `0.9.6` 隐形适配（`WOPModWorkshop v1.1.0-beta` 已内置）：**
  1. **原生 `overlay/aces/` 同步**：重建 `aces.vromfs.bin` 后，工坊会同步写入标准 `data/client-base/2.61.0.11/overlay/manifest.json`（含 `archives.aces.members` 与扩展词表 `nmExtras`），并在 `data/client-build.json` 写入对应的 `modsFingerprint` 与 `overlaySHA256`。这样无论是玩家手动还是 `WTO-Launcher` 启动自检，执行 `rebuild_mod_resources.py --preserve-overlay` 都会命中 `rebuilt: false`（`nativeGuiGamePreserved: true`），`verify_client.py --allow-overlay` 也能顺利通过。
  2. **兼容 `0.9.6` 的最小后端补丁适配**：
     - `backend/mod_loader.py`：适配 `0.9.6` 新增的 `"shopOrder"` 白名单锚点，继续补齐 `gold` / `model` / `fm` / `weaponPresets` / `loadouts` / `names` 与飞机 BLK 路径分流（Bug 7）。
     - `tools/rebuild_mod_resources.py`：工坊现在会把 `0.9.6` 自带的原生 overlay 版本识别为 **`builtIn: true`**，**不再往官方工具脚本里打补丁**，彻底保留官方锁管理与 `--preserve-overlay` 能力。
     - `backend/weapon_entitlements.py`：继续放行 `mod_*` 自定义挂点与预设出击（原版锁定载具规则不变）。
     - `backend/service.py`：保留 3 处缺失载具 `.get()` 防爆保护。**注意**：如果你从 `0.9.5` / `0.9.5+` 复制了买过 `mod_su47_*` 等载具的 `Save/` 存档到 `0.9.6`，停用模组或未接入工坊前登录会立刻报「本地登录失败」（`KeyError`）；在工坊点一次「应用更改」后即可恢复正常登录。

### 2. 空战编队 & 诱饵脚本 Mod（**0 改动，即装即用**）
涉及：`air_wingman_ac8 v0.6.2-mvp`、`adm141_tald_decoy v0.3.2-mvp`。

- 这两套脚本 Mod 在 `0.9.6` 的 `game.vromfs.bin`、`gui.vromfs.bin` 与 `base-aces.vromfs.bin` 中文本锚点全部一次命中（`compatible: true`），代码和压缩包**无需任何修改**。

### 3. 海战 AI 优化（`naval_ai_overhaul v0.5.0-rc1`：**需要 2 处适配，本轮已完成**）
`0.9.6` 上游改了两处脚本与后端代码，已在当前版包与工坊中同步解决：

1. **客户端脚本锚点适配（Mod 包内已改）**：
   - `0.9.6` 的 `gui.vromfs.bin` 中 `scripts/offline/missionbuilder.nut` 将原有 `bot.unit` 变量名改写为 `actorUnit`，导致 `0.5.0-rc1` 原来的 Patch #3（重生/开局舰艇单位读取）在 `0.9.6` 上找不到目标行。
   - **已修法**：在 `naval_ai_overhaul/script_mod.json` 的 Patch #3 追加了第 3 候选 `actorUnit` 锚点并重新封包 `naval_ai_overhaul-0.5.0-rc1.zip`（**同一份 ZIP 同时兼容 `0.9.5` / `0.9.5+` / `0.9.6`**，已过 `21/21` 单元测试与实盘兼容检查）。
2. **后端可选大编队/收益挂钩适配（工坊 `v1.1.0-beta` 已改）**：
   - `0.9.6` 的 `backend/bots.py` 为 `plan(...)` 新增了 `*, reserved_names=()` 参数与 `customSettings` 逻辑；`backend/service.py` 为 `custom_room` 联机房调整了 `start_battle` 写法并增加了一层括号（`make_bot_plan(...)`）。
   - **已修法**：工坊 `compat_patch.py` 已补齐 `0.9.6` 双形态定位与无损回退，`backend/rewards.py` 原版内容核对与 `0.9.5+` 一致，沿用现有逻辑即可。

### 4. 社区散装 / 第三方差量包（**按原规范导入即可**）
- 若社区包内误夹带 `gui.vromfs.bin` 中的 8 份免费声明或版本公告校验文件，工坊会在导入/打包时主动剥离并提示，防止出现 `WOP_FREE_NOTICE_INVALID`。

---

## 三、`0.9.6` 推荐升级与接入操作流程

**拿 `WtSynth` 新建目录配 NTFS 硬链接、完整迁移 `Save/` 并统一用 `WOPModWorkshop` 应用更改，是保留旧版同时零冲突升上 `0.9.6` 的最稳路线。**

### 场景 A：从 `0.9.5` / `0.9.5+` 升级并保留原版目录并存
1. **准备干净底座**：用 `WtSynth V1.2.3-r2`（`wt-synth.exe apply-patch`）将 `0.9.6` `.wtpack` 合成到新目录（例如 `<WOP_096_ROOT>`），勾选 `--include-infantry` 等你需要保留的可选包；**切忌往混装过未还原 Mod 的 `0.9.5` 原目录里硬覆盖补丁**。
   - 提示：同磁盘下 `WtSynth` 对未变化的大资源文件会自动使用 NTFS 硬链接，多目录并存不会额外翻倍占满硬盘，且 `0.9.5` 原目录保持纯净只读最稳妥。
2. **迁移玩家存档**：彻底关掉旧客户端与 `43173` 服务后，将原目录下的 `Save/` 完整复制到 `<WOP_096_ROOT>\Save`。
3. **打开 `WOPModWorkshop.exe`（`v1.1.0-beta` 及以上）**：
   - 点击右上角 **【切换目录】**，选中 `<WOP_096_ROOT>`，确认左上角版本徽章显示 **`WOP 0.9.6 (2.61.0.11)`**。
   - 把你要用的载具/武器 ZIP 与脚本 Mod ZIP 拖入窗口导入（海战 AI 请确保使用更新后的 `naval_ai_overhaul-0.5.0-rc1.zip`），勾选启用后点击 **【应用更改】**。
4. **启动校验与进局**：
   - 等工坊底部 4 步进度条提示完成，或进 **【体检与纯净还原】** 跑一次体检确认全绿（尤其是 6 份档案、`builtIn: true` 与脚本锚点）。
   - 启动 `WTO-Launcher.exe` 进入游戏即可；**以后每次打开或关闭新 Mod，仍应优先在同一个管理器里操作**，尽量不要和旧版管理器混用。

### 场景 B：更新小补丁 / 再用 `WtSynth` 升下个版本前
1. 先彻底退出游戏和 `43173` 后台服务。
2. 在工坊的 **【体检与纯净还原】** 页面点击 **【完全还原纯净原版（含移除补丁）】**，把 `client/`、`data/client-base/` 与 `backend/` 恢复为最初锁定的纯净字节（工坊会自动把已导入的 ZIP 归档保留，**绝不删 `Save/`**）。
3. 再执行官方升级工具即可保证零哈希冲突。

---

## 四、`0.9.6` 常见误区速查

**跨版本丢了「应用更改」导致的报错或混搭冲突，回 `WOPModWorkshop` 重新合并打包与补齐容错就能解开大半问题。**

- **Q1：为什么我刚复制 `Save/` 进 `0.9.6`，还没装 Mod 就提示「本地登录失败」？**  
  **A**：你的旧存档里购买/挂载过停用或尚未装回的 `mod_*` 载具（例如 `mod_su47_ace_su_47` 或 `mod_su47_s37_*`）。先在 `WOPModWorkshop` 里对 `0.9.6` 目录点一次「应用更改」（或只保持启用防爆保护），让 `backend/service.py` 打上 3 处缺失载具容错即可正常登录。
- **Q2：我在 `WTO-Launcher` 的「模组」页已经看到载具了，还需要开 `WOPModWorkshop` 吗？**  
  **A**：如果你**只**玩官方内置的 `m1agds` / `zbd100` 或纯单挂标准 API 1 的单机载具，用启动器就能开玩；一旦需要**同时挂载多架改过 `wpcost.blk` 的作者飞机/武器包**，或需要加载 **`air_wingman_ac8` / `naval_ai_overhaul` / `adm141_tald_decoy` 等脚本与 AI Mod**，就必须通过 `WOPModWorkshop` 统一合并打包。
- **Q3：工坊把我的 `Mod/config.json` 改了，会不会弄坏官方的 `m1agds` / `zbd100`？**  
  **A**：不会。`WOPModWorkshop` 已识别 `0.9.6` `data/builtin-vehicles/` 内置载具机制，在列表上默认锁定保护内置载具，并在写入 `registry.json["loaded"]` 时一并保留。
