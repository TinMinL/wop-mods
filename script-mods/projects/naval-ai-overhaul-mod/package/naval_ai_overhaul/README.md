# 海战 AI 优化重构 (`naval_ai_overhaul`)

> 版本：`0.2.7-mvp`（海战 AI 全权重混编，开局与重生按舰种分配泊位）  
> 目标客户端：`>=2.61.0.0 <3.0.0`（已在 WOP 0.9.5 / `2.61.0.11` 全套基线验证）  
> 装载器：`D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py`

## 已实现能力

- **止血重构**：移除 `missionbuilder.nut` 对海战硬写的 `speed = 30.0` 与统一 `battle_center`，接入 `aidirector.nut` 运行期调度并补齐海战 AI 重生 `flightPayload`、`unitAttackTarget` 与 `request.props.uniqueName`（保持重生后战场称呼仍为玩家名）。
- **行为树与占点分流**：在 `ailist.blk` 追加去除了全队强制跟长机锁的 `offlineShipBot`（亦可通过 `naval_ai_overhaul.json` 热切换回原版 `shipBot`），按近海艇/驱逐/防空巡洋/巡洋/战列舰分层分配 `ndom_capture_area_*`（`bot_goal_*`）与宽距深水侧翼航点（`naval_flank_*`），并在开局、重生与服务端均明确赋予 `fire_at_will` 与敌方全员目标集 `unitAttackTarget`。
- **合法自动损管仲裁**：利用原生服务端事件（`EventShipRequestRepairBreaches`、`EventExtinguishSystemActivateExtinguisher`/`TurnOffExtinguisher`、`EventRepairSystemRequestRepair`）补齐 AI 舰艇堵漏抽水、灭火与模块维修闭环；按优先级单任务专注执行以规避 `shipboardDamageControlWeight` 与 `crew_survive_effort` 多项并发惩罚，全程沿用原版乘员时间参数。
- **水深防搁浅与卡死脱困**：`tracedown_normalized` 对比 `get_water_level()` 前方 250 m 扇区水深避浅 + 20 s 净位移 < 25 m 判卡死自动转向脱困。
- **热开关与局内诊断播报**：支持通过 `work/mod-runtime/script-mods/naval_ai_overhaul.json` 实时调参，并将 `diagnostics.inGameChatReport` 设为 `true` 时在局内小队聊天低频提示损管/避浅/卡死/重生触发。
- **Phase 2 `ammoPolicy` 按舰种/炮位智能配弹**：在开局与每次重生为 AI 舰艇的主炮/副炮/高炮显式配置 `bullets{i}` + `bulletsWeapon{i}` + `bulletsCount{i}`（默认战列主炮优先 AP/APC、巡洋优先 AP/SAP、防空巡与副炮优先 SAP/近炸高爆、驱逐与快艇保留高爆/SAP/APHE，高炮弹链优选 HE/通用，彻底解决原版 2.61 舰炮默认全打股票 HE 的问题；并保留热配置随时开关与调整）。

## 开关与复原

`mixedRoster.ignoreBattleRatingLimit` 默认为 `true`。每队按 `ratios` 分配舰种，在该国对应舰种中等概率抽取，缺该国舰池时用全局舰池。开启时，即使旧热配置里仍留着 `matchBattleRatingBand: true`，也使用全权重。关掉 `ignoreBattleRatingLimit` 可恢复按房间权重选船，再开启 `matchBattleRatingBand` 可恢复按房间权重开放舰种。

`respectBoatOnlySpawn` 默认为 `false`。原先拿到浅水艇泊位的 AI 可换到同队大船泊位，有空位才换。设为 `true` 会让这些 AI 继续开快艇。没有可用大船泊位时使用快艇，快艇也可使用空闲的大船泊位。玩家可选泊位保留。重生根据舰种选已分配的泊位，原版仍决定何时允许 AI 进入下一条命。混编配置在下一场生成 AI 名单时生效。

```powershell
$PY = "D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe"
$SM = "D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py"
$PKG = "D:\WarThunderOffline\wop-script-mod-loader\projects\naval-ai-overhaul-mod\package\naval_ai_overhaul"

# 游戏版本更新后先做只读兼容性体检
& $PY -X utf8 $SM check-compat $PKG

& $PY -X utf8 $SM install $PKG --enable
& $PY -X utf8 $SM disable naval_ai_overhaul
& $PY -X utf8 $SM restore-all
```
