# WOP `0.9.5` 升级 `0.9.5+`（`WtSynth`）完整指南与常见 Bug 排雷手册

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商业倒卖、二改再分发必须同协议强传染开源，详见 `LICENSE` 与 `NOTICE.md`）  
> **适用基线**：WOP `0.9.5` → WOP `0.9.5+`（客户端引擎底稿仍为 `2.61.0.11`，补丁示例包 `wop_0.9.5+_smaller.wtpack` / 工具 `WtSynth.exe` V1.2.0-r2）  
> **阅读定位**：先用下面的速查表按症状直达排雷点；从零更新请直接按第二节「零风险并存四步法」照单走完，不要跳步。

---

## 🔍 故障症状快速检索表（置顶速查）

| 你遇到的现象 / 报错关键字 | 真实原因一句话 | 跳转直达 |
| --- | --- | --- |
| 登录后弹窗 **`本地登录服务响应失败，请重试。`** | `backend/service.py` 查 `ownedUnits` 没写 `.get()`，存档里只要有“已停用/未加载的 Mod 载具”就直接 `KeyError` 炸断登录服务 | [→ Bug 1](#bug-1登录后提示本地登录服务响应失败请重试) |
| `WtSynth` 预演报 **`仍缺少 4 个必需文件 (31.11 KB)`** 或 **`3 个必需文件 (31.07 KB)`** | `Mod/config.json`（39 B 原版空配置）或 v1.6 多次套娃备份把旧补丁版 `crew_qualifications.py` / `profile_progression.py` / `rebuild_mod_resources.py` 顶了回来 | [→ Bug 2](#bug-2wtsynth-预演报缺少-4-个3111-kb或-3-个3107-kb必需文件) |
| `client/aces.vromfs.bin` 读取或覆盖报 **`EPERM` / 权限拒绝** | 管理器写入时附带的管理员 ACL 锁，普通权限下连只读校验都会被挡 | [→ Bug 3](#bug-3clientacesvromfsbin-报-eperm-权限拒绝) |
| 同步旧 `Mod/` 后载具不显示 / 报 **`未知载具字段：fm, gold, model`** / 装旧 v1.6 框架把新版弄崩 | 官方 `0.9.5+` API 1 仍不支持 `assets` / `wpcost` / `localization` / 脚本；把旧版 v1.6 框架直接覆写进去会覆盖新版 `service.py` 等核心模块 | [→ Bug 4](#bug-4mod-不生效报未知载具字段fm-gold-model或装回旧版-v16-框架炸服) |
| 迁到新目录后要求重输密码、忘记本地密码 | `account.json` 只存 60 万次 PBKDF2 哈希（无明文），Windows DPAPI 自动登录凭据不会随文件夹复制到新路径 | [→ Bug 5](#bug-5迁到新目录后要求重输密码--忘记本地密码) |
| 脚本模组 `air_wingman_ac8` 在 `0.9.5+` 上 `check-compat` 报 **3 处 `.das` 锚点失效** | `0.9.5+` 重写了 `let cruise` 括号、移除了巡航 `attackAltRange`、并将陆历 CAS 拆到 `offline_ground_cas.das` | [→ Bug 6](#bug-6脚本模组在-095-上的锚点漂移以-air_wingman_ac8-为例) |
| 自定义飞机/直升机模组在 `0.9.5+` 管理器里显示已注册、科技树可见，但进游戏缺本体配置或落到错误目录 | `0.9.5+` 原版 `backend/mod_loader.py` 把 `flightmodels` 错拼成了 `gamedata/units/flightmodels/<name>.blk`，而引擎实际读取 `gamedata/flightmodels/<name>.blk` | [→ Bug 7](#bug-7自定义飞机直升机-blk-被错写进-gamedataunitsflightmodels) |
| 更新完能不能删老 `0.9.5` 目录？能省出 90 GB 吗？ | 删旧**不会坏新**（NTFS 硬链接计数 2→1），但也**不会省出 89 GB**，只会释放未硬链接的几 GB 独有文件；删前记得先抢救 `.wtsynth\backups\` | [→ 第四节](#四更新后能不能删除旧-095-节省空间ntfs-硬链接真相) |
| 准备自研/维护 `0.9.5+` 模组管理器、补丁升级、VROMFS 重打包或沙盒回归测试 | 易踩 6 类工程暗坑：套娃覆盖原版备份、空字段污染指纹、26,080 文件磁盘假死、`wpcost` 整表互斥、宿主机脏基线污染沙盒、改了脚本忘重编单文件 EXE | [→ 第五节](#五095-适配与模组工具链掉坑经验与避坑建议) |

---

## 一、`WOP 0.9.5+` 与 `WtSynth` 核心更新总览

**`0.9.5+` 在同底包 `2.61.0.11` 上塞进了三时代步兵、内置两台载具和 25 个后端模块改动，靠 `WtSynth` 同盘输出到新目录可复用约 89 GB 零冗余资产。**

### 1. 工具本身：`WtSynth.exe`（V1.2.0-r2）在干嘛？
- **定位**：开源的 WOP 多版本合成、SHA-256 校验、双向差分升级/降级与备份工具（需 `.NET 8` 桌面运行时 x64）。
- **省空间核心机制**：只要源目录和输出新目录在**同一个 NTFS 盘符**，未改动的海量游戏素材通过 **NTFS 硬链接复用**（在 `0.9.5 → 0.9.5+` 实测中，11,556 个文件约 `89.06 GB` 硬链接复用，仅从差分包写入约 `330.88 MB`）。
- **近期关键特性**：
  - `V1.1.0` 新增「备份与恢复」中心（打包 `.wtbackup` 归档）以及原地迁移的事务恢复点；
  - `V1.2.0` / `V1.2.0-r2` 引入 `.wtpack v3`、DXT5 地图纹理可逆重排以及 `client/ui/`、`client/sound/` 分段 Zstandard 二进制差分。

### 2. 更新包本身：`wop_0.9.5+_smaller.wtpack` 到底改了什么？
对差分包尾块清单实拆核对后确认：它的 `packKind` 为 `WopDeltaPatch`、`engineVersion` **依然是 `2.61.0.11`**、`recipeId` 也沿用 `wop_0.9.5_2.61.0.11`，实际上是对 `0.9.5` 的一次**大型增量强化包**（共打包 `205` 个新增/改动文件、`189` 个去重对象，并标记清理 `ModCompat_v0.1.3-snapshot.exe` 与 `wtsynth_state.json`）。主要改动集中在四大块：

1. **步兵模式三时代铺开（现代 / 二战 / 冷战）**
   - 现代阿尔马萨 `almassa_infdom`（`data/infantry/`）：补齐同局原生选装选点、整队阵亡后换生命与 5% 概率抽载具重生、AI 移动与楼顶落差判断、AI 调用原生 `F` 破障拆墙、步兵栏与中文击杀提示；
   - 新增二战步兵 `granitograd_infdom`（`data/ww2-infantry/`）与冷战步兵 `kivu_infdom`（`data/coldwar-infantry/`），均支持街机与历史；
   - 配套塞入 `pkg_infantry` / `pkg_infantry_hq` 模型贴图与 `client/patch/` 下 **54 个步兵补丁文件**。
2. **原生内置两台社区载具 Mod**
   - `Mod/m1agds`（v1.4.1）：M1 AGDS 弹炮合一防空车（美系 VIII 级 ADATS 折叠组，权重 12.3，双 35 mm + ADATS），附 `client/content/pkg_dev/res/` 模型；
   - `Mod/zbd100`（v0.1.8）：ZBD100（中系陆战 VIII 级 ZBD04A 研发线，权重 12.7），附 `client/content/pkg_local/res/` 模型，并在 `data/client-build.json` 记录了履带与场景碰撞修复（`offlineZbd100.modelRepair`）。
3. **客户端核心与一批顽固体验修复**
   - `client/win64/aces.exe`、`client/aces.vromfs.bin`、`client/game.vromfs.bin`、`client/gui.vromfs.bin`、`client/lang.vromfs.bin` 与基准包 `data/client-base/2.61.0.11/aces.vromfs.bin` 全面换新；
   - `data/client-build.json` 新增记录：`groundAiBehavior`（陆历 AI 自适应难度、占点、近战与硬核小队协同）、`battleSkinRepair`（局内涂装）、`battleDecalRepair`（局内贴花）、`gameplayPauseRemoval`（移除局内菜单暂停）、`offlineReplayCameraRepair`（回放常规视角与传感器视角解耦）、`offlineSquadColors`、`offlineBattleMarkers`、`offlineProfileCatalog` 以及 `uk_mosquito.grp` 模型更新。
4. **后端经济与玩法系统大扩张**
   - `backend/` 新增 11 个模块并改写 14 个旧模块，新增或更新了第 24 赛季战斗通行证（`battle_pass.py`）、动态分房权重（`dynamic_battle_ratings.py`）、金鹰宝箱、本地加成卡、活跃时长奖励、战斗参与度、研发效率、武器挂载解锁权与载具涂装目录；
   - `backend/mod_loader.py` 扩展了 `validate_doctrine`（`aiDoctrine.ground` 策略）与 `resolve_module_changes`（改装件/弹药/经济改写），并同步更新 `bin/NetworkGuard.exe` 与免费声明校验脚本。
   - *注：部分构建的差分包内可能夹带 `.cache/daslang` 缓存、`output/cover-background-*` 封面图或 `deployment.json.before-*` 等制作者工作区残留，属于打包时未筛选掉的无害文件，不影响运行。*

---

## 二、零风险标准更新流程（推荐「输出到新目录」并存四步法）

**先锁存档并把老管理器逐个退回原版，再让 `WtSynth` 输出到新目录并迁回 `Save/`，新目录跑绿之前绝不动原目录。**

强烈建议**不要一上来就对现役目录选「原地迁移」**。同盘符走「输出到新目录」靠硬链接只多占几百 MB，新目录跑通前老目录一根毛都不伤。

### 第一步：先锁存档（在动任何管理器之前）
1. 彻底关闭游戏客户端、`WarThunderOffline.exe` 以及所有 Mod 管理器。
2. **右键 → 以管理员身份运行** `WtSynth.exe`。
3. 切到左侧 **「备份与恢复」** → 选中 `<旧版游戏目录>` → 勾选 `账号存档`、`离线原生存档`、`客户端配置`（对应 `client/config.blk`）、`Mod`（以及需要的 `任务`；800+ MB 的 `回放` 一般不建议勾）→ 点击 **「立即备份」** 生成 `.wtbackup`。
4. 备份完成后**先关掉 `WtSynth.exe`**，防止与下一步的管理器抢写文件。

### 第二步：严格串行把老目录退回“纯净 0.9.5”
只要老目录装过脚本叠加器或过渡期管理器 v1.6，必须按**先外后内、开完一个关掉再开下一个**的顺序还原：
1. **先退脚本叠加器**：管理员运行 `wop-script-mod-loader\scriptmod_restore_all.cmd`（或打开管理器点全部还原 + `verify`），确认还原完成后**彻底关闭窗口**。
2. **再退过渡期管理器 v1.6**：运行 `WOPModManager-Admin.cmd`：
   - 停用所有已启用的载具/武器 Mod → 点击 **`应用`**（让 `char.vromfs.bin`、`aces.vromfs.bin`、`grp_hdr.vromfs.bin` 回归原版）；
   - 点击 **`框架补丁`** → 确认卸载框架补丁并恢复安装前 `backend` → 等日志完成后**彻底关闭窗口**。
   - *卡在 3 个文件报错请看下面 Bug 2，从最早一份原始备份还原即可。*

### 第三步：用 `WtSynth` 并存迁出 `0.9.5+` 新目录
1. 重新 **右键 → 以管理员身份运行** `WtSynth.exe`，切到左侧 **「版本迁移」**。
2. 确认参数：
   - **当前本地 WOP 目录**：`<旧版游戏目录>`（如 `D:\WarThunderOffline\WarThunderOffline`）
   - **升级 / 降级包**：指向 `wop_0.9.5+_smaller.wtpack`
   - **更迭方式**：选 **`输出到新目录`**（如 `D:\WarThunderOffline\WarThunderOffline_095+`），**不要勾选强制复制**；
   - **存档继承选项**：选择继承当前 WOP 存档（按需同步 `client/config.blk`）；
   - **高级选项**：保持勾选 **`写入后校验 SHA-256`**。
3. 先点 **`预演更迭`**：确认黄条提示 **`缺失: 0 (0 B)`**（若仍提示缺失 3～4 个小文件，直接跳转 [Bug 2](#bug-2wtsynth-预演报缺少-4-个3111-kb或-3-个3107-kb必需文件)）。
4. 预演全绿后，点击 **`开始迁移`** 等待完成。

### 第四步：完整性校验 + 裸机进机库验货
1. 切到左侧 **「完整性校验」**，用包内基准清单对 `<新版游戏目录>` 跑一次快速校验确认无缺失/损坏。
2. **先不装第三方 Mod**，直接双击 `<新版游戏目录>\WarThunderOffline.exe` 进游戏验四件事：
   - 账号能正常登录进机库；
   - 原有账号进度与载具都在；
   - 步兵模式入口与内置的 `M1 AGDS` / `ZBD100` 正常显示；
   - 登录界面是否有透明遮罩挡点击（`0.9.5+` 包内 `data/client-build.json` 不包含旧版 `loginOverlayFix` 记录，如复发再按需单独修）。

---

## 三、实踩 7 大常见 Bug 根因与精确排雷手册

**这 7 个高频崩溃全集中在旧存档下标越界、`v1.6` 框架误写以及飞机 `flightmodels` 错配路径，照症状表按编号点杀补丁即可。**

### Bug 1：登录后提示「本地登录服务响应失败，请重试。」

- **触发场景**：更新到 `0.9.5+`（或者停用了某款自定义载具 Mod）后，输入正确账号密码登录以前买过该 Mod 载具的老账号时，后端本地服务直接断连报错，没买过 Mod 载具的新号却能正常进。
- **真实根因**：`backend/service.py` 存在 3 处对 `self.catalog[...]` 的无保护下标访问，没有做 `.get()` 判空；只要存档的 `ownedUnits` 里残留着当前未加载的 `mod_<id>_*` 载具 ID，登录初始化执行 `_sync_linked_units` 就会立刻抛出 `KeyError`，而 `service.py` 的 `/v1/local-login` 把非预期异常吞掉或中断响应，前端就弹出「本地登录服务响应失败，请重试。」（注：官方 `Mod/README.md` 声称停用 Mod 不影响存档，但官方代码此处确实漏写了容错）。
- **精确修复（不删存档、不丢进度）**：在 `<新版游戏目录>\backend\service.py` 补齐下面 3 处 `.get()` 判空：
  1. `_is_owned`：
     ```python
     # 原句：master=self.catalog[unit].get('masterUnit')
     master = self.catalog.get(unit, {}).get('masterUnit')
     ```
  2. `_sync_linked_units`：
     ```python
     # 原句：for slave in self.catalog[name].get('slaveUnits',[]):
     for slave in self.catalog.get(name, {}).get('slaveUnits', []):
     ```
  3. `_rank_available`（防止登录进机库后打开科技树计算等级前置时二次触发 `KeyError`）：
     ```python
     # 原句：if (candidate := self.catalog[name]).get('country') == definition.get('country')
     if (candidate := self.catalog.get(name)) and candidate.get('country') == definition.get('country')
     ```
- **极易踩的坑**：报错当下游戏客户端 `aces.exe` 和后台拉起的 `python.exe`（本地登录服务）**仍在运行旧代码**；改完 `service.py` 后必须**完全退出游戏窗口和残留进程**，再重新启动 `WarThunderOffline.exe`。

---

### Bug 2：`WtSynth` 预演报缺少 4 个（`31.11 KB`）或 3 个（`31.07 KB`）必需文件

- **触发场景**：明明已经用管理器停用 Mod 并点了卸载框架补丁，预演仍弹窗阻止：`仍缺少 4 个必需文件 (31.11 KB)`，退完一遍又变成 `仍缺少 3 个必需文件 (31.07 KB)`。
- **真实根因**：这两个数字对应着精确到字节的 4 个非打包小文件（合计 `31,852 B = 31.11 KB`）：
  1. `Mod/config.json`（差的那 `39 B`）：本地残留了启用/停用记录（约一百多字节），而 `WtSynth` 输出到新目录时校验的是原版 39 字节空 JSON（LF 换行、UTF-8 无 BOM，`SHA-256: afacdcdb70786edb87ad01501099ef85672c6028ea1f0309a477662db5cc92d1`）。
  2. `backend/crew_qualifications.py`（原版 `7,706 B`）、`backend/profile_progression.py`（原版 `13,660 B`）、`tools/rebuild_mod_resources.py`（原版 `10,447 B`）合计 `31,813 B = 31.07 KB`：如果历史上反复安装/卸载过多次 v1.6 框架补丁，管理器默认只回退**最近一次**备份，会把“已经带过旧补丁的套娃备份”当原版还原回去，导致这 3 个文件始终多出几百字节。
- **精确解法**：
  1. 先把 `<旧版游戏目录>\Mod\config.json` 写回原版 39 字节空配置（确保提前备份过 `Mod/`）。下面一条 PowerShell 命令使用无 `BOM` 的 `UTF-8` 写入标准空 JSON，清掉所有旧模组开关记录；运行无报错即代表恢复到 `WtSynth` 可通过校验的干净状态：
     ```powershell
     [IO.File]::WriteAllText('<旧版游戏目录>\Mod\config.json', "{`n  `"apiVersion`": 1,`n  `"enabled`": {}`n}`n", [Text.UTF8Encoding]::new($false))
     ```
  2. 从 `<旧版游戏目录>\work\mod-manager\framework-backups\` 里找到**最早时间戳那一份**原始安装备份（例如最早的 `YYYYMMDD-HHMMSS-install`），把上述 3 个文件强制拷回对应路径后再点「预演更迭」即可直接变 `缺失: 0`。

---

### Bug 3：`client/aces.vromfs.bin` 报 `EPERM` 权限拒绝

- **现象**：以普通权限运行工具或校验脚本时，读取/写入 `client/aces.vromfs.bin` 直接报错 `EPERM: operation not permitted`。
- **根因**：管理器在重建 `aces.vromfs.bin` 后会收紧或继承管理员 ACL；而且旧版资源重建和脚本叠加器各自持有不同阶段状态。
- **解法**：所有涉及客户端还原与迁移的操作统一**右键以管理员身份运行**；在用 `WtSynth` 迁移前，务必先用管理员权限跑完 `scriptmod_restore_all.cmd` 解锁还原基线。

---

### Bug 4：Mod 不生效、报「未知载具字段：fm, gold, model」，或装回旧版 v1.6 框架炸服

- **现象 A**：同步老目录的 `Mod/` 到 `0.9.5+` 后，官方 `0.9.5+` 模组管理器里载具包报错 `未知载具字段：fm, gold, model`，`pl15` / `aim9x` 挂载包不显示。
  - **原因**：`0.9.5+` 官方自带的 `backend/mod_loader.py`（API 1）能力边界目前仍较窄，**会直接隔离未知字段**（这是安全隔离，不会弄坏游戏），并且**当前不支持以下四类能力**：

| 能力项 | `0.9.5+` 官方自带接口 | `wop-mods` 过渡期 v1.6 / 脚本叠加器依赖现状 |
| --- | --- | --- |
| 独立载具数值 / 科技树位置 / 改装件 | ✅ 支持（新增 `economySource`、`techTreeFolderWith`、`addModifications`、`aiDoctrine`） | 仅载具注册表部分对齐 |
| 自定义 3D 模型（`.grp` / `.dxp.bin` + `grp_hdr`） | ❌ 不支持（连内置 `m1agds`/`zbd100` 也是直接放进 `pkg_dev`/`pkg_local`） | `su47_s37`、`adm141_tald` 依赖 `vehicle.asset` |
| 挂载 / `char/wpcost.blk` 修改 | ❌ 不支持（`rebuild_mod_resources.py` 只重打 `aces.vromfs.bin`） | `pl15_flankers`、`aim9x_block3`、`adm141_tald` 核心依赖 |
| 动态本地化（`lang/*.csv`） | ❌ 不支持 | 武器与新载具译名依赖 `localization` |
| 局内行为脚本（`.das` / `.nut` / `ailist.blk`） | ❌ 不支持 | 需继续走 `wop-script-mod-loader` |

- **现象 B（红线警示）**：**千万不要把面向旧 `0.9.5` 的过渡期 v1.6 框架补丁直接点进 `0.9.5+`！**
  - **原因**：旧版 v1.6 `framework\` 会直接覆盖 `backend/service.py`、`modes.py`、`bots.py`、`air_bots.py`、`mod_loader.py` 等核心文件，而这批文件在 `0.9.5+` 已全部大幅重写（包含步兵三图、通行证 S24、动态分房、内置 `m1agds`/`zbd100` 逻辑）。硬装会直接把 `0.9.5+` 盖坏，必须等适配 `0.9.5+` 的新版整合管理器，或将所需模组改写为原生形态/独立补丁。

---

### Bug 5：迁到新目录后要求重输密码 / 忘记本地密码

- **原因**：每个本地账号的 `Save/<账号名>/account.json` 里保存的是 `600,000` 次迭代的加盐哈希（`salt` + `verifier`），**本地不存任何明文密码**；而「自动登录 / 记住密码」走的是本机 Windows 用户凭据绑定，换了新游戏根目录后需要重新输入一次。
- **排障**：
  - 记不清账号名时，直接查看 `<游戏目录>\Save\` 下的子目录名和 `data\active-save.txt`；
  - 只是先测试新版本、暂时想不起原号密码，直接在登录页点「注册」建一个新测试号即可，不会影响原有存档目录。

---

### Bug 6：脚本模组在 `0.9.5+` 上的锚点漂移（以 `air_wingman_ac8` 为例）

- **现象**：`naval_ai_overhaul`（`v0.2.7-mvp`）与 `adm141_tald_decoy`（`v0.3.0-mvp`）可直接无修改通过 `0.9.5+` 只读 `check-compat`；但旧版 `air_wingman_ac8`（`v0.4.16-mvp`）在 `0.9.5+` 上会报 3 处 `.das` 文本锚点不匹配：
  1. `game/es/offline_air_participants.das`：`let cruise` 行上游新增了括号 `(phase != 2 && wtoffline_air_ai__keepCruise)`；
  2. `game/es/offline_air_participants.das`：`if searching || (phase == 2 && wtoffline_air_ai__keepCruise)` 巡航限高判断在 `0.9.5+` 已被上游移除；
  3. `game/es/unit_spawn_and_route.das`：陆历 CAS 系统在 `0.9.5+` 被拆入独立文件 `game/es/offline_ground_cas.das`。
- **兼容解法（已落地至 `scriptmod.py` 与 `air_wingman_ac8 v0.4.17-mvp`）**：
  - 修复 `scriptmod.py` 的 `_pack_vromfs_from_baseline`：当某个 `target` 下全部 `textPatches` 均标记 `"optional": true` 且该文件不在当前基线 VROMFS 中时，与 `check_compat` 一样安全跳过而不报错；
  - 在 `script_mod.json` 中为 `let cruise` 配双版本多候选 `anchors`，将巡航限高与旧 `unit_spawn_and_route.das` CAS 补丁标为 `"optional": true`，同时新增同样标为 `"optional": true` 的 `game/es/offline_ground_cas.das` 守卫补丁，实现一份 ZIP 同时通过 `0.9.5` 与 `0.9.5+` 双基线校验。

---

### Bug 7：自定义飞机/直升机 BLK 被错写进 `gamedata/units/flightmodels/`

- **触发场景 & 为什么极其隐蔽**：
  - 装上模组后，管理器日志一片绿、科技树图标也挂上去了，偏偏一进游戏就缺本体配置或者直接吃瘪；
  - 最坑人的是这颗雷专挑**空军模组**炸：`tankmodels`（陆战）在游戏里本来就住在 `gamedata/units/tankmodels/`，所以拿官方内置的 `M1 AGDS` 和 `ZBD100` 怎么测都风平浪静。直到真正塞入自定义飞机（如 `Su-47` / `S-37`），才揪出 `0.9.5+` 原版 `backend/mod_loader.py` 一刀切拼路径 `gamedata/units/{family}/{name}.blk` 的上游 Bug：把 `flightmodels` 也硬塞进了 `gamedata/units/flightmodels/<name>.blk`，而战雷引擎实际读取的是 **`gamedata/flightmodels/<name>.blk`**（又是一起经典的「清单能认 ≠ 文件落对地方」）。
- **避坑建议**（`modloader-v2` 的路径分流与自动升级解法已同步收录于 [WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md](WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md)，这里专记防复发底线）：
  1. **任何载具加载器 / 打包器改动必须“陆空双测”**：绝不能看坦克模组过了检就默认飞机也没事，`tankmodels` 和 `flightmodels` 在游戏目录层级上本来就不对称。
  2. **校验 `aces.vromfs.bin` 时“正反双断言”一起写**：除了检查正确路径 `gamedata/flightmodels/<name>.blk` 确实落盘，顺手加上**负向断言**确认错误路径 `gamedata/units/flightmodels/<name>.blk` 根本不存在，省得旧 Bug 哪天换个马甲卷土重来。

---

## 四、更新后能不能删除旧 `0.9.5` 节省空间？（NTFS 硬链接真相）

**同盘符下新旧目录靠 NTFS 硬链接共享 89 GB 底图，删掉老目录既不会伤新版本，也腾不出 90 GB 磁盘空间。**

1. **删老目录不会弄坏 `0.9.5+`**：如果迁移时选的是同盘 `输出到新目录`，那 `~89 GB` 游戏大文件是以 **NTFS 硬链接** 共享同一份硬盘数据块的。删除旧目录只是解除旧路径的目录项引用（链接计数从 2 降为 1），新目录里的文件数据纹丝不动。
2. **但也根本省不出 90 GB**：在资源管理器右键看旧目录显示几十 GB 只是统计幻觉。真正只有旧目录一份、删掉后能还给磁盘的，仅是旧 `aces.exe` / VROMFS、`work/` 旧备份、重复那份 `Save/` 与录像、以及 `.wtsynth/backups/`，**通常只有几百 MB 到几个 GB**。
3. **清理前两条底线**：
   - 在适配 `0.9.5+` 的新版整合管理器完全跑通并实机验绿之前，**建议先保留旧 `0.9.5` 目录**作为最便宜的对照基线和退路；
   - 真准备删除旧目录前，**务必先把 `<旧目录>\.wtsynth\backups\` 里的 `.wtbackup` 备份归档移到新目录或安全位置**，避免把升降级前的完整存档保险箱一并扬掉。

---

## 五、`0.9.5+` 适配与模组工具链掉坑经验与避坑建议

如果后面还要自己维护或二开 `0.9.5+` 的兼容补丁、统一工坊或者打包测试脚本，下面这 6 笔实打实交过学费的工程经验能帮你少走大半弯路：

1. **补丁升级绝不“叠罗汉”覆盖原版备份（防套娃 + 哈希校验）**
   - 打 `modloader-v1 -> v2` 这类升级补丁时，最忌讳在已经被改过一轮的文件上再打一遍补丁，或者顺手拿“带旧补丁的副本”去覆盖原版备份。
   - **避坑姿势**：首次安装时就把原版文件钉死在独立原始备份区且永不覆盖；升级时必须先校验原始备份的 `stockSHA256`，确认逐字节纯净再从头重打新版补丁。备份缺失或哈希对不上就立刻报错刹车，宁停勿盖。
2. **纯净态指纹（`modsFingerprint`）零漂移原则**
   - 像 `backend/mod_loader.py` 扩展输出字段（比如新增 `"names"` 列表）时，只要目前没有模组写入任何条目，**宁可不输出这个键，也不要往结果里塞一个 `"names": []`**。
   - 否则就算玩家把所有 Mod 全关了，生成的清单指纹依然会和原版对不上号，触发一连串无谓的指纹差异告警。
3. **重封 `aces.vromfs.bin` 远离“26,080 小文件磁盘全拆”**
   - 拿原版拆包工具往硬盘里哗啦啦解出两万多个小文件再回封，一次动辄卡 4 分钟以上。慢得像死机不说，半路还特别容易撞上杀软扫描锁或目录 ACL 报错。
   - **避坑姿势**：能走纯内存流式拼装就直接内存重封并附带 SHA-1 往返校验，实测提速约 40 倍，还顺带消灭了一地临时碎片文件。
4. **`wpcost.blk` 按载具单位块合并，告别“整表互斥”**
   - 以前只要两个挂载模组都动了 `wpcost.blk`，管它改的是不是同一架飞机都直接一刀切互斥，结果 `adm141`（F-14/F-18）、`aim9x`（F-16）、`pl15`（J-16/J-11/J-15）谁都别想同开。
   - **避坑姿势**：在 `plan` 预检阶段把合并粒度下钻到具体的载具 unit block；只要各模组改的机型互不重叠就放行合并，**只在真正动到同一架飞机时才精确拦截报错**。
5. **沙盒回归测试必须防“宿主机已装 Mod 污染”**
   - 直接从现役 `WarThunderOffline_095+` 目录克隆测试沙盒时，如果宿主机自己正开着某几个 Mod 覆写，拷过去的基线其实已经脏了，测试立刻就会测出玄学假阳性/假阴性。
   - **避坑姿势**：沙盒初始化阶段强制从锁定的纯净基线（`stock-backups` / `stock-aces` / `client-base` 等）还原底稿并刷新测试 `client-build.json` 哈希，保证宿主机开不开 Mod 都不影响沙盒自测。
6. **单文件内嵌引擎打包防“改完代码忘重编 EXE”**
   - 只要用了“把 Python 引擎压进 `engine.zip` 再嵌进单文件 `.exe`”这类壳子架构，就一定要刻在脑门上：**改完 `.py` 源码并跑通单元/沙盒测试，不等于桌面上的 `.exe` 也变新了！**
   - **避坑姿势**：每次动完引擎代码，收尾前务必重跑构建脚本（如 `build.ps1`）重新编包，并且瞄一眼 `.exe` 和刚改的 `.py` 时间戳，别拿着旧 EXE 去游戏里空转半天还纳闷“我明明修了怎么没生效”。

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
