# WOP 0.9.5 载具模组开发与交接手册

> **本页重点**：整理自阿末（`GSEMS`）工作区的 WOP `0.9.5` 载具开发与交接实战参考（涵盖原版变体对照起手、`F-22A`/`YF-23` 成品拆解、内构/雷达/挂载与多 AI 接力校验基线）。  
> **阅读提示** · 原作者工作区的文件名仅用于对照历史说明，相关工程与游戏数据不随本文分发。 当前可读的 [示例工程](../../mods/README.md) 与 [接口文档](wop-v1.6-transitional/README.md) 另列。

适用于 Windows 离线版 **WOP 0.9.5 / 客户端 2.61.0.11 / 模组 API 1**。交接基线取自 2026 年 11 月 21 日的实际安装。第一次接手，建议先让一辆沿用原版资源的变体走通「科技树 → 机库 → 试驾 → 重启读档」，再换自己的模型。这样，新模型一旦消失，就有一辆走过同一注册流程的对照车。

## 一、接到工程先认清这三份成品

| 已安装包 ID | 版本 | 成品 ZIP 的 SHA-256 前 12 位 | 本次交付内容 |
|---|---|---|---|
| `amoe_pack` | 0.0.2 | `2c43228cebe0` | 七种载具、十个注册 ID。包括中国载具、T‑14、FOG‑M、BMPT‑34 和 Jagdpanzer E‑100，后三者各有一个旧银币版兼容 ID。 |
| `amoe_aviation_f22` | 1.2.11 | `85f7149bb00c` | F‑22A。沿用 F‑15C MSIP II 的游戏基型，在美国空军树的 F‑14D 后挂接，有独立模型、飞行配置、六种固定挂载及两张资料图。 |
| `amoe_aviation` | 1.2.0 | `50fe69bd30f6` | YF‑23。基型为 F‑15E，挂在 F/A‑18D Late 后。使用单独的 ZIP，当前资料图走基型回退。 |

**F‑22A 最终取舍。** 当前是空对空挂载，已撤回对地预设、相应舱内挂点改动和专用矢量机动模式。普通喷口动画及操纵仍在。1.2.11 相对上一版把焰根和外层半径收小 10%、主焰半径收小 5%。配置已经从成品回读，喷口下缘在全油门和不同俯仰角下的最后一点穿模，仍需实机画面确认。

最后一次交付只撤回了**挂载页强制开启的武器透视**。飞机 ZIP 仍是 1.2.11，GUI 则恢复到加筛选之前的版本。用户接受「可能要试飞再回机库才看到弹药」的表现。源码里仍有旧补丁描述，供安装器识别并移除它。重新启用会让固定机炮也在挂载页高亮。查一个功能是否生效，要沿构建和安装入口看实际调用。F‑22A 构建入口（`aviation/f22.py`） · GUI 安装与撤回（`aviation/install.py`） · 退役透视补丁（`aviation/f22_preview.py`）

## 二、新作者的第一辆车

本手册的 PowerShell 命令从工作区 `GPT` 根目录运行。源码在 `GPT/amoe_release`，离线游戏安装在同级的 `WarThunderOffline`。换电脑后，先把这两个目录的实际位置对上。以下示例使用随游戏提供的 Python。

```powershell
$wop = (Resolve-Path '../WarThunderOffline').Path
$py = Join-Path $wop 'runtime/python/python.exe'
$out = Join-Path $env:TEMP 'amoe-handoff-packages'
```

1. 在独立测试安装中，将 `Mod/Examples/training_variant` 复制到 `Mod/training_variant`。在游戏的「选项 → 模组管理器」刷新并启用，再正常退出、重启。示例默认关闭。验收目标是注册表出现 `mod_training_variant_m2a4`，科技树多出可选变体，原来的 M2A4 仍能选。交接时已经用当前加载器在隔离目录编译通过这个示例。
2. 开发自己的车时，复制示例并换一组稳定的 ID。例如包名用 `studio_demo`，载具用 `mod_studio_demo_m2a4`，基型仍填 `us_m2a4`。同一个包 ID 只保留一个启用来源；目录版和 ZIP 版并存会造成重复注册。中文名以后可以改，已发给玩家的 ID 会关联拥有权、改装和自定义预设。
3. 打 ZIP 时，打开压缩包首先应看到 `mod.json` 和 `vehicles.json`。清单和文本 BLK 用 UTF‑8，包内引用用相对路径和正斜杠。加载器对 ZIP 的大小检查按**解压后 128 MiB**计，F‑22A 和 YF‑23 拆成两包就是可参考的组织方式。
4. 最小变体跑通后，再逐次加入自定义单位 BLK、模型、独立预设和资料图。每加一层就重跑原先通过的入口。做科技树时分别记录 `base` 和 `treeAfter`，前者决定继承谁的数据，后者决定显示在哪辆车之后。还要在相应国家、载具分类和高级载具栏里实际看一次。

API 1 的最小包样例、字段定义及启停方式可直接随工程转交。示例清单（`Mod/Examples/training_variant/mod.json`） · 示例载具（`Mod/Examples/training_variant/vehicles.json`） · 离线版模组制作教程（`Mod/模组制作教程.md`）

## 三、一个改动实际要经过哪些文件

| 看到的现象 | 应查的层 | 工程例子 |
|---|---|---|
| 管理器有包，科技树找不到车 | 清单、启用状态、基型、国家分类、树位置及旧 ID 的隐藏规则 | 加载器（`wop095/mod_loader.py`） · 航空包注册（`aviation/build.py`） |
| 机库有名称和参数，场景里没有机体 | 单位 BLK 的模型名、GRP/DXP 配对、安装计划及游戏端实际资源路径 | F‑22A（`aviation/f22.py`） · YF‑23（`aviation/yf23.py`） |
| 外观正确，内构悬空、点不中或提示错位 | 外观骨架、内构网格、可拾取碰撞边界和部件名称要分别对齐 | 航空内构绑定（`aviation/f22_interior.py`） · E‑100 边界同步（`wop095/e100/sync_damage_bounds.py`） |
| 模型带了挂载，卡片却空白或改装栏仍显示旧装备 | 游戏挂点、预设、经济条目、图标资源和玩家已存的选择 | 槽位与图标（`aviation/f22_loadout.py`） · 改装映射（`aviation/f22_modifications.py`） |
| 商店中文正确，击毁信息却显示内部 ID | 各界面读取不同的本地化键。F‑22 同时提供 `_shop`、`_0`、`_1`、`_2` | 战斗与商店用名（`aviation/f22_names.py`） |
| 改了脚本或模型，重启仍是旧表现 | 查生成包、已安装 ZIP、散装 GRP/DXP、生成注册表，最后查游戏实际载入的归档 | 航空安装器（`aviation/install.py`） · 原生资源同步（`tools/Sync-ModResources.ps1`） |

航空扩展里，`nativeFiles` 把包内 BLK 映射到游戏资源路径；`clientAssets` 里的 GRP、DXP 或任务文件还要部署到对应的客户端目录。两个游戏界面脚本又由安装器按成员更新到 `client/gui.vromfs.bin`。这就是为什么最后一次 GUI 修复可以完全不动 F‑22A 的 ZIP。地面整合包的散装文件由自己的安装计划部署。通用示例复制进 `Mod` 即可，复现整合包则要走配套安装器。

## 四、构建、预检和安装

**复现航空包。** 使用作者原档 `atz_f_22a_free_flight_v1.04.zip` 和 `YF-23.zip`，下列命令假设它们位于当前用户的 Downloads。换目录时传入实际的 `--downloads`。保持原档，构建器会检查依赖、模型名、资源路径、版本和包体积。航空安装器还会预检既有 0.0.2 整合包和 T‑14 履带基线，即使两个航空包之间没有声明依赖。

```powershell
& $py -B -X utf8 .\amoe_release\aviation\build.py --root $wop --downloads "$env:USERPROFILE\Downloads" --output-dir $out
if ($LASTEXITCODE -ne 0) { throw '航空包构建失败' }
& $py -B -X utf8 .\amoe_release\aviation\install.py $out --root $wop --check
if ($LASTEXITCODE -ne 0) { throw '预检失败，请核对报错的文件和版本' }
```

`--check` 的 `pending` 表示待写入的文件数。新安装可以大于零；同一成品刚安装好，再跑应为零。如果只需交接或核验，运行到这里即可。正式安装时先正常退出游戏，再执行：

```powershell
& $py -B -X utf8 .\amoe_release\aviation\install.py $out --root $wop
if ($LASTEXITCODE -ne 0) { throw '安装失败' }
& $py -B -X utf8 (Join-Path $wop 'tools/prepare_mods.py')
if ($LASTEXITCODE -ne 0) { throw '模组注册失败' }
& (Join-Path $wop 'tools/Sync-ModResources.ps1')
if ($LASTEXITCODE -ne 0) { throw '客户端资源同步失败' }
```

用 `Start-Offline.ps1` 正常启动；已有独立试飞档时，传入它的 `-DataDir`。当前组合应看到三个包加载、包错误数为零，F‑22A 机库日志出现 `current=mod_amoe_aviation_f22_f22a`、`loaded=mod_amoe_aviation_f22_f22a` 和 `ready=true`。这能证明机库已载入该机。再从玩家实际入口检查外观、挂载、试飞和返回后的状态。

**从纯净 0.9.5 首次接手整合包。** 使用工作区根目录的 `阿末整合包0.0.2（WOP 0.9.5适配）.exe`。可先运行 `& '.\阿末整合包0.0.2（WOP 0.9.5适配）.exe' --check $wop`，通过后在安装器界面安装。标准版和二次元版使用同一份载荷。升级过航空 GUI 的环境优先使用航空安装器检查当前组合。向他人转交时，附上原模型的作者、来源版本、所用贴图及允许的分发方式，并保留现有安装器的免费资源提示。整合包构建（`wop095/build_release.py`） · 安装器界面（`Checker.cs`）

## 五、美术和动画，先把实物放进同一场景

**对齐外观与内构。** 在 Blender 同时载入作者外模、内构和挂点骨架，固定机头方向、比例和原点；让接手人看到同一个中立姿态。用正侧、俯视、正面加一个斜视角核对；舱门和伸缩挂架还要留关闭、运动中、完全展开三帧。先看挂物是否跟随正确父节点，再改局部坐标。静态偏移恰好修好一帧，却在另一帧穿模，是本次弹舱返工的直接教训。给进气道加黑色封面也曾遮住错误位置，实机成了明显黑块，最后恢复了原外观。F‑22A 内构对照场景（`aviation/model_source/F-22A 内构对照.blend`） · E‑100 定稿场景（`wop095/e100/revised/jagdpanzer-e100.blend`）

**保留材料和动画关系。** 导出时保留每个面角的 UV、拆分法线、绕序和材质槽。先用原灰色机身、座舱玻璃、左右发动机及起落架逐项对照，再调整某个材质。遇到近看正常、拉远消失或变糊，要分别检查 LOD 网格与纹理 mip。F‑22A 的可见喷口和粒子有各自的节点；一层尾焰转了、另一层仍笔直时，应分别追踪两个发射节点的父级。记录中立位置，随后对比左右两端的动画。PW‑Mk.I 可作另一套美术管线的对照，它是独立工程。PW‑Mk.I 外模导出（`../PW-Mk1/war-thunder-build/visual/export_airframe.py`） · LOD 处理（`aviation/highest_lod.py`） · 尾焰节点（`aviation/f22_exhaust_mesh.py`）

**地面载具的两个反例。**

- **T‑14 履带。** 多次重建候选履带后，最终交付用回经确认的原模。成品检查同时核对 `ussr_armata.grp` 和单位 BLK 中的 `VehiclePhys/tracks`。换版本后要重复检查正常外观、内构、试驾前进和倒车，再返回机库。静态哈希能找出错装的履带；履带到底动没动，要看运行画面。
- **Jagdpanzer E‑100 内构。** 外观包和 `_xray.grp` 单独交付，乘员及部件要同时核几何、骨架、碰撞和拾取提示。删除已弃用的部件时，还要清掉单位声明、修理项及绑定，否则网格消失后仍可能被选中。最终模型核验清单保留了源资源和成品哈希；旧 Blender 检查报告单独标注了实机测试状态。定稿模型清单（`wop095/e100/revised/model-verification.json`） · 退役部件清理（`wop095/e100/aiming_drives.py`）

**详情图和缩略图。** F‑22A 用带原涂装及起落架的游戏模型，在 Blender 用两个正交机位分别渲染。详情图机头朝右下，缩略图从另一侧看、机头朝左下。Cycles 输出 960 × 580 透明底 PNG，按 alpha 轮廓裁边、等比居中，导出 512 × 256 和 76 × 68 的 RGBA AVIF。小图要按原尺寸看，尤其留意翼尖、垂尾和起落架。用完整载具 ID 在 `unitImages` 下分别注册 `detail` 与 `thumbnail`，发布前从 ZIP 解码两张图。常规构建读取已有 AVIF，改过 Blender 场景后需要另行渲染。本工程留有两张 PNG 母图和成品 AVIF；当时的 F‑22A 卡图脚本及部分场景输入位于临时目录，换电脑重拍需要另备这些源文件。详情母图（`aviation/model_source/F-22A 资料图.png`） · 缩略母图（`aviation/model_source/F-22A 缩略图.png`） · 航空成品图（`aviation/payload/f22_cards`） · 地面载具双图注册（`wop095/vehicle_art.py`）

## 六、挂载、改装和已有玩家存档

在游戏里选一次挂载，至少会经过四个对应关系：**实体槽号及模型节点 → 预设里的槽号和组件 ID → 编辑器里的显示列 → 商店、图标和存档里的条目**。排查时，选一个容易辨认的例子，例如「仅左侧」。从机库切到右侧、净挂，再保存一份自定义预设，重启读回。观察模型在哪一侧、图标落在哪一列、实际试飞加载了什么。三个位置对不上，就从第一个分歧往回查。

| 这次遇到的坑 | 可复用的修法和验收点 |
|---|---|
| 9X 跟着整套预设出现，无法单独勾；保存后若干挂点互相覆盖 | 查是否放在强制公共配置中，再核每个可选槽的编辑器层级。保留物理槽号，给独立可选槽分开展示列。验双侧、仅左、仅右、净挂。槽位实现（`aviation/f22_loadout.py`） |
| 弹体能看到，顶部挂载卡没图；改装页还列着基型的旧装备 | 从最终的槽号和预设 ID 生成经济组件、类别、数量和图标。检查挂载卡、选择页和改装树三个入口。改装树适配（`aviation/f22_modifications.py`） |
| 撤回对地预设后，旧存档还引用退役项 | 旧混装只过滤退役槽位；旧纯对地预设回退到标准空空；主动保存的净挂仍是净挂。保留已有研究及部分进度。对同一档连续读取两次，并检查另一架飞机的自定义挂载。自定义预设迁移（`aviation/f22_custom_loadout.py`） · 研发权益迁移（`aviation/amoe_f22_progression.py`） |
| 想高亮所选导弹，却把机炮内构也照亮 | 游戏的 `weapon_air` 是整类航空武器筛选，会包含固定机炮。比对首次开机库和试飞返回后的挂载页，分别记录当前预设和视图。F‑22A 最终恢复原生预览。 |
| HUD 显示干扰物总数，试飞只有热焰弹 | 分别核对投放器、装填类型、总容量、试飞载入和 HUD 分项。画面方向有疑问时，从机尾及侧面观察初始发射位置；单张拖尾图不足以确认局部坐标轴。干扰物装填适配（`aviation/f22_countermeasure_loadout.py`） |

数值和视效也要分别验。例如 F‑22 私有雷达中，两项上限分别由读卡界面的对应字段给出，项目把它们设为 20；四条多径曲线的拐点按需求由 60 改为 1。交接记录写「曲线值 1」，物理单位尚未证实。类似需求优先限定在本载具的私有配置，并回读最终打包字段，避免把游戏数值写成现实性能结论。私有雷达配置（`aviation/f22_radar_settings.py`）

## 七、发版验收与故障定位

| 阶段 | 一次有区分度的检查 | 应留下的证据 |
|---|---|---|
| 构建与注册 | 校验 ZIP 的 CRC、成员名唯一性、引用目标和大小；按载具 ID 查注册表以及启停状态 | 包版本、完整 SHA-256、加载报告、模组指纹 |
| 初次进入机库 | 冷启动直达该车。从科技树、改装、挂载三个入口检查名称、图标、模型及返回按钮 | 本次 PID 对应的日志；同一视角的正常外观与内构截图 |
| 动态验证 | 飞机看左右两侧及开合全过程；地面车看履带正反转、部件是否随正确骨架运动 | 能看出动作起止的短录像，写清预设和观察方向 |
| 跨场景与持久化 | 从机库出发、试飞或试驾、返回，再切预设并重启。用一份已有档和一份新建测试档对照 | 冷启动与返回后两次结果、保存前后槽位、复现步骤 |
| 升级与重装 | 包含旧混装、净挂、已有解锁和部分研究进度。安装完成后再跑一次相同预检 | `pending: 0`、变更文件清单、可定位的上个正常版本 |

**黑屏、白模或模型消失。** 先记下问题发生在登录前、机库选车时，还是进试飞时。相同客户端和测试档先选一辆已知正常的基型，再只替换一组资源复现。登录页点不到时先检查窗口模式、分辨率和点击区域；单车失败时先查资源名、GRP/DXP 和版本；只在挂载切换时失败则查预设和界面脚本。这三条路径会产生相似画面，修复位置完全不同。

**源码正确，玩家仍然看见旧效果。** 从 `Mod` 打开实际成品并核对哈希；确认部署后的散装资源；检查 `work/mod-runtime/registry.json` 的 `loaded`、载具 ID 与 `fingerprint`，再比 `data/client-build.json` 的 `modsFingerprint`。如果问题在 GUI，读回实际 GUI 成员。脚本用例可以证明切预设时发生了哪些调用；一次 `ready=true` 可以证明载具已载入；弹体有没有穿模、点击框有没有跟着滚轮移位，最终要在玩家报告的界面重现。

下面这组只读命令可以在目标电脑上区分「文件已经复制」「模组已经注册」和「客户端使用了同一组模组」。沿用第二节的 `$wop`。

```powershell
$registry = Get-Content -LiteralPath (Join-Path $wop 'work/mod-runtime/registry.json') -Raw -Encoding utf8 | ConvertFrom-Json
$build = Get-Content -LiteralPath (Join-Path $wop 'data/client-build.json') -Raw -Encoding utf8 | ConvertFrom-Json
$registry.loaded
$registry.units.PSObject.Properties.Name -contains 'mod_amoe_aviation_f22_f22a'
$registry.fingerprint -eq $build.modsFingerprint
Get-ChildItem -LiteralPath (Join-Path $wop 'Mod') -Filter '*.zip' -File | Get-FileHash -Algorithm SHA256
```

编写本手册时，以上命令列出了第一节的三个包，两项判断均为 `True`。从作者原档在临时目录重新构建后，两份航空 ZIP 的完整 SHA-256 均与安装版一致，安装预检返回 `pending: 0`。最小 M2A4 示例也通过隔离编译，生成了独立的单位 BLK。尾焰穿模和冷启动弹药透视沿用第一节的实机验证状态。

## 八、升级、回滚和移交

1. 发版前留一份能正常进机库的基线，记录 WOP 版本、客户端版本、模组包、GUI 成员及散装资源哈希。工程中的 `纯净离线版快照.txt` 指向 **2.59.0.92** 的增量快照，只适合其标明的基线。要恢复 2.61.0.11，先找到同版本原始资源及对应快照清单。增量快照仍依赖列入清单的共享资源。快照工具（`snapshot_offline.py`）
2. 安装器在 `work/backups/amoe-wop095-时间戳/` 下写 `files.json`，其中每个相对路径都有 `before` 和 `after`；`files/` 保存原先存在的文件。一次变更中途失败，安装器会恢复已写入的文件。事后人工回滚要先对照当前哈希，确保后续更新没有再修改该文件；涉及 GUI 归档时同步核对 `data/client-build.json`。保留玩家 `Save`、账号和按键设置。事务安装实现（`wop095/apply_update.py`）
3. 小范围回滚优先按成员进行。这次撤回 F‑22A 的透视，目标只有 `scripts/weaponry/weaponrypresetswnd.nut` 和 `scripts/dmviewer/dmviewer.nut`。复装后回读整个 GUI 的 3,252 个成员，均与加透视前的备份一致，飞机 ZIP 哈希也仍是 1.2.11。这种检查能发现“机炮高亮修好，却把上一次尾焰调整也退掉”的连带回归。
4. 移交时一起交付成品、源码、作者原档清单、可编辑的 Blender 场景及贴图、构建命令、验收证据和已知现象。把测试档和临时文件的用途写清楚；从接手人的目录实际跑一次构建，能提早发现遗落在 Downloads 或临时目录里的素材。

每次交付用下面六项就能让下一位开发者接着干：

```text
适配版本和包 ID：
成品路径、SHA-256 和上个正常版本：
本次改动的源文件及最终生效的资源：
从哪种安装/存档开始，复现或验证走了哪些游戏入口：
包内回读结果、脚本测试结果、实机画面各证明了什么：
仍待复测的现象、可回退的最小范围及对应备份：
```
