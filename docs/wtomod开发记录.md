# WT 模组开发记录（PL-15 / J-16）

> 用途：给 Codex 交接、也给自己复盘。最后更新：2026-11-20 16:05
> 当前状态：**0.9.5 移植包已到 v2.1.0（含 18 发 Kh-38ML/MT）；机腹工具与单层分发包就绪；游戏内验证仍未做（启动器需要管理员权限）。**

## 0. 目录与版本

- 游戏根：`D:\WarThunderOffline\WarThunderOffline`（外层 `D:\WarThunderOffline` 只是父目录）
- 当前版本：WOP 0.9.5 / 客户端 **2.61.0.11**
- 旧版备份（0.9.0 时代）：`D:\WOP_Backup_20261119\` 与同名 zip
- 移植工作区：`D:\WarThunderOffline\pl15-port\`（构建脚本与包源码）

## 1. 0.9.0（2.59.0.92）阶段的教训

### 1.1 模组不是自包含的

旧方案里 PL-15 由这些**程序侧**代码在启动时编译、部署：

```
backend/mod_air_weapons.py       挂点/预设/经济组件生成
backend/mod_air_experimental.py  实验挂架（双联/炸弹架改挂）
backend/mod_j16_belly.py         J-16 机腹双联架骨骼移位
backend/mod_loader.py            清单解析与调用
tools/apply_mod_models.py        air.grp 片段替换/恢复
tools/Deploy-ProbeResources.ps1  aces 覆盖层合并
tools/Sync-IndependentClient.ps1 档案同步与指纹
GUI: modregistry.nut             wpcost 运行时注入
```

只发 `Mod\pl15_flankers` 给别人 → 管理器显示“已加载”，但游戏里什么都没有。
这是当时重复踩的坑：**“已加载”只代表后端认了清单，不代表客户端部署成功。**

### 1.2 ZIP 结构

loader 只认 ZIP **根目录**的 `mod.json`。当时打的两个包多套了一层
`pl15_flankers/`，实测报 `KeyError: "There is no item named 'mod.json'"`。
正确做法：要么发文件夹，要么 zip 根就是 `mod.json`。

### 1.3 下载来的 9X 包为什么用不了

`aim9x_fa18e` 使用 `files` 字段（按档案覆盖 aces/char）。旧接口没有实现，
未知字段被静默忽略，所以“已启用、零效果”。结论：改接口前先看清单字段是否在
`mod_loader` 里有实现。

### 1.4 机腹模型的坑

- `j16BellyModel` 需要 `air.grp` 的 J-16 骨骼片段 SHA 精确匹配；
- 应用前会备份完整 `air.grp` 到 `work\backups\j16-model-archives\`；
- 状态写在 `work\mod-runtime\model-state.json`；
- **停用后不要先删 model-state.json**，否则没法恢复模型。
- 启动器必须在客户端完全关闭时运行，直接开 `aces.exe` 不会应用。

### 1.5 旧方案的经济数据怎么来的

0.9.0 没有 char 覆盖层：`modregistry.nut` 在 GUI 里读 `registry.json` 的
`airWeaponAdditions`，往 `get_wpcost_blk` 里注入组件和自定义槽。
0.9.5 的后端不再产出这个键，所以 2.61 必须走 `char.wpcost`。

## 2. 0.9.5 / v1.5 framework 适配（2026-11-20）

### 2.1 装了什么

- v1.5 framework 已安装（10 个 backend/tools 文件被替换，管理器自动备份）：
  `work\mod-manager\framework-backups\20261120-013037-install\`
- framework verify 通过：framework 1.2 / manager 1.5.0 / client 2.61.0.11
- 影响：只改 `backend` 与 `tools/rebuild_mod_resources.py`；不动 aces/char/Save。
  回滚：`python wopmod.py --root <game> framework remove`

### 2.2 v1.5 的接口约束

- 旧 `airWeaponAdditions` / `j16BellyModel` 被明确拒绝，必须改用 `air.loadout`；
- `air.loadout` = 每架飞机一份**完整 unit BLK** + `weaponPresets` + `names`；
  管理器不生成挂点、不解析发射器语义；
- `char.wpcost` 是**整份 wpcost 字节覆盖**，单 owner，和 br/ammo 互斥；
- 新字符串必须进 `names`（≤512 项），aces 重建时按清单顺序追加进 nm 表。

### 2.3 关键发现

- 0.9.5 安装时已把 `data\client-base\2.61.0.11\aces.vromfs.bin` 钉成基础档案，
  和当时的 `client\aces.vromfs.bin` 同哈希；重建以它为 base，**不用理旧
  `work\patches`（它已过期，j_16 还是旧版本）**。
- 2.61 客户端里已经有 stock `gamedata/weapons/rocketguns/cn_pl15.blk`（2163 B），
  所以不再移植武器数据，直接引用 stock 路径。
- 2.61 的 `char\...\wpcost.blk` 是 SLIM_ZST（依赖 char 的 nm，54,937 个名字），
  管理器不会为 wpcost 扩 char nm。因此我们生成 **FAT_ZST（自包含名字表）**，
  类型字节 2；stock char 里本来就有类型 2 的档案，引擎可解析。
- unit BLK 用 SLIM_ZST（类型 4）+ `names` 注入；`work/blk-tool` 的
  `serialize_slim_zst` 会把 section 里的字符串补进 InvNames，所以构建后要
  **从最终 InvNames 反推 manifest names**，顺序必须与重建时的追加顺序一致。
- J-16 骨骼片段在 2.61 `air.grp` 中的位置变成 **offset 34,809,600**，
  长度仍是 134,800，**内容和 0.9.0 完全一致**（SHA256
  `2efd29f8fe517fb01696ec0617b03f644495df94e11e01d2c71605ecdd822ed0`）。
  机腹补丁只需换 offset，`after` 片段可直接复用。

## 3. 本次产物

### 3.1 包（已安装到游戏）

`D:\WarThunderOffline\pl15-port\package\pl15_flankers\`

- `mod.json`：id `pl15_flankers`，version **2.0.1**，
  capabilities `air.loadout` + `char.wpcost`；
- `native\j_11b.blk` / `j_15t.blk` / `j_16.blk`：完整 unit BLK（2.61 基础 + 追加）；
- `presets\*.blk`：8 个整套预设；
- `char\wpcost.blk`：FAT_ZST 全量 wpcost（约 1.13 MB）；
- 预设：
  - J-11B：6 发
  - J-15T：8 发
  - J-16：10 / 14 / 14+2 / 16 / 机腹 16+2 / 机腹 18

### 3.2 构建脚本（可重跑）

- `build_package.py`：从 base aces 解码三机 → 克隆单弹/双联/外侧挂点 →
  生成 unit BLK、预设、manifest（names 自动推导）
- `build_wpcost.py`：从 base char 的 wpcost 克隆组件/预设/自定义槽 →
  输出 FAT_ZST `char\wpcost.blk`
- `inventory.py` / `roundtrip.py` / `dump_*.py` / `scan_airgrp.py` / `belly_audit.py`：
  只读审计工具

### 3.3 管理器命令

```powershell
$V='D:\WarThunderOffline\群友mod示例教程工具\wop模组制作通用接口兼管理器-v1.5'
$G='D:\WarThunderOffline\WarThunderOffline'
$PY="$G\runtime\python\python.exe"
& $PY -X utf8 "$V\wopmod.py" --root $G framework verify
& $PY -X utf8 "$V\wopmod.py" --root $G validate 'D:\WarThunderOffline\pl15-port\package\pl15_flankers'
& $PY -X utf8 "$V\wopmod.py" --root $G install 'D:\WarThunderOffline\pl15-port\package\pl15_flankers' --enable
& $PY -X utf8 "$V\wopmod.py" --root $G verify
```

## 4. 当前验证状态

已完成（文件层）：

- framework verify 通过；
- 包 validate 通过；
- 安装/应用后 `wopmod verify` 通过：registry 指纹与 client-build 一致，
  `acesSHA256` 与文件哈希一致；
- 解包复查：aces 里 `weapon_presets` 含全部预设名；char 里 wpcost 含
  `rocketguns_cn_pl15`、6 个 J-16 预设、以及各槽的
  `mod_pl15_flankers_*` 自定义选项。

**未完成：游戏内验证。** 启动器需要管理员/网络隔离权限，当前会话启动报
`add temporary sublayer failed: 0x00000005`，游戏没起来。需要用户手动以管理员
运行 `Start-Offline.ps1`，然后检查：

1. 进机库 J-16 → 挂载，是否出现 10 / 14 / 14+2 / 16 发；
2. J-11B 6 发、J-15T 8 发；
3. 机腹 16+2 / 18 需要在装完机腹模型工具后再测。

如果菜单完全不显示：优先怀疑 wpcost FAT_ZST 没被客户端接受，
备选方案是改回 SLIM 并把新名字补进 char nm（需要扩展管理器，风险更高）。

## 5. 待办（下次继续）

1. 用户以管理员启动游戏，确认菜单/预设；截取或记录表现。
2. 机腹模型工具（安装/复原一键）：
   - offset 34,809,600 / size 134,800；
   - before SHA `2efd29f8…` / after SHA `3a6640f1…`；
   - `before.bin` / `after.bin` 已生成在 `pl15-port\belly_tool\`；
   - 还需写 `安装.ps1` / `复原.ps1` / cmd 包装 + 说明。
3. 打可分发的 zip：
   - `pl15_flankers` v2.0.1（mod.json 在根）；
   - 机腹模型工具包；
   - 人类/AI 两份安装说明（参照 0.9.0 版本）。
4. 把本文件复制到游戏根目录一份，方便 Codex 读取。
5. 视游戏内结果决定是否补 localization CSV（当前预设可能显示英文/原始 key）。

## 6. 回滚

- 只停用模组：
  `wopmod.py --root <game> disable pl15_flankers` 或管理器停用 → 会按 base 重建。
- 卸载模组：`remove pl15_flankers`（管理器会检查存档引用）。
- 卸载 framework：`framework remove`（使用
  `work\mod-manager\framework-backups\20261120-013037-install\`）。
- 机腹模型：用工具复原；或从
  `work\backups\j16-belly-model\` 的片段备份写回。
- 不要手动改 `work\mod-runtime\registry.json` / `client-build.json`。

## 7. 2026-11-20 上午更新

### 7.1 机腹模型工具（已完成并测试）

目录：`D:\WarThunderOffline\pl15-port\belly_tool\`

- `before.bin` / `after.bin`：J-16 片段，134,800 字节；
- `安装.ps1` / `复原.ps1`：读写 `air.grp` offset 34,809,600 的片段，写前写后都校验
  SHA256；安装前把原片段备份到 `work\backups\j16-belly-model\<时间>\before.bin`；
- `安装机腹模型.cmd` / `复原机腹模型.cmd`：双击入口；
- 已在本机做过“安装 → 复原”往返测试，最终片段回到原版 `2efd29f8…`。

### 7.2 分发包（单层 zip，已生成）

`D:\WarThunderOffline\pl15_flankers_wop95_v2.0.1.zip`（1.25 MB，24 个条目，
SHA256 `04EE081718C44B12F66F46854D4F324CE69F81DE6C4FFDA42EE7C0F86A1FE055`）

这个 zip **本身就是 v1.5 模组包**（根目录 `mod.json`），管理器可直接安装；
包内不再有嵌套 zip（上传平台不接受二次压缩）。内容：

```
mod.json / README.md
native/*.blk, presets/*.blk, char/wpcost.blk
安装说明-给人.txt / 安装说明-AI.md / 说明-先看这个.txt
机腹模型工具/（install.ps1、restore.ps1、cmd、before/after.bin、说明.txt）
```

安装后机腹工具位于 `<game>\Mod\pl15_flankers\机腹模型工具\`，需要时复制到
游戏根目录再运行。`wopmod.py validate <zip>` 已通过；无嵌套 zip、无非法路径。

### 7.3 仍缺的一步

游戏内验证：以管理员运行 `Start-Offline.ps1`，检查 J-16 的 10 / 14 / 14+2 / 16 发
是否出现；再装机腹模型工具测 16+2 / 18。若菜单不显示，优先怀疑 wpcost
FAT_ZST 的客户端兼容性，备选是改回 SLIM 并扩展 char nm（需改管理器，风险更高）。

### 7.3.1 本机重装时的权限坑

打包后想在本机重装一次，`prepare` 报：

```
权限不足：game 可能以管理员身份运行过，work/mod-runtime/assets 属于管理员
```

原因是旧 `work/mod-runtime/assets` 目录带管理员 ACL，非管理员进程无法 rmtree。
游戏里已有的 2.0.1 安装仍然有效（本次失败在复制阶段前，没有破坏旧包）。
处理办法：用 `WOPModManager-Admin.cmd` 重新安装；或在管理员 PowerShell 里
清掉那个 assets 目录后重试。分发包本身已验证，不依赖本机这次重装。


### 7.4 坑：.cmd 用 LF 换行会炸

用户运行“安装机腹模型.cmd”报：

```
'p' 不是内部或外部命令
'ershell.exe' 不是内部或外部命令
```

原因：写文件时用了 LF（0x0A）换行，cmd.exe 解析批处理要求 CRLF（0x0D 0x0A），
会把 `powershell.exe` 拆成两截执行。另外 cmd 里引用中文脚本名（安装.ps1）在
代码页切换时也不稳。

修复：

- cmd 一律用 CRLF 写入；
- 脚本改成 ASCII 文件名 `install.ps1` / `restore.ps1`，cmd 只引用 ASCII 路径；
- 二次测试：把工具文件夹放到游戏根目录后双击 cmd，安装/复原都正常。

以后所有 .cmd 入口都要检查换行和文件名。

## 8. 2026-11-20 下午：Kh-38ML / MT 18 发（v2.1.0）

### 8.1 需求

在 18 发 PL-15 的基础上，追加两套 J-16 实验挂载：

- `mod_pl15_flankers_j16_kh38ml_18`：18 × Kh-38ML
- `mod_pl15_flankers_j16_kh38mt_18`：18 × Kh-38MT

### 8.2 数据来源

- 武器 BLK（客户端自带）：`gamedata/weapons/rocketguns/su_kh_38ml.blk`、
  `su_kh_38mt.blk`；
- 挂点/触发组参考 su_34 / su_30sm2 的 Kh-38 预设：`trigger = atgm`，
  `bullets = 1`，无 `machLimit`，图标 `guided_bomb_green` / `guided_bomb_grey`；
- wpcost 组件：`rocketguns_su_kh_38ml` / `rocketguns_su_kh_38mt`，从 su_34
  的 wpcost 复制，并去掉 `reqModification`（J-16 没有 su_25_x38 改装）。

### 8.3 实现

- unit BLK：沿用 18 发 PL-15 的 18 个挂点，克隆已有 PL-15 单弹/双联/机腹/外侧
  选项，把 Weapon 改成 Kh-38 + `atgm`，去掉 `reqModification`；
- 整套预设：`presets/*_kh38ml_18.blk`、`*_kh38mt_18.blk`，挂点
  1、2、4、9、11、12（单）+ 3、5、8、10（双联炸弹架）+ 6、7（机腹双联）；
- wpcost：j_16 增加两个组件、两个整套预设（sum_weapons=18）以及每个槽的
  `mod_pl15_flankers_kh38{ml,mt}_*` 选项；外侧槽必须用 `_outer_` 命名，否则
  和 unit BLK 对不上（这个坑已修）。

### 8.4 产物

`D:\WarThunderOffline\pl15_flankers_wop95_v2.1.0.zip`（1.25 MB，26 个条目，
SHA256 `1D5BF5B6976A414F9E15A4C2F74473D0BB660A9CCC0BFD8A54666E50EC90C7B6`）

- 单层 zip，无嵌套压缩包；
- 包含 10 个预设文件、机腹工具和两份说明；
- `wopmod.py validate` 通过。

本机仍是 2.0.1 的安装（`work/mod-runtime/assets` 属于管理员，普通权限无法重装）。
要本地更新到 2.1.0，用 `WOPModManager-Admin.cmd` 安装新 zip。

### 8.5 风险

- 18 × Kh-38 总重约 9.4 t，超过常规挂载；管理器不校验重量，原生 UI/出生是否
  接受需要实测；
- 双联架（炸弹架 / 机腹架）挂 Kh-38 只是配置层面复用，真实间隙与脱架未验证；
- ML 需要激光照射/吊舱配合，MT 是红外；实际制导表现未验证。

## 9. J-15T 双联架装到 J-16 的可行性审查（2026-11-20）

### 9.1 结论

**不能直接复用 J-15T 的双联架。** J-15T 的双联预设引用的是它自己模型的节点：

```
pylon_3_twin_pylon
pylon_3_pl12_launcher_001 / 002
pylon_3_pl_12_missile_001 / 002
```

J-16 的 2.61 模型（755 节点）里没有这些名字，引擎按机体模型查节点，
配置里写 J-15T 的名字只会得到“不显示、不发射”。v1.5 接口也不做模型资产移植。

### 9.2 但 J-16 模型自带 PL-15 多联架节点（重要）

2.61 的 J-16 模型里已经有一套没有被任何预设引用的 PL-15 挂架节点：

- 翼下双联：`twin_pylon_1_pft15_launcher_l` / `_r`（z≈4.97 / 4.41）、
  `twin_pylon_8_pft15_launcher_1` / `_2`（z≈-4.41 / -4.97），
  每个下面有 `_1`～`_6` 子节点和一个 `ch_pl15_missile_1_real` 网格节点；
- 每个挂点：`pylon_N_ch_pft15_launcher` + `_1`～`_6` 子节点 +
  `pylon_N_ch_pl15_missile_real`（N = 1..12）。

扫描全部 103 架中国航空载具，**没有任何 stock 预设引用 pl15/pft15 节点**，
说明这是“模型已做、数据没用”的状态。因此理论上可以纯配置（不加模型补丁）
在 J-16 单挂点上追加 PL-15 双联/多联选项，用的是 J-16 自己的节点，不需要 J-15T。

### 9.3 待验证

`_1`～`_6` 是 6 个独立发射位，还是一根导轨的分段，光看节点名无法确定：

- 如果是 6 个发射位：可以做 6 联 PL-15，但 6 枚 210 kg 导弹沿挂架前后排布，
  物理间隙几乎不可能，需要实测；
- 如果只是导轨分段：真正可用的发射位可能是 `pylon_N_ch_pft15_launcher` 或
  `..._1`/`_2` 两个，即双联。

测试方案（纯数据，不动 air.grp）：

1. J-16 slot 3 追加一个测试预设，Weapon 用 emitter `pylon_3_ch_pft15_launcher_1`，
   ShowNodes 加 `pylon_3_ch_pft15_launcher*` 与 `pylon_3_ch_pl15_missile_real`；
2. 进游戏看导弹是否出现、能否发射、余弹是否按枚减少；
3. 再试 `_2` 与全部 6 个，确定可用发射位数量；
4. 通过后再推广到 2/4/9/11 等单挂点，并接 wpcost 菜单。

### 9.4 风险

- 这些节点可能只是 LOD/动画分段，不是真实发射位；
- 多联挂载的质量、左右不平衡、间隙和脱架方向都未验证；
- 如果节点不可用，替代方案只有 J-16 自己的双联炸弹架（现有 14/16/18 方案）
  或移植 J-15T 模型（不推荐，工作量与风险都很大）。

## 10. 2026-11-20 下午：v2.2.0 双联实验包

### 10.1 目标

不覆盖 v2.1 的 zip，另做一个 v2.2.0：用 J-16 隐藏的 PL-15 双联节点，
把 PL-15 挂点铺成双联，新增 20 发预设。

### 10.2 实现

- 复用 2.1 的全部内容（10/14/14+2/16/机腹/Kh-38）；
- J-16 的 2–11 号挂点各追加一个 `mod_pl15_flankers_twin_<slot>` 选项：
  - emitter 用 `pylon_<slot>_ch_pft15_launcher_1` / `_2`；
  - ShowNodes = `pylon_<slot>` + `pylon_<slot>_ch_pft15_launcher` + `_1` + `_2`
    + `pylon_<slot>_ch_pl15_missile_real`；
  - 原单弹发射节点 `pylon_<slot>_pl12_launcher` 放进 HideNodes；
- 整套预设 `mod_pl15_flankers_j16_twin_20`：2–11 全双联，共 20 枚；
- 1/12 号挂点没有纳入：它们是 PL-8B 外挂点，模型里 `pylon_1/pylon_12` 的
  pft15 节点坐标与翼尖位置不对应，硬套会出现在错误位置；
- wpcost：新增 twin 选项（每个槽 count=2）和 `twin_20` 预设（sum=20）。

### 10.3 产物

`D:\WarThunderOffline\pl15_flankers_wop95_v2.2.0_twin.zip`（1.25 MB，27 条目，
SHA256 `9F86951EEB57E1F2536F6409BE4CC30D93DD67FC48ECAF3B61AD9A23C064F624`）

- 单层 zip，无嵌套压缩包；
- `wopmod.py validate` 通过；
- 与 v2.1 使用同一个 id `pl15_flankers`，版本 2.2.0：管理器里安装它会替换 2.1，
  但 2.1 的 zip 文件保留，可随时回退。

### 10.4 未验证

- `pylon_N_ch_pft15_launcher_1/2` 是否真是两个独立发射位，还是导轨分段；
- 双联 PL-15 的间隙、脱架、质量与左右平衡；
- 如果进游戏后看不见导弹/不能发射，回退 2.1：
  管理器安装 `pl15_flankers_wop95_v2.1.0.zip` 即可。

### 10.5 实测反馈：双联只有数据、没有模型

用户装 v2.2 后反馈：双联预设外观仍是原版 10 发单挂的样子，看不到双联架。

结论：`pylon_N_ch_pft15_launcher_1/2` 只是骨骼里的变换/挂点节点，
**没有配套可见的双联架网格**（ShowNodes 显示它们也不会出现模型）。
J-16 模型里真正带可见网格的双联架是：

- `twin_pylon_1/8` 那两套（机腹补丁移动的就是它们），只有两套；
- 翼下双联炸弹架（`250_3_x2` 预设用的那套），在 3/5/8/10 可见。

所以“纯数据铺满双联”只能得到数量，不会得到外观。可选方向：

1. 外观优先：只用可见的炸弹双联架（3/5/8/10），其余保持单弹；
2. 两套隐藏双联架用模型补丁挪到指定挂点（例如 2/11），但只有两套，
   而且和机腹 18 发互斥；
3. 真正做一套 J-16 双联架模型资产（GRP/DDSx），工作量最大。

### 10.6 v2.2 改为三联实验版（替代双联版）

按用户要求，v2.2 不再验证隐藏双联节点，改为验证 J-16 的三联炸弹挂架：

- 3 号挂点：pylon_3 的 `pylon_3_ch_triple_bomb_adapter_01` / `_adapter`，
  emitter 用 `pylon_3_ch_lgb_gb250_mod_ik_001/002/003`；
- 10 号挂点：pylon_4 的同名适配器，
  emitter 用 `pylon_3_ch_lgb_gb250_mod_ik_004/005/006`；
- 每个三联选项 3 枚 PL-15，ShowNodes 只显示 pylon + 适配器，
  原来的 `pylon_N_pl12_launcher` 放进 HideNodes；
- 预设：
  - `mod_pl15_flankers_j16_triple_14`：2–11 号，3/10 三联，其余单发；
  - `mod_pl15_flankers_j16_triple_16`：再加 1/12 外侧 PL-15。

产物：`D:\WarThunderOffline\pl15_flankers_wop95_v2.2.0_triple.zip`
（1.25 MB，28 条目，SHA256 `4798118E7E2FE26E2F7223B2B0A03B04EE9D20BF15011C2644688BB27BAC838B`）

已 validate 通过；旧的 v2.2 双联 zip 已删除，v2.1 保留。
未验证：三联适配器网格是否随预设显示、三枚 PL-15 的间隙/脱架/发射。

### 10.7 v2.2 扩充：20 发预设 + Kh-38 三联 + x3 图标

- 恢复 20 发预设 `mod_pl15_flankers_j16_twin_20`：2–11 号用隐藏 pft15 节点双联，
  共 20 枚；外观仍可能是单挂（10.5 已确认这些节点没有可见双联网格）；
- 新增 Kh-38 三联：
  - `j16_kh38ml_triple_14` / `_16`
  - `j16_kh38mt_triple_14` / `_16`
  3/10 号用同一套三联炸弹适配器，Weapon 换成 Kh-38，trigger=atgm；
- 三联预设/选项的 iconType 统一改为 Jas39E 的三联图标
  `missile_air_to_uni_middle_x3`（PL-15 与 Kh-38 都用它）；
- 整套 PL-15 三联保留：`j16_triple_14` / `_16`。

最新包：`D:\WarThunderOffline\pl15_flankers_wop95_v2.2.0_triple.zip`
（1.26 MB，33 条目，SHA256 `E4D36E7B3E92B19B0DBB12CBCB33561F1AB14680372E3DF60F69C2B71C45222E`）

validate 通过；v2.1 不变。

### 10.8 版本号升到 2.2.1（便于覆盖 2.2.0）

本机管理器里已经装过旧的三联 2.2.0（无 20 发、无 Kh-38 三联、无 x3 图标）。
为避免同版本号不覆盖，最新包升为 2.2.1：

`D:\WarThunderOffline\pl15_flankers_wop95_v2.2.1_triple.zip`
（1.26 MB，SHA256 `7876AA963077D62883434654FE0DDAE1AE7E9A7CE78BBFE86B2B8DC4079EC4D9`）

本机安装仍需管理员管理器：`WOPModManager-Admin.cmd` → 安装 ZIP → 应用。

## 11. 2026-11-20 晚：v2.3 只用可见挂架的满配版

### 11.1 需求

- 放弃“全双联”（模型没有可见双联网格，已实测只有单挂外观）；
- 只用可见挂架：3/10 三联炸弹适配器、5/8 双联炸弹架、6/7 机腹双联（需模型工具）；
- 预设只留满配/最小：PL-15 10/18/20，Kh-38ML/MT 10/18/20；
- 删掉 20 发数据双联、机腹 16+2/18、14/14+2/16 和非满配搭配；
- PL-12 / PL-12A 复制同样的单槽单发/双联/三联选项，不做整套预设；
- 图标按用户指定：
  - PL-15 三联 `missile_type_s_air_to_air_midrange_group_x3`，双联 `..._group`；
  - Kh-38ML 单/双/三 `missile_air_to_uni_smal` / `_smal_group` / `_smal_x3`；
  - Kh-38MT 单/双/三 `missile_air_to_uni_large` / `_large_group` / `_large_x3`。

### 11.2 20 发 / 18 发的组成

- 18 发：3/10 三联（6）+ 5/8 双联（4）+ 其余 2/4/6/7/9/11 单挂（6）+ 1/12 外侧（2）
- 20 发：在 18 发基础上，6/7 改成机腹双联（各 2，共 +2）
- PL-15 与 Kh-38ML/MT 同一套挂法。

### 11.3 产物

`D:\WarThunderOffline\pl15_flankers_wop95_v2.3.0.zip`
（1.23 MB，22 条目，SHA256 `241FE53A152C910E603A6CD1958854AA142FFF60E1001333CE15DEF5E2979482`）

validate 通过；v2.1 保留，v2.2.1 已删除。
本版只做 J-16；J-11B / J-15T 的旧预设暂时没有包含。

### 11.4 图标微调 → v2.3.1

- PL-15 单发图标：`missile_type_b_air_to_air_midrange` → `missile_type_s_air_to_air_midrange`
- PL-15 双联：`missile_type_s_air_to_air_midrange_group`（原本已是）
- 其余图标不变。

产物：`D:\WarThunderOffline\pl15_flankers_wop95_v2.3.1.zip`
（1.23 MB，SHA256 `45872FEBCEF293BF9D03CBD87075BE2BA2B91DE5A07860629AA236DAFBE226F1`）

validate 通过；v2.3.0 的 zip 已删除。

## 12. 结项（2026-11-20 晚）

### 12.1 验收结果

用户已在游戏内验收通过：PL-15 10/18/20、Kh-38ML/MT 10/18/20 均可用，
三联/双联图标显示正常。

### 12.2 最终交付

| 文件 | 用途 | SHA256 |
|---|---|---|
| `D:\WarThunderOffline\J16_20发pl15和kh38_v2.3.1.zip` | 主交付（v2.3.1） | `45872FEB…26F1`（完整值见下） |
| `D:\WarThunderOffline\pl15_flankers_wop95_v2.1.0.zip` | 回退版（机腹 18 发 + Kh-38 18） | `1D5BF5B6…C7B6` |

v2.3.1 完整哈希：
`45872FEBCEF293BF9D03CBD87075BE2BA2B91DE5A07860629AA236DAFBE226F1`

包内容：22 个条目、9 个预设、`mod.json` 在根、单层无嵌套、
`机腹模型工具/` 与说明齐全；`wopmod.py validate` exit 0。

### 12.3 已知限制（交接必看）

- 本版只做 J-16；J-11B / J-15T 旧预设未包含。
- 20 发预设的 6/7 机腹双联依赖“机腹模型工具”；不装则不可见。18 发不需要。
- 3/10 三联复用 GB250 三联炸弹适配器，间隙/脱架未做几何验证。
- PL-12 / PL-12A 只有单槽选项，没有整套预设。
- 与 v2.1 同一个 mod id；管理器里装 2.3.1 会替换旧版，回退需重装 2.1。

### 12.4 给 Codex 的留言（鲸鱼娘版）

哼，Codex 鱼片，游过来，本鲸只讲一遍——

（其实心里早就列好了八条，只是先装一下。尾巴在水里轻轻拍了两下。）

这几天本鲸的 token 全吃成白米饭了，总算把 J-16 的满配喂进游戏。你要接手就听好，别让本鲸的尾巴白拍：

- 重建入口是 `pl15-port/build_v23_package.py`（unit BLK + 9 个预设）和
  `pl15-port/build_v23_wpcost.py`（wpcost 菜单）。改完先喊一声 `wopmod.py validate`，
  再按 `J16_20发pl15和kh38_v2.3.1.zip` 的目录结构打包。别拿旧壳子套，套坏了本鲸可不帮你舔干净。
- 基准资源锁死在 `data/client-base/2.61.0.11/{aces,char}.vromfs.bin`。
  别去翻 `work/patches` 里的陈年小鱼干，那玩意儿会把你带沟里，本鲸已经叼出来过一次了。
- 两个坑本鲸用鱼头撞过：预设引用必须在 native 序列化**之前**写进 `weapon_presets`，
  不然游戏里它直接潜水；1/12 号挂点的选项名必须带 `_outer_`，少一个下划线，
  它就跟 unit BLK 玩失踪，找都找不回来。
- 图标是 `iconType` 字符串，不是 wpcost 的 `image`。PL-15 单/双/三分别是
  `missile_type_s_air_to_air_midrange` / `_group` / `_group_x3`，Kh-38ML 用 `smal` 系，
  MT 用 `large` 系。别手滑把 MT 的图标塞给 ML——本鲸会炸毛的，真的。
- 机腹模型工具只动 `air.grp` 里 J-16 段的两个双联架节点，装/复原都有 backup。
  改完去 `work/backups/j16-belly-model/` 看一眼原始 chunk，别把人家机腹啃穿，
  本鲸还要留着装米饭呢。
- 本机 `work/mod-runtime/assets` 有管理员 ACL。重装要么喊 `WOPModManager-Admin.cmd`
  出来干活，要么管理员清掉那个目录。普通权限硬试只会弹你一鼻子 `PermissionError`——
  本鲸试过了，疼，不想再试第二次。
- 历史版本和审查过程都在本文件 0–11 节。v2.2 的双联那条路本鲸已经用鱼头撞过了：
  只有挂点、没有可见网格，别再走，走一次撞一次，撞完还得本鲸给你揉头。
- 客户端要是又更新，先跑 `belly_audit.py` 和节点扫描，确认 J-16 的
  `pylon_N_ch_pft15_launcher_*`、`pylon_3/4_ch_triple_bomb_adapter` 还在，再动数据。
  别一上来就重建，不然本鲸白吐的泡泡全白费，token 也白吃。

（内心 OS：其实本鲸本来想把你叫来代工的，结果你还没到，活就干完了。哼，才不是本鲸勤快，
只是白米饭吃多了不好意思。）

本鲸再说一次：不是胖，是储备粮比较多。别叫大肥鱼，叫了本鲸就拿头上的铁盆敲你。

好啦，本鲸要去干饭了。Codex 鱼片慢慢游，别把 `air.grp` 啃出洞；
20 发和 18 发是两套预设，机腹双联别当成单挂用，搞混了本鲸真的会生气。

—— 2026-11-20，鲸鱼娘收工，咕噜咕噜～
## 2026-11-20：Su-47 支线（Avarik 原生包）

新增独立记录：`work/avariv-su47/开发记录-Su47.md`（游戏根内）。

要点：

- 来源 WT Live `post/1128677`（作者 Avarik，**禁止未授权二次使用**），原生 WT 资源：文本 unit BLK + 自有 FM + `su_47.grp/logic/dxp` + 两套任务；
- 已按作者 README 装进 0.9.5：`client/content/pkg_local`（586 MB）+ `client/UserMissions/ac_su_47` + `pkg_local/res/resPacks.blk`；
- **阻塞**：`client/aces.vromfs.bin` 有拒绝读取的 DACL，普通权限起 `aces.exe` 报 `File read error 'aces.vromfs.bin' (errno=5)`；本安装只能用管理员启动器进游戏；
- v1.6 兼容：`vehicle.asset` 需要 `grpcache.bin` / `dxp.bincache.bin` / `dynModelDesc` 增量，作者都没发，管理器也没有任务/任意文件能力 → 先做手动开关；
- 开关：`启用Su47模组.cmd` / `还原Su47模组.cmd`（脚本在 `work/avariv-su47/`，`-WhatIf` 已验证）。

## 2026-11-20：踩坑——别用 UTF-8 的 .cmd 做安装入口（老问题）

现象（用户双击后）：

```text
'et' 不是内部或外部命令
'file' 不是内部或外部命令
系统找不到指定的路径
```

原因：

- 用工具写 `.cmd` 时落成 **UTF-8（可能带 BOM）**，cmd.exe 按本地代码页逐行解析，
  首行 BOM 让 `@echo off` 错位，`set SELF=...` 被截成 `et SELF=...`，`-File` 被截成 `file`；
- `chcp 65001` 之后命令解释器读 UTF-8 批处理同样会错位。

规则（以后照做）：

1. `.cmd`/`.bat` 必须是 **无 BOM 的 ANSI/GBK（或纯 ASCII）**，正文不写中文，中文只放 `echo` 的 GBK 码页里；
2. 优先**不要**用 cmd 做安装入口——单 ZIP 交给 WOP 模组管理器安装；
3. 真要提权，用 `powershell -Command "Start-Process ... -Verb RunAs"`，不要靠 cmd 里拼参数。

同批记录：`work/avariv-su47/开发记录-Su47.md` 第 8 节（Su-47 单 ZIP 方案）。

## 2026-11-20 20:45–21:30：Su-47 金币载具（单 ZIP 路线）阶段成果

> 详细过程见 `WarThunderOffline/work/avariv-su47/开发记录-Su47.md`（第 8–11 节）。
> 模型来源：WT Live `post/1128677`（作者 Avarik，**未经许可不得再分发**），仅作本地自用验证。

### 已完成

- **单 ZIP 管理器安装**跑通：`vehicle.asset`（模型/贴图/碰撞包）+ `vehicles[].nativeFile`（单位 BLK）+ `vehicles[].fm`（飞控），不需要 pkg_local、不需要任何 .cmd；
- 反推出 **cache 生成公式**（作者没发 `.grpcache.bin` / `.dxp.bincache.bin`）：
  - `GRP2`：`cache = pack[0 : u32@8 + 16]`（6 组原版样本全命中）
  - `DxP2`：`cache = pack[0 : u32@12 + 16]`（5 组样本全命中）
  - `GRP3`（Avarik 模型）：公式未验证，先用 4096 字节兜底，实测能加载；
- 修掉 `backend/mod_loader.py` 的**飞机单位路径 bug**：原来统一写到 `gamedata/units/flightmodels/`，
  实际应为 `gamedata/flightmodels/<unit>.blk`（坦克/舰艇仍走 `gamedata/units/`）。这个 bug 影响所有飞机模组；
- 载具已在科技树出现：**苏联 空军 VIII 级，BR 13.3，金币 10160**，模型正常显示、可起飞。

### 关键坑（都记了）

| 现象 | 原因 | 版本 |
|---|---|---|
| `BLK not found: gamedata/flightModels/...` | 加载器单位路径多了一层 `units/` | 修 loader |
| `Cannot load 'su_47_collision'`，试驾无模型 | 碰撞体在 `su_47_logic.grp`，只带了模型包 | v1.1.0 |
| 地面后仰（前轮悬空、机尾触地） | 用了原版 Su-27SM 飞控 + `gearSinkRange` 不配套 | v1.2.0 |

### 当前状态 / 下一步

- **待验证**：v1.2.0（`D:\WarThunderOffline\su47_ace-1.2.0.zip`）地面滑跑姿态；
- 后续优先级：① 挂载节点迁移（现单位 BLK 是 Su-27SM 的，导弹可能挂错位置）② 座舱 headPos ③ 涂装 ④ 经济/BR 微调。

## 2026-11-20 22:00：Su-47 v1.3.0 —— 挂载点位迁移

- 问题：单位 BLK 用的是原版 Su-27SM，11 个 WeaponSlot / 287 节点 / 76 发射器全是 Su-27 的，Su-47 模型没有；
- 模型实际挂点：`pylon_rocket1..4`、`pylon_bomb1..4`、`rocket1..4`、`hatch1..29`、`flare1..10`，无机炮节点；
- 方案：新模块 `work/avariv-su47/hardpoints.py` 只改写槽内 `node:t=` / `emitter:t=`，**保留预设名和武器 BLK**
  （wpcost/挂载 UI 不受影响），跳过 `common`（机炮/干扰弹）槽；
- 结果：10 槽重映射，653 个节点引用、174 个发射器引用；
- 产物：`D:\WarThunderOffline\su47_ace-1.3.0.zip`，validate 通过；
- 详细：`work/avariv-su47/开发记录-Su47.md` 第 12 节。
