# CFA-44 / X-02A 模型导入与挂架开发日志

> 记录对象：WOP 0.9.5 + 战雷 2.61.0.11 的 CFA-44、X-02A 自定义载具  
> 本日志记录当前实际采用的模型导入方式、挂架结构、Kh-38 开发过程、踩坑和回滚点。  
> 日期：2026-11-20

---

## 1. 最终结果概览

### CFA-44

- 使用 `cfa_44` 外部模型；
- 保留原有两个 `mssl` 导弹槽和左右 EML；
- 追加四个 Kh-38 挂载槽（`index 5–8`），每个 3 发；
- 四个挂架分别绑定模型节点：

```text
pylon_rocket1
pylon_rocket2
pylon_rocket3
pylon_rocket4
```

- Kh-38 槽位：

| 槽位 | 预设名 | 模型节点 | 发射节点 | 数量 |
|---|---|---|---|---:|
| 5 | kh38ml | pylon_rocket1 | rocket1 | 3 |
| 6 | kh38mt | pylon_rocket2 | rocket2 | 3 |
| 7 | kh38ml_2 | pylon_rocket3 | pylon_rocket3 | 3 |
| 8 | kh38mt_2 | pylon_rocket4 | pylon_rocket4 | 3 |

### X-02A

- 使用 `x_02a` 外部模型；
- 原有两个 `mssl` 舱位和 EML；
- 追加两个 Kh-38 槽：

| 槽位 | 预设名 | 模型节点 | 发射节点 | 数量 |
|---|---|---|---|---:|
| 4 | kh38ml | hatch1 | rocket1 | 1 |
| 5 | kh38mt | hatch2 | rocket2 | 20 |

- 右侧挂架重量上限由 `10000 kg` 提高到 `12000 kg`；
- 20 发 Kh-38MT 总重约 `10400 kg`，不会再触发“右侧挂架超重”。

### 当前客户端文件

```text
acesSHA256 = 8a08b23491cbe90fa0deb379706d70287f8d372493acaf7106c43c7b896e28b7
charSHA256 = 3dbb650053d0bec3123741009735b17eb5930f6a3e40394564cb311bb3293b59
guiSHA256  = 85e8d643f7a958bf4d848c636675475e605aa270752d87ea7445fd9e8e367049
modsFingerprint = daebf60d72730197fe807a98d179b49fc74aa8c533c79662dffa377919e7e766
```

---

## 2. 模型导入

### 2.1 资源放置位置

外部模型不是塞进 `aces.vromfs.bin`，而是作为内容包资源放在：

```text
client/content/pkg_local/res/pkg_local_/
```

当前实际文件：

```text
cfa_44.grp
cfa_44_logic.grp
cfa_44.dxp.bin

x_02a.grp
x_02a_logic.grp
x_02a.dxp.bin

x_02a_parts_c.dds
x_02a_parts_n.dds
```

各文件作用：

```text
*.grp
  模型、骨骼、碰撞等基础资源

*.logic.grp
  逻辑/动画/可动件辅助资源

*.dxp.bin
  纹理包（DDSx 集合）
```

`cfa_44.dxp.bin`、`x_02a.dxp.bin` 是纹理包，游戏不会加载散落的普通 DDS；裸 DDS 只能作为源文件，最终必须进入 DDSx/DXP。

### 2.2 新建单位 BLK

CFA-44 的完整单位文件：

```text
Mod/cfa44_cn/native/cfa44.blk
```

X-02A：

```text
Mod/x02a_cn/native/x02a.blk
```

模型入口字段：

CFA-44：

```text
model:t="cfa_44"
fmFile:t="ac_fm/ac_cfa_44.blk"
```

X-02A：

```text
model:t="x_02a"
fmFile:t="ac_fm/ac_x_02a.blk"
```

说明：

- `model` 对应 `.grp` 里的模型名；
- `fmFile` 对应飞行模型；
- 单位 BLK 其余部分可继承 J-16 的基础结构，但模型、飞控、挂架、损伤映射必须逐项核对。

### 2.3 注册成科技树载具

CFA-44：

```text
Mod/cfa44_cn/vehicles.json
```

```json
{
  "id": "mod_cfa44_cn_cfa44",
  "base": "j_16",
  "displayName": "CFA-44",
  "nativeFile": "native/cfa44.blk",
  "rank": 7,
  "battleRating": 13.0
}
```

X-02A：

```text
Mod/x02a_cn/vehicles.json
```

```json
{
  "id": "mod_x02a_cn_x02a",
  "base": "j_16",
  "displayName": "X-02A",
  "nativeFile": "native/x02a.blk",
  "rank": 7,
  "battleRating": 13.0
}
```

这里使用 `base: j_16` 的原因：

- 复用中系科技树和 J-16 的注册信息；
- 让自定义单位有合法的目录、经济和改装基础；
- 真正的模型由 `nativeFile` 覆盖，不会显示 J-16 模型。

注意：`base: j_16` 只解决注册和数据继承，不会自动把 J-16 的挂架变成 CFA/X-02A 可用的挂架；挂架仍然要按模型节点重做。

### 2.4 Mod 清单与覆盖文件

CFA-44：

```text
Mod/cfa44_cn/mod.json
```

关键字段：

```json
"vehicles": "vehicles.json",
"files": [
  {
    "archive": "aces",
    "source": "native/cfa_klj_j16.blk",
    "target": "gamedata/sensors/cfa_klj_j16.blk"
  },
  {
    "archive": "aces",
    "source": "native/cfa_pl12a.blk",
    "target": "gamedata/weapons/rocketguns/cfa_pl12a.blk"
  }
],
"wpcost": "wpcost.json"
```

X-02A：

```json
"vehicles": "vehicles.json",
"files": [
  {
    "archive": "aces",
    "source": "native/x02a_pl12a.blk",
    "target": "gamedata/weapons/rocketguns/ac_msl_standard_f1.blk"
  },
  {
    "archive": "aces",
    "source": "native/x02a_eml.blk",
    "target": "gamedata/weapons/x02a_eml.blk"
  }
],
"wpcost": "wpcost.json"
```

CFA 的 `cfa_pl12a.blk` 是独立武器文件；X-02A 当前复用了 `ac_msl_standard_f1.blk` 路径，所以它影响的是这个公共路径。

### 2.5 皮肤和贴图替换

CFA/X-02A 的单位文件里有：

```text
default_skin
skin
user_skin
```

每个皮肤用 `replace_tex` 把外部模型的贴图名映射到游戏内资源。

X-02A 曾出现起落架轮子发蓝的问题，原因是皮肤里强制把：

```text
x_02a_parts_c* -> x_02a_c*
x_02a_parts_n* -> x_02a_n*
```

导致起落架使用了机身贴图。

修复方向：

1. 移除这两条强制替换；
2. 让模型的 `x_02a_parts_c/n` 使用真实部件贴图；
3. 因为游戏不读取裸 DDS，必须把部件贴图打进 DXP。

当前 `x_02a.dxp.bin` 已包含：

```text
x_02a_parts_c*?q0-1-1na16u01
x_02a_parts_n*?q0-1-1na16u03
```

DXP 中新增项采用：

```text
_c：DXT1，2048×2048，12 层 mip
_n：DXT5，2048×2048，12 层 mip
```

DXP 原文件大小约：

```text
44,019,456 字节
```

加入 parts 贴图后：

```text
52,344,120 字节
```

如果只把 `x_02a_parts_c.dds` 放在 content 目录，模型会找不到贴图，轮子会变黑或缺失；必须进 DXP。

---

## 3. 挂架结构

### 3.1 WeaponSlots

单位 BLK 中挂架总入口：

```text
WeaponSlots{
  maxloadMass:r=20000.0
  maxloadMassLeftConsoles:r=10000.0
  maxloadMassRightConsoles:r=10000.0
  maxDisbalance:r=5000.0

  WeaponSlot{ ... }
  WeaponSlot{ ... }
}
```

字段含义：

```text
maxloadMass
  整机外挂总重量上限

maxloadMassLeftConsoles
  左侧挂点总重量上限

maxloadMassRightConsoles
  右侧挂点总重量上限

maxDisbalance
  左右不平衡允许值
```

X-02A 的 20 发 Kh-38 重量：

```text
20 × 520 kg ≈ 10400 kg
```

原来右侧上限是 10000 kg，所以超重 400 kg。把：

```text
maxloadMassRightConsoles:r=10000.0
```

改为：

```text
maxloadMassRightConsoles:r=12000.0
```

即可保存。

### 3.2 WeaponSlot

一个挂架槽的基本结构：

```text
WeaponSlot{
  index:i=5
  tier:i=11
  order:i=3

  WeaponPreset{
    iconType:t="missile_air_to_uni_smal"
    name:t="kh38ml"

    ShowNodes{
      node:t="pylon_rocket1"
    }

    Weapon{
      trigger:t="atgm"
      external:b=yes
      separate:b=yes
      blk:t="gameData/Weapons/rocketguns/su_kh_38ml.blk"
      emitter:t="rocket1"
      bullets:i=3
    }
  }
}
```

字段说明：

```text
index
  槽位编号，必须唯一

order
  挂载页顺序

name
  预设名，和 wpcost.custom_presets 对应

iconType
  挂载图标

ShowNodes
  选中该挂载时显示哪些模型节点

HideNodes
  选中该挂载时隐藏哪些模型节点

Weapon.blk
  武器定义文件

Weapon.emitter
  发射点/模型发射器节点名

Weapon.bullets
  该槽位装几发
```

### 3.3 为什么不能只复制槽位

CFA 最初尝试直接把 `mssl` 槽复制四份。结果是：

```text
四个槽都使用同样的 ShowNodes
四个槽都使用 emitter:t="rocket1"
```

游戏里看起来仍然只有一个或两个挂点，因为：

- 模型节点相同，视觉上叠在同一个位置；
- 发射点相同，导弹从同一个节点生成；
- `index` 虽然不同，但模型没有对应的新挂点。

正确做法是先在模型里找真实节点，再给每个槽分配独立节点和发射点。

### 3.4 从模型中找节点

CFA 模型 `.grp` 中可找到：

```text
pylon_rocket1
pylon_rocket2
pylon_rocket3
pylon_rocket4

rocket1
rocket1_real
rocket2
rocket2_real
```

以及：

```text
pylon_bomb1
pylon_bomb2
pylon_bomb3
pylon_bomb4
```

因此 CFA 的四个火箭挂点是：

```text
pylon_rocket1–4
```

不是四个相同的 `hatch` 节点。

X-02A 模型则只有：

```text
hatch1
hatch2
```

对应左右两个导弹舱位，所以不能给 X-02A 做四套独立的可见导弹舱位；右侧只能使用 `hatch2`。

---

## 4. CFA-44 四个挂架开发

### 4.1 原始挂架

CFA 原始 `WeaponSlot`：

```text
index 0：common（机炮/干扰弹/吊舱）
index 1：mssl（rocket1）
index 2：eml_left
index 3：eml_right
index 4：mssl（rocket2）
```

只有两个 `mssl` 槽，所以直接添加 Kh-38 时出现“怎么加都只有两个”。

### 4.2 四个新槽的映射

新增：

```text
index 5 -> pylon_rocket1 / rocket1
index 6 -> pylon_rocket2 / rocket2
index 7 -> pylon_rocket3 / pylon_rocket3
index 8 -> pylon_rocket4 / pylon_rocket4
```

前两个使用模型自带的 `rocket1/rocket2` 发射器；后两个模型只有 pylon 节点，没有对应的 `rocket3/rocket4` 发射器，所以直接把 pylon 节点作为 emitter。

为什么这样：

- `pylon_rocket3/4` 在模型中存在，可以显示挂架和导弹；
- 如果强行使用不存在的 `rocket3/rocket4`，可能只显示挂架、不显示导弹，或者无法发射；
- 后续游戏内要验证 3/4 号位的发射方向是否正常。

### 4.3 Kh-38 三联

四个槽的 `bullets` 都是：

```text
bullets:i=3
```

所以 CFA 总载弹：

```text
4 × 3 = 12 发 Kh-38
```

图标：

```text
kh38ml / kh38ml_2 -> missile_air_to_uni_smal
kh38mt / kh38mt_2 -> missile_air_to_uni_large
```

这里 `kh38ml` 和 `kh38mt` 只是预设名，实际武器由 `Weapon.blk` 指定：

```text
su_kh_38ml.blk
su_kh_38mt.blk
```

---

## 5. X-02A 挂架开发

### 5.1 原始舱位

X-02A 原始导弹舱位：

```text
index 1：mssl，hatch1，rocket1，35 发
index 3：mssl，hatch2，rocket2，35 发
index 2：EML
```

模型只有 `hatch1` 和 `hatch2` 两个导弹舱，所以：

- 左侧 Kh-38 使用 `hatch1 / rocket1`；
- 右侧 Kh-38 使用 `hatch2 / rocket2`；
- 不能为 X-02A 造出四个独立可见挂点。

### 5.2 数量

```text
index 4：kh38ml，hatch1，rocket1，1 发
index 5：kh38mt，hatch2，rocket2，20 发
```

右侧 20 发通过：

```text
bullets:i=20
```

实现。

注意：20 发是游戏数据层面的堆叠，模型上不会真的出现 20 个独立挂架；视觉上仍是一个舱位/挂架。

### 5.3 重量

右侧上限：

```text
maxloadMassRightConsoles:r=12000.0
```

20 × 520 kg ≈ 10400 kg，因此可以保存。

---

## 6. wpcost 自定义挂载

### 6.1 CFA

文件：

```text
Mod/cfa44_cn/wpcost.json
```

单位键：

```text
mod_cfa44_cn_cfa44
```

新增武器组件：

```json
"rocketguns_su_kh_38ml": {
  "isWeaponForCustomSlot": true,
  "aamGuidanceType": "none",
  "weaponmask": 128
},
"rocketguns_su_kh_38mt": {
  "isWeaponForCustomSlot": true,
  "aamGuidanceType": "none",
  "weaponmask": 128
}
```

新增自定义槽：

```json
{ "index": 5, "kh38ml": { "rocketguns_su_kh_38ml": 3 } },
{ "index": 6, "kh38mt": { "rocketguns_su_kh_38mt": 3 } },
{ "index": 7, "kh38ml_2": { "rocketguns_su_kh_38ml": 3 } },
{ "index": 8, "kh38mt_2": { "rocketguns_su_kh_38mt": 3 } }
```

### 6.2 X-02A

文件：

```text
Mod/x02a_cn/wpcost.json
```

单位键：

```text
mod_x02a_cn_x02a
```

新增：

```json
{ "index": 4, "kh38ml": { "rocketguns_su_kh_38ml": 1 } },
{ "index": 5, "kh38mt": { "rocketguns_su_kh_38mt": 20 } }
```

并在：

```text
Mod/x02a_cn/mod.json
```

加入：

```json
"wpcost": "wpcost.json"
```

### 6.3 为什么需要 wpcost

单位 BLK 里有 `WeaponSlot`，只代表“模型上能挂什么”。
自定义挂载页面还要从 wpcost 读取：

- 这个武器是否允许用于自定义挂载；
- 武器组件名是什么；
- 每个槽位可用的组件和数量；
- 重量、解锁条件。

没有 wpcost 条目时，常见现象是：

```text
挂载图标出现
但 available=false
或无法保存
```

---

## 7. GUI 可用性兜底

文件：

```text
gui.vromfs.bin / scripts/offline/modifications.nut
```

原有逻辑：

```text
custom_presets 中找不到 choice
-> return false
```

PL-15 和 Kh-38 的自定义槽有时候来自单位 BLK 或当前 wpcost 中已有组件，但旧版 `custom_presets` 没有对应条目，会误判不可用。

当前补丁：

```text
if (choice == null) {
  let presetName = ...
  if (presetName.indexof("pl15") != null
      || presetName.indexof("kh38") != null)
    continue
  return false
}
```

作用：

- `pl15*` 或 `kh38*` 预设缺失时，允许继续；
- 不再直接返回 `available=false`；
- 保留原登录页点击修复和现有 GUI。

---

## 8. 打包与安装流程

### 8.1 修改单位

编辑：

```text
work/aces-case-tree/gamedata/flightmodels/mod_cfa44_cn_cfa44.blk
work/aces-case-tree/gamedata/flightmodels/mod_x02a_cn_x02a.blk
```

### 8.2 修改 Mod 清单

```text
Mod/cfa44_cn/wpcost.json
Mod/x02a_cn/wpcost.json
Mod/x02a_cn/mod.json
```

### 8.3 重新编译 wpcost

```powershell
runtime\python\python.exe tools\prepare_mods.py
```

确认：

```text
loaded 包含 cfa44_cn、x02a_cn
errors 为空
wpcost 包含 mod_cfa44_cn_cfa44、mod_x02a_cn_x02a
```

### 8.4 重新打包 aces

```powershell
runtime\python\python.exe tools\pack_resources.py work\aces-case-tree work\repacked\aces.raw.vromfs.bin --version 2.61.0.11
```

然后在 raw 后附加当前 aces 的 256 字节尾部：

```text
aces.raw + trailer256 -> client\aces.vromfs.bin
```

### 8.5 更新 manifest

```text
data/client-build.json
  acesSHA256
  charSHA256
  guiSHA256
  modsFingerprint
```

### 8.6 启动

退出 aces 和本地 43173 服务后，用：

```text
Start-Offline.ps1
```

启动，不要只直接开 `aces.exe` 而不启动本地后端。

---

## 9. 踩坑记录

### 9.1 DDS 不生效

现象：

```text
x_02a_parts_c.dds 已放在 content 目录
起落架仍然黑/蓝
```

原因：

```text
游戏纹理资源走 DDSx/DXP，不读取裸 DDS
```

解决：

```text
把 DDS 转进 x_02a.dxp.bin
```

### 9.2 四个槽只有两个可见

原因：

```text
四个槽复制自同一个 mssl 块
ShowNodes 都指向 hatch1–3
emitter 都指向 rocket1
```

解决：

```text
每个槽分配独立 pylon_rocketN 和 emitter
```

### 9.3 右侧超重 400 kg

现象：

```text
右侧挂架已超重 400 千克
当前重量 10400 千克，上限 10000 千克
```

原因：

```text
20 × 520 kg = 10400 kg
maxloadMassRightConsoles = 10000
```

解决：

```text
maxloadMassRightConsoles:r=12000.0
```

### 9.4 自定义挂载 available=false

原因：

```text
wpcost.custom_presets 没有对应槽
```

解决：

1. 补 wpcost 组件和 custom_presets；
2. GUI 对 `kh38`/`pl15` 缺失条目做放行兜底。

### 9.5 v2.3.1 与 nm 表

v2.3.1 的 J-16 unit 使用 SLIM_ZST，依赖 aces `nm`。

曾经的问题：

- 在旧版 J-16 挂载包的 `nm` 上继续追加新包 names，导致名称索引错位；
- 客户端启动访问冲突 `0xC0000005`。

正确方式：

```text
base nm + 当前包的 names 列表
```

不要混用上一版挂载包的 names 顺序。

更稳妥的方式：

```text
在隔离环境用 v1.5 管理器安装 v2.3.1
从管理器生成的 aces 中提取：
  nm
  j_16.blk
  weaponPresets
  wpcost
再合并主环境
```

当前隔离环境：

```text
C:\aki\WOP-LAB-v231
C:\aki\WOP-LAB-v231\lab-artifacts
```

---

## 10. 当前挂架验收点

### CFA-44

- [ ] 四个 Kh-38 槽都能在自定义挂载中选中；
- [ ] 每个槽保存后显示 3 发；
- [ ] 1/2 号位导弹出现在 `pylon_rocket1/2`；
- [ ] 3/4 号位导弹出现在 `pylon_rocket3/4`；
- [ ] 3/4 号位可以正常发射；
- [ ] 四个挂点不会互相重叠。

### X-02A

- [ ] 左侧 1 发 Kh-38ML 可选；
- [ ] 右侧 20 发 Kh-38MT 可选；
- [ ] 保存时不再提示右侧超重；
- [ ] 右侧仍使用 `hatch2`，不是 `hatch1`；
- [ ] 实际发射/脱架正常。

---

## 11. 文件清单

### 单位

```text
work/aces-case-tree/gamedata/flightmodels/mod_cfa44_cn_cfa44.blk
work/aces-case-tree/gamedata/flightmodels/mod_x02a_cn_x02a.blk
```

### Mod 源文件

```text
Mod/cfa44_cn/mod.json
Mod/cfa44_cn/vehicles.json
Mod/cfa44_cn/native/cfa44.blk
Mod/cfa44_cn/native/cfa_pl12a.blk
Mod/cfa44_cn/native/cfa_klj_j16.blk
Mod/cfa44_cn/wpcost.json

Mod/x02a_cn/mod.json
Mod/x02a_cn/vehicles.json
Mod/x02a_cn/native/x02a.blk
Mod/x02a_cn/native/x02a_pl12a.blk
Mod/x02a_cn/native/x02a_eml.blk
Mod/x02a_cn/wpcost.json
```

### 模型与纹理

```text
client/content/pkg_local/res/pkg_local_/cfa_44.grp
client/content/pkg_local/res/pkg_local_/cfa_44_logic.grp
client/content/pkg_local/res/pkg_local_/cfa_44.dxp.bin

client/content/pkg_local/res/pkg_local_/x_02a.grp
client/content/pkg_local/res/pkg_local_/x_02a_logic.grp
client/content/pkg_local/res/pkg_local_/x_02a.dxp.bin
client/content/pkg_local/res/pkg_local_/x_02a_parts_c.dds
client/content/pkg_local/res/pkg_local_/x_02a_parts_n.dds
```

### 备份

```text
work/backups/cfa-x02-kh38/
work/backups/cfa-x02-kh38-v2/
work/backups/kh38-racks-v2/
work/backups/kh38-racks-v3/
work/backups/kh38-racks-v4/
work/backups/kh38-gui/
work/backups/final-j16-231-kh38/
```

---

## 12. 结论

CFA-44 和 X-02A 的核心不是“复制 J-16 挂架”，而是：

1. 用外部 `.grp/.dxp` 建模型；
2. 用 `model/fmFile` 把单位指向新模型；
3. 从模型里找真实挂点节点；
4. 为每个挂点建立独立 `WeaponSlot`；
5. 用 `ShowNodes` 控制外观；
6. 用 `emitter` 控制发射位置；
7. 用 `wpcost` 让自定义挂载识别组件和数量；
8. 用 `maxloadMassRightConsoles` 等字段解决重量限制；
9. 最后重新打 aces、更新 manifest，并在游戏内验证。

当前 CFA 已改为四个模型挂点，X-02A 已改为左 1/右 20，重量上限也已提高。剩余主要是游戏内挂点重叠、3/4 号位发射方向、脱架和穿模的实测。

