# 空战 AI 编队飞行与 AC8 友军指令 (`air_wingman_ac8`)

> 版本 `0.4.15-mvp` · 可热配超前油门和减速板。新档待实机，0.4.14 的超前减速和雷达告警已实测。
> 目标客户端：WOP 0.9.5 / `>=2.61.0.0 <3.0.0`（实查基线 `2.61.0.11`）  
> 装载器：`D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py`

## 已实现能力

- **AC8 风格友军编队指令**。通过无线电轮盘（`T -> 7. AC8 编队指令`）、原生快捷无线电与聊天命令支持：
  1. `FORM_UP`（无线电「集合与归队 → 普通集合」）
  2. `ATTACK_TARGET`（读取玩家 `wtoffline_air_ai__contact` 集火，无锁定拒绝且维持原态，摧毁或丢失 >10s 回退 `COVER_ME`）
  3. `COVER_ME`（护航掩护，复用 `airparticipants.nut` `pursued()` 拦截 5 km 内追尾敌机，无威胁时贴近伴飞）
  4. `DISPERSE`（散开自由猎杀）
  5. `HOLD_FIRE` / `SP_WEAPON`（独立停火开关与 `useAuxWeapon` 导弹门控，非编队阶段沿用原版反制和避让）
  6. `RTB`（返航降落补给后自动重新起飞归队）
  7. `FORCE_REJOIN`（无线电「集合与归队 → 强制归队」，也可在聊天里输入 `/forcerejoin`。12 秒内按架等待安全窗口，一次同步到长机后方，随后正常接近槽位。已落地、正在返航、原版正在避障的僚机必须先满足编队接管条件。逐架结果记入黑盒）
- **编队飞行**。原型用长机飞行轨迹定义槽位，长机滚转时槽位高度保持相对于长机的位置。远处截入预计航迹，靠近后沿槽位的速度收拢。重编、接近和守位共用一套转向，油门与减速板仍每 0.05 秒刷新。快速下沉、低表速或姿态发散会解除守位标记。将 `strongRejoin.trajectoryPrototype` 设为 `false` 可切回 0.4.10 的跟飞和自动汇聚路径。
- **同步机动趋势**。默认开启。僚机接近槽位、航向接近且表速充足时，用长机开始滚转和俯仰的角速度提前转动目标姿态。槽位速度仍由各机的轨迹独立计算。只把 `strongRejoin.maneuverCueEnabled` 设为 `false` 可对照 0.4.11 的控制效果。短时对照可把 `diagnostics.intervalSec` 改为 `0.1`。日志记录 `cueBankDeg`、`cuePitchDeg`、`turnReqMps2`、`turnCapMps2`、`turnCmdMps2`、`turnAuthority`、`bankCmdDeg` 和 `bankCapDeg`，可和 `nG` 实测过载一起看。
- **地形避险与安全汇聚**。重编下沉明显快于长机时先回正止沉，地形风险过高时交还原版避险。超过 3.5 公里时可触发距离汇聚。超过 1.2 公里时，原型每当距离相比上次记录缩短 30 米，就重新开始 25 秒计时。汇聚先测地形、水面及友机间距。合格才落在长机后方约 650 米，离地或水面至少 300 米。手动归队与自动汇聚共用冷却，手动另检查长机姿态、表速和落点前方两秒的净空。
- **开局编队**。战前默认复制玩家机型给三个预选僚机。用 squadRoster.matchPlayerAircraft 选择 same_unit、same_family 或 off。formationStartup.preferBehind 默认优先离玩家近的后方出生位，joinDelaySec 和 slotStaggerSec 默认在玩家离地 3 秒后，每隔 1 秒放行一架。两项设为 0 可立即入队。
- **实机验收**。每秒记录模式、淡入进度、整机姿态误差和横滚误差。用 `upY` 对照 `goalUpY` 确认机背朝向，`rollOmega` 与 `rollDvCmd` 可核对横滚响应。自然入槽时的 `bindSent` 统计当前一次入槽的绑定。`omegaAxisSign` 三项是对内置轴转换的修正，默认全 1，旧默认配置可直接使用。
- **集火和归队黑匣子**。集火回执记录长机选中目标和距离；僚机每秒记录任务目标、原生反馈的实际目标以及弹药变化。原生反馈当前不能区分雷达锁定与其他选中方式，所以记 `sensor=unknown`。弹药下降记录为观测值，发射方式和命中仍需对照实机。安全汇聚成功时记录 `manual`、`distance` 或 `rejoin_time` 与进度；`closingMps` 为正表示当前正在缩小与三维槽位的距离。
- **小队绿名机制说明**：通过官方 `set_bot_squad` API 将选中僚机编入与玩家同组的 `squadId=1`，使记分板、小队图标、战斗日志与小队语音合法变绿（`DISPERSE` 或停用自动恢复）；经实查 `2.61.0.11` 全量脚本，离线 AI 无联机共享 `MPlayer.squadId` 写入接口，战场 3D 抬头蓝标颜色由 C++ 渲染侧控制，保持零内存偏移合规边界不越界改写。
- **可改僚机数量**。编辑运行时空战配置的 `wingmanCount`。默认三架，设为一架时更容易观察单机恢复和归队。


## 进阶使用教学

### 大转弯与极限跟飞对照

在管理器打开空战模组的「热配置」，找到下表三项，按列修改后点「保存并校验 JSON」。每轮用同一架长机、同一队形和相近的起始离地高度及真空速。

| 热配置项 | 随包默认 | 已实测能自然回槽的一档 | 极限试飞档 |
| --- | ---: | ---: | ---: |
| `strongRejoin.maxTurnG` | 4.5 | 5.5 | 15.0 |
| `softLock.maxAccelMps2` | 45.0 | 55.0 | 150.0 |
| `strongRejoin.maxBankDeg` | 72.0 | 72.0 | 89.0 |
| 转向修正上限，m/s² | 44.13 | 53.94 | 147.10 |

转向修正取前两项折算后的较小值。极限档的 15.0 是试验用的修正量设定，实测过载看 `nG`。89° 是代码允许的目标倾侧硬上限，还会同时放宽计算目标俯仰时用到的角度范围。实际指令会受姿态和过载等保护约束，见 `turnAuthority`。止沉时改用抬头方向，而且共用这个转向修正上限，所以极限档也会放大止沉动作。

1. 保留 `diagnostics.intervalSec=0.1`。先高空平飞确认三架站稳，再做一次约 90–120° 的转弯，拉平后保持速度。黑盒里的 `turnCapMps2≈147.10` 和 `bankCapDeg=89` 证实极限档已读取。
2. 拉平后等自然回槽。逐架看 `closingMps` 何时持续转正，以及是否在没有汇聚的情况下进入 `SOFT_LOCK`，并连续 3 秒离各自槽位不超过 65 米。对照用的本机汇聚窗口是无进展 35 秒、距离门槛 4000 米。
3. 如果僚机反复翻滚、反复触发 `stopSink`、持续掉高度或依赖汇聚才能回槽，记下时间和机号。对照 `bankCmdDeg` 与 `wmBankDeg` 看机体有没有跟上姿态命令，再用 `turnCmdMps2` 与 `turnAuthority` 看是否退回保护。

本机已实测并保留极限档。实测有僚机短暂倾侧超过 90° 后仍能自然回槽，因此 89° 要看成目标指令上限。判断是否失控时，连着看实际倾侧、槽距和后续是否回槽。

退回已实测能回槽的一档时，只把这三项改回 **5.5 / 55.0 / 72.0**。管理器的「恢复默认模板」会同时恢复其他热配置到随包默认值。

### 超前减速与长机告警

- 做对照时先让已超前的僚机和长机保持同向平飞，再让长机开始滚转或爬降。黑盒 `overshootPower=true` 表示符合独立控油条件，`trimOvershoot=true` 表示同时符合平飞减速条件。缓坡同向时可独立控油并保留姿态跟随。接近保底表速时收板，有速度余量才开板。进入明显滚转、陡爬／陡降或近地保护时退出专用控制，真正需要低速救援时优先恢复速度。
- 用 `cmdPwr` 和 `actPwr` 对照命令与实际应用的油门，`actAb` 按原版仪表要求同时检查应用油门是否达到加力区。超前、平稳且恢复至安全表速后，退出一级低速保护所需的额外速度由 15 m/s 改为 2 m/s。
- 进管理器的空战「热配置」，在 `speedMatching` 里修改 `overshootThrottleLimit` 和 `overshootAirbrakeLimit`。默认都是 `0.40`，分别表示平飞超前减速时的油门上限和减速板最大开度。油门可调范围为 0.08～0.92，减速板为 0～1。想温和一些可试 `0.50` / `0.30`，恢复本版设定就把两项改回 `0.40`。
- 这两项按实际表速逐步生效。表速只比保底值高 8 m/s 或更少时收板并以保速油门为准。余量从 8 到 13 m/s 时逐步靠近设定值，且减速板仍需要有足够的超前速度、可用减速板和合适的迎角、过载。实机核对 `actPwr` 与 `actBrk`，升级时可直接保留自己的热配置。
- 告警诊断读取游戏离线飞行界面的原始回调。起局先找 `WTOFFLINE wingman threat probe ready`。长机被雷达跟踪时找 `signal=radar_track`，原版雷达报发射时找 `signal=radar_launch`，原版导弹逼近告警时找 `signal=missile_warning`。需要用能够显示相应告警的机型实测，按告警出现时间与告警类型核对。
- 本机 0.4.13 和 0.4.14 均实测读到了 `radar_track` 与 `radar_launch`，独立的导弹逼近告警仍待采样。黑盒里的 `hudIndex` 是界面槽号，`rangeRel` 是界面提供的相对距离值。导弹实体与实际制导目标仍待确认。僚机释放干扰或拦截来弹是下一阶段的独立试验。

## 开关与复原

```powershell
$PY = "D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe"
$SM = "D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py"

& $PY -X utf8 $SM install "D:\WarThunderOffline\wop-script-mod-loader\projects\air-wingman-ac8-mod\package\air_wingman_ac8" --enable
& $PY -X utf8 $SM disable air_wingman_ac8
```
