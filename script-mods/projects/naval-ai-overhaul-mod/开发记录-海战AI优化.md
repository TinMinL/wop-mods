# 海战 AI 优化重构开发记录

> **本页重点**：海战 AI 优化已演进到 `0.5.0-rc2`，把「海战设置」独立弹窗接入离线设置页和统一工坊，并在 `0.9.6` 社区沙盒会话里修通了配置修改退出后持久写回。[修复与还原记录](#session-settings-096)  
> **0.5.0-rc2 · 2026-12-03。** 游戏离线设置页的「海战设置」现在打开独立弹窗。在工坊也可通过「编队 / 海战设置」编辑同一份配置。  
> **0.9.6 社区会话保存修复，2026-12-03。** 本机已备份并修正启动脚本。设置保存、退出、下次启动读回已用实际安装的脚本在临时目录验证。[修复与还原记录](#session-settings-096)

> **0.5.0-rc1 历史候选版（已补充 WOP 0.9.6 适配），2026-12-03。** 海战 21/21（跳过 5 项本地可选实盘/外部条件项）、加载器 17/17 通过，已同步完成 `0.9.6` `scripts/offline/missionbuilder.nut`（`bot.unit` -> `actorUnit`）第 3 候选锚点适配并更新 `dist/naval_ai_overhaul-0.5.0-rc1.zip`（`43,229 bytes`，SHA-256 `f7587598fe5bb09035599975d5c3d04f2ff3d856c71cefdca2aa0467caecfff8`，已同步至 `release/latest/`）。实机画面、对战手感和战后界面待作者验收。
> 本机包在 `dist/naval_ai_overhaul-0.5.0-rc1.zip`。WOP 统一模组工坊同步重编至 `v1.1.0-beta`（适配 `0.9.6` `bots.py`/`service.py` 锚点）。[本轮收工结语与实机验收清单](#rc1-acceptance) · [0.9.6 升级与适配指南](../../../docs/guides/WOP-0.9.6-升级与模组安装差异及适配指南.md)

### 0.4.1 历史状态

> **0.4.1-mvp · 6.2a极高**（2026-12-03）。热修工坊旧版导致编制补丁缺失、AI 难度差距、舰种出生分层和玩家同命重复加速。
> 本地发行包 `dist/naval_ai_overhaul_v0.4.1-mvp.zip`，38,544 字节，SHA-256 `4948304643cf0d37f1fbdbd535d143ebcb835b212c39cb3efd504874dc36e1b5`。
> 海战 19 项和加载器 17 项均通过。双版本四路兼容检查与四轮沙盒装卸复原通过。
> 工坊 EXE 的指纹与更新步骤见统一模组工坊开发记录（`mod-manager/开发记录-统一模组工坊.md`）。本版进局和新 `.clog` 待验。

---

## 0. 当前状态与基线

- **0.3.0-mvp 历史基线** 支持敌友分开设难度、五项自定义和同队舰种保底。开局人数由游戏后端登记。验收步骤及档案哈希见文末。

- **0.2.7 历史基线**已通过 15 项海战自测、16 项加载器测试和 2.61.0.11 的目录及 ZIP 基线检查。实机首生、重生和日志待验，见本页末尾的 2026-11-28 条目。
- **0.2.6 历史阶段（Phase 2 #1 `ammoPolicy`）**：第三轮实机（`0.2.5-mvp`，`2026_11_27_18_53_50__28316.clog`）验证 **0 报错**、`mixedRoster`（BR 8.7：快艇 4 / 驱逐 6 / 巡洋 7 / 主力 6）、26 次 `unstuck` 全数仅发生在 `nearShallow=true` 近岸浅滩、深水零误触、270 次避浅与 151 次损管正常运行后；`0.2.6-mvp` 完成 `2.61.0.11` 海战 AI 弹药链路调研、局内切弹 API 边界核查与开局/重生 `ammoPolicy` 分舰种配弹落地（14 项海战单测/E2E、`16` 项加载器回归、`check-compat` 目录/ZIP 与打包均通过；未直写真实游戏目录）。
- **0.2.4 / 0.2.5 历史阶段**：`0.2.4-mvp` 完成 Codex 审校“深水交战 vs 近岸受阻”五判据定型与对照验证；GPT 在 `0.2.5-mvp` 修复了 `wtoffline_naval_has_direct_gunnery_target` 的 `rayhit_normalized` 局部方向向量传参并在实机通过。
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
- **`files/gui/mod_naval_ai.nut` 新增**：`classifyBulletTypes`、`scoreNavalShellCandidate`（采用 `5000/4000/3000/2000/1000` 严格大档差 + 封顶穿深/装药次级平局决胜，杜绝低优弹高穿深反超）、`chooseNavalAmmo`（按主炮膛径 `>=92%` / 副炮 / `<58mm` 或 `isBulletBelt` 弹链自动分槽）与 `applyNavalAmmo`（清理残余槽位并写入紧凑 `bullets{i}` + `bulletsWeapon{i}` + 容量足额 `bulletsCount{i}`），并新增 2 处跨版本 `insert_after` 补丁接入 `missionbuilder.nut`（#2）与 `aidirector.nut`（#10）。
- **验证成果**：
  - 海战单元测试新增 `test_naval_ammo_policy_selection_against_real_261_ships`，直接解包真实 `2.61.0.11` 炮表实证：大和 460mm 优选 `460mm_jp_type91_navy_apc`（`apcbc_tank`）、衣阿华 406mm 优选 `406mm_us_mk8_mod6_navy_apcbc`（`apcbc_tank`）、亚特兰大 127mm 优选 `special_common_tank`、岛风 127mm 保留触爆 `he_frag_tank`、Pr.1124 76mm 优选 `he_frag_tank`、九六式 25mm 防空炮优选 `25mm_type96_naval_incendiary`。
  - **全套测试与校验（2026-11-27）**：
    - `tools/build_and_validate.py`：`validateDir.valid = true`、`validateZip.valid = true`（`version = "0.2.6-mvp"`, `textPatches = 14`, `addFiles = 3`, `blkAppendBlocks = 1`）。
    - `projects/naval-ai-overhaul-mod/tests`：**`Ran 14 tests in 31.319s -> OK`**。
    - `wop-script-mod-loader/tests`：**`Ran 16 tests in 6.462s -> OK`**。
    - `scriptmod.py --root <GAME_ROOT> check-compat`（目录与 ZIP）：均为 **`"compatible": true`**、`"versionCompatible": true`、`14/14` `matchedAnchorIndex: 0`。
    - `scriptmod.py --root <GAME_ROOT> verify`：**`"verified": true`、`baselineOk: true`**（本轮未改写任何游戏目录文件）。
    - **唯一分发包**：`script-mods/projects\naval-ai-overhaul-mod\dist\naval_ai_overhaul_v0.2.6-mvp.zip`（`7` 文件，`27,079` 字节，SHA256：`cb88691635bf9e1a1b6fad3e3fb21062a73d94387fc5e83703cadd7d4b4be666`；旧 ZIP 已清理）。

---

## 1. `v0.2.4-mvp` 审校定型与第二轮实机取证（`2026_11_27_16_37_12__46448.clog`）

### 1.1 Codex 审校定型：区分“有航行目标却被阻卡死”与“深水主动停船/慢速炮战”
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
| **2. 重生后 3D 头顶名牌仍变舰船名（计分板/播报正常）** | 对 `2.61.0.11` `aces.exe` 与 VROMFS 只读逆向证实：<br>• 首生经 `actor.props.uniqueName` -> `unit_init_params`（`setting__uniqueName` `0x116e1c6`）-> `create_unit__construction`（`0x41f700`）写入自定义名；<br>• 重生调用 `call_mission_action("changeUnit", blk)`（`0x12418e0..0x1242a9b`），该函数**从不解析 `props.uniqueName` 或 `uniqueName`**，而 `ship` 模板带 `unit__reCreateOnRespawn:b=yes` 导致重建实体 `uniqueName` 置空；<br>• `unitSetProperties` 无此字段、`Unit` daScript 绑定无 setter、`setting__uniqueName`（FNV hash `0x37d5a961`）无 `on_appear` 系统消费 | 确认为 **C++ `changeUnit` 引擎边界**（严格遵守零偏移、零 `.exe` 版本锁规范，不绕过安全红线）；保留 `request.props.uniqueName` 向前兼容，并确保 `mixedRoster` 下 `bot.unit` 与 `activeBattle.botPlan` 全程保持同步，维持计分板、`botidentity.nut:registerTitle` 军衔头衔与舰种副标题行一致显示 |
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

- 严格遵守《兼容性与跨版本适配规范》底线第 1 条：**零内存偏移、零 `aces.exe` 版本锁**，不杜撰未核实的 C++ 火控解算函数，不修改原版乘员损管时间/速率常数，亦不破解 C++ `changeUnit`。
- 通过 `daslib/type_traits` 的 `static_if typeinfo has_field<字段>(*ptr) || typeinfo safe_has_property<字段>(*ptr)` 对 `Unit const?`、`WarShipModel const?`、`App const?` 的可选属性（`vel`、`isVeryFewCrew`、`isCoverDestroyed`、`isShip`、`usefulTotalTime`）做编译期保护。

---

## 4. 实跑测试、兼容性体检与打包 SHA256 证据

| 检查项 | 执行命令 | 实测结果 |
|---|---|---|
| 海战 13 项全量单测与 E2E 套件 | `& '<GAME_ROOT>\runtime\python\python.exe' -u -B -X utf8 -m unittest discover -s 'script-mods/projects\naval-ai-overhaul-mod\tests' -v` | **`Ran 13 tests in 28.697s -> OK`**（新增深水交战持炮 vs 近岸浅滩/悬崖地形遮挡双对照时间线单测、深水到点/维修防误触单测、`unit-catalog.json` 7 国 4 舰种合规池与权重配额校验、`profile.nut` 防循环引用校验、模拟 `2.63.0.1` 6 处主锚点断裂回退、`skipIfPresent` 12/12 幂等、完整 `2.61.0.11` 重打包/还原与共存测试） |
| 打包与目录/ZIP 双校验 | `& '<GAME_ROOT>\runtime\python\python.exe' -B -X utf8 'script-mods/projects\naval-ai-overhaul-mod\tools\build_and_validate.py'` | **`validateDir.valid = true`**，`version = "0.2.4-mvp"`、`clientVersion = ">=2.61.0.0 <3.0.0"`、`addFiles = 3`、`textPatches = 12`、`blkAppendBlocks = 1`；**`validateZip.valid = true`** |
| 跨版本只读体检（包目录 & ZIP） | `& '<GAME_ROOT>\runtime\python\python.exe' -B -X utf8 'script-mods/scriptmod.py' --root '<GAME_ROOT>' check-compat <PKG_DIR / ZIP>` | 两者均返回 **`"compatible": true`**、`"versionCompatible": true`，12/12 补丁 `matchedAnchorIndex: 0`，`blkAppendBlocks` 无冲突 |
| 模组加载器回归测试 | `& '<GAME_ROOT>\runtime\python\python.exe' -u -B -X utf8 -m unittest discover -s 'script-mods/tests' -v` | **`Ran 13 tests in 7.405s -> OK`** |
| 真实游戏目录只读完整性校验 | `& '<GAME_ROOT>\runtime\python\python.exe' -B -X utf8 'script-mods/scriptmod.py' --root '<GAME_ROOT>' verify` | **`"verified": true`**，`"baselineOk": true`，维持用户当前启用的 `["air_wingman_ac8", "naval_ai_overhaul"]`，本轮未作任何直写 |

- **分发 ZIP 产物**：`script-mods/projects\naval-ai-overhaul-mod\dist\naval_ai_overhaul_v0.2.4-mvp.zip`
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
   $PY = "<GAME_ROOT>\runtime\python\python.exe"
   $SM = "script-mods/scriptmod.py"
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
- 分发包 `dist/naval_ai_overhaul_v0.2.7-mvp.zip`，29,380 字节，SHA256 `de414a0149f36959cf9e5e0fae35a9d4ec19e2800ff28f37cf9f5961e0433a92`。
- 收工结语：候选包已产出，真实游戏目录全程只读。下一轮在获准的测试客户端开一场低 BR、两类泊位齐全的海战，检查首生位置、快艇重生换大船后的水深和航点，并在 `.clog` 核对实际脚本报错、配弹、损管和避浅。Quirrel 测试与基线检查尚未覆盖游戏内的水深、舰体碰撞或 daScript 实机加载。

## 2026-11-28 · **Codex 整合复核** · 海战 0.2.7-mvp

- **开发归属**。上节 0.2.7 的全权重混编、同队泊位分配和重生选船，以及当时打包，来自 Codex 会话「解除 AI 海战舰船权重限制」。本会话只整合记录、复跑测试和复核双模组叠加，海战版本及程序源码沿用该会话成果。
- **本轮 Codex 验证**。海战 15/15、管理器 16/16，海战源码的 2.61.0.11 兼容检查命中 15 个首选锚点。管理器只读清单核对显示已安装版本和本地源码都为 0.2.7-mvp，既有 ZIP 哈希和原交付一致。用本地海战源码与空战 0.4.1-mvp 源码在同一隔离基线副本启用，读回 `missionbuilder.nut` 和 `profile.nut` 的两套入口，重复启用与恢复后的三个档案哈希符合预期。 [管理器联合记录](../../开发记录-脚本模组叠加器.md)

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

**收工结语**。分发文件验证完成，完整海战实机对局仍待内测。 `最终 ZIP`


## 2026-12-02 · Codex（6.2a极高）· 0.3.0-mvp 敌友难度与舰队混编

本轮验收为双版本面板、下局难度快照、全图泊位、双基线装卸和可复验 ZIP。

### 实现与边界

- 新增 `mod_naval_settings.nut/.tpl`，在离线设置页提供敌军和友军两组控件。读取两版实际 `client/gui.vromfs.bin` 和管理器基线。A、B 的 `std/json.nut` 均为 SHA256 `0e245e1c12a1d28aa1cb690b7b954cd2ddfea7f075316ccf997143b180d1a043`，第 13～18 行使用 `io.file(path,"wt+")` 写入，第 73 行导出 `saveJson`。官方同名实现亦可核对。[Dagor JSON 源码](https://github.com/GaijinEntertainment/DagorEngine/blob/main/prog/scripts/sq/std/json.nut)
- 管理器在 `scriptmod.py:42` 保护原版 `settings.nut`。首次打包检查在此处拒绝直接注入。最终方案在 `settings.tpl` 加容器，原生 `optionswindow.nut` 完成设置页填充后加载海战控件。重置存档导致原版重画页面后，保留「展开海战 AI 难度」入口。没有改管理器或后端设置白名单。
- 以启动参数 `offlineProjectDir` 定位 `work/mod-runtime/script-mods/naval_ai_overhaul.json`。保存前读完整配置，保留其他字段，备份上份有效 JSON，保存后回读两侧的全部数值。Quirrel VM 实际执行随游戏分发的 `saveJson` 和文件读写；测试替代界面、原生 JSON 编解码，并使用 VM 文件系统。两版均完成存取、重新打开和失败提示测试。游戏进程对实际 Windows 目录写入、重启后回显仍待实测。
- `syncActiveBattle` 在新对局按 `army` 生成难度快照。首生属性、首生命令、重生属性和选弹使用阵营参数。实体组件把炮术、射击率、巡航速度、避浅脱困窗口、抢点分工和损管参数交给 `mod_naval_ai.das`。服务端初始化使用同步后的值。目标区域使用原始任务 actor 名，兼容实体名带 `_0` 后缀。冲突快照在通知订阅者前同步，失败会打印具体错误。六档与五项取值见[包内说明](package/naval_ai_overhaul/README.md)。
- 原版人数下重新配额。默认每侧 16 个 AI 时快艇/驱逐/巡洋/战列及战巡为 **5/2/3/6**，旧默认 **2/4/5/5**。每侧单独保底，稀缺大船位优先给主力舰。海战库中有 124 张双组别、24 张纯艇和 4 张纯舰图，两版海战/空战共用布局文件哈希一致。
- **人数阻断**。A 的 `service.py:1084–1097`、B 的 `service.py:1378–1399` 在创建任务时确定参战人数和名单。只在客户端添加 actor 或 ID 时，A 的 `bots.py:265–267`、B 的 `bots.py:310–312` 查无其人并结束重生。A 的 `battle_awards.py:370`、B 的 `battle_awards.py:436` 在结算人数不同时跳过整队比较奖项。不推出会丢失生命及奖项的扩编按钮。两版原生后端测试证实未知 ID 未推进生命、未知设置键触发异常。计分板、击杀、结算及最小后端设计逐项列在[工坊提案](design/WOPModWorkshop-海战编制后端补丁.md)。

### 三栏验收

| 静态与单测结果 | 双版本 check-compat 与沙盒装卸结果 | 实机试玩与 .clog 待验清单 |
| --- | --- | --- |
| `tests/test_naval_ai_overhaul.py` 18/18，加载器 `script-mods/tests` 17/17，无跳过。B 另跑 Quirrel 混编与阵营消费、全图、保存/重开 3/3。验证极端自定义的交叉组合、同一舰型两侧实际选择 AP/HE、首生/重生一致、ECS 数值、当前局冻结与下局切换。 | A、B 各对源码目录和最终 ZIP 调用管理器 CLI，4/4 通过。每份检查含 18 处文本补丁、5 个新增文件、1 个行为树追加。A 的 18 处均命中主锚点，B 重生配弹用第 2 个锚点，其他 17 处用主锚点。 | 在两个获准安装的测试客户端各打开一次设置页，敌军选硬核、友军选简单；再测试交叉自定义、关闭重开和重启客户端。改后首场读回 JSON 及 `naval settings saved=true`、每侧一行 `naval difficulty`。 |
| 152 张真实海战图 × 双侧 × 16/20/24/28 四档，共 1,216 份泊位方案。包含 24 个受小图容量限制的“地图×请求”组合，另有 304 个超容量请求返回空计划。检查原始坐标、玩家预留、首生/备用泊位互斥、纯艇限制与主力舰位。20/24/28 仅用于压力测试。 | 每版各用目录、ZIP 做安装→启用→真实 v1.6 重建→读回→停用→卸载。开启时 5 个新增文件与源码逐字节一致，客户端 ACES 与重建后的基础 ACES 一致。卸载时四份档案逐字节哈希复原，配置和安装项清除。两轮启用结果也一致。隔离副本无其他载具包。 | 选混合泊位图查 `naval roster`、`start props`、`naval ammo`、`naval AI initialized`、`naval DC` 和 `respawn payload`。各观察一次首生、沉没、换舰重生、抢点或走侧翼、受损启动损管；查看实地水深与碰撞、计分板击杀和最终结算。 |

### 沙盒 SHA256

表内 ACES 行同时对应基础文件与 `client/aces.vromfs.bin`，两份都做了独立校验。首次验证时 Windows 将临时目录中的解压库映射进进程，装卸结束后的目录清理被占用。验证脚本改为先从只读安装位置加载解压库，再复制测试数据。首次残留已清理，最终两套脚本都确认临时目录消失。

| 基线 | 档案 | 装前与两轮卸载后 | 两轮启用后 |
| --- | --- | --- | --- |
| 0.9.5 | GAME | `1efc0f2d39964ded0dc31305ee17420dddbb6ee35978137aa56a32a941cde38e` | `faf0d372300f92667d5eb70480ca23de578766716548392795eaa0978e444de8` |
| 0.9.5 | GUI | `9167c9b2fd23d951c41051b8e259cbd1e94427341e2c59719ee4b23eafafb697` | `8515b11f88a1989aa58b76fbfd869d5a53f73bf41198c470609442510d1f8def` |
| 0.9.5 | ACES | `991386fac0456acffce038b0e6132d80c6f64adf5f4ee0fb432ef4592fb870c9` | `fb2b9a6263e4f306b7de1d1e440644e63669051059a564e22e4f99a63a70128c` |
| 0.9.5+ | GAME | `615c2f6511f8273a01b5b396e8ef38cb736ef18d087dc92b7ac2f55e1d2ef529` | `4db755c2e89785e262f04b12dff9a0da58db3f7150c70734a87e0640aca33526` |
| 0.9.5+ | GUI | `f3355b4fe9848ab2367db5bc3110764961e8be88bc7898d75c14173f8160a331` | `df1f19dac4fbe4a8c58a96d16986bb7fb03cef93435779c239989fa053a2924a` |
| 0.9.5+ | ACES | `638bb1edd124f7c2dbb9d32f4c353936c55ec976768be4d0bb6bdef2fc04c097` | `1655980db020327764d583a4f2f7393065a1fe95c9e3b49f4ccc4b3f56024546` |

### 复跑与交接

在本项目目录执行。两次发布验证各自创建并清理全新副本，正式游戏目录用作只读输入。

```powershell
$py = '<GAME_ROOT>/runtime/python/python.exe'
$env:QUIRREL_WASM_RUNNER = '<GAME_ROOT>/work/steam-26109-sync-8fbf77fe/gui-rebase-next/quirrel-source/doc/wasm/quirrel.js'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $py -B -X utf8 -m unittest discover -s tests -v
& $py -B -X utf8 -m unittest discover -s ../../tests -v
& $py -B -X utf8 tools/build_and_validate.py
& $py -B -X utf8 tools/verify_release.py '<GAME_ROOT>' dist/naval_ai_overhaul_v0.3.0-mvp.zip
& $py -B -X utf8 tools/verify_release.py '<GAME_ROOT_095+>' dist/naval_ai_overhaul_v0.3.0-mvp.zip
```

**收工结语**　候选 ZIP 已交付，独立脚本包已完成双版装卸。下一棒从上表第三栏开始，用测试客户端记录同一艘舰首生、沉没、重生对应的 actor 与 .clog 时间。20/24 人扩编的下一个开发入口是工坊后端创建对局的分支。本轮没有正式安装、Git 提交或推送。

## 2026-12-03 · Codex（6.2a极高）· 0.4.0-mvp 海战编制、泊位分层与玩家出生

- 新版工坊在普通海战开局读取已启用的海战脚本配置。默认请求每队 24 人，上限 28，友军含玩家。先用原生 SpawnLayout 为玩家留位，再对两侧合法舰种的泊位按坐标去重。双方共同按更紧的一侧缩编。服务端原生生成 ID、昵称、队列和参战总人数。
- 艇优先用艇位。主力、巡洋、驱逐优先按泊位名中的 heavy、cruiser、destroyer 分层。缺少标签时用距最近占点区的距离，空白任务用双方中心。首生和各舰种备用位占用同一坐标表。换舰种需要独占的备用位，没有位置就保留可安全重生的舰种。
- 在实际 GUI 设置中增加舰队规模、公用保存按钮和玩家出生开关。Quirrel 测试改动、关闭重开、读盘、写失败提示，以及玩家专用 ECS 开关传值。
- 已查两版游戏档案。Unit 可以读取水平速度。ShipActor / DngShip 的原生样例主要读声音状态中的车钟与转速，不能据此写入 WarShipModel 的船速。已实现一次性的 unitSetProperties 起航命令，使用舰种基准的 60% 作目标，水平航速严格低于 1.5 m/s 时才触发。玩家就位后已移动也会消费该机会，后续减速或倒车不会再触发。命令发出约一秒后打印 `WTOFFLINE naval player spawn boost` 和实测值 `sampledMps`。客户端是否对人控船采纳这组参数、首帧物理初速和前进车钟均待实机；现阶段保留为前进辅助。

### 自动验证

- 海战 19/19，加载器 17/17。152 图双侧测每队 16、20、24、28，共 1,216 份排位，另外 304 次超容量请求拒绝。24 对 24 档有 256 组同侧同时出战列和驱逐，战列平均离最近点更远的为 256 组，组均差 1,800.7 米。验证坐标去重和类属；水深、船体大小及实际行船表现待实机观察。
- 0.9.5、0.9.5+ 对包目录和 ZIP 的 `check-compat` 合计 4/4。每版分别安装目录和 ZIP，在隔离副本启用、用原 v1.6 工具重建、停用和卸载，4 轮均回到装前哈希。0.9.5+ 重生配弹使用备用锚点，其余使用首选锚点。
- 原生 ProfileStore 的两版开局测试通过。实际大图 48 参战者、47 个唯一 AI，小图缩至 32 人，高值截到 56 人。确认新增席位能重生，0.9.5 正常结算，0.9.5+ 延迟结算能冻结并恢复这 48 个参战席位。后端补丁卸载恢复 stock 字节。实机计分板条目、击杀归属和各种奖项仍待测。

### 档案 SHA256

| 基线 | 档案 | 两次回滚后 | 两次启用后 |
| --- | --- | --- | --- |
| 0.9.5 | `client/game.vromfs.bin` | `1efc0f2d39964ded0dc31305ee17420dddbb6ee35978137aa56a32a941cde38e` | `44e4897fc8692c85100c714d03e57da6504e2a6903bad855f7b940dc084b03d2` |
| 0.9.5 | `client/gui.vromfs.bin` | `9167c9b2fd23d951c41051b8e259cbd1e94427341e2c59719ee4b23eafafb697` | `a981833bd98c134bf09817566967f491cd49257e9f0e34d1aad5e6f777fa4333` |
| 0.9.5 | `data/client-base/2.61.0.11/aces.vromfs.bin` | `991386fac0456acffce038b0e6132d80c6f64adf5f4ee0fb432ef4592fb870c9` | `08fd4d434a2b166ad96a1ee50ad7547495c803a240bbaab92499bf2c44d74e13` |
| 0.9.5 | `client/aces.vromfs.bin` | `991386fac0456acffce038b0e6132d80c6f64adf5f4ee0fb432ef4592fb870c9` | `08fd4d434a2b166ad96a1ee50ad7547495c803a240bbaab92499bf2c44d74e13` |
| 0.9.5+ | `client/game.vromfs.bin` | `615c2f6511f8273a01b5b396e8ef38cb736ef18d087dc92b7ac2f55e1d2ef529` | `799c17abb420dea66a35eb4194d940090e96f84a7cf45d488e9a2fa0c24c5735` |
| 0.9.5+ | `client/gui.vromfs.bin` | `f3355b4fe9848ab2367db5bc3110764961e8be88bc7898d75c14173f8160a331` | `f75eb09ce4d82dcd8a0fa76699c1e5ba1cabaeadae81c0dc4f39aa304190ceb9` |
| 0.9.5+ | `data/client-base/2.61.0.11/aces.vromfs.bin` | `638bb1edd124f7c2dbb9d32f4c353936c55ec976768be4d0bb6bdef2fc04c097` | `76413e2986ff845e9282030f8f8570352704be2c55bd2695ae897ab480905c8e` |
| 0.9.5+ | `client/aces.vromfs.bin` | `638bb1edd124f7c2dbb9d32f4c353936c55ec976768be4d0bb6bdef2fc04c097` | `76413e2986ff845e9282030f8f8570352704be2c55bd2695ae897ab480905c8e` |

### 复跑命令

使用 `<GAME_ROOT_095+>/runtime/python/python.exe`，统一加 `-B -X utf8`。在本项目目录跑 `-m unittest discover -s tests -v`、`-m unittest discover -s ../../tests -v` 和 `tools/build_and_validate.py`。Quirrel VM 用前一版本记录中的 `QUIRREL_WASM_RUNNER`。分别用两套目录作为 `tools/verify_release.py` 的第一个参数，第二个参数为 `dist/naval_ai_overhaul_v0.4.0-mvp.zip`。

### 收工结语

候选 ZIP 已打包。实机先在大图选 24、再用小图验证自动缩编，并跟踪一艘额外 AI 的计分、沉没换船、奖励和提前退出。用快艇和主力舰各测首生、重生及倒车，核对实际航速与 `sampledMps`，关闭辅助作对照。之后可从[玩法与年代分房报告](design/海战趣味玩法与年代分房可行性.md)的无线电指令样机接力。

---

## 2026-12-03 · Codex（6.2a极高）· 0.4.1-mvp 实机反馈热修

- 日志 `2026_12_03_00_24_14__23532.clog` 仍有 16 敌、15 友的原版阵容（解码行 15289、15291）。旧根目录工坊体积为 199,168 字节，新版为 202,240 字节。根目录工坊已同步。导入本版后，用新开的工坊窗口点一次「应用更改」，检查「海战舰队编制」状态。
- 旧日志中友方简单为精度 0.3625、射速 0.405，敌方硬核为 1.0、1.0（25653、25655）。热修后简单为 0.10、0.15，硬核仍为 1.0、1.0。五档的原生 AI 技能依次为 1、2、3、4、4，乘员熟练度为 0.05、0.45、0.70、0.90、1.0。自定义使用炮术和损管反应平滑插值乘员熟练度；开局、重生请求和服务端诊断均带入这两个字段。
- 旧日志的 `africa_gulf` 上，敌 3、6 号驱逐舰分到了巡洋泊位（15327、15351）。现在先按近占点距离切开深水、中段和前排，再在各段内按舰种标签择位。火地岛部分布局优先保留各舰种的最低配额，允许把超出保底且不利于分层的大船席位换作有空位的艇。主力舰开局偏远距侧翼，驱逐优先前推。
- 三局旧日志都在正式部署确认前后各出现一次衣阿华初速，两个单位的原生 ID 均为 0（19209／19968／20152，29742／29941／30056，39347／39652／39838）。现在由正式部署确认下发对局号和生命序号，服务端校验当前受控舰，用同一份记录跨实体更替去重。水平航速低于 1.5 m/s 才下发一次舰艇配置极速的 60% 及前进车钟；速度足够时直接标记本命已处理。
- 152 张图以四种人数设置测了 1,216 个单侧泊位方案。24 对 24 请求下，256 个齐备四舰种的单侧样本均为战列／巡洋／驱逐／快艇的平均距离递减，平均相邻间距约为 1,184／861／2,006 米。全部样本无坐标重叠，另外 48 个单侧样本缺至少一种舰艇。

### 本轮验证与收工结语

- 本项目 `build_and_validate.py` 源码与 ZIP 两次结构校验通过，包含 19 处文本补丁、5 个注入文件和 1 处数据块追加。海战测试 19/19（63.925 秒），共享加载器测试 17/17（19.955 秒）。
- 对 0.9.5、0.9.5+ 分别用项目的 `tools/verify_release.py` 核验最终 ZIP 和源码。四路 `check-compat` 通过。0.9.5 使用 19 个首选锚点。0.9.5+ 的重生配弹、部署确认采用备用锚点，其余采用首选锚点。
- 源码和 ZIP 在两套隔离副本各装卸一次，共四轮。同版启用后的两类输入哈希一致。每轮卸载后均还原 `game`、`gui`、基础 `aces`、当前 `aces` 四份档案的原始哈希。临时副本均已删除，两个正式游戏目录仍保持只读。
- 当前 ZIP 已封包，根目录新版工坊已就位。自动测试能证明参数下发和装卸结果，实际舰艇行为需用新日志复查。

### 实机待验

在大图和小图各开一局，检查 48 人计分板及泊位不足时的缩编、选手重生和战后结算。在同一阵容互换敌友的简单／硬核档，查看开局和重生的 `skill`、`crewSkillK`，对照命中、装填、防空和损管。用 `africa_gulf` 检查实际出生与航向。用快艇、驱逐和战列测试首生、重生及倒车，核对每个 `battle/life` 最多一条 `WTOFFLINE naval player spawn boost`、`sampledMps` 与实际前进车钟。

<a id="fleet-review-041"></a>

## 2026-12-03 · 6.2a极高 · 海战维护与复测手记

作者 TinMinL。本节归档 0.3.0～0.4.1 的开发成果、故障定位与复测条件。上文保留各版本的实测值与命令。工作区本次重新核对了 0.4.1 ZIP 和两份工坊 EXE 的 SHA-256。此处的测试计数取自对应版本那次执行。

| 下次遇到的现象 | 最先核对的证据 | 修法与回归条件 |
| --- | --- | --- |
| 面板能改，保存报错或下局恢复默认 | 查模组自己的 JSON 和保存后回读结果。两版后端均会拒绝未知设置字段，原生设置脚本也受保护。 | 让设置页容器在原生窗口填充后挂载。用随游戏分发的 `saveJson` 合并写入模组配置，留存上一份有效数据。复测写失败、重开面板、局中改设置和下一局取值。 |
| 已选 24，仍出现敌 16、友 15 个 AI | 先确认根目录启动的工坊指纹、诊断的 `navalFleet` 状态和启用配置，再查后端开局人数及去重容量。已知旧日志的名单在 15289、15291 行。 | 在创建原生对局时将玩家和双方 AI 一次登记。回归包含大图开出 47 个 AI、小图共 32 人、同一个新增 ID 重生和延迟结算；关模组和缺配置也要覆盖。 |
| 敌友难度打印正确，换舰后强度仍像默认档 | 对照同一 actor 的预设、创建属性、重生载荷和服务端初始化。旧日志 25653、25655 行只证明精度、射速和损管系数已分开。 | 在原生默认值填完后给开局 actor 和重生请求写 `skill`、`crewSkillK`。用敌友相反极值、自定义交叉滑条和第二条命验证参数，用实际装填间隔和命中样本验证体感。 |
| 分到 heavy 泊位仍与巡洋舰挤在一起 | 对照泊位名、实际坐标和距最近占点的距离。旧日志 15327、15351 行里的驱逐舰分别取得两个巡洋泊位。 | 先按几何距离切段，再在段内使用标签。同一坐标表预留玩家位、首生位和备用位。火地岛在有空艇位时换掉超出保底的部分大船。报告单侧样本数、缺类数量和相邻间距，水深与船体间距另用实景观察。 |
| 同一艘玩家舰出现两条起航日志 | 以部署确认事件为界串起三行记录。旧样本三个对局均为起航、确认、再次起航，两次都报单位 ID 为 0。 | 正式接管后核对当前受控实体，按对局与后端生命序号消费一次。条件未达速度阈值时发令，已经起航则直接记账。首次部署、同命换实体、下一命、手动停车和倒车都要覆盖。 |

### 复验时留下哪些数字

先用同一工坊 EXE 分别指定 A、B 两套基线运行启动自检。装卸时同时测源码目录与最终 ZIP，记下 19 个锚点各自命中的候选序号。B 的重生配弹和玩家部署确认各用了备用锚点。停用并卸载后核对 `game`、`gui`、基础与实际加载的 `aces` 四份 SHA-256，确认临时副本已消失。Windows 会保持已载入的解包 DLL 映射，先从只读安装位置加载编解码库，再在临时目录复制数据。

下一次实机请保留地图、舰型、敌友档位、参战人数、同一 actor 首生与重生的字段，以及每一对 `battle/life` 的起航次数。把目标千米／小时与采样米／秒换成同一单位，并记录实际车钟。0.4.1 的装填、命中、防空、损管差距和玩家初速仍等这份新日志。玩法扩展和年代房的数据抽样、引擎边界与工作量另存于[可行性报告](design/海战趣味玩法与年代分房可行性.md)。

## 2026-12-03 · Codex · 0.5.0-rc1 开工

沿用当前工作树的 0.4.1 热修。验收覆盖原版回退、开关往返、具体游戏角色选靶、击沉提示、账本与预览同价、私仓沙盒装卸与 EXE 启动自检。

<a id="rc1-acceptance"></a>

## 2026-12-03 · 0.5.0-rc1 本地收工结语与实机验收

设置页可保存原版或优化模式。人数、编成、泊位、起航、目标、配弹、损管与导航可以分别控制，局中修改在下场生效。关闭动态调度会交回原版选敌。噩梦保留游戏原生火控，弱点锁瞄缺少海战精度、持续开火与性能实测。详见[击沉提示与收益报告](design/海战击杀显示与收益修复报告-供制作组合入.md)和[噩梦可行性评估](design/噩梦难度弱点锁瞄可行性评估.md)。

| 本地验证 | 结果 |
| --- | --- |
| 海战、加载器、统一工坊 | 分别通过 21/21、17/17、13/13。工坊含合装还原、两版本后端、EXE 启动自检。 |
| 两套只读基线 | 0.9.5 与 0.9.5+ 各检查源码目录及 ZIP。每次 22 个文本定位点匹配，4 轮临时副本装卸后，game、gui、基础 aces、实际加载的 aces 四份档案的 SHA-256 均与各自基线一致。 |
| 本机成品 | ZIP 43,216 字节，SHA-256 为 `a8e7b32bd37d085986a3aa9c125c5661ac933da92597f077e820112e438f85fe`。私仓根目录与工坊 dist 的 EXE 均为 204,288 字节，SHA-256 为 `c64d9dd5338beed23e383314449859bb7e4e777d6835d2737bf09dc2299ec3ca`。 |
| 工坊联动 | 覆盖更新的修复与回归已单独提交。EXE 内的 14 份 Python 文件已与 Git 源码逐个对照（详见 `mod-manager/开发记录-统一模组工坊.md`）。 |

### 游戏内勾验

每项记录客户端版本、地图、玩家舰、敌友设置，留一份本场日志。不同设置用新对局比较。

| 项目 | 观察什么 |
| --- | --- |
| 原版回退 | 先开优化打一场，再保存「原版海战」重开同图。核对原版人数、名单、泊位、起航和单笔收益，确认重开面板仍选中原版。 |
| 编成与出生 | 固定玩家舰和地图，各开一场原版编成、同权重混编、全舰种混战。另用同一编成开关分层泊位，记录两队实际人数、舰种与出生点。测试「跟随原版人数」和自定义人数，单列小图的泊位上限。 |
| 动态选敌与反击 | 关闭后观察恢复原版选敌，再开标准或强同舰种偏好。记录舰种、当前目标、何时受击及换目标时间，另做关闭跨级反击的对照。 |
| 四档玩家倾向 | 同地图、同舰与相近航线分别开低调、标准、积极、高压。记录观察时长、首次被盯上的时间及同时攻击玩家的敌舰数，多局比较。 |
| 击沉弹窗、预览与结算 | 舰艇击沉应显示通用摧毁提示，空中目标保留空战提示。用历史模式 Tribal、无会员或额外加成，逐笔对照银狮/研发。完整击沉候选 2420/212，原版 161/35。候选重损与本人补沉各 1210/106，共享 0/0。胜利、占点与其他奖励单列。 |
| 噩梦档 | 敌方噩梦、玩家倾向跟随难度时观察高压表现。再手选低调，复核手选优先。记录是否持续开火、首生和重生是否一致，以及有无停火或卡顿。 |

<a id="session-settings-096"></a>

## 2026-12-03 · Codex · 修复 0.9.6 启用社区模组后的海战设置保存

**只在启用海战模组时向 `0.9.6` 社区会话注入独立配置与开关，并在退出时比对写回主配置，修好了会话改设 `saved=false` 丢配置的问题。**

19:15 的游戏日志中，两次保存均返回 `saved=false`，主配置与 `.prev` 均在临时会话中打开失败。主安装的配置存在且可解析。官方启动器为社区模组新建 `work` 目录，海战界面和后端因此读不到工坊已启用的设置。

修复只在已启用海战模组时向会话提供独立的配置和海战启用标记，正常退出时对比内容再写回。如果工坊同时修改了主配置，会话改动单独保留。正式存档和现有偏好保留。0.9.6 的其他适配沿用原有工作。

25 项海战测试通过。使用安装后的启动脚本、当前配置副本和 0.9.6 自带的 JSON 模块，在脚本测试环境点保存，下一次会话读回每队 28 人、敌军噩梦、友军简单。另验证停用、双方同时修改、读坏配置后的恢复和回退原启动脚本。新一局游戏窗口内的点击尚待玩家验证。

修复工具为 [patch_096_session_settings.py](tools/patch_096_session_settings.py)，参数为游戏根目录，加 `--restore` 可还原。只识别已核对的官方脚本和此修复，遇到其他版本会保留现状。本机另留修前备份与原件（`<GAME_ROOT>/work/unified-manager/stock-backups/0.9.6-naval-settings/community_mod_session.py`）。安装前后主配置的 SHA-256 均为 `a4c727156c18eef90da29b15d1f973cff8f179eecc4740fe3698e8d7b6a3a379`。
