# 空战 AI 编队飞行与 AC8 友军指令开发记录

> **当前状态卡（2026-12-07） · `0.6.4-mvp` 已交付（适配 `0.9.5` / `0.9.5+` / `0.9.6` / `0.9.6b`）**
> - `air_wingman_ac8` **0.6.4-mvp** 已打包。本地构建产物 `dist/air_wingman_ac8_v0.6.4-mvp.zip`，单层 11 文件（`addFiles: 7`、`textPatches: 34`、`blkAppendBlocks: 1`），`69,986` 字节，SHA-256 为 `3fa7dcf8171fabdbeb7860830278c027dcfd5ab8bd742700cc116513bfe45f04`。
> - 本版新增 **敌机针对玩家进攻倾向（`enemyPlayerAggro`）** 并完成 **WOP `0.9.6` 与 `0.9.6b`（`E:\WOP0.9.6`）** 四版本适配验证：提供 4 档模式（`off` 原版关闭 / `standard` 积极 18 km / `aggressive` 猎杀 38 km / `hunter` 王牌围剿全图）与 `maxChasers` 上限（默认 3，可选 `1/2/3/4/6/0不限`），支持设置弹窗可视化切换及战局内 `/aggro`、`/aggromax` 快捷指令，并带 `activeHunters` 迟滞、轰炸机/返航/出界豁免与己方机场 `8 km` 防空区保护。
> - 验证：`build_and_validate.py` 通过；`wingman_formation_vm.cjs`（真实 Quirrel WASM）返回 `WINGMAN_FORMATION_OK`；`tests/test_air_wingman_mod.py` `17/18` 通过（`Ran 18 tests in 136.002s - OK (skipped=1)`，其中 `test_1`~`test_8` 含 `0.9.5`/`0.9.5+`/`0.9.6`/`0.9.6b` 校验与装卸测试全过，仅 `AirWingmanDasNumericsTests` 因未设置 `WOP_DASLANG_EXE` 跳过）；`script-mods/tests` `17/17` 通过；四版本 `check-compat` 与 `compat_patch` 干跑均通过。

> **0.6.3-mvp · 2026-12-03。** 游戏离线设置页的「空战编队设置」现在打开独立弹窗。在工坊也可通过「编队 / 海战设置」编辑同一份配置。

---

## 0. 基线核验与工程边界

- **只读基线档案指纹（2026-11-27 实测）**：
  - `client/game.vromfs.bin`：`1efc0f2d39964ded0dc31305ee17420dddbb6ee35978137aa56a32a941cde38e`（1,134 成员）
  - `client/gui.vromfs.bin`：`9167c9b2fd23d951c41051b8e259cbd1e94427341e2c59719ee4b23eafafb697`（3,252 成员）
  - `data/client-base/2.61.0.11/aces.vromfs.bin`：`991386fac0456acffce038b0e6132d80c6f64adf5f4ee0fb432ef4592fb870c9`（26,028 成员）
  - 注：`client/aces.vromfs.bin` 带管理员 ACL，所有只读核对均从 `data/client-base/2.61.0.11/aces.vromfs.bin` 读取。
- **零污染约束**：本轮未修改 `D:\WarThunderOffline\WarThunderOffline\`、`scriptmod.py` 与 `projects\naval-ai-overhaul-mod\`；游戏内实际目录保持 `enabled: []` 干净状态（`scriptmod.py verify` 通过）。

---

## 1. Phase 1 MVP 交付清单与精确补丁锚点

### 1.1 运行时配置（`runtimeConfig`）

- 源文件：`package/air_wingman_ac8/config/defaults.json`
- 启用后部署目标：`work/mod-runtime/script-mods/air_wingman_ac8.json`
- 核心配置项：`enabled`（热开关）、`wingmanCount`（1..3）、`defaultCommand`（`"cover"`）、`defaultFormation`（`"finger_four"`）、5 种队形坐标表 `formations`、`speedMatching` 参数、`safetyPriority` 开关与 `inputs`（`radioWheelEnabled` / `quickHotkeysEnabled`）。

### 1.2 新增文件（`addFiles`，共 3 个）

| 归档 | 包内源文件 | VROMFS 目标路径 | 职责说明 |
|---|---|---|---|
| `game` | `files/game/mod_air_wingman_policy_common.das` | `game/es/mod_air_wingman_policy_common.das` | 共享纯逻辑模块（`module mod_air_wingman_policy_common shared`，无 ECS/引擎绑定）：5 种编队偏移表、安全优先级仲裁 `wingman_safety_owner`、速度投影与加力/减速板滞后 `wingman_speed_matching`、指令状态机 `wingman_step_order`。 |
| `game` | `files/game/mod_air_wingman.das` | `game/es/mod_air_wingman.das` | 独立 ECS 系统 `wtoffline_air_wingman_es`（`[es(tag=server, after=wtoffline_air_participant_es)]`），在 0.25s 采样帧同步介入：执行安全优先退出、`offlineAirWingmanFormation` / `missionFighter` 切换、`unitMoveTo(follow_target=true, follow_offset=..., tas=true)`、加力/减速板闭环及 `HOLD_FIRE` / `useAuxWeapon` 门控。 |
| `gui` | `files/gui/mod_air_wingman_orders.nut` | `scripts/offline/mod_air_wingman_orders.nut` | AC8 指挥官模块：每 ~2s 读取 `air_wingman_ac8.json` 热开关与参数；挑选 1~3 名友军僚机（优先 `squadId == 1` 且偏好战斗机）；实现 6 大指令 + 队形轮换 + SP 武器开关；读取玩家 `wtoffline_air_ai__contact`；目标击毁/丢失 >10s 自动回退 `COVER_ME`；通过 `mpChatModel.onOfflineMessage` + `radioaudio.enqueue` 播报无线电。 |

### 1.3 精确文本补丁（`textPatches`，共 15 处，已在真实 2.61.0.11 档案核实 `count == 1`）

1. **`gui` :: `scripts/wheelmenu/voicemessages.nut`（6 处）**
   - `insert_after`：`let { handlersManager } = require("%scripts/baseGuiHandlerManagerWT.nut")\n`  
     -> 注入 `let wingmanOrders = require("%scripts/offline/mod_air_wingman_orders.nut")\n`
   - `replace_exact`：`let getCategoryLoc = @(category) loc($"voice_message_category/{category}")\n`  
     -> 对 `"wingman"` 返回 `"AC8 编队指令"`，其余沿用原生 `loc(...)`。
   - `insert_before`：`  foreach (idx, record in voiceMessageNames) {\n`  
     -> 当 `category == "wingman" && wingmanOrders.isWheelAvailable()` 时生成 8 瓣 AC8 指令轮盘项（带 `wingmanOrderId`）。
   - `insert_after`：`  foreach (idx, record in voiceMessageNames) {\n`  
     -> 插入 `if (category == "wingman") break`，防止原生列表遍历向 `menu` 追加空表 `{}`。
   - `insert_before`：`  if (category == "") {\n    for (local i = 0; i < NUM_FAVORITE_VOICE_MESSAGES; i++) {\n`  
     -> 在主轮盘第 7 瓣（`LIMIT_SHOW_VOICE_MESSAGE_PETALS = 8` 之前）挂载 `"AC8 编队指令"` 入口瓣（`offlineCategory = "wingman"`）。
   - `insert_after`：`  let callback = require("%scripts/offline/chat.nut").active() ? function(index) {\n    let item = menu?[index]\n`  
     -> 拦截 `item?.offlineCategory == "wingman"`（切 `localNativeRadio = false` 并打开 `"wingman"` 子菜单）与 `item?.wingmanOrderId != null`（关闭轮盘并执行 `wingmanOrders.issueOrder`）。

2. **`gui` :: `scripts/offline/chat.nut`（5 处）**
   - `insert_after`：`let radioAudio = require("%scripts/offline/radioaudio.nut")\n`  
     -> 注入 `let wingmanOrders = require("%scripts/offline/mod_air_wingman_orders.nut")\n`
   - `insert_after`：`  radioAudio.reset()\n`  
     -> 调用 `wingmanOrders.reset(id)` 随新战局重置指令与槽位表。
   - `insert_after`：`function send(text, mode = CHAT_MODE_TEAM) {\n  if (text == "")\n    return\n`  
     -> 调用 `if (wingmanOrders.tryHandleChatCommand(text)) return`，支持 `/formup`、`/attack`、`/cover`、`/disperse`、`/holdfire`、`/spweapon`、`/rtb`、`/formation <name>`。
   - `insert_after`：`function quick(id, squad = false) {\n`  
     -> 调用 `wingmanOrders.onNativeQuickMessage(id, squad)`，使原生快捷无线电 `voice_message_follow_me` / `cover_me` / `attack_target` / `return_to_base` 同步驱动编队指令。
   - `insert_after`：`  reset()\n  radioAudio.tick()\n`  
     -> 调用 `wingmanOrders.tickRadio()`。

3. **`gui` :: `scripts/offline/airparticipants.nut`（3 处）**
   - `insert_after`：`let profile = require("%scripts/offline/profile.nut")\n`  
     -> 注入 `let wingmanOrders = require("%scripts/offline/mod_air_wingman_orders.nut")\n`
   - `insert_after`：`  let zoneClaims = [{}, {}, {}]\n`  
     -> 调用 `wingmanOrders.preAirUpdate(active, nativeRows, byEid, states, now)`（在循环 2 前处理配置加载、槽位分配、RTB 启动/返航完成切换与攻击目标击毁/超时回退）。
   - `replace_exact`：`  })\n}\n\nreturn {update, landing = @(eid) [5, 7].contains(states?[eid.tostring()].phase)}\n`  
     -> 调用 `wingmanOrders.postAirUpdate(active, nativeRows, byEid, states, now, boundaryTracks, pursued)` 并导出 `pursued` 供掩护威胁检测复用。

4. **`aces` :: `wtlibs/templates/units.blk`（1 处）**
   - `insert_after`：`  wtoffline_air_ai__orderAge:r=0.0\n  wtoffline_air_ai__diagnosticAge:r=0.0\n`（位于 `base_unit{` 内，与海战组件不冲突）  
     -> 注入 `wtoffline_wingman__modEnabled`、`wtoffline_wingman__isPlayerWingman`、`wtoffline_wingman__slot`、`wtoffline_wingman__leaderActor`、`wtoffline_wingman__command`、`wtoffline_wingman__formation`、`wtoffline_wingman__targetActor`、`wtoffline_wingman__holdFire`、`wtoffline_wingman__allowSpWeapon`、`wtoffline_wingman__commandSeq` 及速度匹配/安全/状态同步所需组件（共 21 个字段）。

### 1.4 顺序保持块追加（`blkAppendBlocks`，共 1 处）

- 目标：`aces` :: `gamedata/ai/ailist.blk`（FAT `0x01` 二进制 BLK）
- 源文件：`files/aces/offline_air_wingman.blk`
- 追加顶层块：`selector { name:t="offlineAirWingmanFormation" ... }`
  - 仅保留 `groundAhead`、`collisionAhead`、`outsideBattleField` 三条生存反应 + `ifThenElse(findLeader -> followTarget(offsetFromBot=yes, useTarget=no) / flyToPos)`；
  - 刻意移除 `regularCheck`、`recalculateTree` 与 `getTargetFromList`，避免原版 `missionFighter` 在长机命令编队期间擅自切回自由交战。

---

## 2. 关键设计取舍与踩坑记录

1. **为什么未对 `game/wt_init.das` 打补丁**：
   - 核查真实 `client/game.vromfs.bin` 中的 `game/main.das` 与 `game/es/unit_spawn_and_route.das:41` 后确认，游戏启动时 `dasMain:t="%appGame/main.das"` 会执行 `load_folder("%appGame/es")`，自动加载 `game/es/*.das` 全部文件；现有 `offline_air_*.das` 均未在 `game/wt_init.das` 中 `require`。
   - 若在 `wt_init.das` 额外 `require %appGame.es.mod_air_wingman`（非 `shared` 模块），反而可能与 `main.das` 的目录扫描冲突或触发 ES 重复注册；因此仅将 `mod_air_wingman_policy_common.das`（`module ... shared`）与 `mod_air_wingman.das` 放入 `game/es/` 即可被原生加载。
2. **与 `offline_air_participants.das` 同帧对齐，不改原文件**：
   - `offline_air_participants.das` 每 `0.25s` 会将 `wtoffline_air_ai__sample` 重置为 `0.25` 并对非地面状态刷写 `airbrake`、`power` 及（在 `retask` 时）`unitSetProperties(useAuxWeapon=true)`。
   - `mod_air_wingman.das` 声明 `[es(tag=server, after=wtoffline_air_participant_es)]` 并检测 `wtoffline_air_ai__sample > wtoffline_wingman__prevSample`，从而锁死在完全同一帧执行：当 `holdFire` 或 `!allowSpWeapon` 激活时紧接着覆盖 `unitSetProperties`；当安全优先级（`defending > avoiding > airportAvoid > boundaryReturn`）或跑道起降（`phase 5/6/7/8`）触发时立即退让。
3. **退出 `offlineAirWingmanFormation` 时必须主动恢复 `missionFighter`**：
   - 审读 `offline_air_participants.das:343` 发现，原生逻辑只在 `phase == 2/3/4` 切换时才重新加载行为树，切入 `phase == 1`（如 `defending`、`airportAvoid` 或 `DISPERSE`）**不会**重载 `missionFighter`。
   - 因此 `mod_air_wingman.das` 维护 `wtoffline_wingman__behTreeOwned`，只要发生安全接管、切换非编队指令或热开关关闭（且非 `boundaryOwned`），立即显式调用 `unitLoadBehTree(..., "missionFighter")`。
4. **编队坐标采用速度对齐且横滚稳定的参考系**：
   - 在 `wingman_slot_world_pos` / `wingman_speed_matching` 中，使用速度单位向量 `fwd`、水平横向向量 `side = normalize(-fwd.z, 0, fwd.x)` 及垂直正交向量 `frameUp`，避免长机急滚转时宽编队槽位（如 `spread` 400m 横向）跟随机身局部 Y/Z 轴瞬间插入地面。
5. **无线电轮盘与后端 `RADIO_IDS` 约束**：
   - `backend/local_chat.py` 会校验 `post_chat` 中 `quick` 字段必须属于 `data/radio-message-ids.json` 白名单；且原版 `requestLocalVoiceMenu` 会设置 `localNativeRadio = true` 并把按键转发给 C++ `on_voice_message_button`。
   - 因此在 `voicemessages.nut` 中点击 `"AC8 编队指令"` 或子菜单指令时显式置 `localNativeRadio = false` 交回 Squirrel 处理；同时无线电反馈经由 `mpChatModel.onOfflineMessage(..., CHAT_MODE_SQUAD, true, ...)` 与 `radioaudio.enqueue` 播放已白名单化的原生语音事件（如 `voice_message_yes` / `voice_message_attacking_target` / `voice_message_return_to_base`），无需改动后端或 `data/` 文件。
6. **实查暴露出的踩坑点**：
   - `gui.vromfs.bin` 内所有路径必须全小写，例如真实路径为 `scripts/wheelmenu/voicemessages.nut`（而非快照里的驼峰 `voiceMessages.nut`）。
   - `work/bugfix-list-20261117` 快照与真实 `2.61.0.11` 档案在 `units.blk`（31,404 B vs 33,190 B）、`combat.nut`、`aidirector.nut` 等文件上存在差异，所有锚点必须直接从真实只读 VROMFS 解包验证。
   - `units.blk` 在真实 `aces.vromfs.bin` 中为 CRLF（`\r\n`）行尾，`gui` 脚本为 LF（`\n`）行尾，`scriptmod._apply_text_patch` 会自动规范化锚点并按目标原始行尾回写。
   - Quirrel 的 `ecs.SqQuery` 必须在模块顶层初始化（不能延后到函数内动态构造）；daScript `shared` 模块尽量只依赖 `require math`（用 `dot(v, v)` 替代 `length_sq`）避免跨模块编译期依赖漂移。

---

## 3. 自动化测试与实机排障修复记录（2026-11-27 `0.2.4-mvp`）

### 3.0 Codex 审校漏洞修复与可观测性补强（`0.2.3-mvp` -> `0.2.4-mvp`）

1. **拆分 `synced` / `commandWritten` / `appliedPhase9` 日志计数（修复 `matchedCount` 误导）**
   - **原缺陷**：`mod_air_wingman_orders.nut` 原在地面/RTB/边界门禁（`st == null || !airborne || returning || boundaryReturning`）前就累加 `matchedCount`，导致日志无法区分“被选中同步配置”和“真正写入 `phase = 9` 切入编队”。
   - **修复**：`wingmanSyncQuery` 内拆分为 `syncedCount`（命中僚机并同步 `wtoffline_wingman__*`）、`commandWrittenCount`（实际写入 `wtoffline_air_ai__phase`/`target`）与 `appliedPhase9Count`（实际切入 `phase = 9`），并附 `phase9Actors=[...]` 与 `skipped=[actor:reason]`（reason 取 `no_state`/`ground`/`rtb`/`boundary`/`rtb_wait`）日志输出。
2. **per-wingman 两阶段 `CMD_RTB` 状态机（修复一架先起飞中断全队返航）**
   - **原缺陷**：`preAirUpdate` 中只要任意 1 架僚机先完成返航重起飞（`!returning && airborne`），就把全局 `activeCommand` 改回 `CMD_COVER_ME`，导致一前一后返航的其他僚机中断或错过返航流程。
   - **修复**：引入 `rtbRequestedActors`（待发起）与 `rtbInProgressActors`（正在返航/落地补给/重起飞）及 `clearRtbTracking()`；逐机推进并在离场/阵亡时自动修剪陈旧键防死锁；仅当 `rtbRequestedActors.len() == 0 && rtbInProgressActors.len() == 0` 全部归队时才切回 `CMD_COVER_ME`；`postAirUpdate` 允许已先重起飞归队的单机先行切入 `phase = 9` 伴飞等待其余僚机。
3. **补强 `.das` `unitMoveTo` 关键日志与局部子表热配置合并**
   - `mod_air_wingman.das` 在关键 `unitMoveTo`（首次进入/指令变更/安全恢复/加力切换）打印 `WTOFFLINE wingman unitMoveTo actor=... slot=... tree=offlineAirWingmanFormation ab=... tgtTas=... dist=... aim=...`，与 `squad synced` -> `ecs sync (appliedPhase9=...)` -> `enter formation` -> `formation ... dist=...` 构成闭环证据链。
   - `mod_air_wingman_orders.nut:reloadConfig()` 新增 `SUBTABLE_MERGE_KEYS` 键级合并，支持局部只覆盖 `{"wingmanCount": 1, "rally": {"enableSafeTeleport": false}}` 而不丢失其余默认值。

<details>
<summary>历史记录：0.2.3-mvp &amp; 0.2.2-mvp 实机日志排障（已继承保留）</summary>

1. **0.2.3-mvp（`2026_11_27_16_37_12__46448.clog`）**：修复 `byActorSlot` 未匹配 `_0` 后缀（`ally_6` vs `ally_6_0`）导致的编队断链；`offline_air_wingman.blk` 改用 `flyToPos` + 每 0.25s `set_destination_way_point` 驱动；接入原生合法 `set_bot_squad` 小队绿名标记（停用/`DISPERSE` 自动还原）；新增 `rally` 远距加速与安全前出传送、低频 `WTOFFLINE wingman formation` 诊断日志。
2. **0.2.2-mvp（`2026_11_27_15_25_58__35008.clog`）**：修复 2.61.0.11 `voicemessages.nut` `request_voice_message_list` 2 参报错（解锁 T 键轮盘）；修复 `mod_air_wingman.das` 移除 `safe_has_property` 并改为 `var plane_net_phys : PlaneActor&`；补齐 `wingmanSyncQuery` 3 个 AI 组件及 `array.findvalue` / `eid.tostring()` 空安全写法。

</details>

### 3.1 空战 Mod 单元测试 + 真实 2.61.0.11 基线拷贝端到端测试（10/10）

```powershell
D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe -B -X utf8 -m unittest discover -s D:\WarThunderOffline\wop-script-mod-loader\projects\air-wingman-ac8-mod\tests -v
```
结果：`Ran 10 tests in 19.119s - OK`
- `test_1_policy_files_and_defaults_consistency` ~ `test_5_aim_point_and_rally_teleport_guards`：验证纯逻辑编队、安全仲裁、速度匹配/滞回、指令状态机、`wingman_aim_point` 与 `wingman_rally_plan` 守卫及 `.nut`/`.das`/`.blk` 静态契约（含 `appliedPhase9Count`、`rtbInProgressActors`、`SUBTABLE_MERGE_KEYS`、`WTOFFLINE wingman unitMoveTo actor=`）。
- `test_6_per_wingman_rtb_staggered_completion`：实证两架僚机一先一后返航时，第一架先完成起飞归队后全局仍维持 `CMD_RTB` 且第二架完整走完落地补给并重起飞后才切回 `CMD_COVER_ME`；并验证僚机阵亡离场不死锁。
- `test_1_manifest_validation_and_exact_anchors_on_real_261` ~ `test_4_pack_single_layer_zip_and_validate`：验证跨版本范围、16 处多锚点 + `skipIfPresent`、真实 2.61.0.11 基线拷贝端到端 `install` -> `enable` -> `verify` -> `restore_all` 字节级复原，以及 `check_compat`。

### 3.2 `wop-script-mod-loader` 回归套件（13/13）

```powershell
D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe -B -X utf8 -m unittest discover -s D:\WarThunderOffline\wop-script-mod-loader\tests -v
```
结果：`Ran 13 tests in 6.758s - OK`

### 3.3 分发 ZIP 打包、只读兼容性检查与游戏状态只读核验

```powershell
D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe -B -X utf8 D:\WarThunderOffline\wop-script-mod-loader\projects\air-wingman-ac8-mod\tools\build_and_validate.py
D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe -B -X utf8 D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py check-compat D:\WarThunderOffline\wop-script-mod-loader\projects\air-wingman-ac8-mod\package\air_wingman_ac8
D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe -B -X utf8 D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py check-compat D:\WarThunderOffline\wop-script-mod-loader\projects\air-wingman-ac8-mod\dist\air_wingman_ac8_v0.2.4-mvp.zip
D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe -B -X utf8 D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py status
```
- 单层分发包：`dist/air_wingman_ac8_v0.2.4-mvp.zip`（7 个文件，已移除旧版 `v0.2.3-mvp` ZIP）
- ZIP SHA256：`c040ae2d99f1bf4caf146fd086209b41b3e58b8226ab099df571562200bfa88d`
- `validateDir.valid = true`、`validateZip.valid = true`
- `check-compat`（目录与 ZIP）：`compatible: true`、`versionCompatible: true`、`actualClientVersion: "2.61.0.11"`、3 个 `addFiles` / 16 个 `textPatches`（全部 `matchedAnchorIndex: 0`）/ 1 个 `blkAppendBlocks` 全部 `ok: true`
- 真实游戏目录未作任何写入（只读 `status` 显示游戏端目前仍挂载 `air_wingman_ac8 0.2.2-mvp` 与 `naval_ai_overhaul 0.2.2-mvp`，需在 GUI 同步更新为 `0.2.4-mvp`）。

---

## 3.4 无瞬移单僚机实机排查热配置与 `.clog` 4 环证据链

将 `D:\WarThunderOffline\WarThunderOffline\work\mod-runtime\script-mods\air_wingman_ac8.json` 局部设为（其余默认参数会自动按子表合并保留）：
```json
{
  "enabled": true,
  "wingmanCount": 1,
  "rally": {
    "enableSafeTeleport": false
  },
  "diagnostics": {
    "enabled": true,
    "intervalSec": 3.0
  }
}
```
进空战按 `T -> 7 -> 1. 集合编队` 后，解码最新 `.clog` 按顺序核对以下 4 环关键日志即可 100% 验收“零瞬移纯物理追赶收敛”：
1. **选入小队（绿名）**：
   - `WTOFFLINE wingman squad synced count=1 leader=player roster=[0:ally_X:...]`
   - `WTOFFLINE wingman squad green synced bot=... actor=ally_X slot=0 joined=true`
2. **写入 ECS 与 `phase = 9`**：
   - `WTOFFLINE wingman ecs sync synced=1 commandWritten=1 appliedPhase9=1 cmd=1 form=0 syncedActors=[0:ally_X_0] phase9Actors=[0:ally_X_0] skipped=[]`
3. **`.das` 接管行为树并下发 `unitMoveTo`**：
   - `WTOFFLINE wingman enter formation actor=ally_X_0 slot=0 leader=player_0 cmd=1 form=0`
   - `WTOFFLINE wingman unitMoveTo actor=ally_X_0 slot=0 tree=offlineAirWingmanFormation ab=true tgtTas=... dist=...`
4. **纯物理追赶距离单调收拢**：
   - 连续每隔 `3.0s` 出现的 `WTOFFLINE wingman formation actor=ally_X_0 slot=0 cmd=1 form=0 dist=... eFwd=... spd=... tgtTas=... ab=... brk=... beh=true`（且全程无 `WTOFFLINE wingman rally teleport`），可观测 `dist` 随时间持续缩小直至在槽位附近稳态伴飞。

---

## 4. 游戏内实测探针（Probe-A1 / Probe-A2）与 Phase 1 上机验收清单

> **注意**：当前仅完成了档案级叠加校验，尚未实机运行 `aces.exe`；需等海战 Mod 也打包完后，在管理员权限终端一起执行 `scriptmod.py install ... --enable` 后进游戏实测。

1. **启动与编译零报错验证**：
   - 查看游戏日志确认 `Das scripts are loaded` 无 `mod_air_wingman` 编译/加载报错；进入空战街机/历史确认 `mod_air_wingman_orders.nut` 无 Quirrel 报错且 `work/mod-runtime/script-mods/air_wingman_ac8.json` 生效。
2. **Probe-A1（`offlineAirWingmanFormation` + 0.25s 编队与速度匹配）**：
   - 进入空战开启 `T -> 7 -> 1. 集合编队`：确认最多 3 架友机进入 `phase = 9` 切入 `offlineAirWingmanFormation` 并在指尖四机槽位跟飞；
   - 分别测试亚音速平飞、9G 横滚急转、开加力俯冲与突然收油门：观察僚机是否超过 500m 开加力追赶、进入 150m 自动关加力、冲前 >60m 开减速板回落，无剧烈拉锯震荡或急滚转扎地。
3. **Probe-A2（`useAuxWeapon=false` 导弹门控）**：
   - 带空空导弹的现代喷气机对局下测试 `T -> 7 -> 7. 禁用导弹 (Guns Only)`：在接敌时核实僚机仅使用机炮、不发射 IR/ARH 导弹；切回 `允许导弹` 后恢复正常发射。
4. **AC8 六大指令与无线电回复闭环**：
   - `FORM_UP`（`T->7->1`）：僚机收拢队形并停火，小队频道回复；
   - `ATTACK_TARGET`（`T->7->2`）：无目标锁定时拒绝并回复“未发现长机指定目标”，维持原指令；锁定敌机后发起攻击，目标阵亡或丢失 >10s 自动播报并切回 `COVER_ME`；
   - `COVER_ME`（`T->7->3`）：有敌机追尾长机（5 km 内）时优先拦截，无威胁时贴近长机伴飞；
   - `DISPERSE`（`T->7->4`）：僚机恢复 `missionFighter` 自主索敌；
   - `HOLD_FIRE`（`T->7->5`）：武器停火但仍正常放干扰弹和做导弹/防撞机动；
   - `RTB`（`T->7->8`）：僚机返航降落补给、重新起飞后自动归队；
   - `enabled: false` 热开关验证：将 `work/mod-runtime/script-mods/air_wingman_ac8.json` 设为 `{"enabled": false}` 后，轮盘第 7 瓣消失、僚机 2 秒内平滑释放回原版 `missionFighter`。

---

## 5. 联合上机启用与一键回滚命令（管理员终端运行）

```powershell
$PY = "D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe"
$SM = "D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py"
$AIR_ZIP = "D:\WarThunderOffline\wop-script-mod-loader\projects\air-wingman-ac8-mod\dist\air_wingman_ac8_v0.2.4-mvp.zip"
$NAVAL_ZIP = "D:\WarThunderOffline\wop-script-mod-loader\projects\naval-ai-overhaul-mod\dist\<海战包实际文件名>.zip"

# 1. 等海战包也就绪后，分别安装并启用（顺序无关，叠加器按 priority + id 确定性重算）
& $PY -X utf8 $SM install $AIR_ZIP --enable
& $PY -X utf8 $SM install $NAVAL_ZIP --enable

# 2. 查看挂载状态与完整性
& $PY -X utf8 $SM status
& $PY -X utf8 $SM verify

# 3. 单独停用空战 Mod（保留海战 Mod）
& $PY -X utf8 $SM disable air_wingman_ac8

# 4. 全量停用并字节级无损复原至原版基线
& $PY -X utf8 $SM restore-all
& $PY -X utf8 $SM verify
```


## 2026-11-27 · GPT 修改（Codex）

开工记录：以 18:11 客户端的编译错误和现有热配置为起点。验收范围包括编译调用、配置升级、管理器重建与校验，并分别记录包、安装、实机证据。

本节由 GPT（Codex）接手 AGY 的 0.2.4 工作后编写。新包标识为 `air_wingman_ac8 0.2.5-mvp`。

- 实机依据为 18:11 的 `2026_11_27_18_11_52__49724.clog`。L5539–5549 的 30341 错误指出，`teleportToPos` 收到只读 `Unit const&`，调用需要可写单位。该局稍后仍有 `synced=3 commandWritten=3 appliedPhase9=3`，说明指令端能写入，但此局的飞行执行模块编译失败。关闭瞬移开关无法修复编译期类型检查。
- GPT 修改 `files/game/mod_air_wingman.das` 的瞬移调用。沿用当前系统已有的 `var unit__ref : UnitRef&`，直接使用 `*unit__ref.unit |> teleportToPos(false, safePos)`。引擎自带 `game/es/unit_spawn_and_route.das` L160、L183 展示相同的可写引用和调用方式。其他只读用途继续使用局部单位变量。后续如果整理为共享局部变量，要先在实际客户端确认其可写类型。
- GPT 更新包清单、包内 README、分发 ZIP。保留 AGY 的逐机返航、诊断计数、物理追赶和集结开关。新包模板中 `rally.enableSafeTeleport` 默认仍为 true。按用户本次需求，仅在现用配置 `D:/WarThunderOffline/WarThunderOffline/work/mod-runtime/script-mods/air_wingman_ac8.json` 设为 false。玩家当前配置仍为 3 架僚机。旧文件能看到新增配置由管理器的对象字段合并保证。
- 已打包并启用 `air_wingman_ac8_v0.2.5-mvp.zip`，ZIP SHA256 为 `e1bed1546f27bc2c575a69c823bd22a240c4f86a1fb68568cd67d6be01a85998`。10/10 测试通过，ZIP 通过真实基线兼容检查。真实 `client/game.vromfs.bin` 中主脚本与源文件、ZIP 内容逐字节一致，主脚本 SHA256 为 `b84251d1cfdead21369400b8114eefc216f6cae3b8d275b835dd5bf357ea9b8b`。
- 收工结语：等待用户稍后启动 0.2.5。先看新日志里此模块的编译结果，再对照同一僚机的 `appliedPhase9`、进入编队、航点下发和槽位距离趋势。18:11 日志只能证明旧版的问题。

---

## 3.5 第三轮实机测试（0.2.5-mvp / 18:53 `.clog`）根因定位与 `0.2.6-mvp` 修复

实机日志依据：`D:\WarThunderOffline\WarThunderOffline\client\.game_logs\2026_11_27_18_53_50__28316.clog`（共 72,897 行，244 行 `WTOFFLINE wingman` 诊断；`mod_air_wingman.das` 编译耗时 43 ms 零报错，`ally_0_0`/`ally_10_0`/`ally_12_0` 均已切入 `phase=9` 与 `offlineAirWingmanFormation`）。

### 问题 1：僚机飞离至 5–32 km（`ally_10_0` 靠近到 427m 后飞出 32,223m）
- **根因 1（最大元凶：`outsideBattleField` 行为树节点抢权）**：`files/aces/offline_air_wingman.blk` 曾带有 `reaction { event:t="outsideBattleField" flyToPos { speed:r=550.0 dist:r=-1.0 minAlt:r=200.0 destType:t="battleField" } }`。实机玩家航线距地图中心 `(0,0,0)` 约 43–49 km，触发原版 `outsideBattleField` 事件后，AI 在约 172s / 355s 被行为树强制以 443–461 m/s 折返 `battleField`（地图中心），直接覆盖掉 `aimPoint` 与 `tgtTas`。对照 `2.61.0.11` 原版 `ailist.blk` 中的 `offlineAirBoundaryTrack` 与 `offline_air_participants.das`，边界返航已由 `wtoffline_air_ai__boundaryReturn` 接管，因此不可挂 `outsideBattleField`。
- **根因 2（`flyToPos` 未包裹循环）**：原 `flyToPos` 直接挂在 `selector` 下，到达单次航点后可能终止而非持久循环，已按 `missionFighter` 规范包裹 `sequencer { repeat:b=yes flyToPos { ... } }`。
- **根因 3（`"battle_center"` 目标冲突与同频抢写）**：`mod_air_wingman.das` 原每隔 1.0s 对外下发 `unitMoveTo(target="battle_center")`；同时 `offline_air_participants.das` 在 `phase=9` 上因 `powerChanged` 触发 `retask` 也会重置 `unitMoveTo`（令 `wtoffline_air_ai__orderAge = 0.0`）。现已彻底移除 `"battle_center"`，`unitMoveTo.target` 改为 `leaderMissionName`（如 `player_0`），并侦测 `wtoffline_air_ai__orderAge < 0.05`（`aiRetasked`）立即夺回 `unitMoveTo` 与 `unitSetProperties`，定期刷新周期调整为 `>= 4.0s` / `tasDelta > 12.0`、`waypointReachedDist = 10.0`。
- **前瞻引导点收敛优化**：`wingman_aim_point` 在 `dist > 400m` 且超前 `eFwd < -150m` 时将前瞻 `leadT` 收紧到 `clamp(..., 0.5, 1.5)`，避免冲在前面还向前远距外推。

### 问题 2：超前过度减速导致喷气机失速（`tgtTas=95`，实飞掉至 `110–132 m/s`）
- **根因**：`wingman_speed_matching` 使用固定 `minSafeSpeedMps = 95.0`，且只要 `eFwd <= -60m`（哪怕相距 1.9–18.8 km 且航向相反）就满减速板 + `power=0.25`，导致喷气机掉速失去回转能量。
- **修复（保持向后兼容，可热调参数）**：
  - `defaults.json`、`script_mod.json`、`mod_air_wingman_orders.nut` 与 `mod_air_wingman_policy_common.das` 新增 `jetMinManeuverSpeedMps`（默认 `165.0`）、`minSpeedLeaderRatio`（默认 `0.72`）、`brakeMaxDistM`（默认 `450.0`）、`brakeMinHeadingCos`（默认 `0.70`）。
  - 喷气/高速机取 `dynamicMin = max(165.0, leaderSpeed * 0.72)`（低速螺旋桨仍兼容 `95.0`）；仅当 **近距（`dist <= 450m`）且同向对齐（`headingCos >= 0.70`）且超前** 时才允许减油门（`0.35` / `0.45`）与开减速板；远距或大角度回转时保持至少 `leaderSpeed * 0.90` 能量并允许开加力回转汇合。

### 问题 3：远距集结（`rally teleport`）在 32 km 未触发
- **主因**：日志显示当时真实游戏目录中的热配置 `work/mod-runtime/script-mods/air_wingman_ac8.json` 仍保留了 `"rally": { "enableSafeTeleport": false }`（包内默认模板 `defaults.json` 为 `true`）。若需启用超距前出拉近，需把本地覆盖配置中的该项删去或改为 `true`。
- **次要隐患修复**：原 `mod_air_wingman.das` 在地图边界或海面上 `wtoffline_wingman_ground_y` 返回 `-100000.0` 时会让 `leaderAgl = -1000.0` 或直接静默跳过传送。现已增加海平面兜底（`leaderAgl` 回退 `max(0.0, leaderPos.y)`，`rallyGround` 回退 `0.0`），并在编队日志中新增 `dynMin=... hdgCos=... rallyEn=... rallySkip=...` 诊断字段，方便下一轮 `.clog` 一眼分辨是配置关闭、冷却期还是低空拦截。

### 问题 4：3D 抬头名牌仍为蓝色而记分板/日志已变绿（2.61.0.11 接口实查结论）
- **实查依据**（均读取 `2.61.0.11` 真实解包脚本）：
  - `gui/scripts/offline/squads.nut` + `backend/local_chat.py`：`set_bot_squad` 修改 `battleSquadState`，通过 `squadIcon.setSquadPlayersInfo()` 与 `player.isInHeroSquad` 合法刷新 TAB 记分板、小队图标、战斗日志与小队语音颜色（实机已确认记分板变绿）。
  - `gui/scripts/offline/botidentity.nut`（`L93-L97`）与 `game/game/es/offline_player_ownership.das` / `offline_air_spotting.das`：WarThunderOffline 为离线 AI 扩展 3D 称号/机种图标时通过 `calc_crew_parameters` 传入 `wtofflineHudEid`、`wtofflineHudTitle`、`wtofflineHudFlags = (roleIndex << 8) | (airRb ? 1 : 0)`，并无任何小队/绿名标志位；`game.vromfs.bin` / `gui.vromfs.bin` 亦无向脚本开放修改离线 AI `MPlayer.squadId` 或 C++ 3D 单元名牌着色器的接口。
  - **结论**：按`兼容性与跨版本适配规范.md`零内存偏移硬规则，记分板/小队图标/聊天绿名已走满官方合法接口；3D 世界空间抬头名牌颜色受限于 `2.61.0.11` C++ 渲染未向脚本暴露接口，暂保持合法蓝色边界（不进行任何偏移劫持）。

### `0.2.6-mvp` 构建、全量测试与只读校验结果
- 版本号：`0.2.6-mvp`（`clientVersion: ">=2.61.0.0 <3.0.0"`，单层 ZIP 含 7 个文件；已清理 `dist/` 下旧版 `0.2.4-mvp` / `0.2.5-mvp` ZIP）
- `tests/test_air_wingman_mod.py`：`Ran 10 tests in 19.932s - OK`（新增移除 `battle_center`/`outsideBattleField`、喷气防失速下限、近距同向刹车与远距/大角度能量保留、海平面集结兜底等断言）
- `wop-script-mod-loader/tests`：`Ran 16 tests in 8.366s - OK`
- 分发包：`dist/air_wingman_ac8_v0.2.6-mvp.zip`（25,283 bytes）
- ZIP SHA256：`342d8dcacb296e6c485090d65fd65ea8905956a5b5cc83e25c99c4b41879eb08`
- `scriptmod.py check-compat`（目录与 ZIP 双通）：`compatible: true`、`versionCompatible: true`、`actualClientVersion: "2.61.0.11"`、3 个 `addFiles` / 16 个 `textPatches`（全部 `matchedAnchorIndex: 0`）/ 1 个 `blkAppendBlocks` 全部 `ok: true`
- 只读 `scriptmod.py status`：真实 `D:\WarThunderOffline\WarThunderOffline` 未作任何修改（仍停留在上机测试时的 `0.2.5-mvp`，待用户通过 GUI 或管理员脚本同步更新 `0.2.6-mvp`）。

---

## 3.6 第四轮实机测试（0.2.6-mvp / 21:57 `.clog`）底层真相排查与 `0.2.7-mvp` 架构重构

实机日志依据：`D:\WarThunderOffline\WarThunderOffline\client\.game_logs\2026_11_27_21_57_40__24172.clog`（共 64,935 行，123 行 `wingman`/`behTree` 日志，零脚本报错，但 `ally_0_0`/`ally_2_0`/`ally_10_0` 触发 `rally teleport` 后保持旧航向几乎直飞不转向，每 ~12 秒重复瞬移却无法归队；`ally_0_0` 同向超前 `eFwd=-1200m` 时因 `dist > 450m` 被 `ab=true` 推到 `467–505 m/s`）。

### 一、2.61.0.11 底层三真相（只读源码与 `aces.exe` 只读字符串/结构实查，零内存偏移）
1. **真相 A（为何 `0.2.6` 几乎直飞且瞬移不改航向）**：
   - 实查 `2.61.0.11` `aces.exe` 中 `flyToPos::update` 逻辑：原生 `flyToPos` 节点内部写死了 `maxRoll = 30.0°`、`maxPitch = 12.0°`，在 `450 m/s` 高速下最大过载仅约 0.5G（实机每 5s `hdgCos` 仅偏转 1.5°–3°/s，转弯半径超过 20–30 km）；
   - 原 `rally teleport` 只调用 `unit.teleportToPos(false, safePos)` 改变三维坐标，未对齐航向矩阵与速度向量；
   - `0.2.6` 中只要 `dist > 450m` 且 `!closeAligned`，即使 `ally_0_0` 已经处于玩家前方（`eFwd=-887m..-2421m`）且与长机同向（`hdgCos=0.97..0.996`），`wingman_speed_matching` 仍强制 `ab=true` 把它加速飞跑。
2. **真相 B（`followTarget` 原生五参接线与 `cheatSpeed` 真实机制）**：
   - 实查 `aces.exe` `followTarget::load` 支持 5 个 BLK 键：`offsetFromBot:b`、`useTarget:b`、`offset:p3`（长机机身局部偏移 `(back, up, right)`）、`cheatSpeed:b`、`aggressiveness:r`（经 `max(0.1, v) * 0.005` 缩放），且 `followTarget::update` 无 30° 滚转死区（`maxPitch=30°`、可高 G 大坡度机动）；
   - 当 `useTarget:b=yes` 时，`followTarget` 直接读取 `pilot->target`（对应 daScript 公开 API `get_unit_target(unit)`）；原版 `missionFighter` 是用 `unitAttackTarget(target=leaderMissionName, forceTarget=true, fireRandom=false, playerAttracted=false, resetObjectToFollow=false)` 把长机实机 `Unit*` 写入 `pilot->target`（无阵营限制）。配合 `offlineAirWingman_*` 行为树内不放任何攻击节点 + `unitSetProperties(useSearchRadar=false, targetAir=false, targetGnd=false, useAuxWeapon=false, attack_type="hold_fire")`，即可让僚机零开火、零雷达告警地咬住长机编队；
   - `followTarget` 自带的 `cheatSpeed:b=yes` 受全局游戏模式门控限制（街机生效、历史忽略）。
3. **真相 C（官方 `2.61.0.11` daScript 公开位姿与速度 API）**：
   - 对照官方原版 `game/infantry/es/drone_launcher.das`（L246, L257），`2.61.0.11` 已向 daScript 公开 `*fmw |> setTm(false, tm)`（`FlightModelWrap::setTm`）与 `plane_net_phys.phys |> flight_model_setVelocityRough(vel)`（`acesfm::FlightModel::setVelocityRough`），零硬编码偏移即可合法实现：**瞬移时同步对齐航向/速度**，以及**街机/历史通用的平滑纵向速度辅助匹配（`cheatSpeedAssist`）**。

### 二、`0.2.7-mvp` 核心改动
- **17 棵原生行为树（[offline_air_wingman.blk](file:///d:/WarThunderOffline/wop-script-mod-loader/projects/air-wingman-ac8-mod/package/air_wingman_ac8/files/aces/offline_air_wingman.blk)）**：生成 5 队形 × 3 槽位共 15 棵 `offlineAirWingman_f{0..4}_s{0..2}`（内置 `sequencer { repeat:b=yes selector { followTarget { offsetFromBot:b=no useTarget:b=yes offset:p3=... cheatSpeed:b=yes aggressiveness:r=4.0 } flyToPos { ... } } }`，无 `outsideBattleField`）、1 棵纯 `offlineAirWingmanFlyToPos` 回退树与结尾保留的 `offlineAirWingmanFormation`。
- **同向超前防逃逸 + `wingman_cheat_speed_assist`（[mod_air_wingman_policy_common.das](file:///d:/WarThunderOffline/wop-script-mod-loader/projects/air-wingman-ac8-mod/package/air_wingman_ac8/files/game/mod_air_wingman_policy_common.das)）**：拆分 `closeAligned` / `aheadAligned`（同向且超前时不分距离禁止 `ab=true`、允许减速控速） / `rejoin`；新增每 0.25s 限幅纵轴加速（默认 `35 m/s²`）/减速（默认 `45 m/s²`）辅助函数与 `1.5 m/s` 死区。
- **动态树切换、瞬移对齐与安全退出（[mod_air_wingman.das](file:///d:/WarThunderOffline/wop-script-mod-loader/projects/air-wingman-ac8-mod/package/air_wingman_ac8/files/game/mod_air_wingman.das)）**：接入 `%game.utils.utils_common` 的 `get_unit_target` 验证 `followLock`；退出编队或进入安全/拦截阶段时恢复 `useSearchRadar=true` 并通过 `resetObjectToFollow=true` 将 `pilot->target` 迁回敌方小队；瞬移启用 `*fmw |> setTm(false, rallyTm)` + `flight_model_setVelocityRough(alignVel)`；新增 `followLock=`、`angDeg=`、`turnDegS=`、`dvAssist=` 诊断日志字段。
- **热配置扩展（[defaults.json](file:///d:/WarThunderOffline/wop-script-mod-loader/projects/air-wingman-ac8-mod/package/air_wingman_ac8/config/defaults.json)、[script_mod.json](file:///d:/WarThunderOffline/wop-script-mod-loader/projects/air-wingman-ac8-mod/package/air_wingman_ac8/script_mod.json)、[mod_air_wingman_orders.nut](file:///d:/WarThunderOffline/wop-script-mod-loader/projects/air-wingman-ac8-mod/package/air_wingman_ac8/files/gui/mod_air_wingman_orders.nut)）**：新增 `formationFlight` 子表（`useFollowTarget`、`cheatSpeedAssist`、`cheatSpeedMaxAccelMps2`、`cheatSpeedMaxDecelMps2`、`alignVelocityOnTeleport`），全部保持向后兼容合并。

### 三、`0.2.7-mvp` 验收与只读校验结果
- 版本号：`0.2.7-mvp`（`clientVersion: ">=2.61.0.0 <3.0.0"`，单层 ZIP 含 7 个文件；已清理 `dist/` 下旧版 `0.2.6-mvp` ZIP）
- `tests/test_air_wingman_mod.py`：`Ran 10 tests in 19.646s - OK`（覆盖 17 棵树在真实 2.61 `ailist.blk` 中的精准追加、同向超前防加力逃逸、纵轴速度辅助限幅/死区、E2E 打包复原）
- `wop-script-mod-loader/tests`：`Ran 16 tests in 9.880s - OK`
- 分发包：`dist/air_wingman_ac8_v0.2.7-mvp.zip`（27,500 bytes）
- ZIP SHA256：`a8e5bdb11f0604a0daba613ae498a9b639f8cbce9ac543a216852f060b487dbd`
- `scriptmod.py check-compat`（目录与 ZIP 双通）：`compatible: true`、`versionCompatible: true`、`actualClientVersion: "2.61.0.11"`、3 个 `addFiles` / 16 个 `textPatches`（全部 `matchedAnchorIndex: 0`）/ 1 个 `blkAppendBlocks`（17 棵行为树零冲突）全部 `ok: true`
- 只读 `scriptmod.py status`：真实 `D:\WarThunderOffline\WarThunderOffline` 未作任何修改（当前仍挂载上轮测试时的 `0.2.6-mvp`，待用户通过 GUI 或管理员脚本更新至 `0.2.7-mvp`）。


---

## 3.7 第五轮实机测试（0.2.7-mvp / 00:07 `.clog`）底层铁证排查与 `0.2.8-mvp` 修复

实机日志依据：`D:\WarThunderOffline\WarThunderOffline\client\.game_logs\2026_11_28_00_07_35__60984.clog`（零脚本报错，但日志出现 `followLock=false` 150/150 次、200 秒内瞬移 25 次、`ally_10_0` 在 254.86s `rally teleport aligned=true` 后仅 0.77s 仍跌至 `spd=122.79 m/s, hdgCos=0.486`、以及 `ally_0_0` 以 421.5 m/s 冲到距槽位 25m 处存在碰撞风险）。

### 一、2.61.0.11 实查三大底层真相（零硬编码内存偏移）

1. **为什么 `0.2.7` 中 `followTarget` 整局 0 次生效，以及 `get_unit_target` 为何误报**：
   - 核查 `2.61.0.11` `aces.exe` 的 `unitAttackTarget` 实现：`attack_type` 参数经解析后，`DontAim=0`、`HoldFire=1`、`ReturnFire=2`、`AttackTarget=3`。代码在比较 `attack_type == AttackTarget (3)` 时若不等则**直接跳过写入 `pilot->missionTargets` 与 `pilot->target`（长机绑定）**；`0.2.7` 传入 `attack_type="hold_fire"` 导致 `unitAttackTarget` 100% 提前返回、根本没绑定长机。
   - 核查 `setAttackType` 实现：它仅写 AI 交战态标志位，**不会清空已绑定的 `pilot->missionTargets` 或 `pilot->target`**；并且官方 `ailist.blk` 中的 `missionTargetEliminator` 在 `followTarget` 前显式串联了 `findUnit { searchForAir:b=yes onlyMissionTargets:b=yes enemy:b=no radius:r=100000.0 }` 从任务目标池捞回友军单位。
   - 核查 `utils_common.das` / `offline_air_participants.das:614`：`get_unit_target(unit)` 调用的是武器选中目标 `get_selectedTarget`，并非行为树的 `pilot->target`，因此 `followLock` 命名存在误导；`0.2.8` 已改名为诚实的 `selTargetMatch`，并新增 `followMode` 与 `bindSent` 追踪绑定下发次数。
2. **`waypointFollow` 不能作为动态高 G 回退**：
   - 核查 `2.61.0.11` `aces.exe` 的 `waypointFollow::update`：它只读取由静态 `unitSetRoute` 设置的命名航路表（`missionWayPointsBlk`），遇到空航路表立即返回失败，不读取 `set_destination_way_point` 写入的动态航点。因此回退分支继续保留 `flyToPos`，主通道彻底转向“通道 A 正确绑定”。
3. **`flight_model_setVelocityRough` vs `flight_model_addImpulseImmediately`**：
   - 对比 `2.61.0.11` 已暴露的 `acesfm::FlightModel` daScript 官方成员函数绑定清单：巡航帧调用 `flight_model_setVelocityRough` 在实机 0.25s 循环中被物理步长持续吸收，`dvAssist=-11.25` 对 410 m/s 过冲压制乏力；而 `flight_model_addImpulseImmediately(fm : FlightModel&, deltaVel : float3, deltaOmega : float3)` 会直接向活跃刚体速度向量与角速度向量累加 `deltaVel` / `deltaOmega`。
   - 为避免下一轮日志再出现无效数字掩盖实况，`0.2.8` 移除巡航中的 `setVelocityRough` 与虚假的 `dvAssist=`，改为：
     - 合法 `power`/`airbrake` 控制 + **预测性接近减速**；
     - 可热配的 `fmImpulseAssist` 调用 `flight_model_addImpulseImmediately(impulse.deltaVel, float3(0.0))`（`15 m/s` 死区、默认限幅 `18 / 25 m/s²`、安全球与刹车状态禁用正向冲量）；
     - 诊断日志直出相邻采样间隔的**真实速度实测变化量 `spdPrev=... spd=... spdDelta=...` 与 `impDv=...`**，待第 6 轮实机日志一锤定音验证 `addImpulseImmediately` 在飞行 AI 上的真实加速度。

### 二、`0.2.8-mvp` 核心改动与防撞体系

1. **正确顺序绑定长机 + 通道 A `findUnit + followTarget`**：
   - [mod_air_wingman.das](file:///d:/WarThunderOffline/wop-script-mod-loader/projects/air-wingman-ac8-mod/package/air_wingman_ac8/files/game/mod_air_wingman.das) 在 `phase == 9` 先调用 `unitAttackTarget(target=moveTarget, forceTarget=true, attack_type="attack_target")` 写入友军长机绑定，**同帧紧接着**调用 `unitSetProperties(..., targetAir=false, targetGnd=false, useSearchRadar=false, useAuxWeapon=false, attack_type="hold_fire")` 锁死武器安全与关闭雷达；
   - [offline_air_wingman.blk](file:///d:/WarThunderOffline/wop-script-mod-loader/projects/air-wingman-ac8-mod/package/air_wingman_ac8/files/aces/offline_air_wingman.blk) 全部 15 棵 `offlineAirWingman_f{0..4}_s{0..2}` 优先执行 `sequencer { findUnit(searchForAir=yes, onlyMissionTargets=yes, enemy=no, radius=100000.0) followTarget(useTarget=yes, offsetFromBot=no, cheatSpeed=yes, aggressiveness=4.0) }`，零攻击/开火节点，无 `outsideBattleField` 抢权。
2. **拉宽错层队形、长机安全球、僚机间分离与低频传送**：
   - [defaults.json](file:///d:/WarThunderOffline/wop-script-mod-loader/projects/air-wingman-ac8-mod/package/air_wingman_ac8/config/defaults.json) 与 [mod_air_wingman_policy_common.das](file:///d:/WarThunderOffline/wop-script-mod-loader/projects/air-wingman-ac8-mod/package/air_wingman_ac8/files/game/mod_air_wingman_policy_common.das) 将 5 种默认队形拉宽到 `>=120m`、3 槽位竖直严格错层（如指尖四机 `[-95, 18, 90]` / `[-95, 32, -90]` / `[-175, 48, 170]`）；
   - 新增 **长机防撞安全球**（`leaderSafetyRadiusM=80.0`：距长机 `<80m` 时强制熄灭加力、限速 `<=0.90*leaderSpeed`、外推安全避让点）、**预测接近刹车**（同向逼近 `closingSpeed > 40 m/s` 提前收油开板）与 **僚机间防撞推离**（`wingmanSeparationM=60.0`，动态扫描同队友机按槽位竖直/侧向推开）；
   - `rally` 降频至极端脱离兜底：`teleportThresholdM=4500.0`、`teleportCooldownSec=30.0`、`teleportBackOffsetM=600.0`，生成在玩家后侧上方安全区（后 `600m+`、侧 `±150m+`、高 `+80m+`），避免 12s 高频瞬移贴脸。
3. **配置兼容与 manifest 同步**：
   - [script_mod.json](file:///d:/WarThunderOffline/wop-script-mod-loader/projects/air-wingman-ac8-mod/package/air_wingman_ac8/script_mod.json) 升级至 `0.2.8-mvp` 并追加 `impulseDeadband` / `leaderSafetyM` / `wingmanSepM` / `prevDiagSpd` / `lastImpDv` / `bindSentCount` 6 个 ECS 默认字段；[mod_air_wingman_orders.nut](file:///d:/WarThunderOffline/wop-script-mod-loader/projects/air-wingman-ac8-mod/package/air_wingman_ac8/files/gui/mod_air_wingman_orders.nut) 向后兼容合并旧热配置 `cheatSpeedAssist` 键名。

### 三、`0.2.8-mvp` 验收与只读校验结果

- 版本号：`0.2.8-mvp`（`clientVersion: ">=2.61.0.0 <3.0.0"`，单层 ZIP 含 7 个文件；已清理 `dist/` 下旧版 `0.2.7-mvp` ZIP）
- `tests/test_air_wingman_mod.py`：`Ran 10 tests in 13.064s - OK`（新增 `attack_target -> hold_fire` 顺序检查、15 棵 `findUnit + followTarget` 行为树验证、全队形 `>=120m` 错层检查、长机 80m 安全球、预测接近刹车、`addImpulseImmediately` 限幅/死区、4500m/30s 低频安全区瞬移及零内存偏移正则审计）
- `wop-script-mod-loader/tests`：`Ran 16 tests in 6.870s - OK`
- 分发包：`dist/air_wingman_ac8_v0.2.8-mvp.zip`
- ZIP SHA256：`072d0dc1489c21264574c42829cad961828d80c7f91a0d8cf45544434c502ce0`
- `scriptmod.py check-compat`（目录与 ZIP 双通）：`compatible: true`、`versionCompatible: true`、`actualClientVersion: "2.61.0.11"`、3 个 `addFiles` / 16 个 `textPatches`（全部 `matchedAnchorIndex: 0`）/ 1 个 `blkAppendBlocks`（17 棵行为树零冲突）全部 `ok: true`
- 只读 `scriptmod.py status`：真实 `D:\WarThunderOffline\WarThunderOffline` 未作任何修改（当前仍挂载上轮实机测试时的 `0.2.7-mvp`，待用户通过 GUI 同步更新至 `0.2.8-mvp` 后飞下一轮并校验 `.clog` 中的 `spdPrev/spd/spdDelta/impDv/turnDegS/bindSent`）。


## 2026-11-28 · Codex 修改 · 0.2.9-mvp 编队控制回归修复

开工目标：排查 0.2.8 掉队、持续滚转与失速反馈，保留指令链路，稳定航点飞行后重打分发包。

- 反馈与实机依据：用户在最新版观察到 AI 僚机掉队、概率性持续滚转，另有一场出现全队失速。01:28 与 01:36 的 `.clog` 证明编队指令送达，脚本和编队树确实进入。01:28 日志中 `ally_10_0` 多次低于 100 m/s（最低约 96.55 m/s），与长机的距离在最末抽样仍逾 2 km。两场均有反复瞬移。旧 `turnDegS` 来自相邻速度向量夹角，不能作为机身滚转角或失速的直接证据。
- 源码核对：0.2.8 的编队分支同时周期绑定 `unitAttackTarget`、发布 `unitMoveTo` 与世界航点，并主动覆盖物理速度、动力或减速板。现有证据能确认多条控制路径和低速/掉队同时出现，无法从日志单独归因哪一步造成每次滚转。
- Codex · `mod_air_wingman.das`：编队固定走已有 `offlineAirWingmanFlyToPos` 树，导航只更新同一条世界坐标航点，移除编队期间的目标绑定、独立 `unitMoveTo`、FM 速度脉冲、传送和姿态对齐。保持编队停火与安全控制优先级，并保留非编队时原有的任务/战斗目标恢复。
- Codex · `mod_air_wingman_policy_common.das`：低速时的前方航点以僚机自身机头水平投影为主，地形净空有更高优先级。恢复期间释放减速板并给足油门，速度达到进入阈值的 110% 后归还油门控制并继续跟飞。恢复阈值使用僚机类型和自身速度上限计算，普通目标速度也不能被长机速度抬到自身上限以上。日志新增 `recovery`、`recoveryThreshold`、机身上轴分量 `upY`，保留槽位距离供下轮复核。
- Codex · `mod_air_wingman_orders.nut` / `defaults.json`：即便用户升级时保留 0.2.8 的 true 开关，也禁止选中实验目标跟随、速度脉冲或瞬移姿态路径。队形、僚机数、追赶余量继续可调。旧行为树和字段在包内随原档案结构留存，避免因这次修复触发新的 aces 叠加改动，当前编队只选择航点树。
- 验证：空战 11/11，管理器 16/16，海战 14/14 均从新整合包解压后通过。两个内包通过 2.61.0.11 的只读体检。真实基线的临时副本验证了双包同时启用、空海执行脚本逐字节读回和复原基线。正式客户端仍由用户选择是否升级。0.2.9 实机加载、跟飞、滚转和失速均待用户下一场验证。

- 收工结语：空战 0.2.9 单包和整合包已落盘，整合包 SHA256 为 `989999bc74f23060914a27bfa01405bad1912d5c83f90a1b8d6a7918054999a1`。下一轮看同一架僚机的槽位距离和 `recovery` 前后速度，再结合实机画面判断是否还有滚转或失速。


## 2026-11-28 · Codex 0.3.0-mvp 编队飞控

开工目标是按规格书收敛行为树、隔离原版 phase 9 循环并接入纵向控制。验收包括全量测试、打包和 2.61.0.11 档案副本重复装卸，六科试飞由玩家完成后核对日志。

- 五种槽位表与规格书 3.3 对齐，右梯队三架的 Z 均为负。原生行为树负责跟飞姿态。15 棵兼容树保留同一结构，旧航点树仅保留定义。
- GUI 保留资源、返航和边界判断，接管期间跳过原版任务写入。服务端增加四处 phase 9 门卫，覆盖原版编队意图、反制、重生后仍可能运行的地形与支援循环。接管前等待原版已强制的反制输入释放。
- 独立 20 Hz 纵向控制用水平槽位、限幅角速度补偿和长机反馈驱动油门与减速板，按每秒一条记录上一条命令及实测反馈。Tier 2 的近地触发取离地 80 m 内、下降快于 30 m/s，只有实测 IAS 低于 125 m/s 才能用正向冲量。
- 加载器升级会保留旧热配置。脚本识别 0.2.9 原样旧预设，在内存换用新默认；单槽位的自定义数值仍用自定义值。未写真实游戏目录。
- 空战 14/14、加载器 16/16、海战 15/15。直接用官方 daScript 0.6.5 执行 5 个纯控制用例，包括简化模型中的 1.5 km 追赶收敛。Quirrel WASM 使用替代引擎接口验证了原版补丁后的脚本、旧配置迁移和接管条件。适配器也通过替代接口的独立语法检查，真实游戏绑定仍待验。
- 初次自检发现支援 ES 的补丁锚点在档案中重复，已加上同函数的前置参数限定。独立编译器发现 daScript 多行表达式须用括号，已修并复验。
- 构建后的目录和 7 文件 ZIP 均通过 2.61.0.11 只读兼容检查，3 个新增文件、22 个文本补丁和 1 个 BLK 追加通过，所有首选锚点唯一命中。最终 ZIP 在基线副本两次安装启用、两次停用卸载，重复启用哈希一致，三个脚本读回与包内字节一致，三档案复原哈希与基线逐一一致。
- 档案顺序为 game、gui、base-aces。复原 SHA256 分别是 1efc0f2d39964ded0dc31305ee17420dddbb6ee35978137aa56a32a941cde38e、9167c9b2fd23d951c41051b8e259cbd1e94427341e2c59719ee4b23eafafb697、991386fac0456acffce038b0e6132d80c6f64adf5f4ee0fb432ef4592fb870c9。正式目录的最终 aces 档案读取受 ACL 限制，这轮用基线副本验证叠加，未跑正式 v1.6 最终 aces 重建和客户端加载。

收工结语：0.3.0-mvp 候选 ZIP 已落盘，SHA256 为 35818e06ff573e4e6182cf121b07695c4905534511156dcdb023f60ce7cb316d。下一轮用玩家六科试飞对应的 .clog 核对加载、跟飞、油门是否被原生覆盖及右梯队投影。selLeaderSource=sent 明示 selLeaderMatch 只核对发往玩家的绑定，尚无原生已绑定对象的独立读回证据。


## 2026-11-28 · Codex 0.3.1-mvp

开工目标是修正 5G 盘旋误触发 Tier 1 和同向严重超前时无法减速。验收看两项 daScript 回归、空战/加载器/海战全量测试及 2.61.0.11 兼容检查。行为树与 22 个补丁锚点用于逐项比对。

- 对照 WT_FormationLab 仿真报告与 0.3.0 的控制代码后，两项新增 daScript 用例先在旧代码上复现断言失败，再在修复后通过。
- 新增可热配的 speedMatching.stall1gIasMps，默认 105.0 m/s。过载项封顶 260 m/s，再与 165 m/s 机动下限取较大值。默认 5G 保护线约 234.8 m/s。5G、247.7 m/s 表速的用例保持 Tier 0 和 0.70 油门，232 m/s 仍触发 Tier 1。
- 保留 REJOIN 滞回。同向超前且航向差小于 35° 时允许按原安全门槛开板。REJOIN 超前且目标速度低于当前速度时，基础油门跟随长机，命令最小可到 0.08。超前 350 m 的用例实测开板并收到 0.08，同时验证 35°、高迎角及低表速会关板。
- 行为树文件与 0.3.0 逐字节一致。22 个锚点和补丁布局均逐项核对，清单仅升版本及在原 units 模板补丁内容中新增一个配置字段。
- 空战 16/16、加载器 16/16、海战 15/15，空战包含 7 项编译后执行的 daScript 数值测试与 2.61.0.11 副本重复装卸。目录及最终 ZIP 均通过真实 2.61.0.11 基线只读兼容检查，22 个首选锚点全部命中。7 个 ZIP 成员与源码逐字节一致。

收工结语：0.3.1-mvp 候选 ZIP 已生成，SHA-256 为 c14bd5c19229d08d6f6c1daa6d95e06b8f89b1bb5538087e8c80dc650ac3316e。真实客户端未安装本版，六科与引擎加载仍待试飞。下一轮用对应 .clog 核查 5G 的 stallTier、cmdPwr / actPwr，以及超前后的 eFwd 与 cmdBrk / actBrk。


## 2026-11-28 · Codex 0.3.2-mvp

开工目标是修复 2.61.0.11 飞行模型读取编译失败及表格输入被清空导致的编队启动失败，并为每个未接管的僚机记录原因。游戏目录只读，验收包括真实 Quirrel 回归、三套全量测试、基线兼容检查和 ZIP。

- 只读复核 2026_11_28_13_41_23__87932.clog。L5508 起有 7 条 31211，宏拒绝 FlightModelWrap 的飞行模型指针。L20445 与 L126195 都记录了 FORM_UP 后已同步 3 架、实际接管 0 架，跳过原因为空。
- 飞行模型沿用原版 PlaneActor 查询取得 phys，优先取 cache.indSpeed，查不到有效表速才用 fmw.ias。可选嵌套字段先处理指针再做反射检查。getPower(0) 与加力查询对照 2.61.0.11 原版脚本签名，先确认发动机指针和数量。
- 编队 GUI 两个入口接受 table 和 array。编队意图汇合到一处写入阶段 9，并给 no_player、follow_off、cm_held、cm_roll 添加明确日志。攻击、拦截和返航等待继续走各自的路径。
- 真实 Quirrel 虚拟机先用 0.3.1 源码复现表格输入导致已同步、接管为 0、跳过原因为空，然后验证新版两种输入和四种跳过原因。独立 daScript 用指针形状的替身复现旧版 31211。新版通过结构体、嵌套指针和 getPower(0) 回退三种替身，核对了表速优先级和加力调用。这些检查没有执行真实客户端的原生模块绑定。
- 空战 17/17、加载器 16/16、海战 15/15，包含真实 2.61.0.11 档案副本重复装卸。构建、源码目录及最终 ZIP 的基线兼容检查通过，22 个首选锚点全部命中，7 个 ZIP 成员与源码相同。清单仅升版本，行为树和纵向控制公式保持逐字节一致。

收工结语：0.3.2-mvp ZIP 已生成，SHA-256 为 3bb2fbc3287966847a1db74a88535825312c63ce24c90a100bf9b8f29f367608。游戏目录仅做只读核对。下一轮先用 0.3.2 的真实日志确认 mod_air_wingman.das 编译通过，再从 FORM_UP 日志确认阶段 9 接管与后续编队遥测。


## 2026-11-28 · Codex 0.3.3-mvp

开工目标是同机型或同机族编队、超前拦截时保持前向引导、Tier 2 冲量观测和起飞后分批入队。游戏目录仅供读取。验收为三套全量测试、2.61.0.11 基线兼容检查及 ZIP，真实飞行待用户测试。

- 只读复核 0.3.2 日志 2026_11_28_14_50_15__84320.clog。首次三架接管成功，ally_4_0 的守位距离有低于 8 m 的采样。ally_0_0 在 85.47–93.46 秒超前 513–735 m，机身上轴 Y 有 +0.93 与 -0.99 交替。ally_2_0 的最低表速为 74.37 m/s。
- 619.17 秒，ally_0_0 在 STAY，表速 297.92 m/s，速度比长机快约 139.5 m/s，eFwd=-161.15 m，7.96G、迎角 19.0°。旧控制记录 Tier 1、油门 1.10、减速板 0。用这组数据回归后，恢复为 Tier 0、油门 0.08，并保留原有减速板指令。高能量判定为表速至少 230 m/s，或超前超过 80 m 且真实速度比长机快至少 60 m/s。高能量尖峰不能额外开板，Tier 2 与真实低表速保护仍生效。
- 超前超过 80 m 且航向差小于 40° 时，引导点跟在僚机当前机头前方，用距离与航向门槛触发重绑。回到 -35 m 以内开始分步归还标准槽位。油门仍按原槽位计算，Tier 2 使用同高度的前向引导。重绑最短间隔 0.5 秒，实际姿态与保持前向的效果待复飞。
- 旧日志 1,924 条采样中，153 条表速低于 125 m/s，全部为 Tier 2 且冲量值为零。旧代码先打印上一控制步的值，单凭打印顺序无法归因。旧冲量调用受 PlaneActor 字段反射保护，是否在被测客户端折叠尚无旧日志证据。已采用与表速采样一致的已绑定物理对象入口，确认客户端二进制含原生冲量接口名。每秒汇总 impReq、impHit 和当期送出的最大 impDv，分别用于验证请求、查询命中和调用，实际速度响应仍需复飞。
- Air RB 战前使用玩家出生变换给同队候选排序，优先近处后方。选定的 actor 和槽位沿用到局内，profile 刷新时重应用机型替换。默认 same_unit。same_family 识别注册的主从关系和可辨识的型号派生，没可用同族时回退玩家本机型。off 只关闭换机。换机清理旧武器、挂载和副油箱元数据，原版流程按新机型取挂载。现代空战原版布局提供纵深排列。原生出生坐标与起飞顺序未改，默认在玩家实际离地后第 3、4、5 秒依槽位放行。机型与出生位排序配置从下一局使用。
- 空战 19/19、加载器 16/16、海战 15/15。Quirrel 实跑三种机型配置、后方排序、profile 刷新、离地门槛与第二顺位延迟。daScript 实跑超前防倒追、Tier 2 引导、渐进回槽和 619.17 秒门控，适配器用独立编译器及替代绑定过语法检查。构建与目录、ZIP 的 2.61.0.11 基线兼容检查通过，24 个首选锚点全部命中，原 22 个锚点保持一致。最终空战 ZIP 与海战同时装入基线副本，在 missionbuilder 和 profile 读回两个模组的入口，三个档案复原 SHA-256 与原版一致。

收工结语：0.3.3-mvp 已打出 ZIP，SHA-256 为 454f5cf43f42ecea26720751be92d707dedea48d3214553bc92652d1797045c8。正式客户端只读。复飞先查 opening roster、leader_ground / join_delay、阶段 9 接管，以及导向状态、滚转、Tier 1、冲量计数和实际飞行状态。


## 2026-11-28 · Codex 0.3.4-mvp 进局故障修复

开工目标是复核 0.3.3 实机进局失败，并用最小改动修复阻断开局与飞控加载的两条异常。游戏目录只读。验收包括日志复现、三套测试、2.61.0.11 档案兼容和候选 ZIP。

- 16:01 和 16:05 的实机日志都有两条独立故障。最新 `2026_11_28_16_05_45__86308.clog` 第 12204–12210 行显示空战准备在 `missionbuilder.configure()` 调用 `prepareSquadRoster()` 时中断。日志里的玩家位置是原生 Point3 实例，AI 计划里的坐标是数组。原版 `worldbuilder.nut` 对矩阵行使用 `.x`、`.y`、`.z`。修复以同样方式读取玩家位置和机头方向，AI 坐标仍按数组读取。Quirrel 回归在旧代码中复现完全相同的索引错误，在新版验证朝 Z 轴时仍选中后方三架，并继续验证同机型、同机族、关闭换机和离地顺位。
- 同一日志第 5223–5234 行给出原生冲量函数的候选签名，第二个向量参数要求常量引用。旧版传入临时 `float3()` 导致 30341，整个飞控脚本未加载。改为先声明零向量变量再传入。独立 daScript 以实机日志的引用参数签名复现旧版 30341，新版原调用段可编译执行，测试验证送入的方向与零作用点。客户端实际加载与冲量效果仍待验证。
- 空战 20/20、加载器 16/16、海战 15/15，共 51 项通过。2.61.0.11 基线副本装卸及复原通过。源码与 ZIP 的只读兼容检查均命中 24 个首选锚点，包内 7 项与源码逐字节一致。与 0.3.3 对比，仅两份脚本、版本号与 README 有差异。

收工结语：0.3.4-mvp ZIP 的 SHA-256 为 `d7c1c5c807bc48c776202f616cd962c482c9dfc8ef2c41b7d7e58edb3d581e51`。游戏目录仅只读，本版尚未装入正式客户端。下次先重进原先失败的空战，看任务能否创建、飞控脚本是否加载，再核对开局名单、阶段 9 接管和低速冲量数据。

## 2026-11-28 · Codex 0.4.0-mvp 柔顺伴飞与强重编

开工目标是按定稿规格书增量实现三态伴飞、热调参、安全汇聚与诊断，继承 0.3.4 的开局同机型分配、离地入队、原生绑定和相容性修复。游戏目录只读，禁止内存偏移。验收包括规格书算法回归、空战/加载器/海战全量测试、2.61.0.11 兼容与副本装卸复原、候选 ZIP。

- 只读复核 0.3.4 的 `2026_11_28_16_17_48__88028.clog`。第 5353 行记录飞控脚本已加载，第 12400、70245 行记录 J-16 的 `same_unit` 开局名单，三次同步记录显示 `appliedPhase9=3`。新包中的坐标读取和战前名单函数与 0.3.4 逐字节相同。右梯队三组负 Z、原有 17 棵行为树和 24 处补丁锚点都保留。冲量仍直接查询 `PlaneActor.phys` 后调用，线速度与角速度增量均用局部向量变量传递。
- 强重编与伴飞锁定交给新增的四轴回中静默树。自然入槽一次绑定原生跟随，进入静默阶段后不再挪动原生跟随点。远距或大角度禁止超前慢车与开板，近距离同向超前仍可直线收油退回。强重编用尾后漏斗和每帧的线速度、角速度修正，横向加速度上限 4.5G，期望坡度上限 72°。
- 稳定 1 秒后淡入柔顺锁定，三维长机坐标架随航迹更新，队形切换每秒最多滑移 40 米，0.8 秒淡入和 1.5 米错相微扰可调。迎角/过载/表速/姿态误差/近距条件负责锁定熔断，默认 3 秒冷却。地形探测发现前方危险时交还原版控制，短时挡住自动入队。诊断保留旧字段并新增 `mode`、`lockBlend`、`attErr`、`dvMag`、`dOmMag`、`abort`、`rallyTp`。 `bindSent` 按一次自然入槽计数，离开再进入是新的轮次。
- 安全汇聚默认启用，标准落点在长机后方 650 米，实测地表或障碍以上至少 300 米。位置需要距离长机及活跃友机至少 500 米，并检查本帧其他僚机预留点。无有效地形或友机占用时推迟。纵队等槽位横向偏置靠近中线时使用 105、−105、210 米三条返回线。只有确认落点后才顺序调用正式姿态与速度接口。运行时只在整套旧汇聚预设仍为旧默认时迁移它，保留自定义汇聚设置。
- 验证为 25 项空战、16 项加载器、15 项海战，合计 56 项全过。执行真实 Quirrel 虚拟机验证热配置及安全退出，独立 daScript 执行正交基、对头 160°、入锁计时、5G 姿态目标、五类熔断、强重编与汇聚安全线。独立编译器还以替代引擎接口检查了完整运行脚本，两只向量参数用常量引用签名实跑。这个检查不替代 2.61.0.11 客户端加载或飞行。
- 源码和最终 ZIP 的 2.61.0.11 只读兼容检查均命中 24 个首选锚点，行为列表共追加 18 个节点。空战副本重复启停及装卸保持归档哈希一致。最终 ZIP 与海战模块同时启用写入隔离的 2.61.0.11 副本，战前及快照入口读回均含两套模组，恢复后的三档案哈希均与基线一致。正式游戏目录只读取了档案和旧日志。

收工结语：`air_wingman_ac8_v0.4.0-mvp.zip` 已构建，七个成员与源码逐字节一致，SHA-256 为 `110f1bfa03c25bfe5745e88a78f24004e9bd33e5801d80b6be5e1b7c87c434c2`。0.4.0 实机加载、角速度三轴符号、实际过载和平滑度、安全汇聚效果待按规格书第 5 章六科验收。先做科目 0，确认启动编译与低速救援路径，再复核伴飞时实测姿态与角速度。

## 2026-11-28 · **Codex 开发** · 0.4.1-mvp 伴飞启动修复

本轮从 0.4.0 两次实机失败的日志入手，修安全汇聚导致的飞控编译失败和旧版遗留的换机挂载字段缺失。开发统一在脚本管理器的主目录，验收前仅交源码和验证证据，暂缓新 ZIP。

- **Codex 查证**。 `2026_11_28_18_16_54__76116.clog` 解码后第 5221–5231 行和 `2026_11_28_18_14_06__84320.clog` 第 5470–5480 行，均报告 `setTm` 的第一参数为只读飞行模型。该错误使整份 `mod_air_wingman.das` 未加载，长机离地标志没有写入。两局均选出三架 J-16 并收到 `FORM_UP`，随后显示 `leader_ground`、`appliedPhase9=0`，全局没有编队飞控遥测。
- **Codex 修复汇聚绑定**。从现成的可写 `UnitRef&` 访问 `as_fmw(aircraft.unit)`，与原版无人机入口一致。通过原有地形、距离及实体查询后再执行 `setTm` 和速度设置。替代引擎同时声明只读和可写两个绑定，用旧版本再次复现相同的 `30341`，用新版本实际执行变换和速度写入。完整模块也通过这些替代接口的独立编译。
- **Codex 修复挂载记录**。最新一局有 1,458 条带 `SQRL` 前缀的 `weapon` 缺字段异常。0.3.4 同样存在该异常，同时有 732 条编队遥测。问题出在换机删除旧武器字段后，任务创建临时选了新挂载，而战斗观察的 `watchNativeBombing` 仍直接读取名单。现在用原版任务中的 `botWeapon` 为换机选对空预设，写回名单并在快照刷新后沿用。机种匹配且已有预设时保留已选挂载，缺字段时补上。Quirrel 验证了同机型、同机族、关闭匹配以及快照恢复四条路径。
- **本轮验收证据**。空战 26/26、管理器 16/16、海战 15/15，共 57 项。源码目录通过 2.61.0.11 兼容检查，24 处全部命中首选锚点。空海源码目录同时启用的隔离副本读回两个战前及快照入口并复原三份档案。比对 0.4.0 归档确认飞控数学、行为树和默认配置逐字节一致。管理器只读盘点识别空战本地 0.4.1 源码和当前客户端 0.4.0。
- **接续**。在获准的测试客户端从管理器选择 0.4.1 本地源码目录。先查新 `.clog` 是否出现飞控已加载、`FORM_UP` 后 `appliedPhase9>0` 且 `watchNativeBombing` 无缺字段异常，再确认 `REJOIN → APPROACH → SOFT_LOCK` 与六科表现。 [管理器总记录](../../开发记录-脚本模组叠加器.md) · [海战复核](../naval-ai-overhaul-mod/开发记录-海战AI优化.md)

收工结语：0.4.1-mvp 源码已修复并通过自动验收。当前两项原故障的消失和伴飞效果仍待真实客户端验证。正式游戏目录只读，旧的 0.4.0 ZIP 保留作历史证据，本轮没有生成新分发 ZIP。

## 2026-11-28 · **Codex 开发** · 0.4.2-mvp 防倒扣

开工目标是依据 0.4.1 实机日志定位编队倒扣，修正横滚与阶段交接，先验正飞再验机动跟进。游戏目录只读，候选源码留在主项目，实机验收前暂缓新分发 ZIP。

- **Codex 实机取证**。只读解析 `2026_11_28_18_44_11__80556.clog`，第 5388 行确认飞控已加载，第 20508 行已有三架 J-16 接管。本局未见前版的 `30341` 或 `weapon` 缺字段报错。319 条飞控采样里有 229 条 `upY < 0`，其中强重编 198/224、自然入槽 10/67、柔顺锁定 21/28。最明显的是 `ally_6_0`，96.44 秒已在锁定，`upY=+0.997`；98.44 秒变为 −0.399，101.46 秒到 −0.9997。机头误差在这段仍仅约 3°，旧熔断持续为 `none`。
- **Codex 横滚修复**。从物理反馈看，首要嫌疑是横滚轴对几何旋转的符号相反。按此证据反转原生 X 轴的内置转换，同时用于僚机姿态命令与长机角速度前馈。Y、Z 的默认符号维持原样，`omegaAxisSign` 保留作乘在内置转换上的热调参数。用反向原生 X 模型执行旧版，+20° 初始倾角跑到约 177°（`upY=-0.999`），新版压回接近 0°。复现和对照是数学验证，实机同号响应仍待确认。
- **Codex 阶段保护与诊断**。姿态误差现同时看机头、机背和翼轴，180° 纯滚转可被报出。锁定中机背朝下立即记录 `abort=roll` 并回强重编。强重编先恢复机背朝向，`upY <= 0.25` 时停止横向追赶，正飞恢复后逐步恢复转向。 `upY > 0.35` 才允许强重编交给自然入槽，入槽后低于 0.25 交回。伴飞目标保持正飞，日志追加 `rollErr`、`goalUpY`、`leadUpY`、`rollOmega`、`rollDvCmd`。
- **验证**。空战 28/28、加载器 16/16、海战 15/15，合计 59 项。包含正负扰动与接近 180° 的回正、实机倒扣样本的熔断、入槽门槛和倒扣时停止横向追赶。完整适配器通过替代原生接口编译，2.61.0.11 源码兼容检查 24 个空战、15 个海战首选锚点命中。两个源码目录在隔离副本同时启用、重复启用和三档案复原均通过。 [管理器复核](../../开发记录-脚本模组叠加器.md)

收工结语：0.4.2-mvp 源码已完成，正式客户端仍是 0.4.1，未生成分发 ZIP。下一轮先看平飞及切入中 `upY` 和 `rollErr` 的走向，确认机背朝上后再验证 5G 机动跟进。

## 2026-11-28 · **Codex 开发** · 0.4.3-mvp 低空脱险与指令复核

本轮用玩家报告的 0.4.2 实机试飞核对盘旋、爬升、摔机、重编和其他指令。验收范围为低空保护及较远跟进两处改动和指令回执，现有游戏目录只读，暂缓 ZIP。

- **0.4.2 实机表现**。 `2026_11_28_19_28_09__78984.clog` 有 355 条编队采样，354 条 `upY>0`，唯一负值出现在强重编，180 条锁定都在正飞。两架曾到距槽位 3.8 米和 5.6 米。玩家观察平飞、入槽、盘旋及爬升基本跟进，一次试飞仍不足以证明极限机动。两架幸存僚机在锁定时先换右梯队再换纵队。右梯队切换后，`ally_6_0` 的横向投影从约 +106 米滑到 −85 米。前一次指尖换楔形时，一号槽只前后改 10 米，二号槽坐标相同，外观看起来变化小。
- **入水和落队**。 `ally_7_0` 在 118.09 秒触发地形交还，118.25 秒原版报告离地 103 米，119.10 秒 GUI 已允许重新入队，119.29 秒原版报告只剩 30 米，119.87 秒确认为 `REASON_DROWN`。它的正飞采样一直为正。 `ally_6_0` 后半局曾两次汇聚，也曾锁定。最后一次护航重编里，距槽位从约 6.21 公里增到 6.75 公里，之后在接到集火指令约 0.82 秒后被敌机击落，属另一事件。旧控制在允许的 72° 正飞坡度只给约 20% 横向引导，强化了大角度追赶不利。该次汇聚未发生的具体阻断没有旧日志可判定。
- **Codex 飞控改动**。提前按下降速度和前方 2.5 秒轨迹检查地形与水面，恢复阶段持续确认至少 150 米余量，并在危险解除后留足 2.5 秒再允许入队。安全汇聚以水面或地形较高者为基准。正常最大坡度仍有完整横向控制权，低于 `upY=0.25` 继续先回正。自然入槽阶段仅在真实槽位发生变化时重绑一次，锁定中照旧滑移，避让微调不触发绑点。
- **其他指令实机分界**。散开在 277.44 秒退出编队控制。两次护航均继续伴飞，没选到拦截目标。集火在 341.20 秒写入两架任务，原版随后可见 `phase=2 target=enemy_9`，无空战武器实际开火或命中的验证。两轮停火和导弹开关都有指令日志，旧版没有动作级记录，本局也没有返航指令。新版追加逐架任务和武器策略写入日志，护航区分跟飞与拦截。新日志能验证写入，实机开火效果仍需有战斗条件的复验。
- **验收**。空战 30、加载器 16、海战 15，合计 61 项通过。覆盖水面前视、脱险余量、仅测到水面的汇聚、72° 引导、队形单次重绑及 Quirrel 指令回执。完整适配器通过带引用参数的替代原生接口编译。2.61.0.11 只读兼容命中 24 个空战、15 个海战首选锚点，两套源码同时启用、重复启用及三档案复原通过。 [管理器记录](../../开发记录-脚本模组叠加器.md)

收工结语：0.4.3-mvp 源码已修，实机下一场优先复飞同类低空下降并单独测每条交战指令，再用新回执对照游戏动作。正式游戏目录只读，未生成新分发 ZIP。

## 2026-11-28 · **Codex 开发** · 0.4.4-mvp 机动跟进与交战移交

本轮用最新实机日志核对慢入队、冲过头、机动跟进和交战行为。验收范围为飞控和指令回归、2.61.0.11 兼容及隔离副本验证。源代码继续在管理器主目录维护，正式游戏只读，实机验收前暂缓 ZIP。

- **0.4.3 实机证据**。`2026_11_28_20_33_00__93516.clog` 中 94.51 秒三架 J-16 均获编队接管。`ally_6_0` 与 `ally_5_0` 约在 119、122 秒首次入锁，第三架 `ally_4_0` 到 268 秒才入锁。96.01 秒，`ally_6_0` 虽与长机基本同向、纵向超前 157 米，却还横偏 474 米，被误套用直线减速策略。561.73 秒，`ally_4_0` 真空速 544 m/s，重编目标速度 390 m/s，旧代码仍下达 100% 油门。持续大转弯与俯冲发生过脱编、重编和低空交还。
- **集火与散开实机证据**。六次集火均写入指定目标，三架退出编队接管。第一次集火后原版在 474.08 秒明确记录需要回到最低约 6000 米的巡航高度，多架多次采样的武器余量维持原数；`ally_6_0` 后段的导弹余量由 4 变 0，本日志无法确认发射给谁或是否命中。该局未找到散开指令回执，上一轮 0.4.2 已观察到散开后原版接管与击落敌机。
- **Codex 飞控改动**。只有实际贴近槽位航线且基本同向的超前，才走直线回落分支；重编参考即将到达的槽位，并在超过引导目标速度时收油。软锁开始按长机实际加速度提前跟进，追加垂直误差、长机和僚机垂直速度、长机垂直加速度和过载日志。安全汇聚遇到占位增加两个备选侧向落点，仍要求测到安全高度、与友机留足距离，并保持冷却。原有 4.5G 重编限制、失速保护、近地交还和编队接管防抢控继续生效。
- **Codex 交战改动**。集火和有目标的掩护清除巡航要求；散开释放编队接管，交给原版搜索与追击，并解除这批玩家僚机的巡航限高。仍遵守停火、导弹限制、地形脱险和原版战斗条件。逐架武器策略回执增加 `keepCruise`，供下一场对照实际飞行与弹药变化。散开继续沿用原版选敌，没有为三架强行指定三个不同目标。
- **自动验证**。空战 32、加载器 16、海战 15 项全过。覆盖 544 m/s 过速收油、大横偏仍继续转向、爬升下压前馈、集火/掩护/散开解除巡航，以及完整飞控脚本在模拟原生绑定下的编译。2.61.0.11 只读兼容命中空战 26、海战 15 个首选锚点，其中空战 24 处旧锚点保留，另加两处原版巡航门控。两套源码在隔离副本同时启用，读回修改，重复启用一致，三份档案按哈希复原。 [管理器记录](../../开发记录-脚本模组叠加器.md)

收工结语：0.4.4-mvp 源码已完成本轮修复。下一次实机验收看第三架首次入锁用时、高过载盘旋和连续拉升下压是否频繁掉队，并把集火和散开分开测试，用任务回执、原版追击状态及弹药变化复核。实机加载和交战效果待验。正式游戏目录只读，未生成 0.4.4 分发 ZIP。

## 2026-11-28 · **Codex 开发** · 0.4.5-mvp 止沉与强制归队

- **确认的问题**。0.4.4 黑盒 `2026_11_28_21_40_42__86708.clog` 显示三架 J-16 在 357.96 秒均获编队接管。二号槽 `ally_6_0` 从未入槽，在重编阶段持续俯冲。369.93 秒僚机下降 272 m/s，长机下降约 11 m/s。370.22 秒以 275 m/s 的下沉速度触发地形交还，373.41 秒撞地。交还前距槽位约 3.2 公里，重编约 13 秒，均未达到自动汇聚门槛。重编控制将按坡度折减的系数同时乘在水平转向和向上修正上；高坡度时抬升权也会下降。本局未记录交还时实际净空与原版是否开始拉起，不能确定最后三秒的操纵细节。
- **待验范围**。另两架首次入锁约在 436.60、443.92 秒。一架在长机约 7.1G 时短暂保持锁定，另一段约 6.3G 时掉出。最后一次集合发生在两架返航期间，回执为 `rtb`。本局没有集火回执。持续高过载、拉升下压及 0.4.4 的追击效果仍待分项验证。
- **开工与验收目标**。增加快速下沉时的独立止沉优先级，以及玩家手动请求的一次性安全归队，复用原版接口和现有安全汇聚约束。正式游戏目录只读，无内存偏移，无逐帧重写位置，无分发 ZIP。验收包含止沉回归、指令一次性与取消、净空/占位及超时回执、2.61.0.11 兼容和档案副本复原。
- **Codex 飞控修复**。重编时将往上拉和横向转向拆开。正飞大坡度可继续向上修正，倒飞未持续下沉时仍先回正。僚机下降超过 45 m/s，且比长机下降至少快约 35 m/s 时，优先把机翼摆平、制止下沉并取消追赶增速。失速、实际地形危险及原版避险仍优先。编队日志增加 `stopSink`，地形交还时追加测得净空 `agl` 和按当前垂直速度估算的 `verticalImpactSec`。无有效测量时记 -1。
- **Codex 强制归队**。聊天输入 `/forcerejoin`，以当时选中的僚机实体为范围，等待安全窗口最多 12 秒。兼容同一长机方向的浅爬升和浅下降。长机最低表速 150 m/s、速度向量长度至少 165 m/s、机背朝上且垂直速度绝对值不超过 35 m/s 时，按现有汇聚逻辑在长机后方约 650 米找错开的安全位置。落点和接下来两秒的三处轨迹需有至少 300 米净空，落点与长机、友机及其保留位置仍按 500 米规则检查。每架每次指令最多执行一次，使用长机速度向量和对齐后的正飞姿态，随后恢复有上限的编队控制。与自动汇聚共用冷却。返航、原版避险等仍按现有优先级。单独的集合、集火、掩护、散开或返航会取消挂起的强制归队。黑盒记录逐架等待、成功时的落点/速度/姿态和待处理请求关闭。原版无线电轮盘每页八项，语音处理器关闭了翻页，这版从聊天进入。
- **自动验证**。用近似 369.93 秒的坡度与下降速度验证回正止沉，也复验了倒飞且未深度下沉时先回正。脚本运行测试覆盖聊天触发、保持同一个序号、取消、返航跳过、超时和配置禁用。模拟原生飞控测试确认位置、速度、姿态写入及拒绝前方净空不足的落点。整段 daScript 通过模拟原生签名编译。空战 33、加载器 16、海战 15 项全过。2.61.0.11 只读兼容命中空战 26、海战 15 个首选锚点，两套源码在隔离副本同时启用、读回、重复启用与三份档案复原通过。 [管理器记录](../../开发记录-脚本模组叠加器.md)

收工结语：0.4.5-mvp 源码已实现止沉优先和手动强制归队。下一轮先验平飞时每架只执行一次，以及急降时能等待或明确失效，再复现掉队后的回正止沉和连续高过载盘旋、拉升下压。集火需单独下令，确认原版追击状态及弹药变化。当前无 0.4.5 实机编译、飞行或交战验收结果，正式游戏目录只读，未生成分发 ZIP。

## 2026-11-29 · **Codex 开发** · 0.4.6-mvp 无线电归队入口

按玩家确认，将 AC8 无线电首项改为「集合与归队」，下设「普通集合」与「强制归队」。首层仍为八项。无线电和聊天复用现有指令处理。验收要在 2.61.0.11 副本读回无线电补丁，并验证打开子菜单本身不下令、两个选项各自下令一次。正式游戏目录只读，暂缓分发 ZIP。

- **入口**。无线电 → AC8 编队指令 → 集合与归队。普通集合继续处理 `FORM_UP`。强制归队和 `/forcerejoin` 都交给原有 `FORCE_REJOIN`，沿用 12 秒等待、净空检查和逐架回执。
- **验证**。从 2.61.0.11 隔离副本读回无线电补丁，用 Quirrel 执行实际的菜单选择回调。进入子菜单无指令，选普通集合和强制归队各发一次对应指令，仅强制归队产生归队请求。检查了首层其余七项及聊天指令。空战 33、加载器 16、海战 15 项通过。基线兼容命中空战 26、海战 15 处首选锚点，双模组同时启用、重复启用和三份档案复原通过。 [管理器记录](../../开发记录-脚本模组叠加器.md)

收工结语：0.4.6-mvp 源码已可供验收。进游戏先确认两级菜单能打开，再分别选择普通集合和强制归队，核对黑盒回执与归队动作。正式游戏目录只读，未生成分发 ZIP。

## 2026-11-29 · **Codex 开发** · 0.4.7-mvp 集火与归队诊断

按玩家确认，先核查外测 `30151` 的版本与安装证据，暂不改对应飞控赋值。其余工作补集火选中目标、命令距离、僚机原生取得目标与弹药变化，以及归队触发原因和跟进速度。验收以脚本回归、2.61.0.11 基线兼容与副本复原为准。正式游戏目录只读，暂缓分发 ZIP。

- **外测核查**。`00_10_02__1528` 第 4384 行是 `mod_air_wingman.das` 的结构体赋值 `30151`，该次没有飞控加载成功或编队样本。随后三份日志分别在第 4188、4077、4192 行报告飞控加载成功，均有止沉字段和编队样本。四份都报告游戏版本 2.61.0.11，但均缺少可核对的模组或飞控脚本校验值。当前无法确认四次安装内容一致，也无法归因到安装或源码。保留原赋值。如再次出现，先对比失败与成功安装实际加载的游戏档案和飞控脚本校验值。
- **外测接战证据**。最后一局五次集火被接受，一次因无有效目标被拒绝。原生击落记录确认编队的 `ally_5_0` 击落 `enemy_8`，`ally_6_0` 击落 `enemy_12` 和 `enemy_14`。指定目标死亡后返回护航，其中两架随后触发自动归队。日志缺少实际发射距离与可辨认的雷达锁定来源，本次外测也没有散开指令回执。
- **Codex 诊断改动**。记录长机取到和丢失目标，集火回执记录选中目标和命令距离。僚机在伴飞与接战期间按配置采样，最低每秒一次的间隔；切换指令时立即记一条。日志并列显示任务目标、原生接口实际返回的目标和当时距离，以及机炮和空空导弹余量、相邻样本减少量。传感器来源始终按已知能力写为 `unknown`，弹药变化仅代表采样间余量变化。安全汇聚成功记录手动、距离或计时原因、触发距离和时间，编队持续记录向槽位接近的速度。本轮沿用现有目标来源、开火条件及归队门槛。
- **验证**。空战 34、加载器 16、海战 15 项通过。Quirrel 测到有效与无效目标回执及命令距离，模拟原生绑定的 daScript 回归覆盖实际目标、弹药变化、采样节流、接近速度和整段飞控脚本编译。2.61.0.11 兼容命中空战 26、海战 15 个首选锚点。隔离副本同时启用两套源码，读回新增日志、保持原重编赋值并通过重复启用与三份档案复原。 [加载器记录](../../开发记录-脚本模组叠加器.md)

收工结语：0.4.7-mvp 源码可供实机复验。下一局按只扫描、锁定未下令、锁定后集火、散开攻击四组对照；跟队单独看锁定、接近速度与归队触发原因。雷达航迹备选来源、超视距发射和归队行为调整需看新证据。正式游戏目录只读，未生成分发 ZIP。

## 2026-11-29 · **Codex 开发** · 0.4.8-mvp 本机无线电有回执但无编队

本机确认启用空战 0.4.7-mvp，日志 `2026_11_29_01_34_47__106044.clog` 内普通集合与强制归队均有回执，三架持续因 `leader_ground` 被拦截。第 5547 行报告新目标诊断的 `get_unit_target` 引用不可见，且实参类型不可写，导致整个飞控脚本未加载，也就没有长机离地信号。本轮修复该接口调用，原外测 `30151` 结构体赋值按先前要求保留，正式游戏目录只读，暂缓分发 ZIP。

- **本机证据**。103.44 秒收到普通集合，118.13 秒收到强制归队，另一局也有两种回执。两局的 `appliedPhase9` 始终为 0，整个日志没有飞控编队、接战诊断或传送样本。加载器确认本机装的是 0.4.7-mvp，正式 `game.vromfs.bin` 和 `gui.vromfs.bin` 校验通过。正式客户端的 `aces.vromfs.bin` 受权限限制。
- **Codex 修复**。按 2.61.0.11 自带的空中目标侦察脚本补 `%game.utils.utils_common` 导入，从可写的 ECS 单位引用直接调用 `get_unit_target(unit__ref.unit)`。诊断的其他读数仍用只读引用。把替代引擎接口改成同样接收可写指针，并单独复现旧调用以只读指针传参时的 `30341`。修正版本通过诊断采样测试与整段替代引擎编译。
- **自动验证**。空战 34、加载器 16、海战 15 项通过。2.61.0.11 空战 26、海战 15 个首选锚点全部命中。隔离副本双模组同时启用、补丁读回、重复启用和三档案复原通过。 [加载器记录](../../开发记录-脚本模组叠加器.md)

收工结语：0.4.8-mvp 源码修复本机已确认的 0.4.7 编译回归。下一次实机先看飞控成功加载、起飞后三架进入编队，再分别验证普通集合和强制归队。正式游戏目录只读，本机仍是 0.4.7-mvp，未生成分发 ZIP。

## 2026-11-29 · **Codex 开发** · 0.4.9-mvp 止沉状态赋值编译修复

本机已启用 0.4.8-mvp。黑匣子 `2026_11_29_01_47_59__100740.clog` 第 5277 行复现外测的 `30151`，发生于读取 `step.lastAtt` 并同时整体赋值给 `step`。本机日志未再出现上一版的 `30341`。86.05 秒和 104.57 秒分别有普通集合和强制归队回执，但由于飞控没加载，持续报 `leader_ground`，接管数为零。按确认的源码问题修复止沉状态返回。正式游戏目录只读，暂缓分发 ZIP。

- **安装与源码核对**。从本机 0.4.8 的游戏档案读回飞控脚本，确认上一版的目标接口修复已在档案内，同时存在触发 `30151` 的自引用赋值。此次无编队可归因到实际加载脚本中的这处赋值。
- **Codex 修复**。止沉切换由原有状态函数直接返回新状态，保留最后的姿态误差、原冷却计时和近距避让的优先级。飞控脚本只读取一次返回值。测试覆盖锁定后止沉、本要入队时止沉、近距避让优先及关闭强重编的情况，并禁止恢复旧赋值写法。
- **验证**。空战 34、加载器 16、海战 15 项全过。替代引擎环境的飞控编译通过。2.61.0.11 基线兼容命中空战 26、海战 15 个首选锚点。隔离副本启用两套模组后读回新状态函数和上一版目标接口修复，重复启用及三份档案复原通过。 [加载器记录](../../开发记录-脚本模组叠加器.md)

收工结语：0.4.9-mvp 源码移除了本机已复现的 `30151` 调用方式。下次冷启动先确认飞控成功加载，再在起飞后复验普通集合与强制归队。本机仍安装 0.4.8-mvp，正式游戏目录只读，无分发 ZIP。

## 2026-11-29 · **Codex 开发** · 0.4.10-mvp 入槽横漂

本机 0.4.9-mvp 黑匣子 `2026_11_29_02_03_23__107012.clog` 确认飞控成功加载，三架响应普通集合，首次强制归队三架均执行。平飞中 `ally_7_0` 约在 249 秒进入自然入槽，随后横偏约 6 米涨到 327 米。约 204–207 秒的 10–11G 机动使三架先后退出锁槽。先修已能复现的入槽交接，验收横漂时保持重编并有相反方向的纠偏，收住后可自然入槽。正式游戏目录只读，暂缓分发 ZIP。

- **Codex 修复**。以前只比较机头方向和双方速率，接近槽位的僚机仍可能横着穿过去。新版用僚机与移动槽位的横向速度差判定。自然入槽要求不超过 20 m/s，超过 35 m/s 回到主动重编，稳定锁槽前要求不超过 12 m/s。入槽附近主动重编按横向偏差和相对速度平滑减小横漂，远距和大夹角仍按原引导。新增 `slotVRelLat` 遥测记录三维槽位横向相对速度。
- **回归证据**。从本机档案读回 0.4.9 的策略，与 0.4.10 源码用相同的横漂输入离线对照。旧版提前放行，新版保持重编。新增测试还覆盖横漂被收住后正常入槽、锁槽速度门槛，以及槽位随长机转弯时正确去除槽位自身的横向速度。完整飞控脚本通过替代引擎编译检查。
- **联合验证**。空战 35、加载器 16、海战 15 项通过。2.61.0.11 兼容命中空战 26、海战 15 个首选锚点。隔离副本启用两套模组，读回飞控文件，重复启用一致，三份档案按哈希复原。 [加载器记录](../../开发记录-脚本模组叠加器.md)

收工结语：0.4.10-mvp 源码已完成横漂修复，下一轮实机先看平飞和小转弯能否三架同时守位，再观察大转弯脱离后是否能自行回归。10–11G 跟飞仍未通过验收。本机仍安装 0.4.9，未修改正式游戏目录，未生成分发 ZIP。

## 2026-11-29 · **Codex 开发** · 0.4.11-mvp 轨迹跟随原型

本机 0.4.10-mvp 已加载，两条集合指令可用。最新黑匣子显示平飞可入槽，转弯脱队后的持续接近也曾被计时汇聚打断。本轮试做统一槽位轨迹与接管路径，另验证有进展时的汇聚计时。验收目标是离线对照可见、基线兼容，实机仍需试飞。正式游戏目录只读，暂缓分发 ZIP。

- **实机依据**。本机 `2026_11_29_10_49_26__129288.clog` 第 5275 行确认 0.4.10 的飞控加载，普通集合接管三架。491 条采样内无三架同时守位。八次自动汇聚均记 `rejoin_time`。其中 `ally_6_0` 在约 144–150 秒仍由 2.6 公里接近到约 2.0 公里。约 151 秒的 `ally_5_0` 同向超前约 1.2 公里且比长机快约 77 m/s，旧重编仍持续推高油门。
- **Codex 实现**。远距截入、自然接近与守位用同一个轨迹控制器。槽位基于航迹方向和世界竖直方向，拐弯时槽位速度随同一航迹旋转。编队阶段持续使用已有的静默行为树，使接近时不会把转向交回原生跟随。油门与减速板用同一个目标速度，原有低表速、地形与安全汇聚入口保留。距离超过 1.2 公里时，原型每缩短至少 30 米更新距离记录并重置停滞计时。3.5 公里的距离汇聚独立判断。默认启用 `strongRejoin.trajectoryPrototype`，设为 `false` 可回到 0.4.10 路径进行对照。
- **离线对照**。同向超前约 1.2 公里时，旧策略给高油门，原型能收油开板。持续接近时不触发 25 秒停滞汇聚。简化速度模型中，约 2G 持续转弯在第 10 秒后最大槽偏 2.68 米。90° 航向差的单机重编在 60 秒内自行接近槽位，最大距离约 1.80 公里。这两个闭环用例直接积分速度修正，未模拟原生飞行模型、真实舵效、近地气动或三机干扰。
- **联合验证**。空战 40、加载器 16、海战 15 项通过。完整飞控脚本通过替代引擎编译检查。2.61.0.11 的空战 26、海战 15 个首选锚点全部命中。隔离副本双模组同启、四个飞控及海战脚本读回、重复启用和三份档案按哈希复原通过。 [加载器记录](../../开发记录-脚本模组叠加器.md)

**收工结语**。0.4.11-mvp 源码原型与离线验证已完成。实机先确认 `trajectory=true`、`bindSent=0`，再观察平飞、小转弯和大转弯拉平后的自然归队。高过载全程紧跟、实机姿态与低空避险待验证。正式游戏目录未修改，未生成分发 ZIP。

## 2026-11-29 · **Codex 开发** · 0.4.12-mvp 近槽同步机动趋势

0.4.11 实机黑盒已观察到三架同时守位和大机动后的自然回槽，也见到大过载下僚机转向明显滞后。本轮试做近槽提前跟随长机滚转与俯仰，并核对限幅前后命令与飞行模型实测。保留现行保护阈值，正式游戏目录只读，暂缓分发 ZIP。

- **Codex 实现**。近槽且基本同向时，从已有长机角速度读数提取滚转和俯仰趋势，最多将目标倾侧提前约 11.5°、目标抬压头提前约 4.3°。距离、夹角、表速、姿态与受力情况都会降低提前量，止沉、近距避让和近地保护优先。只改变目标姿态，槽位速度仍由 0.4.11 轨迹控制计算。`strongRejoin.maneuverCueEnabled` 默认开启，设为 `false` 可用同一套轨迹逻辑对照。黑盒追加长僚机倾侧、目标倾侧与俯仰、提前量、申请转向、有效上限和实际发往飞模前的转向修正。
- **锁 G 核对**。默认转向修正上限是 `min(4.5 × 9.80665, 45)`，约 44.13 m/s²。单把 `maxTurnG` 调到 7，离线实测有效上限为 45 m/s²。两项一起调整才会继续提高。72° 是可配置目标倾侧上限，另有 89° 的代码钳制和姿态保护。9.5G 是守位退出阈值，也是转向降权的参考。读取飞模实测 `nG` 时没有对读数限幅。0.4.11 的 962 条实机样本中最高实测约 5.07G，游戏飞模自身的过载边界仍未定。
- **高机动脱队后直飞复核**。黑盒 `2026_11_29_11_26_18__131232.clog` 第 61892–62249 行，`ally_6_0` 在重编且仍受接管，真空速目标被 390 m/s 上限压住，实际保持约 394 m/s。长机在 454–466 秒从约 486 加到 542 m/s，航向差仅约 1–9°，槽距却从 1.9 涨到 3.4 公里，随后触发计时汇聚。第 41344–44537 行，`ally_7_0` 仍差 52–58°，`stopSink=true` 时控制器把转向修正换成抬头止沉，横向距离继续拉大。本次只定位这两条路径，下一次单独验证追赶速度上限与止沉恢复后的转向接续。
- **验证**。空战 42、加载器 16、海战 15 项通过。替代引擎全飞控编译通过。2.61.0.11 基线兼容空战 26、海战 15 个首选锚点。隔离副本双模组同启、脚本读回、重复启用和三档案复原通过。 [加载器记录](../../开发记录-脚本模组叠加器.md)

**收工结语**。0.4.12 候选源码已完成。实机先用同机型在同一队形做 3–5G 左右转和拉升／下压，以 `diagnostics.intervalSec=0.1` 分别记录开启和关闭同步时的起转时间、最大槽距和回槽时间。实机编译、轴向与真实跟飞效果未验。正式游戏目录未修改，未生成分发 ZIP。

### 2026-11-29 · **Codex 调整** · 0.4.12 大转弯归队热配置试验

本机黑盒 `2026_11_29_12_24_12__106392.clog` 确认 0.4.12 已加载。小转弯可三机守位，长机过载绝对值 ≥6G 的 65 条采样中 51 条转向申请超过原有上限。集火两轮记录 7 枚导弹消耗，玩家实测两个指定目标中弹，另有一发命中邻近非指定目标。

- 只更新本机空战热配置。将 `strongRejoin.maxTurnG` 从 4.5 改为 5.5、`softLock.maxAccelMps2` 从 45 改为 55，实际转向修正上限从 44.13 提至 53.94 m/s²。将 `rally.stalledRejoinSec` 从 25 改为 35 秒、`rally.teleportThresholdM` 从 3500 改为 4000 米。诊断改为 0.1 秒。72° 目标倾侧、止沉、地形和失速保护保留。
- 读回 JSON 核对只有这五项变化。可读游戏档案、加载器状态与默认模板的哈希一致，受限的客户端 aces 档案只核了大小和时间。没有生成分发 ZIP。

**收工结语**。试验参数已保存，待同机型高空大转弯实测。逐架记录拉平后缩短槽距的时间、最大槽距和是否在 65 米内连续守住 3 秒。发生汇聚即记为该架未自然回槽。这轮同时放宽转向与汇聚窗口，只能先判断组合效果。还原时按上述参数原值修改。

### 2026-11-29 · **Codex 开发** · 0.4.12 高空极限机动试配

上一档在 `2026_11_29_12_52_44__134516.clog` 确认生效，三架都曾从明显脱队自然回槽。本轮只调转向和目标倾侧三项，用户将上机观察是否翻滚失控，另在进阶教学记录黑盒判定与退档步骤。

- **上一档实机**。53.94 m/s²、72° 下，三架从各自约 1.46–2.10 公里的最远槽距，在约 25–31 秒后进入 65 米以内并守住 3 秒，期间汇聚计数未增加。集火后的强制归队处理留待后续单独复测。 [实机黑盒](D:/WarThunderOffline/WarThunderOffline/client/.game_logs/2026_11_29_12_52_44__134516.clog)
- **本轮调整**。本机热配置的 `strongRejoin.maxTurnG`、`softLock.maxAccelMps2` 和 `strongRejoin.maxBankDeg` 分别改为 15.0、150.0、89.0，转向修正上限为 147.10 m/s²。89° 达到代码的目标倾侧上限，且同一配置会放宽目标俯仰的角度范围。0.1 秒诊断、35 秒停滞计时与 4000 米汇聚门槛沿用上一档。
- **验证**。运行原 daScript 策略，饱和输入得到转向修正 147.10 m/s² 和目标倾侧 89°。实际倾侧约 80° 的样例仍会把常规转向力度降为零，止沉样例给到 147.10 m/s²。保存后读回确认只有三个配置字段变化，可读取的档案、加载器状态及默认模板哈希一致，受限的客户端 aces 档案大小和时间一致。高强度下的实机稳定性待验。 [进阶使用教学](package/air_wingman_ac8/README.md#进阶使用教学)

**收工结语**。极限档已保存到本机热配置。试飞对照看同一大转弯后是否出现翻滚、止沉反复、脱队或汇聚。退回实测档只改回 5.5、55.0、72.0。强制归队逻辑未改，未生成分发 ZIP。

**实机补记（Codex 复核）**。用户确认极限档可用，继续保留本机 15.0／150.0／89°。黑盒 `2026_11_29_13_06_55__133096.clog` 的 2998 条采样均读到 147.10 m/s² 与 89°。两架从约 467–475 米无汇聚回槽。其中 `ally_5_0` 曾短暂倾侧到约 100°，持续约 0.7 秒录到机背向下，随后回到守位。该局未采到掩护拦截。约 143 秒出现三架同向超前、比长机快约 56 m/s、仍给加力区油门且减速板指令为零。该段表速约 168–169 m/s，真空速目标被安全表速换算后的约 225 m/s 托住，实际只比该目标快约 5 m/s，减速板反馈未越过 7 m/s 的死区。下一步先验超前时切断长机加力前馈及避免正向速度补偿，保留失速保护。

## 2026-11-29 · **Codex 开发** · 0.4.13-mvp 超前控制与长机告警验证

复现原版 0.4.12 在高空低表速超前时跟长机加力。本轮验证同向平飞时独立控油，有余量才减速，长机已开始机动或僚机不宜减速时保持轨迹跟随。同时只验证游戏已有的长机告警数据来源。保留本机实测极限档，正式游戏档案只读，暂缓分发 ZIP。

- **超前控制**。同向、超前距离仍在增长，且长僚机都接近平飞时暂停长机加力前馈和正向速度补偿。接近保底表速时独立控油并收板，有速度余量才收油开板。明显滚转、爬降或不宜减速时退出专用减速，保留原有轨迹跟随和符合条件的机动同步。测试复现约 168.5 m/s 表速仍跟长机加力的黑盒场景，并验证高表速开板、长机滚转／爬升及失速救援。追加 `trimOvershoot` 日志。
- **长机告警**。从 2.61.0.11 基线档案确认 `twsstate.nut` 的雷达与导弹逼近回调可提供跟踪、发射告警和逼近告警。只读诊断限定在离线、玩家存活且未观战或回放。Quirrel 替身验证三类记录、节流和观战过滤。现有回调提供界面编号、方向和相对距离，缺导弹实体编号与实际制导目标。实机告警需结合玩家画面与黑盒采样确认，之后再评估僚机只释放干扰和原生武器能否选中来弹。
- **联合验证**。空战 43、加载器 16、海战 15 项通过，替代引擎通过完整飞控编译。真实 2.61.0.11 基线的空战 30、海战 15 个首选锚点命中。隔离副本双模组同启，四份飞控及海战脚本和告警钩子读回，测试保留现用极限热配置，重复启用一致，三份档案复原。 [加载器记录](../../开发记录-脚本模组叠加器.md)

**收工结语**。0.4.13 候选源码与离线验证完成。实机先看 `trimOvershoot` 与三类长机告警。正式客户端仍运行现用版本，实机雷达跟踪和来弹告警未复验，无分发 ZIP。 [进阶教学](package/air_wingman_ac8/README.md#超前减速与长机告警)

## 2026-11-29 · **Codex 开发** · 0.4.14-mvp 超前低速恢复复修

0.4.13 最新实机确认长机雷达跟踪与发射告警读入。两次超前暴露低速保护迟迟不退出及缓坡下加力前馈复接。本轮修正这两处并校准加力读数，以黑盒原始输入做离线回归。正式档案只读，保留本机极限配置。

- **实机告警**。`2026_11_29_13_37_35__116272.clog` 第 2494 行确认探针加载，Su-30SM2 实机记录 36 条 `radar_track` 和 16 条 `radar_launch`，首条跟踪在日志 174.39 秒，另一轮从 329.54 秒开始，333.69 秒开始出现发射告警。独立的 `missile_warning` 本局未出现。日志缺少一一对应的倒计时读数，飞弹实体和制导目标仍未确认。
- **两段超前**。146.51 秒，`ally_5_0` 明显超前且已进专用减速，但 IAS 176.89 m/s 仍被先前一级低速状态的 15 m/s 回差托住，持续送 1.10 油门。369.88 秒，长僚机同向缓爬且都接近平翼，僚机垂速约 38.95 m/s 使旧门控退出，一级低速仍送 1.10。旧 `actAb` 在全部 9072 条编队采样为 1，含实际油门约 0.08 的采样，因此旧字段不能判实际加力。
- **Codex 修正**。明确超前、平稳且表速已恢复时，一级低速退出余量改用 2 m/s。真正低速和失速保底照常。缓坡仍跟随长机轨迹和姿态，独立控油并避免纵向补偿脉冲，减速板留给适合制动的平飞段。新增 `overshootPower` 与 `trimOvershoot` 联合判断。加力状态采用 2.61.0.11 原版仪表判据，应用油门达到 1.009 且引擎加力有效才记开。
- **验证**。黑盒两段离线输入通过，第一段解除一级低速后收油，第二段保留爬升跟随并退出加力。仍低速、剧烈滚转和失速救援也通过。空战 44、加载器 16、海战 15 项通过。替代引擎全飞控编译通过。2.61.0.11 比对确认仪表判据，空战 30、海战 15 个首选锚点命中。隔离副本双启用、脚本读回、极限配置原样升级、重复启用和三档案复原通过。 [加载器记录](../../开发记录-脚本模组叠加器.md)

**收工结语**。0.4.14 候选源码与离线验证完成。实机复测重复第一轮平飞收油与第二轮同向缓爬，核对 `stallTier`、`overshootPower`、`actPwr`、`actAb`、槽距和减速板。正式客户端仍为现用版本，真实导弹逼近待单独取样，无分发 ZIP。 [进阶教学](package/air_wingman_ac8/README.md#超前减速与长机告警)

**实机补记（Codex 复核）**。用户确认已看到超前减速。2.61.0.11 本机 0.4.14 的黑盒 `2026_11_29_13_55_10__121660.clog` 有 1254 条独立控油采样，1249 条实际加力关闭。151.48 秒长机加力，`ally_7_0` 实际油门约 0.60、减速板约 27%、加力关闭。另一段约 250–267 秒三架的槽距分别从约 1.13–1.17 公里缩至约 0.45–0.49 公里，期间没有汇聚。玩家记下约 3:10、5:30 两次告警。黑盒见到两组雷达告警，按日志时钟分别约 269–301、392–409 秒，各有跟踪和发射提示。全局共 65 条 `radar_track` 和 55 条 `radar_launch` 采样，独立逼近告警 `missile_warning` 仍未采到。 [实机黑盒](D:/WarThunderOffline/WarThunderOffline/client/.game_logs/2026_11_29_13_55_10__121660.clog)

## 2026-11-29 · **Codex 开发** · 0.4.15-mvp 超前减速热配置

用户要求在失速保护之上加强超前减速，目标约 0.40 油门和 40% 减速板，并写入进阶教学。以 0.4.14 已实测的 151.48 秒样例做离线对照，保留已验证的极限热配置及缓坡跟随机制。正式游戏档案只读。

- **Codex 实现**。在平飞超前专用减速内，按表速比保底值多出的 8～13 m/s 逐步加大制动。余量充足时应用油门上限 0.40、减速板最大开度 0.40。余量降到 8 m/s 时立即收板并回到保速油门。只有平飞减速分支读取新调参，缓坡保持原有独立控油与姿态跟随。停火、低速救援和近地保护沿用原逻辑。
- **热配置与验证**。`speedMatching.overshootThrottleLimit` 和 `speedMatching.overshootAirbrakeLimit` 均可热配。以 178.07 m/s 表速的黑盒输入离线算得油门命令 0.40，减速板渐开到约 40%；在 172 m/s 输入时立即收板，恢复到 0.8 以上的保速油门。自定 0.55／0.25、无减速板、缓坡和失速救援用例均通过。空战 45、加载器 16、海战 15 项通过，替代引擎全飞控编译及 2.61.0.11 空战 30、海战 15 个首选锚点通过。隔离副本验证旧极限配置只补两个新项、保留自定义值、双模组重复启用一致、三份档案复原。 [加载器记录](../../开发记录-脚本模组叠加器.md)

**收工结语**。0.4.15 源码和进阶调参教学已完成。下一轮对照 `actPwr` 与 `actBrk`，核对实机油门、开板以及减速过程中是否保持安全表速。正式客户端待升级试飞，无分发 ZIP。 [进阶教学](package/air_wingman_ac8/README.md#超前减速与长机告警)

## 2026-11-29 · **Codex 开发** · 0.4.15-mvp 公开内测分发与下一版规划

当前源码与海战 0.2.7-mvp、随包管理器一同打出分发 ZIP。空战 45 项测试及 2.61.0.11 的 30 个首选锚点通过，已解压最终包在干净档案副本和海战同时启用、读回、重复启用与复原。基础与进阶教学进包，注明平飞超前的 0.40／40% 配置、实机证据区分和已知限制。0.4.15 的实机幅度仍待验证，目前真实试飞证据来自 0.4.14。

**收工结语**。内测包与发布资料已生成。后续先验证第 5 项武器许可与第 6 项直选队形，再以第 7 项做单架特技和眼镜蛇动作试验。此轮只做规划。 [后续更新规划](D:/WarThunderOffline/release/WOP-AI-Mod-Pack-2026-11-29-OpenBeta/后续更新规划.md)

## 2026-11-29 · **Codex 开发** · 缩小僚机飞控查询

三台客户端均在飞控入口报查询组件过多。本轮尝试把只读编队配置移到同一实体的独立小查询，保留状态写回、热配置和飞控时序。验收目标为各查询留出引擎容量、旧配置可续用、通过 2.61.0.11 档案副本装卸。正式游戏目录只读，外测僚机交接异常独立追查。

- **Codex 实现**。候选版本 0.4.16-mvp。主飞控的组件参数从 161 缩到 117。仅编队飞控接管且长机可用时，按僚机实体编号另查编队锁定配置 24 项、强重编与汇聚配置 20 项。组件值、GUI 热配置同步、状态写入及飞控计算沿用原映射。缺配置时恢复常规飞行，等下一轮同步。现有默认 JSON、空战策略算法、GUI 和行为树与 0.4.15 的 ZIP 内文件逐字节一致，清单只升版本。
- **关键处理**。一次性把 44 项移入同一回调时，替代编译器的普通调用碰到 32 参数上限，调整为 24／20 两组。替代引擎通过全飞控脚本编译，验证 44 项非默认读值及两种查询未命中分支。加入查询容量回归测试，按全部组件计数。
- **自动与副本验证**。空战 46、管理器 16、海战 15 项通过。真实 2.61.0.11 基线空战 30、海战 15 个首选锚点匹配。副本中双模组启用、脚本逐字节读回、重复启用一致、单项停用、三份档案按哈希还原及卸载通过。副本未执行全量客户端资源重建。

**收工结语**。0.4.16-mvp 源码候选已通过测试。正式游戏目录与旧发布 ZIP 保持原样。实机需确认启动不再出现主飞控查询容量报错，再分别看僚机名单、编队阶段和飞控输出。两位外测的上游名单同步缺失以及第二位的文件打开异常仍独立排查。

## 2026-11-29 · **Codex 实机核验与离线试验** · 0.4.16-mvp 与更高机动档

验收 0.4.16 已安装实机黑盒，核对查询告警和僚机控制。把超前上拉换速做能量核算，用当前飞控做更高机动档离线对照。读本机配置和对局档案，沿用用户实测基线。

- **实机验收**。本机管理器在 19:21:51 应用 0.4.16-mvp，读回游戏档案的主飞控脚本与候选源码逐字节一致。19:23:16 开始的 2.61.0.11 对局没有查询组件过多、配置查询未命中或 daScript 编译失败。仍有 77 条 AOT 链接告警，脚本随后加载。111.95 秒三架 appliedPhase9=3，全局 6546 条飞控记录，三架都曾进入柔顺锁定。145.07 秒强制归队收到三架，两架立即应用，第三架先避开不安全点，150.79 秒应用。329.57 秒集火指令写入三架，结束当前编队阶段。 [实机黑盒](D:/WarThunderOffline/WarThunderOffline/client/.game_logs/2026_11_29_19_23_16__138348.clog)
- **超前减速**。653 条平稳超前采样，僚机表速中位数 172.26 m/s，长机 127.05 m/s，全部收板且没有实际油门降到 0.40。223.44 秒代表样本，长机表速 103.88、僚机 172.68 m/s，真速分别 130.69 和 215.61 m/s，僚机比槽位超前约 152 m。脚本守速分支只在比能量保底高 8～13 m/s 时渐开板和降低油门。理想无损换算，250 m/s 真速上拉 120 m 约降 4.8 m/s，降到 240 m/s 需约 250 m 高度。慢速实测样本若单靠换高拉平速度需约 1500 m，且已接近守速区。下一步可做有表速余量时的短时轻拉换高，按沿航线相对速度与槽位误差安排回落。长机持续低于僚机有效守位速度时可独立试侧后延长航线等待。
- **更高机动档**。实机热配 15／150／89，实际转向限值 147.1 m/s²。有 1133 条非止沉采样的转向请求超过该值，102 条实际修正贴上限。259 条实测倾侧至少 85° 的采样，转向权重均不超过 0.10。固定输入回放 6537 条，18／180 可让 513 条实际修正至少多 5 m/s²，20／200 对应 537 条，两者都无法增加这些大倾侧样本的修正。简化 daScript 速度模型中，三档持续盘旋结果相同。90° 航向差回槽至 65 m 且持续一秒的首次进入时间分别为 11.60、10.65、10.25 秒，最高槽距约 555、520、510 m。下一轮可把 18／180／89 当单独试验档，保留攻角、过载与近地自保。后续优先研究大倾侧时指令如何被衰减。

**收工结语**。0.4.16-mvp 本机实机过关，外测两套环境仍待复验。已离线对照高机动档与换高能力。没有更改飞控源码、热配置或 ZIP，现用 15／150／89 仍是实机基线。

---

## 2026-12-02 · **AGY** · `0.4.17-mvp` 适配 WOP `0.9.5+`（兼顾 `0.9.5` 双版本）

比对 `WOP 0.9.5+` 更新包（`wop_0.9.5+_smaller.wtpack`）`client/game.vromfs.bin` 后，定位 `0.4.16-mvp` 在 `0.9.5+` 上漂移的 3 处 `.das` 文本锚点：
1. `game/es/offline_air_participants.das`：`let cruise = phase == 1 || phase == 4 || (phase != 2 && wtoffline_air_ai__keepCruise)` 已把 `phase != 2` 括号改写；新增该句为首选锚点（`0.9.5` 原句保留作回退锚点）。
2. `game/es/offline_air_participants.das`：`0.9.5+` 上游已自行移除 `if searching || (phase == 2 && wtoffline_air_ai__keepCruise)` 巡航限高块；标为 `"optional": true`。
3. `game/es/unit_spawn_and_route.das`：`0.9.5+` 将陆历 AI CAS 拆入独立 `game/es/offline_ground_cas.das`；原 `unit_spawn_and_route.das` CAS 守卫标为 `"optional": true`，并新增 `offline_ground_cas.das`（`"optional": true`）同步注入 `wtoffline_ai_phase9_cas` 守卫（`textPatches` 总计 31 条）。

- **改动文件**：`package/air_wingman_ac8/script_mod.json`（升版 `0.4.17-mvp`）、`tests/test_air_wingman_mod.py`（补 `test_5_real_095plus_compat_and_isolated_overlay`）、同步更新 `wop-script-mod-loader` 镜像及 `release/latest/air_wingman_ac8_v0.4.17-mvp.zip`（SHA-256 `672b93f9a0389c96163f99a3e8fc3c63d2dd969b23ddd85cbac63eb267dd1f6d`）。
- **验证分栏**：
  - **静态与单测**：`build_and_validate.py` 通过；`test_air_wingman_mod.py` 通过（2 项依赖外部 `WOP_DASLANG_EXE` / `QUIRREL_WASM_RUNNER` 跳过）；`0.9.5` 与 `0.9.5+` 只读 `check-compat` 均 `compatible: true`（31/31）。
  - **隔离沙箱回读**：`test_2`（`0.9.5` 副本）与 `test_5`（`0.9.5+` 副本）均完成 `install -> enable -> verify -> 拆包校验 -> restore_all 逐字节复原`。
  - **待实机验证**：`0.9.5+` 目录实机启用脚本后进空战/陆历对局及 `.clog` 编译/飞控验证。

---

## 2026-12-02 · **AGY** · `0.4.18-mvp` 修复 `0.9.5+` 编队小队聊天栏无回显（`isMyself` / `isSquadMember`）

- **问题根因（来自 `0.9.5+` 实机 `.clog` `L59257`）**：`0.9.5+` 的 `scripts/chat/mpChatModel.nut:65,80` 在收到离线小队消息后会直接读取 `offline.isMyself` 与 `offline.isSquadMember` 两个必需字段；旧版 `emitSquadChat()` 仅传入 `{ team = 1, time = now }`，导致编队功能正常但无线电广播在进入聊天栏前抛出 `AN ERROR HAS OCCURRED [the index 'isMyself' (type='string') does not exist]`。
- **修复内容**：
  - `files/gui/mod_air_wingman_orders.nut`：更新 `emitSquadChat(sender, text, quickVoice = "", isMyself = false)` 传入 `{ team = 1, time = now, isMyself, isSquadMember = true }`（向下兼容 `0.9.5`）；玩家 `issueOrder` 10 处发话传 `isMyself = true`，僚机 `sendWingmanReply` 保持 `isMyself = false`。
  - `script_mod.json` 升版至 `0.4.18-mvp`，重新封包 `release/latest/air_wingman_ac8_v0.4.18-mvp.zip`（SHA-256 `d4b8dd355f5ab1ab7d2c4a548d1f2dd26ecaaac7a4916bd19989372c83108c7b`）。
- **验证**：`test_air_wingman_mod.py` 通过（11 OK, 2 skipped），`0.9.5` 与 `0.9.5+` `check-compat` 均通过，并已导入并应用至实盘 `WarThunderOffline_095+`；等待下一场空战试飞进局观察小队聊天回显。

## 2026-12-02 · Codex · 0.5.0-mvp 轮盘与单机特技

本轮以私有仓 0.4.18 为起点。验收覆盖三个轮盘入口、任务连续性、单机保护与四段试演、两个游戏基线的源码及成品兼容检查和隔离副本两轮还原。

### 本轮实现

- 第 5 项合并停火、导弹与默认许可。停火期间变更导弹的回执明确提示全队仍保持停火。解除停火时，空中目标与地面目标按当前游戏任务恢复。保留 0.4.18 的小队聊天字段。
- 第 6 项直选五种队形。轮盘和聊天共用同一入口。攻击目标及返航名单继续沿用，当前队形和预选队形分开存放。编队／掩护直接应用，散开时选队形重新集合。
- 第 7 项优先选槽位 0，否则按已知长机距离选择可用僚机。特技跟飞独占这架僚机的本帧飞控，缩短滚转滤波并放宽姿态和载荷限制。眼镜蛇在 ENTRY 检查离地高度、表速、姿态与预计净空，PULL_UP 施加限幅角速度冲量，RECOVER 收板并加推力，REJOIN 在状态稳定后交回常规飞控。地形强退时先发一次限幅改平指令，再交还原生避险。任何阶段都可手动退出。
- 新增状态通过独立小查询读写。主飞控查询签名、既有两组配置查询以及小队聊天发送函数均已与 0.4.18 成品比对，统一换行后逐字一致。主查询 117 个组件，原有配置分组 24／20 个。实现只使用游戏脚本接口。
- 改动位于包清单、默认配置、指令脚本、两份 daScript、随包说明、项目测试及本开发记录。构建入口为 `tools/build_and_validate.py`。确认源码改动后只在本项目 `dist` 生成成品。

### 静态与单测结果

| 实际执行 | 结果 |
| --- | --- |
| 私有仓空战 `tests/test_air_wingman_mod.py -v` | 51/51。含 37 项独立 daScript 编译或数值测试、8 项策略与 GUI 测试、6 项真实档案测试。 |
| 私有仓 `script-mods/tests` | 17/17。两套测试合计 68 项，零跳过。Python 使用正式游戏附带的解释器及 `-B -X utf8`。 |
| 单机与四段试演 | 三架在编的 Quirrel 用例仅选一架，每个活动阶段都能中止。数值测试覆盖高度未知／不足、速度窗两侧、姿态、最近间距、地形、失速、超限及恢复超时。简化俯仰模型在目标 65°、80°、95° 下的峰值分别为 65.002°、80.077°、95.023°，三次都回到稳定姿态并交回。 |
| 飞控与轮盘 | daScript 0.6.5 使用替代引擎绑定编译完整飞控。Quirrel 虚拟机执行两套副本解包出的轮盘路由，覆盖分组、叶项派发与点选后关闭轮盘；同时验证攻击目标、返航名单和小队消息字段。虚拟机使用 Gaijin Quirrel `23067e5b4c5eb389ff6d037d49a8dac20c73cfdc` 的 `doc/wasm`。 |

### 双版本 check-compat 与沙盒装卸结果

| WOP 基线 | 源码目录／最终 ZIP | 各自 31 条文本补丁 |
| --- | --- | --- |
| 0.9.5 | 两次 `compatible=true` | 30 条应用。该版本缺少可选的独立陆战 CAS 文件，按清单跳过 1 条。 |
| 0.9.5+ | 两次 `compatible=true` | 28 条应用。原版已有 1 项轮盘修正，另有 2 处可选旧锚点缺失，均按清单跳过。 |

四次检查均通过 3 个新增文件和 1 组 BLK 行为树追加。副本使用普通文件复制，各自完成两轮最终 ZIP 的安装、启用、校验、解包读回、停用和卸载。ZIP 中 7 个文件逐字节等于源码，启用档案中的 3 个新增脚本也与源码一致。测试结束后确认所有游戏副本已删除，剩余临时工具与日志已移入回收站，临时目录路径已不存在。另从已启用的原版 0.4.18 ZIP 升级，验证旧热配置保留自定 `strongRejoin.maxTurnG=15`，仅补 `aerobatics` 默认项。

下表为两轮均一致的 SHA-256。沙盒走脚本叠加器的快速档案路径，跳过 v1.6 全量客户端资源重建。`client/aces.vromfs.bin` 的副本在快速路径中保持原始哈希。

| WOP | 副本档案 | 启用后 | 停用与卸载后（等于装前） |
| --- | --- | --- | --- |
| 0.9.5 | client/game | `82185697ca62823ef87767142e03c3e44a3275fa48a601e9a420975c7f090371` | `1efc0f2d39964ded0dc31305ee17420dddbb6ee35978137aa56a32a941cde38e` |
| 0.9.5 | client/gui | `5a92187239c8082ec10598604644c03230e3f5293d6869cdeb2d41e29866b2d7` | `9167c9b2fd23d951c41051b8e259cbd1e94427341e2c59719ee4b23eafafb697` |
| 0.9.5 | base-aces | `ad78fc3b0fd9ec4c87d1a6eb386dcac765fe52503085472df67cde375847d82c` | `991386fac0456acffce038b0e6132d80c6f64adf5f4ee0fb432ef4592fb870c9` |
| 0.9.5 | client/aces | `991386fac0456acffce038b0e6132d80c6f64adf5f4ee0fb432ef4592fb870c9` | `991386fac0456acffce038b0e6132d80c6f64adf5f4ee0fb432ef4592fb870c9` |
| 0.9.5+ | client/game | `7d44496a915e61cdf4394dc42af3c5d02ef7bc43f8aaeb2917e56d8538192792` | `615c2f6511f8273a01b5b396e8ef38cb736ef18d087dc92b7ac2f55e1d2ef529` |
| 0.9.5+ | client/gui | `f6804d856aacf339bf05fe70c7c411740206104ba7e808103afb4ce39b1d0f8e` | `f3355b4fe9848ab2367db5bc3110764961e8be88bc7898d75c14173f8160a331` |
| 0.9.5+ | base-aces | `78379ff32d62e2908876d3999d63bf477b0e92d5978ff2d5fcc55a53f76ea83d` | `638bb1edd124f7c2dbb9d32f4c353936c55ec976768be4d0bb6bdef2fc04c097` |
| 0.9.5+ | client/aces | `638bb1edd124f7c2dbb9d32f4c353936c55ec976768be4d0bb6bdef2fc04c097` | `638bb1edd124f7c2dbb9d32f4c353936c55ec976768be4d0bb6bdef2fc04c097` |

### 实机试飞与 .clog 待验清单

两个版本各留一份新对局日志，按游戏时间与机号对照。以下各项均待实机。

1. **聊天与武器**。依次按 `T → 7 → 5 → 1、2、2、3`（每项重新开轮盘）。检查长机发令和僚机回话都进小队聊天。依次查 `holdFire`、`allowSpWeapon` 和实际任务的 `auxAllowed`，确认停火时仍禁止开火，最后解除停火且允许导弹。编队本身的停火策略仍生效。检查有无 `isMyself`／`isSquadMember` 缺字段异常。
2. **队形与任务**。普通集合后逐次按 `T → 7 → 6 → 1…5`，看当前标记、槽位移动与右梯队方向。选定游戏目标后按 `T → 7 → 2`，再按 `T → 7 → 6 → 4`。返航用 `T → 7 → 8` 后再选另一队形。对照 `order=FORMATION` 的 `deferred/preset/form/cmd/seq`、`taskTarget` 和返航逐机完成记录，直到编队重新接管。
3. **单机跟飞**。高空稳住长机，按 `T → 7 → 7 → 1` 滚转或拉起，核对选中机的 `actor/slot/stage/bankDeg/nG/ias`，另两架应继续输出普通编队日志。任意时刻按 `T → 7 → 7 → 3`，确认 `reason=manual` 和常规跟飞恢复。
4. **试演与强退**。先在不满足高度或速度的条件下按 `T → 7 → 7 → 2` 看中文拒绝原因；再在僚机满足进入条件时重试。按同一机号查 `ENTRY → PULL_UP → RECOVER → REJOIN`、`reason=complete` 及后续编队记录。比对 `agl/ias/aoa/targetDeg/nG/leadM/friendM/pitchRate/dPitch/cmdPwr/actPwr/cmdBrk/actBrk`。另测手动中止及近地保护的 `stage=LEVEL_OUT`、`reason=terrain`，核对实机改平、收板、补速与回槽。持续掉高、重复翻滚、碰撞、误带其他僚机或未归队均需记下时间与机号。

**收工结语**。0.5.0-mvp 已完成私有仓源码、自动化验收、双版本兼容检查和本地打包。两套正式游戏目录只读，本轮没有启动游戏、改热配置或提交 Git。下一棒可直接使用顶部 ZIP 和上述试飞清单检查真实机型表现。

## 2026-12-02 · Codex · 0.6.0-mvp 特技修正、间距与协同支援

P0 先验证游戏俯仰轴约定、全队跟飞、间距与对地指令并打包，再以 0.9.5+ 档案核查 P1 两题。

**自动化证据**。指定 0.9.5+ Python 以 `-B -X utf8` 运行。空战 52/52，加载器 17/17，零跳过。daScript 实跑迎角、双段改出、角速度前馈和防撞数值用例；Quirrel 执行实际模组及两版打补丁后的无线电菜单。另用本地 SDK 加引擎替身编译飞行系统脚本。ZIP 内 7 项与源码逐字节一致。

| 游戏基线（客户端均为 2.61.0.11） | 源码 / ZIP check-compat | 最终 ZIP 安装、启用、停用、卸载 | 还原后的 SHA-256，顺序为 game / gui / base-aces / client-aces |
|---|---|---|---|
| 0.9.5 | 均通过（3 个新增文件、31 处文本补丁、1 个行为树块组） | 两轮通过，启用后逐项读回，停用与卸载均与原档一致 | `1efc0f2d39964ded0dc31305ee17420dddbb6ee35978137aa56a32a941cde38e` / `9167c9b2fd23d951c41051b8e259cbd1e94427341e2c59719ee4b23eafafb697` / `991386fac0456acffce038b0e6132d80c6f64adf5f4ee0fb432ef4592fb870c9` / `991386fac0456acffce038b0e6132d80c6f64adf5f4ee0fb432ef4592fb870c9` |
| 0.9.5+ | 均通过（3 个新增文件、31 处文本补丁、1 个行为树块组） | 两轮通过，启用后逐项读回，停用与卸载均与原档一致 | `615c2f6511f8273a01b5b396e8ef38cb736ef18d087dc92b7ac2f55e1d2ef529` / `f3355b4fe9848ab2367db5bc3110764961e8be88bc7898d75c14173f8160a331` / `638bb1edd124f7c2dbb9d32f4c353936c55ec976768be4d0bb6bdef2fc04c097` / `638bb1edd124f7c2dbb9d32f4c353936c55ec976768be4d0bb6bdef2fc04c097` |

**这版怎么用**

| 操作 | 游戏里的预期效果 |
|---|---|
| `T → 7 → 7 → 1 / 2 / 3 / 4` | 依次为全队超机动跟随、单架眼镜蛇、立即中止、单机特技跟随。全队指已就位的在编僚机，默认最多三架。超机动分支镜像长机姿态，使用长机角速度提前响应；间距、地形及失速保护继续生效。 |
| `T → 7 → 6 → 6 / 7 / 8` | 依次为紧密 0.55 倍、标准 1 倍、宽大 1.5 倍。五种队形均可切换。也可用 `/spacing tight`、`/spacing standard`、`/spacing wide`，或热改 `formationSpacing`。档位标记显示所选预设；若间距低于防撞下限，实际距离会上调。 |
| 开局前设置 `squadRoster.matchPlayerAircraft` | `same_unit` 为同款，`same_family` 优先同机族、其次同类且匹配分接近、最后用玩家机型，`off` 保留原版选机。每局开局决定，日志记录原机与结果。 |
| `T → 7 → 5 → 4` 或 `/cas` | 对地／海协同支援优先用玩家当前选中的有效敌方地面或水面单位，空选时找前方。长机和僚机未进入目标范围时先伴飞，随后各机依自身弹药和武器许可进入原生阶段 3、改用机炮或归队。目标清空后回到掩护。 |

**修正与取证**。玩家提供的旧局 `2026_12_02_22_34_33__35800.clog` 指出抬头对应机体负 Z 角速度。先把数值试验的符号改为此约定，旧控制器未通过。新版拉起有角速变化限幅，目标迎角可设 65°–85°，默认 80°，短暂停留最多 0.20 秒；进场表速 180–245 米/秒，过快时拒绝。改出先沿速度方向卸回正迎角 2°–5°，再扶平补速。试验加入反向气动力矩。三组目标的结果是简化飞模证据，新版真实飞模仍待试飞。

原生空战 contact 会用 `as_fmw(acquired)` 排除地面目标。CAS 从长机独立系统发布玩家真实选中实体，再按阵营、存活与类别筛选。回归覆盖了前方舰船、后方已选坦克、友方／无效目标、各机弹药差异、停火以及目标清空。原主 ECS 查询与 0.5.0 包逐字比较一致，仍为 117 个组件参数。新增长机读取与挂载采样用小查询；本模组未加硬编码内存偏移。

**实机 .clog 待验，两套基线分别飞**

1. 先拉开间距。按 `T → 7 → 7 → 2`，分别在低空、超出速度窗、间距不足、满足条件时请求。小队聊天应报告拒绝原因。按同一 `actor` 对齐 `WTOFFLINE wingman aerobatic`，检查 `from/stage/reason/age/agl/ias/aoa/targetDeg/nG/pitchRate/dPitch`。有效试演应从 `ENTRY` 拉起，负向俯仰速率对应正迎角，峰值接近目标；依次见 `HOLD → RECOVER → RECOVER_LEVEL → REJOIN`。卸载时核对迎角、滚转和 `cmdPwr/actPwr/cmdBrk/actBrk`，确认没有倒扣、失速或持续下沉。
2. 三架就位后按 `T → 7 → 7 → 1`，做滚转、倒飞及大仰角，检查各 `slot` 的 `stage/leadM/friendM/bankDeg/reason`。按 `T → 7 → 7 → 3`，确认所有参与者退出。地形告警时看 `stage=LEVEL_OUT`、`applied/yieldSec` 及后续归队；再按末位 4 确认仅一架进入。分别核对五种队形的三个间距档、当前标记和 `wingman spacing preset/multiplier`。对攻击、返航各下一次队形指令，原任务应持续。
3. 用三种机型设置各开一局，按 `wingman roster` 的 `slot/actor/mode/original/assigned/reason` 对照实际出生机型。用 `/cas` 分别试地面和水面目标，含玩家选中后方与前方另有目标的情形；`T → 7 → 5 → 1 / 2 / 3` 交叉测试停火、禁用和复原。看 `wingman cas actor/mode/target/stores/guns`、`wingman combat phase/taskTarget/gunDrop` 和 `wingman weapon policy holdFire/auxAllowed`。核对原生实际投放／开火、禁用时的门控、清空后的 `reason=target_clear` 以及聊天反馈。命令被接收和真正使用了武器需要分别观察。

**P1**。空战脚本可以观察弹体；目前缺少把弹体送进原生武器锁定的入口证据。额外队员的完整生命周期要由后端开局登记。两项的档案位置、行为树、真实函数夹具及最小路径见 [Phase 3 可行性调研](design/Phase3-可行性调研.md)。

**收工结语（2026-12-03）**。0.6.0 源码和安装包完成本轮自动化验收。本次操作限于模组目录，正式游戏仅作基线读取。没有启动新版对局，也没有修改后端或提交 Git。下一次接手直接从上述同一版本 ZIP 和两套游戏的试飞清单开始。

## 2026-12-03 · Codex · 0.6.1-mvp 客户端编译热修

按 2.61.0.11 原档核查取目标和弹药查询签名，用原始 0.6.0 重现 30341，随后验证修复、最终 ZIP 与两套基线的隔离回滚。

**故障定位**。只读解码 0.9.5+ 的 `2026_12_03_00_24_14__23532.clog`。L5544 记录服务端脚本编译失败，L5558–5566 报 30341，位于 `mod_air_wingman.das:304:19`。由于无法确定返回的 selected 类型，L5583、L5600 又报字段读取错误。0.6.0 的 Python 检查及旧 SDK 夹具曾通过；其 `UnitRef.unit` 普通指针字段未模拟游戏从只读组件获取只读指针的行为。

**签名核查与改动**。直接读取两版 `client/game.vromfs.bin`；0.9.5+ 本次读到的游戏档案 SHA-256 为 `e02fc00a09aba433165c4e8f9a95dd32723097e82eaee8b4d770be337aec9100`。两个版本导出的相关签名一致。

| 检查对象 | 档案或代码依据 | 结论 |
|---|---|---|
| 长机取目标、战斗诊断 | `gamecommon/utils/utils_common.das:37` 的 `get_unit_target(unit : Unit?) : Unit?`；B 版原生 `game/es/offline_air_participants.das:87,181` | 长机 ES 的组件声明改为 `var unit__ref : UnitRef&`。普通飞行状态读取显式保留 `Unit const?`，可变访问限于目标查询，不写飞机、引用或选中目标。战斗诊断原已使用可变引用。 |
| CAS 弹药 | `game/es/offline_air_inventory_common.das:34` 的 `wtoffline_air_group_ammo(unit : Unit const?; group : WeaponTriggerGroups) : int` | 库存采样保持只读。两版均存在 BOMBS、ROCKETS、ROCKETS_TERTIARY。 |
| 0.6.0 其余新增 daScript 调用，包括热修文件 L310 到末尾 | 对比 0.5.0、0.6.0 的两个发布版 .das：长机读取、库存采样、`wingman_aero_step` 的间距参数、`wingman_limit_vector`、`wingman_aero_impulse`、姿态前馈及改出分支。与当前包逐项复核导入和实际参数。 | 游戏绑定集中在上述取目标、弹药和既有飞模读取。策略内的向量、角速度、限幅及姿态函数使用已有本地定义或 math；SDK 编译完整脚本适配夹具及策略，未发现另一处类型或导入错误。主 ES 签名与 0.6.0 完全相同。 |

**防回归**。`tests/test_air_wingman_mod.py` 从真实游戏包装函数声明提取要求可变 Unit 指针的接口，逐处检查直接传入组件指针时的绑定，含子查询作用域。编译夹具为 `UnitRef.unit` 设置读写两种访问器，实际编译并执行长机、库存和诊断三个系统。用修前源码跑这两项，静态守卫指出 L304，编译器报 30341；修后两项通过。另从旧、新两个 ZIP 取完整运行脚本，使用相同的引擎替身和 daScript SDK 分别编译，0.6.0 复现相同报错，0.6.1 成功。

**最终验收**。使用 0.9.5+ 内置 Python 的 `-B -X utf8` 跑空战测试 53 项及加载器回归 17 项，全部通过、零跳过。构建器对源码和 ZIP 均验证成功，包内 7 项与源码字节一致。四次 `check-compat` 均匹配 3 个新增文件、31 处补丁和 1 组行为树，无冲突。以下循环均使用本次 dist 的最终 ZIP。

| 基线 | 源码 / 最终 ZIP | 隔离装卸次数 | 回滚指纹前 12 位（game、gui、底稿 aces、client aces） |
|---|---|---|---|
| 0.9.5 | 均通过 | 2 轮，每轮停用、卸载后逐档比对完整 SHA-256 | `1efc0f2d3996` / `9167c9b2fd23` / `991386fac045` / `991386fac045` |
| 0.9.5+ | 均通过 | 2 轮，每轮停用、卸载后逐档比对完整 SHA-256 | `615c2f6511f8` / `f3355b4fe984` / `638bb1edd124` / `638bb1edd124` |

**收工结语**。本次只改本模组运行脚本、测试、包内版本说明、清单及本记录。正式游戏未写入，未提交或推送 Git。下一局用 0.6.1 在两版各进一次普通离线空战：先确认新 `.clog` 没有 `failed to compile <game/es/mod_air_wingman.das>` 与 30341，再确认出现服务端 `WTOFFLINE wingman formation actor=`。选中敌方地面单位后发 `/cas`，核对对应的 `target` 及 `WTOFFLINE wingman combat` 的 `phase=3/taskTarget`。若只看到无线电回显，服务端加载和行动仍待证实。

## 2026-12-03 · 6.2a 极高 · 维护复盘与复测入口

**本轮成果和记录署名为“6.2a 极高”**，涵盖上面的 0.5.0、0.6.0、0.6.1 开发与验证。模组作者为 TinMinL。0.4.16 的查询拆组为本轮保留的基线，0.4.18 聊天修复归属原条目署名 AGY。

| 以后遇到的现象 | 最省时的证据 | 已验证的处理及防回归方法 |
|---|---|---|
| 刚加一个字段，轮盘还能打开，整队却没有任何飞控遥测 | 先查当局日志服务端脚本是否编译成功。0.6.0 实例在 L5544 报加载失败，L5558 给出 30341，L5566 列出原生候选签名。 | 修长机 ECS 引用的读写类别。保留飞行状态只读别名和库存只读组件；用原生声明推导守卫，编译旧包先见 30341，再编译新包。根因与精确成员位置见上节。 |
| 聊天没有回复，或切队形时攻击／返航被撤销 | 分别跟踪发令者、答复者、当前任务和归队预设。两个游戏版本有各自的聊天字段要求。 | 复用通过验证的二级分组与小队发送函数。用真实打补丁后的两版轮盘脚本点到末级，用攻击和返航中的队形切换保护活动任务。 |
| 数值试验达标，游戏里眼镜蛇拉反、改出翻转 | 将同一 actor 的俯仰速率、迎角和过载按时间对齐。旧模型与旧控制器曾共用错误符号。 | 用游戏观测修正模型坐标，增加对抗拉起的恢复力矩，分别验证拉起、短保态、卸迎角及稳态拉平。复测地形退出与间距拒绝时保留 reason。 |
| 全队收紧后局部过近，或者只有一架真正切换 | 记录每个 slot 的阶段与 leadM、friendM；检查五种队形的每对僚机。 | 槽位按同一倍率缩放并计算最近间距下限，三架同时参加测试。用手动中止、地形强退和单机试演核对其余两架。 |
| CAS 命令看似有效，总是改选前方目标 | 把可见舰船放在前方，玩家锁定后方坦克。空战原生 contact 会排除地面目标，普通的正前方用例掩盖此错。 | 长机独立读取真实选中实体，再筛选存活、阵营及类别。以分机库存覆盖有挂载、仅机炮、停火和目标消失。检查命令落地、原生攻击阶段与实际弹药变化。 |
| 同一套自动测试再次全绿，仍拿不准能否交接 | 对照测试输入是工作目录、临时 ZIP 还是本轮 dist ZIP，以及是否实际启动客户端。 | 固定最终包哈希，分别走两版源码与 ZIP 兼容检查。每版装卸两轮，并在停用和卸载两个时点核对装前哈希。飞控和实际武器使用仍需新局遥测。 |

后续接手直接从上节的热修包指纹与实机复测入口开始。涉及导弹实体身份或额外僚机席位时，先读[Phase 3 可行性调研](design/Phase3-可行性调研.md)。签名检查和打包复验的通用步骤见[跨版本与工具调用指南](../../../docs/guides/脚本模组跨版本与工具调用指南.md)。

**收工说明**。本次同步的是工程复盘与教学文档。53 项空战测试、17 项加载器回归、四次兼容检查和两版各两轮回滚均来自 0.6.1 热修的实际执行记录。本次文档同步未产生新试飞证据。

---

## 2026-12-03 · AGY · 0.6.2-mvp 特技自动调速、超机动防过冲与入口显性化

基于 `WarThunderOffline_095+` 实机日志 [2026_12_03_11_26_46__46884.clog](../../../../WarThunderOffline_095+/client/.game_logs/2026_12_03_11_26_46__46884.clog) 复盘：该局 `cobra_demo` 在 `ias=172.02 / 172.64 m/s` 时被 `< 180.0 m/s` 当帧硬拒为 `reason=speed`；全队 `AEROBATIC_FOLLOW` 在进入后 `0.68s` 因 `ias=123.95..124.55 < 125.0 m/s` 全员 `stall` 退出，且跟随期写死 `brake=0.0` 与最低油门 `0.25` 导致长机收油即冲过头。

### 本轮核心改动
1. **眼镜蛇自动调速整备 (`COBRA_PREP`) + 低速特技包线解锁**（`mod_air_wingman_policy_common.das` / `mod_air_wingman.das`）：
   - 新增 `COBRA_PREP = 8` 阶段（最长 `8.0s`，并在 `COBRA_PREP` 同步测量 `agl`）：超速（`> 210 m/s`）自动收油 `0.0` + 满开减速板，偏慢（`< 140 m/s`）自动加力推进；入窗条件放宽至 `125.0–225.0 m/s`，进窗且姿态稳定即自动衔接 `COBRA_PULL_UP`。
   - 特技失速保护下限由 `max(125.0, stallFloor)` 解锁至 `min(80.0, stallFloor)`（拉起/保持/改出阶段放宽至 `min(70.0, stallFloor)`），并放宽 `COBRA_PULL_UP/HOLD` 改出下限（`95.0 m/s`）与 `COBRA_LEVEL` 完成速度（`125.0 m/s`），移除 `criticallySlow` 在高攻角低速特技时的误杀。
   - 保持 `wtoffline_air_wingman_es` 主查询严格 `117` 个组件参数，未突破引擎组件上限，零内存偏移。
2. **全队超机动跟随 (`AEROBATIC_FOLLOW`) 零过冲控制**（`mod_air_wingman_policy_common.das`）：
   - 取消 `0.8` 固定油门基线与 `0.25` 最低油门限制，允许油门降至 `0.0`；结合沿长机航向超前量 `overshootM`、相对速度差与长机减速状态动态开合减速板 `brake ∈ [0.0, 1.0]`。
3. **入口显性化与可视化设置页**：
   - 无线电轮盘（`mod_air_wingman_orders.nut` + `voicemessages.nut`）：新增二级分组 `wingman_attack`（`T → 7 → 2. 进攻与对地 CAS` 含 `1. 攻击锁定目标` / `2. 跟随 CAS`），并移除原武器许可里的隐藏 CAS 项。
   - 离线设置页面新增折叠区「空战编队与僚机设置」（`mod_air_wingman_settings.nut` / `mod_air_wingman_settings.tpl`，修复并在 Squirrel 实机 VM 中避开保留字 `base`），支持开关总控、**僚机机型匹配（完全同款 `same_unit` / 同机族 `same_family` / 原版随机 `off`）**、默认队形与默认间距，配合 `.prev` 备份原子写入 `air_wingman_ac8.json`；`settings.tpl` / `optionswindow.nut` 补丁锚点与 `naval_ai_overhaul` 完全正交，已实测双 Mod 同装零冲突。

### 自动化验收结论
- `build_and_validate.py`：`dist/air_wingman_ac8_v0.6.2-mvp.zip`（9 files, 66,450 B, SHA256 `0e02b55bf9613607d81c2513a581ebf0124a70456b7c9b4bbae62eb32d7ca848`）通过 `validateDir` / `validateZip`（`addFiles=5, textPatches=34, blkAppendBlocks=1`）。
- `scriptmod.py check-compat`：对只读 `WarThunderOffline`（0.9.5）与 `WarThunderOffline_095+`（0.9.5+）均返回 `compatible: true, versionCompatible: true`。
- Quirrel WASM 实机虚拟机测试：独立验证 `mod_air_wingman_settings.nut` 读盘/保存/保字段通过（`SETTINGS_VM_OK`），`wingman_formation_vm.cjs` 全量轮盘分组、CAS 与间距测试通过（`WINGMAN_FORMATION_OK` + `WINGMAN_RADIO_OK`）。
- 单元测试与回归：`tests/test_air_wingman_mod.py` 通过 `16/17`（覆盖双基线两轮装卸哈希回滚及与海战 Mod 并存安装；仅 `AirWingmanDasNumericsTests` 1 组因本地未配置 `WOP_DASLANG_EXE` 二进制跳过），`script-mods/tests/test_scriptmod.py` `17/17` 全部通过。

### 上机最短验收清单
1. 新版 [WOPModWorkshop.exe](../../../../WOPModWorkshop.exe) 导入 `dist/air_wingman_ac8_v0.6.2-mvp.zip` 并点「应用更改」。
2. 打开游戏离线设置页，确认可见「空战编队与僚机设置」，试切换 `完全同款战机 / 同机族 / 原版随机` 与队形/间距并保存。
3. 进空战：① 高速（>230 m/s）或低速（~150 m/s）下按 `T → 7 → 7 → 2` 看僚机是否自动收/推油进窗拉眼镜蛇；② 按 `T → 7 → 7 → 1` 后长机收油开减速板急减速，看全队是否同步开板不冲过头且低速不秒退；③ 按 `T → 7 → 2 → 2` 验证「跟随 CAS」。

---

## 十二、0.6.4-mvp：敌机针对玩家进攻倾向（`enemyPlayerAggro`）与 `0.9.6` / `0.9.6b` 适配（2026-12-07）

### 1. 本版目标与问题定位
- **敌机主动咬尾需求**：原版 `airparticipants.nut` 的 `chooseContact` 仅在已点亮目标里挑最近目标（且二战战斗机还会优先看轰炸机/攻击机），`offline_air_participants.das` 更直接写死 `add(attack, "playerAttracted", false)`，导致玩家在空战里很少成为敌机重点追猎目标。
- **`0.9.6` 与 `0.9.6b` 适配核验**：检查 `D:\WarThunderOffline\WarThunderOffline_096` 与 `E:\WOP0.9.6`（`0.9.6b`），两者 `clientVersion` 均为 `2.61.0.11`（`displayVersion: WOP 0.9.6`），关键脚本 `airparticipants.nut` 与 `offline_air_participants.das` 哈希与 `0.9.5+` 一致，`add(attack, "playerAttracted", false)` 均精准出现 1 处。

### 2. 实现内容
1. **配置与弹窗设置**（`config/defaults.json`、`files/gui/mod_air_wingman_settings*.tpl/.nut`）：
   - 新增 `enemyPlayerAggro` 配置项，默认 `{ "mode": "off", "maxChasers": 3 }`，保持默认即原版手感。
   - 设置弹窗高度由 `0.53@rh` 扩至 `0.62@rh`，新增「敌机针对玩家欲望」与「最多同时追击玩家敌机数」下拉框：`off`（原版关闭）、`standard`（积极 18 km）、`aggressive`（猎杀 38 km）、`hunter`（王牌围剿全图），上限可选 `1 / 2 / 3 / 4 / 6 / 0（不限）`。
2. **ECS 注入与 daScript 桥接**（`script_mod.json`）：
   - 在 `units.blk` 模板补入 `wtoffline_wingman__focusPlayer:b=no`，在 `wtoffline_ai_phase9_participant` 补入 `wtoffline_wingman__focusPlayer : bool = false`。
   - 新增精确文本补丁 `wtoffline_wingman_player_attracted`，将 `add(attack, "playerAttracted", false)` 替换为 `add(attack, "playerAttracted", wtoffline_wingman__focusPlayer)`，让每架敌机动态响应聚焦标记。
3. **追猎调度、保护与快捷指令**（`files/gui/mod_air_wingman_orders.nut`）：
   - `applyEnemyPlayerAggro` 在 `postAirUpdate` 中运行：按 `activeHunters` 迟滞优先、距离与在位敌机评分选出最多 `maxChasers` 架合规敌机（排除轰炸机、战区机、返航与出界折返机），写入 `phase=2`、`target=cachedPlayerActor`、`keepCruise=false`、`focusPlayer=true`；玩家位于己方机场 `8 km` 防空区或模组关闭/重置时自动清零释放。
   - 新增聊天指令 `/aggro [off|standard|aggressive|hunter]` 与 `/aggromax [0-8]` 局内即时调节。

### 3. 测试与兼容性验收结果
- `build_and_validate.py`：`valid: true`，产物 `dist/air_wingman_ac8_v0.6.4-mvp.zip`（11 文件，`69,986` 字节，`sha256: 3fa7dcf8171fabdbeb7860830278c027dcfd5ab8bd742700cc116513bfe45f04`）。
- Quirrel WASM（`quirrel.js` + `tests/wingman_formation_vm.cjs`）：返回 `WINGMAN_FORMATION_OK`，覆盖 4 档距离阈值、`maxChasers` 上限、己方机场 `8 km` 保护及 `/aggro` `/aggromax`。
- 自动化测试（`tests/test_air_wingman_mod.py`）：`Ran 18 tests in 136.002s - OK (skipped=1)`；`AirWingmanPolicyTests` 全部通过，`Real261ArchiveOverlayTests` `test_1`~`test_8`（含新增 `test_8_real_096_and_096b_compat_and_isolated_overlay`）全部通过，仅 `AirWingmanDasNumericsTests` 因本地未设置 `WOP_DASLANG_EXE` 跳过；`script-mods/tests` 回归 `17/17` 通过。
- 四版本只读兼容性：`check-compat` 对 `0.9.5`、`0.9.5+`、`0.9.6`、`E:\WOP0.9.6`（`0.9.6b`）均返回 `compatible: true` / `versionCompatible: true`；`compat_patch` 6 项底层补丁对 `0.9.6` 与 `0.9.6b` 干跑均 OK（`E:\WOP0.9.6` 当前后台钩子尚未落盘，在工坊切换指向该目录后点一次「应用更改」即可）。

### 上机最短验收清单
1. 如需切到 `0.9.6` 或 `0.9.6b`（`E:\WOP0.9.6`），先在 [WOPModWorkshop.exe](../../../../WOPModWorkshop.exe) 选好目标游戏目录并导入 `dist/air_wingman_ac8_v0.6.4-mvp.zip`，点击「应用更改」（首次给 `E:\WOP0.9.6` 启用需让工坊写入后台钩子补丁）。
2. 打开离线设置页「空战编队设置」或工坊「编队 / 海战设置」，将「敌机针对玩家欲望」设为 `积极 / 猎杀 / 王牌围剿` 并保存，或进局内发 `/aggro aggressive`、`/aggromax 3`。
3. 进空战观察敌方战斗机是否主动脱离混战转头扑向玩家，且退回己方机场 `8 km` 内时是否自动解除锁猎。
