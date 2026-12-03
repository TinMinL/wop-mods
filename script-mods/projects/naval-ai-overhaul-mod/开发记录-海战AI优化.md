# 海战 AI 优化重构开发记录

> 源码位置：[script-mods/projects/naval-ai-overhaul-mod/](package/naval_ai_overhaul/README.md)  
> 模组 ID：`naval_ai_overhaul`  
> 当前公开源码 **0.2.7-mvp**。开发复盘至 **0.4.1-mvp**（6.2a极高），热修版实机待验。
> 目标游戏范围：`>=2.61.0.0 <3.0.0`（已在 WOP `0.9.5` / `0.9.5+` 双基线通过只读 `check-compat`，`2.61.0.11` 全套单测通过，实机对局待验）  
> 兼容规范：[兼容性与跨版本适配规范.md](../../兼容性与跨版本适配规范.md)  
> 装载底座：[scriptmod.py](../../scriptmod.py)  
> 最后更新　2026-12-03

---

## 0. 当前状态与基线

- **0.2.7 候选包**已通过 15 项海战自测、16 项加载器测试和 2.61.0.11 的目录及 ZIP 基线检查。实机首生、重生和日志待验，见本页末尾的 2026-11-28 条目。
- **0.2.6 历史阶段（Phase 2 #1 `ammoPolicy`）**：第三轮实机（`0.2.5-mvp`，`2026_11_27_18_53_50__28316.clog`）验证 **0 报错**、`mixedRoster`（BR 8.7：快艇 4 / 驱逐 6 / 巡洋 7 / 主力 6）、26 次 `unstuck` 全数仅发生在 `nearShallow=true` 近岸浅滩、深水零误触、270 次避浅与 151 次损管正常运行后；`0.2.6-mvp` 完成 `2.61.0.11` 海战 AI 弹药链路调研、局内切弹 API 边界核查与开局/重生 `ammoPolicy` 分舰种配弹落地（14 项海战单测/E2E、`16` 项加载器回归、`check-compat` 目录/ZIP 与打包均通过；未直写真实游戏目录）。
- **0.2.4 / 0.2.5 历史阶段**：`0.2.4-mvp` 完成 Codex 审校“深水交战 vs 近岸受阻”五判据收口与对照验证；GPT 在 `0.2.5-mvp` 修复了 `wtoffline_naval_has_direct_gunnery_target` 的 `rayhit_normalized` 局部方向向量传参并在实机通过。
- **只读基线档案指纹（2026-11-27 从 `baseline\2.61.0.11` 核对一致）**：
  - `game.vromfs.bin`：`1efc0f2d39964ded0dc31305ee17420dddbb6ee35978137aa56a32a941cde38e`（`1.84 MB`，`1134` 个成员）
  - `gui.vromfs.bin`：`9167c9b2fd23d951c41051b8e259cbd1e94427341e2c59719ee4b23eafafb697`（`10.84 MB`，`3252` 个成员）
  - `base-aces.vromfs.bin`：`991386fac0456acffce038b0e6132d80c6f64adf5f4ee0fb432ef4592fb870c9`（`20.54 MB`，`26028` 个成员；规避带管理员 ACL 的 `client/aces.vromfs.bin`）

---

## 0.5 Phase 2 #1（`v0.2.6-mvp`）：海战 AI 弹药链路调研、API 边界与 `ammoPolicy` 设计

### A. 为什么 2.61 原版海战 AI 默认全打 HE（实查证据）
1. **炮表默认弹种就是高爆弹**：解包真实 `2.61.0.11` `base-aces.vromfs.bin` 舰炮 BLK（例如大和 `460mm_45_type_94_naval_user_cannon.blk`、衣阿华 `406mm_50_mk7`、得梅因 `203mm`、亚特兰大 `127mm`、岛风 `127mm`、Pr.1124 `76mm`），顶层默认 `"bullet"` 块全都是 `"bulletType":t = "he_frag_tank"`，而穿甲弹（`460mm_jp_type91_navy_apc` / `406mm_us_mk8_mod6_navy_apcbc` / `127mm_usa_mk46_special_common_sap`）放在解锁改装子块里。
2. **`missionbuilder.nut:244` 与 `aidirector.nut:524` 仅对陆战配弹**：`missionbuilder.nut` 与 `aidirector.nut` 只在 `mode.group == "army"` 时调用 `botammo.nut.apply(...)`；且 `botammo.nut:15` 显式校验 `!unit.isTank()` 直接返回空数组。海战 AI 开局和重生虽然携带 `applyAllMods = true` 与全额 `bulletsCount0..3 = 1000`，却从未写入 `bullets{i}` 与 `bulletsWeapon{i}`，导致整局只能按默认股票 HE 开火。

### B. 局内按目标动态切换弹种（`ap`/`he`）的 2.61 API 边界声明
- 实查 `2.61.0.11` `game.vromfs.bin`、`base-aces.vromfs.bin/gamedata/ai/ailist.blk` 与 `aces.exe` 导出符号：
  1. `Weapon` daScript 绑定（`0xbf4000..0xc12000`）仅暴露只读弹种检查（`currentBulletSet`、`properties.bulletSets`、`check_weapons_have_same_bullets`）和 `start_reloading_gun` / `requestRecalcReloadTime`，**不存在 `setNextBulletType` / `selectBulletSet` / `change_bullet_type_for_set` 等 AI 可调用函数**；
  2. `ailist.blk` 的 `shipBot` 与所有行为树节点中**没有任何切换炮弹类型的节点**；
  3. Squirrel 的 `changeBulletType`（`0x1870ad2`）属于本地玩家 HUD/键鼠控制接口（依赖本地控制载具 `getVehicleControlsState`），无法对服务端 AI 实体寻址切弹。
- **工程结论（零偏移诚实方案）**：2.61.0.11 脚本层无法在不碰内存偏移前提下在战斗中逐发切换弹种；最合规、跨版本稳健的解决路径是在 **开局（`missionbuilder.nut`）与每次重生（`aidirector.nut`）** 利用原版 `bulletsInfo.nut` + `calculate_tank_bullet_parameters` 为各舰种各炮位自动优选最匹配的首选弹种并写入 `bullets{i}` / `bulletsWeapon{i}` / `bulletsCount{i}`。

### C. `v0.2.6-mvp` 实现与真实舰炮实测结果
- **`config/defaults.json` 新增 `ammoPolicy`**（支持 2s 热开关与按舰种调优）：
  - `enabled: true`
  - `battleshipPrimary: "ap_first"`（AP/APC/APCBC > SAP > HE > VT HE）
  - `cruiserPrimary: "ap_or_sap"`（AP / SAP 并重优先）
  - `aaCruiserPrimary: "sap_or_he_vt"` & `secondaryMode: "sap_or_he_vt"`（SAP > VT近炸 > 触爆HE > AP）
  - `destroyerPrimary: "sap_or_he"`（SAP > 触爆HE > VT > AP）
  - `boatPrimary: "he_or_aphe"`（HE > SAP > APHE > 纯固AP）
  - `aaBeltMode: "he_or_universal"`（按防空弹链 `heRatio` + 混装穿甲占比打分，拒绝纯固 AP 弹链）
- **`files/gui/mod_naval_ai.nut` 新增**：`classifyBulletTypes`、`scoreNavalShellCandidate`（采用 `5000/4000/3000/2000/1000` 严格大档差 + 封顶穿深/装药次级平局决胜，杜绝低优弹高穿深反超）、`chooseNavalAmmo`（按主口径 `>=92%` / 副炮 / `<58mm` 或 `isBulletBelt` 弹链自动分槽）与 `applyNavalAmmo`（清理残余槽位并写入紧凑 `bullets{i}` + `bulletsWeapon{i}` + 容量足额 `bulletsCount{i}`），并新增 2 处跨版本 `insert_after` 补丁接入 `missionbuilder.nut`（#2）与 `aidirector.nut`（#10）。
- **验证成果**：
  - 海战单元测试新增 `test_naval_ammo_policy_selection_against_real_261_ships`，直接解包真实 `2.61.0.11` 炮表实证：大和 460mm 优选 `460mm_jp_type91_navy_apc`（`apcbc_tank`）、衣阿华 406mm 优选 `406mm_us_mk8_mod6_navy_apcbc`（`apcbc_tank`）、亚特兰大 127mm 优选 `special_common_tank`、岛风 127mm 保留触爆 `he_frag_tank`、Pr.1124 76mm 优选 `he_frag_tank`、九六式 25mm 防空炮优选 `25mm_type96_naval_incendiary`。
  - **全套测试与校验（2026-11-27）**：
    - `tools/build_and_validate.py`：`validateDir.valid = true`、`validateZip.valid = true`（`version = "0.2.6-mvp"`, `textPatches = 14`, `addFiles = 3`, `blkAppendBlocks = 1`）。
    - `projects/naval-ai-overhaul-mod/tests`：**`Ran 14 tests in 31.319s -> OK`**。
    - `wop-script-mod-loader/tests`：**`Ran 16 tests in 6.462s -> OK`**。
    - `scriptmod.py --root D:\WarThunderOffline\WarThunderOffline check-compat`（目录与 ZIP）：均为 **`"compatible": true`**、`"versionCompatible": true`、`14/14` `matchedAnchorIndex: 0`。
    - `scriptmod.py --root D:\WarThunderOffline\WarThunderOffline verify`：**`"verified": true`、`baselineOk: true`**（本轮未改写任何游戏目录文件）。
    - **唯一分发包**：`D:\WarThunderOffline\wop-script-mod-loader\projects\naval-ai-overhaul-mod\dist\naval_ai_overhaul_v0.2.6-mvp.zip`（`7` 文件，`27,079` 字节，SHA256：`cb88691635bf9e1a1b6fad3e3fb21062a73d94387fc5e83703cadd7d4b4be666`；旧 ZIP 已清理）。

---

## 1. `v0.2.4-mvp` 审校收口与第二轮实机取证（`2026_11_27_16_37_12__46448.clog`）

### 1.1 Codex 审校收口：区分“有航行目标却被阻卡死”与“深水主动停船/慢速炮战”
在 `v0.2.3-mvp` 基础上结合对上一轮 15 次 `unstuck`（其中 14 次在 119~264m 深水）的审校复盘，`v0.2.4-mvp` 进一步补齐 **5 信号联合判据**（详见 [design/总体设计与实机探针清单.md](design/总体设计与实机探针清单.md) 第 5 节）：
1. **浅滩与地形遮挡实测**：`minSurroundingDepth < max(safeDepth * 3, 20m)`（250m 四向探深最小值）或前向/目标向 `140m` 水平 `rayhit_normalized` 命中岛屿/建筑（`terrainBlocked`）；
2. **活跃航行目标与到点判据**：`hasActiveGoal` 为假（无航行指令）或已进入目标球半径（主力/巡洋 `450m`、驱逐/快艇 `220m`）时深水绝不触发脱困；
3. **深水交战持炮状态（`inDeepCombat`）**：新增 `wtoffline_naval_combat_es` 监听原生 `EventUnitDamage`（双方同时续期 `lastCombatAt`，默认持续 `combatHoldSec = 35s`），并辅以 `wtoffline_naval_has_direct_gunnery_target`（分舰种主炮射程内直瞄通视未受地形遮挡的敌舰），深水交战期间 **重置停滞计时、零强转舵**，彻底保护战列舰侧舷炮击姿势；
4. **深水维修与慢速巡航降权**：深水修船/抽水时暂停计时；航速 `>= 0.8 m/s` 慢航按 `0.25x` 慢速累计且不会作为纯零速死卡触发；
5. **非交战真死卡兜底窗上调至 `60s`**（冷却 `45 -> 60 -> 75s`，柔和 `±60°` 向深水微调），仅真近岸/撞岛 `kind=1` 维持 `20s` 快响应脱困。

- **单测双对照组实证**（`test_deep_water_gunnery_hold_vs_coastal_terrain_stuck_contrast`）：
  - **对照 A（深水停船/慢航交战 + 无航点）**：水深 `185m`、`speed=0`、`inDeepCombat=true` 连续模拟 120s **触发 0 次 `unstuck`**；无活跃目标与 `1.5m/s` 慢航同样 **0 触发**；
  - **对照 B（近岸浅滩 / 陡岸地形遮挡 + 有活跃航点）**：`7.5m` 浅滩及 `40m` 深水峭壁 `terrainBlocked=true` 场景即使处于交火下仍在 `t=20s` 准确触发 `NAVAL_STUCK_TERRAIN`（`kind=1`），冷却退避 `15s -> 28s` 并在脱离岛礁后清零连卡计数。

### 1.2 第二轮实机取证与历史变更基线（`2026_11_27_16_37_12__46448.clog`）

第二轮实机黑匣子（99,965 行，`ERRORS: 0`）已实证：**39 条 `WTOFFLINE naval AI initialized`**（开局 31 + 重生 8）、**378 条 `WTOFFLINE naval DC`**（全部单线仲裁 `proc=0/2`）、**16 条 `WTOFFLINE naval respawn`**、开火与重生移动均已正常工作；同时精确定位出 3 项问题与 `mixedRoster` 需求：

| 问题 / 需求 | 实机日志与源码 / 二进制定位根因 | `v0.2.3-mvp` 解决方案 |
|---|---|---|
| **1. 深水慢船炮击/到点待命误触 20s 脱困** | 日志实测 `ally_13`（水深 `135~263 m`）在 `t=713.33..854.93` 每隔 ~20.2s 连续触发 8 次 `unstuck`、`enemy_4`（水深 `118~156 m`）连续触发 6 次；根因是 `naval_stuck_evaluate` 未区分水深、目标区到达状态、修复状态，且固定 `12s` 冷却并来回翻转 `unstuckSide` | 新增 `naval_evaluate_stall` / `naval_choose_unstuck_direction` / `naval_arrival_radius`：1) 深水已到达目标球区（主力舰 `450m` / 驱逐快艇 `220m`）重置计时不判卡；2) 深水维修/抽水时暂停计时；3) 区分浅滩受阻（`minSurroundingDepth < max(safe*3, 20m)`，20s 窗 + `15→28→41→60s` 退避）与深水真停滞（50s 窗 + 低频 `±60°` 微调，航速 `>= 1.8m/s` 慢速炮战仅按 `0.25x` 计窗）；4) 连续移动正常后清零 `consecutiveStucks` |
| **2. 重生后 3D 头顶名牌仍变舰船名（计分板/播报正常）** | 对 `2.61.0.11` `aces.exe` 与 VROMFS 只读逆向证实：<br>• 首生经 `actor.props.uniqueName` -> `unit_init_params`（`setting__uniqueName` `0x116e1c6`）-> `create_unit__construction`（`0x41f700`）写入自定义名；<br>• 重生调用 `call_mission_action("changeUnit", blk)`（`0x12418e0..0x1242a9b`），该函数**从不解析 `props.uniqueName` 或 `uniqueName`**，而 `ship` 模板带 `unit__reCreateOnRespawn:b=yes` 导致重建实体 `uniqueName` 置空；<br>• `unitSetProperties` 无此字段、`Unit` daScript 绑定无 setter、`setting__uniqueName`（FNV hash `0x37d5a961`）无 `on_appear` 系统消费 | 确认为 **C++ `changeUnit` 引擎边界**（严格遵守零偏移、零 `.exe` 版本锁规范，不绕过安全红线）；保留 `request.props.uniqueName` 向前兼容，并确保 `mixedRoster` 下 `bot.unit` 与 `activeBattle.botPlan` 全链路同步，维持计分板、`botidentity.nut:registerTitle` 军衔头衔与舰种副标题行一致显示 |
| **3. 局内诊断更直观可观** | 默认 `inGameChatReport: false` 不干扰游玩；开启后单一高频 `dc` 播报易占用全域 `8s` 冷却窗口挤掉导航/重生提示 | `minReportIntervalSec` 调优为 `6.0s`，`emitDiagChat` 增加分类独立冷却（`roster:12s / dc:8s / nav:6s / respawn:4s`）与舰种短标签（`[快艇]/[驱逐]/[防空巡]/[巡洋]/[主力]`），并接入 `shallowCount` 与混编开局摘要 `reportRoster` |
| **4. 新增 `mixedRoster` 多舰种混编出击** | 原版顶级海战 `botPlan` 32 名 AI 全选 `tier=5` 战列/战巡（清一色 `naval_flank_*` + `speed=42`），无法看出快艇抢点、驱逐支援与主力舰外侧炮战分工 | 在 `defaults.json` 新增 `mixedRoster`（默认开启，可随时改 `false` 退回原版，配 `ratios: boat 0.15 / destroyer 0.25 / cruiser 0.30 / battleship 0.30`、按房权重自动分层解锁、同国优先、`applyToRespawns` 多舰种轮换）；从只读 `unit-catalog.json` + `hidden-vehicle-pool.json` + `wpcost` 严格过滤可玩 `inShop` 舰船（排除 `masterUnit`/`slaveUnits`/箱车/`exp_naval_ferry_barge`，保留海岸快艇浅水泊位安全约束）；通过 `missionbuilder.nut:configure` + `profile.nut`（函数内懒加载同步 `snapshot`）保证战局/计分板/击杀归属/重生完全一致 |

---

## 2. `v0.2.2-mvp` 与 `v0.2.1-mvp` 历史修复记录（归档保留）

### 2.1 `v0.2.2-mvp` 启动报错排查（`2026_11_27_16_23_09__45432.clog`）
- **好消息（L6713）**：`v0.2.1-mvp` 修复 `Unit const?` / `WarShipModel const?` 后，`game/es/mod_naval_ai.das` 已实现 **41 ms 零报错编译加载**。
- **黑屏根因（L2496）**：`scripts/offline/mod_naval_ai.nut` 第 452 行诊断分支误写了 Python/daScript 关键字 `elif`，触发 `Squirrel compile error: ... ERROR: Unknown variable [elif]`，级联阻塞登录界面的 `.nut` 引用。
- **修复与防复发**：
  1. 将 `mod_naval_ai.nut` 第 452 行改为 Quirrel 合法关键字 `else if`，并全文扫描 469 行（确认零其他 `True/False/None/def/pass/lambda/elif` 误写，圆/花/方括号 `213/52/59` 全部严格闭合）；
  2. 在 `tests/test_naval_ai_overhaul.py` 增设静态正则与括号配对守卫，彻底封死同类语法回退。

### 1.2 `v0.2.1-mvp` 首次实机日志复盘与 5 项行为修复（`2026_11_27_15_25_58__35008.clog`）

对照 `2026_11_27_15_25_58__35008.clog` 与 `Save\111\native-ai-*.blk` 实测证据，5 项现象的精确根因与修复如下：

| 现象 | 实机日志 / 源码定位根因 | 本次修复措施 |
|---|---|---|
| **总根因：`mod_naval_ai.das` 未编译运行** | `.clog` L5752–5790 报 `error[30341]`：`wtoffline_naval_is_delayed_unit` / `wtoffline_naval_ship_incapacitated` 参数声明为 `Unit?` / `WarShipModel?`，但 ECS 只读 `UnitRef` 传入 `Unit const?` / `WarShipModel const?`，导致整份服务端 `mod_naval_ai.das` 编译失败，动态占点分流、20s 脱困、250m 避浅、重生重挂树与自动损管全部未启动（`require daslib/type_traits` 与 `static_if` 本身零报错） | 全部 5 个 `static_if` 包装函数形参改为 `Unit const?` 与 `WarShipModel const?`，并在单测加入防回退断言 |
| **1. 不再扎堆中点但分流体感弱** | 除 `mod_naval_ai.das` 未生效外，本次 `jp_battleship_yamato` 为 `rank=23` 全战列局（31 名 AI 全为 Tier 5 战列/战巡），且原有侧翼间距 `2400m / 3 桶 × 750m` 与航速差偏小 | 修复 `mod_naval_ai.das` 动态分流生效；巡洋/战列航速调整为 `68/60/52/52/42 km/h`，战列侧翼拉开至 `standoff = 3000m`（5 桶 × `900m`），防空巡洋 `2200m`，重巡 `1700m` |
| **2. AI 几乎不开火** | `missionbuilder.nut:233-235` 开局会清掉模板自带的 `unitAttackTarget`；而 `mod_naval_ai` 开局、重生 `-naval.blk` 及服务端均未下发 `unitAttackTarget`（针对 `bot_air_targets_enemy` / `bot_air_targets_ally`），且也未显式补齐 `attack_type = "fire_at_will"`、`useAuxWeapon = true` 与 `set_unit_attack_type` | 1) `applyStartProperties`、`buildRespawnActions`、`wtoffline_naval_apply_properties` 补齐 `useAuxWeapon = true`、`attack_type = "fire_at_will"` 与提高 `effShootingRate`；2) `addStartOrders`、`buildRespawnActions` 与 `mod_naval_ai.das`（配合 `set_unit_attack_type(unit, "fire_at_will")`）在行为树和移动之后追加 `unitAttackTarget(target = bot_air_targets_enemy / bot_air_targets_ally, fireRandom = true)` |
| **3. 重生后场景名变回舰船名（计分板正常）** | `missionbuilder.nut:267` 开局给 `actor.props.uniqueName` 写了 `botidentity.markerName(...)`，但 WOP 上游 `aidirector.nut:504-517` 构造 `changeUnit` 重生 `.blk` 时漏写 `request.props.uniqueName`（已在 `Save\111\native-ai-*.blk` 核实缺该字段） | 在 `aidirector.nut` 仅针对 `["ships", "boats"]` 追加 `modNavalAi.applyRespawnRequest(request, next, current)`，写入 `request.props.uniqueName = identity.markerName(...)` 与 `request.props.attack_type = "fire_at_will"` |
| **4. 损管仲裁与脱困局内难见** | `mod_naval_ai.das` 编译失败未运行，且此前仅打控制台 `.clog` 无局内播报 | 在 `config/defaults.json` 新增默认关闭的 `diagnostics` 段（`inGameChatReport: false`, `minReportIntervalSec: 8.0`），热开启后在 `mod_naval_ai.nut:tick` 通过 `mpChatModel.onOfflineMessage` 低频播报损管切换/20s脱困/250m避浅/重生接管 |
| **5. 炮弹看似水平飞行未随抛物线俯仰** | 已核实完全属于 **2.61.0.11 原版客户端物理/渲染表现**；本模组不改动任何武器/炮弹/弹道文件（且首测时 `.das` 根本未编译），不作越界修改 | 保持原版弹道与炮弹表现不动 |

---

## 2. 修改 / 新增文件与跨版本补丁锚点

全部交付代码封装在 `package/naval_ai_overhaul/`，由 `script_mod.json`（`schemaVersion: 1`, `version: "0.2.4-mvp"`, `clientVersion: ">=2.61.0.0 <3.0.0"`, `priority: 110`）统一声明：

### 2.1 运行时配置模板（`runtimeConfig`）
- `config/defaults.json` -> 部署为 `work/mod-runtime/script-mods/naval_ai_overhaul.json`
- 核心段：
  - `enabled`: `true`、`useShipBotBehTree`: `true`、`behTreeName`: `"offlineShipBot"`（可热切回 `"shipBot"`）、`fixRespawnOrders`: `true`、`enableAutoDamageControl`: `true`
  - `damageControlPolicy`: `priorityOrder: ["unwatering", "extinguish", "repair"]`、`avoidTriplePenaltyOverlap: true`、`checkIntervalSec: 1.0`
  - `classRoleSplit`: `boatsPreferNearestCap` / `destroyersSupportCaps` / `capitalShipsPreferDeepWaterFlank` / `aaCruisersKeepAirDefense`（均为 `true`）
  - `navigationSafety`: `stuckWindowSec: 20.0`、`deepWaterStuckWindowSec: 60.0`、`combatHoldSec: 35.0`、`deepWaterThresholdMeters: 20.0`、`stuckMinMoveMeters: 25.0`、`capitalArrivalRadiusMeters: 450.0`、`smallArrivalRadiusMeters: 220.0`、`shallowProbeLookAheadMeters: 250.0`、`minSafeWaterDepthMeters: 5.0`、`fleetColumnFormation: true`
  - `mixedRoster`: `enabled: true`、`applyToRespawns: true`、`keepSameCountry: true`、`matchBattleRatingBand: true`、`ratios: { boat: 0.15, destroyer: 0.25, cruiser: 0.30, battleship: 0.30 }`
  - `diagnostics`: `inGameChatReport: false`（默认关闭，改 `true` 2s 热生效）、`minReportIntervalSec: 6.0`、`reportRoster: true`、`reportDamageControl: true`、`reportNavigation: true`、`reportRespawn: true`

### 2.2 新增文件（`addFiles`，共 3 个）
| 目标档案 | 包内源文件 | 档案目标路径 | 职责摘要 |
|---|---|---|---|
| `game` | `files/game/mod_naval_ai_policy_common.das` | `game/es/mod_naval_ai_policy_common.das` | 纯逻辑共享模块：5 级舰种航速（`68/60/52/52/42 km/h`）与安全/到达半径、损管优先级编解码与仲裁（`naval_dc_arbitrate`）、占点分流（`naval_select_objective_index`）、水深/到点/维修感知脱困判定（`naval_evaluate_stall`、`naval_choose_unstuck_direction`）与避浅转向 |
| `game` | `files/game/mod_naval_ai.das` | `game/es/mod_naval_ai.das` | 服务端独立 ECS：使用 `Unit const?` / `WarShipModel const?` + `daslib/type_traits` `static_if` 保护 `vel`/`isShip`/`isDelayed` 等字段；`wtoffline_naval_ai_es`（挂载行为树、`unitSetProperties`、`fire_at_will`、`unitAttackTarget`、深水防误触脱困与指数退避、250m 避浅计数/日志、动态占点）与 `wtoffline_naval_damage_control_es`（驱动原生损管并实时同步 `repairing`） |
| `gui` | `files/gui/mod_naval_ai.nut` | `scripts/offline/mod_naval_ai.nut` | Squirrel 控制桥接：2s 热重载、`mixedRoster` 动态混编与重生轮换同步、5 级舰种识别、深水侧翼区 `naval_flank_*`、开局/重生 `unitAttackTarget`、分类节流局内诊断 `[海战AI诊断]` |

### 2.3 跨版本非破坏性文本补丁（`textPatches`，共 12 处，零 `replace_exact`）

全部 12 条补丁均为 `insert_after` / `insert_before`，每条都配备多候选 `anchors` 列表与 `skipIfPresent` 幂等保护，并在真实 `2.61.0.11` 档案通过 `matchedAnchorIndex == 0` 检验：

1. **`gui:scripts/offline/missionbuilder.nut`（`insert_after`，引入海战模块）**
2. **`gui:scripts/offline/missionbuilder.nut`（`insert_after`，开局建图前调用 `modNavalAi.syncActiveBattle(active)` 同步混编队列）**
3. **`gui:scripts/offline/missionbuilder.nut`（`insert_after`，外层覆盖 `speed = 30.0` 并开火属性）**
4. **`gui:scripts/offline/missionbuilder.nut`（`insert_before`，前置分流海战开局指令 + 挂 `unitAttackTarget`）**
5–7. **`gui:scripts/offline/profile.nut`（3 处 `insert_after`，分别位于 `bindAccount`、`sendNext` 成功与回退分支内 `snapshot = ...` 之后，通过函数内懒 `require` 同步 `activeBattle.botPlan`，避免顶层循环 `require` 并保持重生/计分板一致）**
8. **`gui:scripts/offline/aidirector.nut`（`insert_after`，引入海战模块）**
9. **`gui:scripts/offline/aidirector.nut`（`insert_after`，重生补全 `request.props.uniqueName` 与 `attack_type`）**
10. **`gui:scripts/offline/aidirector.nut`（`insert_before`，独立补全海战重生 `-naval.blk` 载荷）**
11. **`gui:scripts/offline/aidirector.nut`（`insert_before`，接入运行期 `tick`）**
12. **`aces:wtlibs/templates/units.blk`（`insert_after`，注入 42 个 `wtoffline_naval_ai__*` ECS 组件，含深水脱困阈值、修复态与避浅计数）**

### 2.4 行为树二进制块追加（`blkAppendBlocks`，共 1 处）
- **`aces:gamedata/ai/ailist.blk`** <- `files/aces/offline_ship_bot.blk`
- 追加第 55 个独立根块：`parallel:offlineShipBot`（保留 `findNextShipWaypoint`、`checkIfShipHasDestination`、`recalculatePathToTarget`、`findCapturePointToSail(canCapture:b=yes)`、`shipSail`、`stopShipEngine`、`sendSupportAircraft`，去掉全 `squad` 跟长机锁），**不改动任何原版行为树块**。

---

## 3. WarShipModel API 边界说明

- 严格遵守《兼容性与跨版本适配规范》铁律 1：**零内存偏移、零 `aces.exe` 版本锁**，不杜撰未核实的 C++ 火控解算函数，不修改原版乘员损管时间/速率常数，亦不破解 C++ `changeUnit`。
- 通过 `daslib/type_traits` 的 `static_if typeinfo has_field<字段>(*ptr) || typeinfo safe_has_property<字段>(*ptr)` 对 `Unit const?`、`WarShipModel const?`、`App const?` 的可选属性（`vel`、`isVeryFewCrew`、`isCoverDestroyed`、`isShip`、`usefulTotalTime`）做编译期保护。

---

## 4. 实跑测试、兼容性体检与打包 SHA256 证据

| 检查项 | 执行命令 | 实测结果 |
|---|---|---|
| 海战 13 项全量单测与 E2E 套件 | `& 'D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe' -u -B -X utf8 -m unittest discover -s 'D:\WarThunderOffline\wop-script-mod-loader\projects\naval-ai-overhaul-mod\tests' -v` | **`Ran 13 tests in 28.697s -> OK`**（新增深水交战持炮 vs 近岸浅滩/悬崖地形遮挡双对照时间线单测、深水到点/维修防误触单测、`unit-catalog.json` 7 国 4 舰种合规池与权重配额校验、`profile.nut` 防循环引用校验、模拟 `2.63.0.1` 6 处主锚点断裂回退、`skipIfPresent` 12/12 幂等、完整 `2.61.0.11` 重打包/还原与共存测试） |
| 打包与目录/ZIP 双校验 | `& 'D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe' -B -X utf8 'D:\WarThunderOffline\wop-script-mod-loader\projects\naval-ai-overhaul-mod\tools\build_and_validate.py'` | **`validateDir.valid = true`**，`version = "0.2.4-mvp"`、`clientVersion = ">=2.61.0.0 <3.0.0"`、`addFiles = 3`、`textPatches = 12`、`blkAppendBlocks = 1`；**`validateZip.valid = true`** |
| 跨版本只读体检（包目录 & ZIP） | `& 'D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe' -B -X utf8 'D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py' --root 'D:\WarThunderOffline\WarThunderOffline' check-compat <PKG_DIR / ZIP>` | 两者均返回 **`"compatible": true`**、`"versionCompatible": true`，12/12 补丁 `matchedAnchorIndex: 0`，`blkAppendBlocks` 无冲突 |
| 模组加载器回归测试 | `& 'D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe' -u -B -X utf8 -m unittest discover -s 'D:\WarThunderOffline\wop-script-mod-loader\tests' -v` | **`Ran 13 tests in 7.405s -> OK`** |
| 真实游戏目录只读完整性校验 | `& 'D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe' -B -X utf8 'D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py' --root 'D:\WarThunderOffline\WarThunderOffline' verify` | **`"verified": true`**，`"baselineOk": true`，维持用户当前启用的 `["air_wingman_ac8", "naval_ai_overhaul"]`，本轮未作任何直写 |

- **分发 ZIP 产物**：`D:\WarThunderOffline\wop-script-mod-loader\projects\naval-ai-overhaul-mod\dist\naval_ai_overhaul_v0.2.4-mvp.zip`
  - 包含文件数：`7`（`config/defaults.json`、`files/aces/offline_ship_bot.blk`、`files/game/mod_naval_ai.das`、`files/game/mod_naval_ai_policy_common.das`、`files/gui/mod_naval_ai.nut`、`README.md`、`script_mod.json`）
  - 体积：`23,894` 字节
  - **ZIP SHA256**：`9881676bd7202cfa66be18f721e8c23a9747aa6dd415896e156398de84a5e545`

---

## 5. 第三轮上机实测重点验收清单

更新并在 GUI 中重新启用 `naval_ai_overhaul_v0.2.4-mvp.zip` 后（两类对照探针与热配置诊断详细步骤见 `design/总体设计与实机探针清单.md` 第 5 节）：

1. **验证 `mixedRoster` 混编出击与各司其职**：使用顶级海战队列开局，确认双方 AI 按比例混编快艇（~15%）、驱逐（~25%）、巡洋（~30%）、战列/战巡（~30%），快艇高速直奔最近点抢点、驱逐中近线支援、主力舰外侧 `3000m` 深水侧翼拉开散阵，重生切换不同舰种后计分板与行为正常。
2. **验证深水交战 vs 近岸脱困对照组**：开启 `"inGameChatReport": true` 后，深水炮战持火/到点战列不再每隔 20s 误报 `unstuck`（`.clog` 无 `119~264m` 连刷），而近岸浅滩或撞岛 AI 在 20s 后准确弹出 `[海战AI诊断]` `搁浅/停滞脱困` 并产生 `kind=1` 日志与退避冷却。
3. **验证局内诊断播报（可选）**：将 `work\mod-runtime\script-mods\naval_ai_overhaul.json` 内 `"inGameChatReport": true`（支持 2s 热生效），小队聊天应输出 `[海战AI诊断]` 开局混编摘要、损管优先切换、避浅/脱困与重生接管提示，且不会因为单个单位修船刷屏阻塞其它提示。
4. **停用 / 回滚命令**（如排查问题需要）：
   ```powershell
   $PY = "D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe"
   $SM = "D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py"
   & $PY -X utf8 $SM disable naval_ai_overhaul
   & $PY -X utf8 $SM restore-all
   ```


## 2026-11-27 · GPT 修改（Codex）

开工记录：以 18:11 客户端的编译错误和现有热配置为起点。验收范围包括编译调用、配置升级、管理器重建与校验，并分别记录包、安装、实机证据。

本节由 GPT（Codex）接手 AGY 的 0.2.4 工作后编写。新包标识为 `naval_ai_overhaul 0.2.5-mvp`。

- 实机依据为 18:11 的 `2026_11_27_18_11_52__49724.clog`。L5588–5604 的 30341 错误定位在海战主脚本第 137 行。原调用把表达式 `delta / dLen` 作为 `rayhit_normalized` 第二个参数，2.61.0.11 的五参数绑定需要可按引用传入的方向变量。报错使整个海战主执行模块编译失败。
- GPT 修改 `files/game/mod_naval_ai.das` 中的 `wtoffline_naval_has_direct_gunnery_target`。长度小于等于 1 时直接结束本次目标回调，其余情况下先计算局部向量 `dir`，再把 `dir` 传入原五参数调用。沿用既有距离限制、遮挡掩码及返回条件。可参考引擎脚本 `game/infantry/ai/ai_combat_common.das` L93–95。后续精简时需保留方向变量和除法前的长度检查。
- GPT 同步更新 `script_mod.json`、包内 README、分发 ZIP 和版本断言。海战测试过去只提供 base aces，缺少真正的客户端 aces，旧管理器会直接跳过。两个测试环境现在都在临时目录从自身的基线或精简档生成最终档，并按实际内容设置摘要，可走管理器真实校验分支。
- 已打包并启用 `naval_ai_overhaul_v0.2.5-mvp.zip`，ZIP SHA256 为 `272c88dd669ae24cbbccfcaadf791643cb5d22435a14e1077c0c16884573a8f0`。海战 13/13 测试通过，ZIP 通过真实基线兼容检查。真实游戏脚本档案中主脚本与源文件、ZIP 逐字节一致，主脚本 SHA256 为 `e9fe4497c8e224dcac4035c4df0a0a8e65253900504cb50bc68a9579723b00dc`。
- 收工结语：用户稍后自行启动。下一轮先看此脚本编译及 `WTOFFLINE naval AI initialized`，再比较深水停船交战与近岸受阻两个场景的日志。单测和档案读回并未覆盖 0.2.5 的实机海战。

## 2026-11-28 · 0.2.7-mvp 开工

验收目标：默认放开海战 AI 首生和重生的 BR 选船范围，按舰种分配双方原版泊位，保留玩家分房、队列和泊位。只读真实 2.61.0.11，完成海战与加载器回归、目录和 ZIP 兼容检查并产出候选 ZIP。

- `mixedRoster.ignoreBattleRatingLimit` 默认 `true`，优先于旧配置中的 `matchBattleRatingBand: true`。全权重模式按四类比例配额，在同国对应舰种的整个可用舰池等概率抽取，缺对应国舰池才回全局。开局优先使用本局没抽过的船，重生优先使用同一 AI 队列里没抽过的船。保留 crate、dummy、ferry_barge 等排除规则。混编配置在生成下一场名单时读入。
- 上游 `worldbuilder.botSpawnTarget` 默认让海战 AI 回开局坐标。混编时改读 `data/arcade-naval-spawns.json` 分配同队原版泊位，回避玩家预留位，开局泊位和换舰种备用泊位按坐标去重。大船专用 `ships` 泊位，快艇可用空闲大船泊位。图上没有合适的大船位时回退到快艇，原版布局数据缺失或无法给全队安全排位时沿用原编队的水面组别和位置。`respectBoatOnlySpawn: true` 可让原先在纯快艇泊位的 AI 保持快艇。玩家自己的 BR、队列和泊位由原版流程处理。
- 为巡洋和战列舰预建各舰种的侧翼航点，服务端按同一名称读取。与 0.2.6 ZIP 逐字节对照，损管与避浅的代码及原行为树一致，服务端唯一改动为侧翼航点名称，配弹接入保留。后端继续决定每个 AI 能否进入下一条命，客户端混编覆盖已获准重生的舰船与泊位。
- Quirrel 执行测试使用真实舰船目录和原版泊位数据，确认相同随机种子在 BR 1.0 和 8.7 产生同一份 24 艘名单，开局快艇 / 驱逐 / 巡洋 / 战列分别为 4 / 6 / 8 / 6。测试覆盖快艇与三种大船互换、重生泊位与侧翼目标、玩家预留位、仅艇位和仅舰位地图、旧配置升级和同一场快照同步。首次运行发现测试用的 DataBlock 模拟对象调用了运行器不提供的方法，改为模拟实际用到的属性与方法后通过。
- 海战自测 15/15、加载器自测 16/16。真实 `2.61.0.11` 的包目录和 ZIP 兼容检查均通过，15/15 处主锚点、3 个附加文件和 1 个行为树追加检查通过。目录与 ZIP 校验通过，ZIP 内 7 个文件与源码一致。只读 `verify` 返回 `verified: true` 和 `baselineOk: true`，当前权限不能读取最终 `client/aces.vromfs.bin`。
- 分发包 `naval_ai_overhaul_v0.2.7-mvp.zip`，29,380 字节，SHA256 `de414a0149f36959cf9e5e0fae35a9d4ec19e2800ff28f37cf9f5961e0433a92`。
- 收工结语：候选包已产出，真实游戏目录全程只读。下一轮在获准的测试客户端开一场低 BR、两类泊位齐全的海战，检查首生位置、快艇重生换大船后的水深和航点，并在 `.clog` 核对实际脚本报错、配弹、损管和避浅。Quirrel 测试与基线检查尚未覆盖游戏内的水深、舰体碰撞或 daScript 实机加载。

## 2026-11-28 · **Codex 整合复核** · 海战 0.2.7-mvp

- **开发归属**。上节 0.2.7 的全权重混编、同队泊位分配和重生选船，以及当时打包，来自 Codex 会话「解除 AI 海战舰船权重限制」。本会话只整合记录、复跑测试和复核双模组叠加，海战版本及程序源码沿用该会话成果。
- **本轮 Codex 验证**。海战 15/15、管理器 16/16，海战源码的 2.61.0.11 兼容检查命中 15 个首选锚点。管理器只读盘点显示已安装版本和本地源码都为 0.2.7-mvp，既有 ZIP 哈希和原交付一致。用本地海战源码与空战 0.4.1-mvp 源码在同一隔离基线副本启用，读回 `missionbuilder.nut` 和 `profile.nut` 的两套入口，重复启用与恢复后的三个档案哈希符合预期。 [管理器联合记录](../../开发记录-脚本模组叠加器.md)

收工结语：海战全权重混编和同队泊位代码仍在原主目录。此次复核完成源码回归、兼容和双模组档案读回。实际水深、碰撞、重生换舰与局内配弹仍沿用上一节实机验收清单。本次未生成新分发包。

### 2026-11-28 · **Codex 联合复验** · 配合空战 0.4.2-mvp

海战仍为 0.2.7-mvp，海战 15 项复跑通过，2.61.0.11 源码兼容命中 15 处首选锚点。与空战 0.4.2 源码在隔离副本同时启用后，重复启用及三档案复原均通过。本条仅记录联合验证。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-28 · **Codex 联合复验** · 配合空战 0.4.3-mvp

海战 0.2.7 源码 15 项复跑、2.61.0.11 的 15 处首选锚点及与空战 0.4.3 的档案副本叠加和复原均通过。本轮海战范围为源码兼容及共存检查，仍沿用现有实机验收条件。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-28 · **Codex 联合复验** · 配合空战 0.4.4-mvp

海战 0.2.7 的 15 项测试及 2.61.0.11 的 15 处首选锚点复验通过。与空战 0.4.4 在隔离副本共存、重复启用及三份档案复原通过。海战仍按原实机清单验收。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-28 · **Codex 联合复验** · 配合空战 0.4.5-mvp

海战 0.2.7 的 15 项测试与 2.61.0.11 的 15 处首选锚点复验通过。与空战 0.4.5 在隔离副本读回共存入口、重复启用和三份档案复原通过。海战实机验收仍沿用原清单。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-29 · **Codex 联合复验** · 配合空战 0.4.6-mvp

海战 0.2.7 的 15 项测试和 2.61.0.11 的 15 个首选锚点复验通过。与空战 0.4.6 在隔离副本启用、重复启用与三份档案复原通过。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-29 · **Codex 联合复验** · 配合空战 0.4.7-mvp

海战 0.2.7 的 15 项测试与 15 个 2.61.0.11 首选锚点复验通过。与空战 0.4.7 在隔离副本同时启用、重复启用及三份档案复原通过。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-29 · **Codex 联合复验** · 配合空战 0.4.8-mvp

海战 0.2.7 的 15 项测试及 2.61.0.11 首选锚点复验通过。与空战 0.4.8 在隔离副本同时启用、重复启用及三份档案复原通过。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-29 · **Codex 联合复验** · 配合空战 0.4.9-mvp

海战 0.2.7 的 15 项测试及 15 个 2.61.0.11 首选锚点复验通过。与空战 0.4.9 在隔离副本同时启用、重复启用及三份档案复原通过。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-29 · **Codex 联合复验** · 配合空战 0.4.10-mvp

海战 0.2.7 的 15 项测试、15 个 2.61.0.11 首选锚点和与空战 0.4.10 在隔离副本同时启用、重复启用及档案复原通过。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-29 · **Codex 联合复验** · 配合空战 0.4.11-mvp

海战 0.2.7-mvp 的 15 项测试与 15 个 2.61.0.11 首选锚点全过。与空战轨迹跟随原型在隔离副本同启后，海战脚本读回与源码一致，重复启用和三档案复原通过。海战实机验收待测。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-29 · **Codex 联合复验** · 配合空战 0.4.12-mvp

海战 0.2.7-mvp 的 15 项测试及 15 个 2.61.0.11 首选锚点均通过。与空战近槽同步候选同时启用后的海战脚本读回、重复启用和档案复原通过。海战实机验收待测。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-29 · **Codex 联合复验** · 配合空战 0.4.13-mvp

海战 0.2.7-mvp 的 15 项测试及 15 个 2.61.0.11 首选锚点通过。与空战超前控制和告警诊断候选在副本同启，海战脚本读回一致，重复启用和档案复原通过。海战实机仍待验。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-29 · **Codex 联合复验** · 配合空战 0.4.14-mvp

海战 0.2.7-mvp 的 15 项测试及 15 个 2.61.0.11 首选锚点通过。与空战 0.4.14 在副本同启后的海战脚本读回一致，重复启用与三档案复原通过，海战实机仍待验。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-29 · **Codex 联合复验** · 配合空战 0.4.15-mvp

海战 0.2.7-mvp 的 15 项测试及 15 个 2.61.0.11 首选锚点通过。与空战 0.4.15 在隔离副本同启，海战脚本读回一致，重复启用与三档案复原通过。海战实机仍待验。 [管理器记录](../../开发记录-脚本模组叠加器.md)

### 2026-11-29 · **Codex 开发** · 海战 0.2.7-mvp 公开内测分发复验

海战随空战 0.4.15-mvp 与管理器一同打包。沿用 0.2.7-mvp 的海战脚本与默认配置，15 项测试和 2.61.0.11 的 15 个首选锚点通过。最终解压件在干净档案副本中与空战同启、读回和复原均通过，基础与进阶教程一同入包。

**收工结语**。分发文件验证完成，完整海战实机对局仍待内测。对应合集包：`WOP-AI-Mod-Pack-2026-11-29-OpenBeta.zip`。

<a id="naval-review"></a>

## 2026-12-03 · 6.2a极高 · 海战 0.3.0 到 0.4.1 的开发与排错

作者为 TinMinL，本轮工程成果与记录署名 **6.2a极高**。本文记录开发版在 WOP 0.9.5 和 0.9.5+ 上的验证。当前公开仓清单仍为 0.2.7-mvp。读者可以用下面的诊断顺序区分设置、游戏后端和工坊入口各自的问题。

### 设置改了，下一局会用哪套值？

0.3.0 给敌友各设五档预设和一档自定义，五项滑条分别控制炮术、射速、损管、进攻倾向和选弹。原版后端的设置接口有字段白名单，向它提交新增海战字段会报错。原版设置脚本也受加载器保护。做法是在原生设置页填充完毕后挂载控件，让模组用两版游戏附带的 `saveJson` 写自己的配置。保存前先合并旧配置，写完回读，错误留在面板上。新对局开局按阵营取一次快照，后端刷新队伍和舰艇重生都读同一份。

复测时故意给两侧设相反的极值，保存后关闭并重开面板，再开一局，对照首生和重生。这样能分别发现界面只改内存、两军读了同一侧、重生回到默认值三类问题。脚本虚拟机能验证设置读写和失败分支，游戏进程在实际安装路径上的读写还要用客户端复查。

### 地图容得下，为什么计分板还是 32 人？

0.3.0 核查发现，客户端临时增补的舰艇 ID 查不到后端的生命记录。参战人数与开局登记不符时，结算还可能跳过整队比较奖项。因此 0.4.0 让工坊在普通海战创建原生队伍之前确定人数。先给玩家留一个泊位，再按坐标去重，检查两侧原生舰池能用的泊位数。默认每队请求 24 人，最多 28 人。若实际每队可容纳 N 人，后端登记 2N 名参战者并生成 2N−1 个 AI，含玩家的一侧少一个 AI。

两版后端副本的大图均开出 48 人，小图样例缩至 32 人。回归还跟踪了一名新增 AI 的换舰重生与战后结算。排查时先看实际启动的工坊、第五项海战补丁状态和原生名单人数，再看地图是否需要缩编。仅看面板显示的请求值，无法区分这两种情况。[工坊入口与补丁漏装排查](../../../docs/guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md#naval-workshop)

### 两边难度日志已经不同，为什么打起来仍相似？

旧版日志里，简单档炮术和射速已分别降到 0.3625 和 0.405，硬核两项都是 1.0。开局和换舰时，原生 AI 技能与乘员熟练度仍沿用其他默认值。0.4.1 在这两个生成入口都写回 `skill` 和 `crewSkillK`，随后由服务端记录收到的两项数值。

| 原生参数 | 简单 | 标准 | 挑战 | 专家 | 硬核 |
| --- | ---: | ---: | ---: | ---: | ---: |
| AI 技能等级 `skill` | 1 | 2 | 3 | 4 | 4 |
| 乘员熟练度 `crewSkillK` | 0.05 | 0.45 | 0.70 | 0.90 | 1.00 |

简单的炮术／射速现为 0.10／0.15，硬核为 1.0／1.0。自定义档按炮术与损管反应滑条的平均值插值乘员熟练度。实测时在同图用同舰型互换敌友档位，同时查 `naval start props`、重生请求和 `naval AI initialized`。装填秒数、射击命中与损管启动时间仍需要新对局观测。

### 驱逐舰拿到了巡洋泊位，战列舰也离前排太近

在 `africa_gulf`，原生重舰泊位和巡洋泊位只差几百米，两艘驱逐舰还分到了巡洋泊位。0.4.1 按距最近占点的距离划分后、中、前三段，无占点时使用战场中心，再在段内按舰种标签选位。战列舰优先远距侧翼，驱逐舰优先前推。火地岛有大船位比艇位还靠前，遇到这种布局且艇位有余量时，把超出舰种保底的部分席位换成快艇。玩家预留位、首生和备用位置一并去重。

152 张图分别跑双方和 16／20／24／28 四档，共 1,216 个单侧方案，均无重复坐标。24 对 24 请求下，304 个单侧方案中有 256 个齐备四类舰。逐侧比较各舰种的平均出生距离，这 256 个均为战列舰 > 巡洋舰 > 驱逐舰 > 快艇，相邻平均差约 1,184／861／2,006 米。余下 48 个缺至少一类。真实船体是否相碰、航道是否畅通，还需要跑图。

### 为什么同一条命打了两次初速日志？

旧版三局均在正式部署确认前后各出现一次初速记录，占位与接管阶段的原生单位 ID 都是 0。0.4.1 改在正式部署确认后，由服务端确认当前受控舰，以对局标识和后端生命序号记账。水平航速低于 1.5 米／秒时，该命仅发一次起航指令，目标速度取本舰基础极速的 60%。若就位时速度已足，直接消费本次机会，防止玩家随后停车或倒车又被推走。

复测时记录 `battle`、`life`、`targetKmh` 和约一秒后的 `sampledMps`。同一对局／生命应最多有一条起航日志，换舰重生后可以出现下一条。目标值用千米／小时，采样值用米／秒，两者换算以后再比较，并观察实际车钟。

### 验收到哪一步

0.4.1 开发包的海战测试 19/19、共享加载器 17/17、工坊 8/8。源码与 ZIP 分别对两个版本做兼容检查，共四路通过。两版均在隔离副本分别装卸源码和 ZIP，四轮结束后均校验了游戏脚本、界面、基础资源和实际加载资源四份档案的原始哈希。两版的重生和部署确认用了不同文本锚点，源码能装仍需验证最终 ZIP。

本次复盘有旧版故障日志与热修版自动化结果。0.4.1 的实机验收还缺大图 48 人计分板、小图缩编、敌友强度互换、分层出生实景，以及同命起航次数和实际车钟。
