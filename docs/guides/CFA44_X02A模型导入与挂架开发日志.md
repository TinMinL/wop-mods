# CFA-44 / X-02A 模型导入与挂架开发日志

> **记录对象**：WOP `0.9.5` + 战雷 `2.61.0.11` 的 CFA-44、X-02A 自定义载具  
> **日期**：`2026-11-20`  
> **本页重点**：外部 3D 模型和贴图打包成 `.grp`（模型与骨骼资产包）和 `.dxp.bin`（`DDSx` 压缩贴图包）放进 `client/content/pkg_local/res/pkg_local_/` 即可被客户端加载，而单位定义、飞控与外挂架则通过 `Mod/<id>/native/*.blk` 与 `vehicles.json` 接入 `VROMFS`（虚拟只读文件系统档案）。

本日志记录当前实际采用的模型导入方式、挂架结构、Kh-38 开发过程、踩坑和回滚点。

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

开始魔改前先记下当时实测客户端与档案对应的 SHA-256 基线指纹，后续对比回滚都看这组哈希：

```text
acesSHA256 = 8a08b23491cbe90fa0deb379706d70287f8d372493acaf7106c43c7b896e28b7
charSHA256 = 3dbb650053d0bec3123741009735b17eb5930f6a3e40394564cb311bb3293b59
guiSHA256  = 85e8d643f7a958bf4d848c636675475e605aa270752d87ea7445fd9e8e367049
modsFingerprint = daebf60d72730197fe807a98d179b49fc74aa8c533c79662dffa377919e7e766
```

---

## 2. 模型导入

### 2.1 资源放置位置

**外部 3D 模型和贴图统一打进 `pkg_local` 资产包，裸 DDS 贴图源文件不会由游戏单独加载。**

外部模型不往 `aces.vromfs.bin` 里硬塞，而是作为独立内容包资源放进以下客户端本地资源目录（启动时引擎自动挂载该文件夹下的模型与纹理归档）：

```text
client/content/pkg_local/res/pkg_local_/
```

该目录下当前实际部署了两架飞机的 `.grp` 模型包、`.logic.grp` 动画逻辑包和 `.dxp.bin` 贴图包，外加用于源图备查的两张部件 `.dds`：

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

这三类产物各管一段，打包进游戏之前要先分清对应分工：

```text
*.grp
  模型、骨骼、碰撞等基础资源

*.logic.grp
  逻辑/动画/可动件辅助资源

*.dxp.bin
  纹理包（DDSx 集合）
```

`cfa_44.dxp.bin`、`x_02a.dxp.bin` 才是引擎读取的 `DDSx`（压缩纹理合集包）；散落的普通 `.dds` 只能当构建输入源文件，最终必须封装进 `DXP`。

### 2.2 新建单位 BLK

**两架飞机的单位主定义 `.blk` 通过 `model` 和 `fmFile` 字段把外部模型与气动飞控绑定到 Mod 接口目录。**

CFA-44 的完整单位配置路径位于下方 `Mod/cfa44_cn` 目录下，所有挂架和损伤映射都在这里定义：

```text
Mod/cfa44_cn/native/cfa44.blk
```

X-02A 的完整单位配置路径位于下方 `Mod/x02a_cn` 目录下：

```text
Mod/x02a_cn/native/x02a.blk
```

编辑 CFA-44 单位文件开头两行，将 `model` 指向 `.grp` 内的 `cfa_44` 模型、`fmFile` 指向对应飞行模型文件：

```text
model:t="cfa_44"
fmFile:t="ac_fm/ac_cfa_44.blk"
```

同理，在 X-02A 单位文件开头写入下方两行，把外观与飞控绑定到 `x_02a` 和 `ac_x_02a.blk`：

```text
model:t="x_02a"
fmFile:t="ac_fm/ac_x_02a.blk"
```

说明：
- `model` 对应 `.grp` 里的模型资产名；
- `fmFile` 对应飞行模型（FM）路径；
- 单位 `.blk` 其余部分先继承 J-16 的基础结构，后续逐项核对模型、飞控、挂架和损伤映射。

### 2.3 注册成科技树载具

**两架自定义战机在 `vehicles.json` 里用 `base: "j_16"` 借用中系科技树位置和经济骨架，实际外形仍由 `nativeFile` 接管。**

下面这份 JSON 写入 `Mod/cfa44_cn/vehicles.json`，用于把 CFA-44 注册成 VII 级 BR 13.0 单位并挂在 J-16 科技树分支下：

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

同理，把下面这份 JSON 写入 `Mod/x02a_cn/vehicles.json`，让 X-02A 以 `mod_x02a_cn_x02a` 的身份进驻同一等级与权重：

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

使用 `base: "j_16"` 有三点用途：
- **复用中系科技树定位**：不用重画整条科技树节点和研发线；
- **补齐合法经济框架**：自动带出可购买、改装和乘员组分配的基础字段；
- **不串模外观**：真实 3D 外观由 `nativeFile` 接管，进机库不会显示成 J-16。

注意：`base: "j_16"` 只管注册和经济继承，不会自动替 CFA/X-02A 接通 J-16 挂架，挂架必须照各自模型节点重新做。

### 2.4 Mod 清单与覆盖文件

**`mod.json` 负责把自定义雷达和导弹 `.blk` 映射进 `aces` 虚拟档案，注意 X-02A 覆盖的是公共标准导弹路径。**

CFA-44 的 `Mod/cfa44_cn/mod.json` 声明了需要写进 `aces` 档案的独立雷达与 PL-12A 导弹文件，内容重点集中在下面这三块：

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

X-02A 的 `Mod/x02a_cn/mod.json` 也按同一格式映射导弹与电磁炮，区别在于它的 `target` 覆写了公共路径 `ac_msl_standard_f1.blk`：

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

CFA 的 `cfa_pl12a.blk` 走独立文件名互不打架；X-02A 因为复用了 `ac_msl_standard_f1.blk`，改动会连带影响所有引用该路径的飞机。

### 2.5 皮肤和贴图替换

**单位文件里的涂装重定向一旦误把部件贴图指向机身贴图，就会让起落架轮子变成整片机身颜色或发蓝。**

打开 CFA 或 X-02A 单位 `.blk`，可以看到控制默认涂装与玩家自定义涂装的三组配置节：

```text
default_skin
skin
user_skin
```

每个皮肤节用 `replace_tex` 把外部模型的贴图名映射到游戏资源。X-02A 之前起落架轮子发蓝，原因就在皮肤里写了下面两条强制替换，误把部件贴图拐去了机身漫反射和法线图：

```text
x_02a_parts_c* -> x_02a_c*
x_02a_parts_n* -> x_02a_n*
```

**修复做法**：
1. 删除这两条强制贴图重映射；
2. 让模型上的 `x_02a_parts_c/n` 读取真实部件贴图；
3. 游戏不认散装 `.dds`，必须把两张部件贴图塞进 `.dxp.bin`。下方两行就是重建 `x_02a.dxp.bin` 后核对到的合法纹理包条目：

```text
x_02a_parts_c*?q0-1-1na16u01
x_02a_parts_n*?q0-1-1na16u03
```

重新打包后新增进 `x_02a.dxp.bin` 里的两张贴图采用如下压缩格式与分辨率参数：

```text
_c：DXT1，2048×2048，12 层 mip
_n：DXT5，2048×2048，12 层 mip
```

修改贴图前，原版 `x_02a.dxp.bin` 的基准文件字节数如下：

```text
44,019,456 字节
```

将部件漫反射与法线贴图重新打包进 `x_02a.dxp.bin` 后，文件体积增长至如下字节数，说明真实贴图数据已写入包内：

```text
52,344,120 字节
```

如果只把 `x_02a_parts_c.dds` 放在 `content` 目录，模型找不到贴图会让轮子变黑或整件隐身，因此必须打包进 `DXP` 纹理包。

---

## 3. 挂架结构

**挂架总控块 `WeaponSlots` 卡着全机及左右机翼挂架的总重上限，单槽 `WeaponSlot` 则绑定挂载槽编号、可见挂架节点和导弹弹体。**

### 3.1 `WeaponSlots`

**修改 `WeaponSlots` 中的分侧载重上限，确保满挂重型对地导弹时不触发超重校验失败。**

下面这段写在单位 `.blk` 顶层的 `WeaponSlots{}` 区块里，用来定义整机与左右机翼外挂重量上限及最大允许偏重：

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

这些载重限制键分别控制整机总载重和左右翼对称载重阈值：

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

以 X-02A 挂载 20 发 Kh-38 为例，单弹折合总重量达到以下数值（已超出默认单翼 10000 kg 上限 400 kg）：

```text
20 × 520 kg ≈ 10400 kg
```

把原先报错的右侧翼下总重上限字段（见下方第一行）放宽到 `12000.0 kg`（第二行），重新保存即可解除超重拦阻：

```text
# 修改前（右侧上限 10000 kg 会拦截 10400 kg 满挂）
maxloadMassRightConsoles:r=10000.0

# 修改后（放宽至 12000 kg）
maxloadMassRightConsoles:r=12000.0
```

### 3.2 `WeaponSlot`

**每个 `WeaponSlot` 决定了一个可换弹挂载点在菜单中的排序、显示哪些挂架模型节点以及关联哪种导弹 `.blk`。**

下面这个示例写出了 5 号槽位下挂 3 发 Kh-38ML 的完整结构，包含挂架显示节点 `ShowNodes` 和导弹触发属性 `Weapon`：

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

其中控制槽位排布与索引的两个关键数值含义如下：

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

**只复制槽位而不换模型节点，多出来的武器会在机翼同一位置重叠且共用同一个发射点，进游戏看不到也多放不出来。**

CFA 最初把 `mssl` 槽连复制了四份，由于没改节点名，最终等价于下面这两行死配置：

```text
四个槽都使用同样的 ShowNodes
四个槽都使用 emitter:t="rocket1"
```

游戏里看起来仍只有一两个挂点，原因有三层：
- **网格重合**：`ShowNodes` 指向同一个模型节点，视觉上全部叠在一起；
- **发射点重叠**：`emitter` 同名，导弹全部从同一个出生点挤出来；
- **无实模支撑**：虽然 `index` 递增了，模型本身没多出对应实体节点。

正确步骤是先从 `.grp` 模型里拆出真实节点名，再一一分给不同槽位。

### 3.4 从模型中找节点

**从 `.grp` 资源名表里查出哪些 `pylon_*` 和 `rocket*` 真实存在，再按节点数量决定能开多少可见挂架。**

在 CFA 模型 `.grp` 的节点表里可以搜出四根火箭架和两对火箭发射点：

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

同一模型里还能找到另外四根用于炸弹挂架的独立节点：

```text
pylon_bomb1
pylon_bomb2
pylon_bomb3
pylon_bomb4
```

因此 CFA 可用且互相错开的四个独立火箭挂点如下（四对真实挂架，相互不重叠）：

```text
pylon_rocket1–4
```

而 X-02A 模型里则只做了一左一右两个内置导弹舱门节点：

```text
hatch1
hatch2
```

这决定了 X-02A 只能左右对称复用 `hatch1` 与 `hatch2`，不能硬捏四套独立可见导弹舱位。

---

## 4. CFA-44 四个挂架开发

**保留原版机炮与左右电弧炮，把第 5–8 号新槽一一对上 `pylon_rocket1..4`；其中 3/4 号位缺独立 `rocket` 发射点，直接借用 `pylon_rocket3/4` 当发射器。**

### 4.1 原始挂架

CFA-44 原生定义了 0 到 4 号共五个槽位，其中只有 1 号和 4 号槽能挂导弹：

```text
index 0：common（机炮/干扰弹/吊舱）
index 1：mssl（rocket1）
index 2：eml_left
index 3：eml_right
index 4：mssl（rocket2）
```

只有两个 `mssl` 槽，不新增槽位硬塞挂载就会出现“加多少都只认俩”的现象。

### 4.2 四个新槽的映射

为避免覆盖原槽位，在后面追加 `index 5–8` 四个新槽位，它们各自的可见挂架与发射器对应关系如下：

```text
index 5 -> pylon_rocket1 / rocket1
index 6 -> pylon_rocket2 / rocket2
index 7 -> pylon_rocket3 / pylon_rocket3
index 8 -> pylon_rocket4 / pylon_rocket4
```

5/6 号槽复用自带的 `rocket1/rocket2` 发射器；后两个位置缺少 `rocket3/rocket4` 节点，只好把 `pylon_rocket3/4` 兼作发射点：
- **先保证有模型与有坐标**：`pylon_rocket3/4` 是模型里的真实节点，能正常挂出弹体和挂架；
- **躲开空节点失踪**：强填不存在的 `rocket3/rocket4` 会导致导弹隐身或无法按发射；
- **待实机验证方向**：后续上机检查 7/8 号位的导弹离架朝向。

### 4.3 Kh-38 三联

把 `5–8` 四个新槽的 `Weapon.bullets` 都设为每槽 3 发（即如下参数）：

```text
bullets:i=3
```

按四槽汇总后，CFA-44 的全机总载弹量达到 12 枚 Kh-38：

```text
4 × 3 = 12 发 Kh-38
```

下面这两行对应在挂载选择页（UI）展示小图与大图的 `iconType` 字段映射：

```text
kh38ml / kh38ml_2 -> missile_air_to_uni_smal
kh38mt / kh38mt_2 -> missile_air_to_uni_large
```

`kh38ml` / `kh38mt` 仅作预设标识符，实际装哪颗弹取决于 `Weapon.blk` 指向的客户端武器文件路径：

```text
su_kh_38ml.blk
su_kh_38mt.blk
```

---

## 5. X-02A 挂架开发

**受限于仅有 `hatch1/hatch2` 两个弹舱节点，X-02A 在数据层把单侧弹数拉到 `bullets:i=20` 并把右翼载重上限提到 `12000 kg` 来实现大载弹。**

### 5.1 原始舱位

X-02A 原版只开放 1、2、3 号三个槽位（左右导弹舱夹中间电磁炮），其中导弹舱与发射器绑定如下：

```text
index 1：mssl，hatch1，rocket1，35 发
index 3：mssl，hatch2，rocket2，35 发
index 2：EML
```

模型只带左右两个舱门，左侧绑定 `hatch1 / rocket1`，右侧绑定 `hatch2 / rocket2`，没法造四个外观舱位。

### 5.2 数量

新增第 4、5 号两套实验槽分别测试左 1 发 `Kh-38ML` 与右 20 发 `Kh-38MT`，映射关系写为：

```text
index 4：kh38ml，hatch1，rocket1，1 发
index 5：kh38mt，hatch2，rocket2，20 发
```

右侧一次挂满 20 发只需要把 `Weapon` 块里的弹数改写成如下字段：

```text
bullets:i=20
```

注意：`20` 发是数据层的库存堆叠，模型不会多画 20 个挂架，视觉仍是一个舱位与单弹外观。

### 5.3 重量

同步修改单位文件右侧挂点载重上限字段（由默认 10000 抬到 12000）即可放行 `20 × 520 kg ≈ 10400 kg` 挂载：

```text
maxloadMassRightConsoles:r=12000.0
```

改完后右翼限重多余出 `1600 kg` 裕度，保存加载不再触发超重拦截。

---

## 6. wpcost 自定义挂载

### 6.1 CFA

修改文件位置位于 `Mod/cfa44_cn/wpcost.json`：

```text
Mod/cfa44_cn/wpcost.json
```

在该 JSON 文件中查找并挂载的 CFA-44 单位主键名为：

```text
mod_cfa44_cn_cfa44
```

向该单位的可用武器组内注册以下两条 Kh-38ML / MT 武器组件定义，标记 `isWeaponForCustomSlot` 为真，界面才会在自定义挂载中放行：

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

接着在同一档案的自定义槽位列表补上 5 至 8 号四个槽、每槽分配 3 枚对应组件：

```json
{ "index": 5, "kh38ml": { "rocketguns_su_kh_38ml": 3 } },
{ "index": 6, "kh38mt": { "rocketguns_su_kh_38mt": 3 } },
{ "index": 7, "kh38ml_2": { "rocketguns_su_kh_38ml": 3 } },
{ "index": 8, "kh38mt_2": { "rocketguns_su_kh_38mt": 3 } }
```

### 6.2 X-02A

**X-02A 写入左 1 发 `kh38ml` 与右 20 发 `kh38mt` 槽位并在 `mod.json` 挂载该文件即可使菜单读取。**

打开 X-02A 经济与挂载配置文件（路径如下）：

```text
Mod/x02a_cn/wpcost.json
```

在文件中对应修改的 X-02A 单位主键为：

```text
mod_x02a_cn_x02a
```

在自定义槽列表补入 4 号（1 发）和 5 号（20 发）两项挂载条目：

```json
{ "index": 4, "kh38ml": { "rocketguns_su_kh_38ml": 1 } },
{ "index": 5, "kh38mt": { "rocketguns_su_kh_38mt": 20 } }
```

同时打开 X-02A 的清单入口文件确认挂载关联：

```text
Mod/x02a_cn/mod.json
```

在清单顶层补上这一行声明，确保打包器读取自定义经济配置（保存后 `prepare_mods` 会一并校验写入）：

```json
"wpcost": "wpcost.json"
```

### 6.3 为什么需要 wpcost

**`WeaponSlot` 决定机体允许挂什么，`wpcost` 才决定 UI 允许选多少发、扣多少权重以及能不能点保存。**

单位 `.blk` 里有 `WeaponSlot` 只代表“模型与武器槽能兼容”，自定义挂载页面还要读取 `wpcost` 的以下四项：
- **自定义开关权限**：这个武器是否允许用于自定义槽位；
- **组件字典名**：具体映射哪一段武器组件名；
- **数量与槽位配对**：每个槽位允许选取的组件与数目；
- **重量与解锁门槛**：总重检查及研发改装前置。

若漏掉 `wpcost` 条目，游戏 UI 常见报错形态会表现为挂载看得到图标但实际不可用或无法保存：

```text
挂载图标出现
但 available=false
或无法保存
```

---

## 7. GUI 可用性兜底

**旧版 `modifications.nut` 查不到对应 `custom_presets` 就直接拦成 `available=false`，放行 `pl15*` 与 `kh38*` 前缀名称即可让新自定义挂载过检。**

要改动的游戏脚本位于 `gui.vromfs.bin` 内部以下路径：

```text
gui.vromfs.bin / scripts/offline/modifications.nut
```

该脚本原版遇到槽位条目在 `custom_presets` 找不到对应 `choice` 时的逻辑如下，会一刀切判成不可用：

```text
custom_presets 中找不到 choice
-> return false
```

PL-15 和 Kh-38 新增槽位来自单位 `.blk` 与新版 `wpcost`，旧版 `custom_presets` 表未收录它们时会被误伤。把判断改成下方代码片段（遇到名称含 `"pl15"` 或 `"kh38"` 时跳过拦阻，其余照原规则检查）：

```text
if (choice == null) {
  let presetName = ...
  if (presetName.indexof("pl15") != null
      || presetName.indexof("kh38") != null)
    continue
  return false
}
```

改动效果如下：
- `pl15*` 或 `kh38*` 预设缺失时允许继续遍历挂载点；
- 不再无故标红并卡成 `available=false`；
- 保留原登录页点击修复和现有 GUI 行为。

---

## 8. 打包与安装流程

**改完单位和 `wpcost.json` 后按“编 `wpcost` → 重封 `aces.vromfs.bin` 并拼回 256 字节尾迹 → 刷写清单指纹 → 启动离线后端”四步落地。**

### 8.1 修改单位

先在解包工坊树中打开这两架战机的 `.blk` 单位定义文件写入新 `WeaponSlots` 与载重上限：

```text
work/aces-case-tree/gamedata/flightmodels/mod_cfa44_cn_cfa44.blk
work/aces-case-tree/gamedata/flightmodels/mod_x02a_cn_x02a.blk
```

### 8.2 修改 Mod 清单

同步确认以下三份处于 `Mod/` 下的 JSON 配置已保存到位：

```text
Mod/cfa44_cn/wpcost.json
Mod/x02a_cn/wpcost.json
Mod/x02a_cn/mod.json
```

### 8.3 重新编译 wpcost

运行下面这条游戏内置 Python 命令，重跑模组挂载制备与 `wpcost` 校验：

```powershell
runtime\python\python.exe tools\prepare_mods.py
```

命令跑完后核对标准输出里满足下方三项条件，确认新载具与组件已无报错写入：

```text
loaded 包含 cfa44_cn、x02a_cn
errors 为空
wpcost 包含 mod_cfa44_cn_cfa44、mod_x02a_cn_x02a
```

### 8.4 重新打包 aces

用打包脚本将修改后的解包目录重新封成未带尾迹的 `aces.raw.vromfs.bin`（指定版本 `2.61.0.11`）：

```powershell
runtime\python\python.exe tools\pack_resources.py work\aces-case-tree work\repacked\aces.raw.vromfs.bin --version 2.61.0.11
```

随后把原版 `aces.vromfs.bin` 末尾 256 字节格式尾迹拼回 raw 档案末尾，得到最终客户端识别的主档案：

```text
aces.raw + trailer256 -> client\aces.vromfs.bin
```

### 8.5 更新 manifest

更新 `data/client-build.json` 中下面四项哈希与指纹（避免启动器自检因签名不符报错或覆盖还原）：

```text
data/client-build.json
  acesSHA256
  charSHA256
  guiSHA256
  modsFingerprint
```

### 8.6 启动

退出 `aces` 和本地 `43173` 后端服务后，务必调用根目录启动脚本拉起完整环境（单独双击 `aces.exe` 缺少本地后端无法加载模组与存档）：

```text
Start-Offline.ps1
```

---

## 9. 踩坑记录

**贴图失效、多槽重合、单翼超重、`available=false` 与 `nm` 错位碰撞五类故障都各自对应明确根因与一键定位写法。**

### 9.1 DDS 不生效

把部件 `.dds` 丢进目录后若实机依然出现如下症状，多半是因为纹理没走进二进制纹理包：

```text
x_02a_parts_c.dds 已放在 content 目录
起落架仍然黑/蓝
```

引擎材质系统底层硬规则决定了它只认打包压缩后的纹理集合，不直接读取散装图片：

```text
游戏纹理资源走 DDSx/DXP，不读取裸 DDS
```

解法很简单，按 `daBuild` 规范把原图编译进对应的 `.dxp.bin` 纹理包：

```text
把 DDS 转进 x_02a.dxp.bin
```

### 9.2 四个槽只有两个可见

扩出 4 槽位后若画面与发弹依然只有两个，多半是因为下面三项节点定位偷懒复制：

```text
四个槽复制自同一个 mssl 块
ShowNodes 都指向 hatch1–3
emitter 都指向 rocket1
```

每个新增槽位必须分到各自独立的可见挂架节点和导弹发射器才能互相错开：

```text
每个槽分配独立 pylon_rocketN 和 emitter
```

### 9.3 右侧超重 400 kg

游戏内选挂载保存时若弹出以下超重报错，说明 20 发导弹总质量超出单侧机翼限额：

```text
右侧挂架已超重 400 千克
当前重量 10400 千克，上限 10000 千克
```

按单枚重 `520 kg` 乘算后，总重超出默认 10000 kg 上限 `400 kg`：

```text
20 × 520 kg = 10400 kg
maxloadMassRightConsoles = 10000
```

在单位 `.blk` 里将右侧机翼外挂重上限调高到 12000 kg 即可顺利保存：

```text
maxloadMassRightConsoles:r=12000.0
```

### 9.4 自定义挂载 available=false

界面上看得见图标却提示不可选或无法保存，根因通常出在经济表缺失：

```text
wpcost.custom_presets 没有对应槽
```

解决路径分两层配合：
1. 在 `wpcost` 补齐对应武器组件与 `custom_presets`；
2. GUI 侧对 `kh38`/`pl15` 缺失条目做放行兜底。

### 9.5 v2.3.1 与 nm 表

`v2.3.1` 的 J-16 unit 使用 `SLIM_ZST`（依赖公共 `nm` 名表的紧凑二进制 `.blk`），索引错了进局就崩。

曾经踩过的坑：
- 在旧版 J-16 挂载包的 `nm` 上继续追加新包 `names`，引发名表序号错位；
- 客户端启动触发访问冲突 `0xC0000005` 闪退。

正确叠加顺序必须以干净原版 `base nm` 起步，再拼入当前包的 `names`：

```text
base nm + 当前包的 names 列表
```

不要混用上一版挂载包的 `names` 顺序。更稳妥的隔离提取流程如下：

```text
在隔离环境用 v1.5 管理器安装 v2.3.1
从管理器生成的 aces 中提取：
  nm
  j_16.blk
  weaponPresets
  wpcost
再合并主环境
```

当前用于拆解合并的隔离实验室目录及产物归档位于以下路径：

```text
C:\aki\WOP-LAB-v231
C:\aki\WOP-LAB-v231\lab-artifacts
```

---

## 10. 当前挂架验收点

**实机试飞按 CFA-44“四槽独立、每槽 3 发、3/4 号位发弹正常”和 X-02A“左 1 右 20 过秤并从 `hatch2` 发射”逐项打勾验明正身。**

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

**下面按单位配置文件、Mod 源码定义、模型/纹理资产与历史备份四组列出全部关联路径，方便对照回查或回滚。**

### 单位

解包构建树内改动后的两架自定义战机主配置 `.blk`：

```text
work/aces-case-tree/gamedata/flightmodels/mod_cfa44_cn_cfa44.blk
work/aces-case-tree/gamedata/flightmodels/mod_x02a_cn_x02a.blk
```

### Mod 源文件

对应于 `Mod/` 目录内的两份清单、载具映射、挂载武器与 `wpcost` 经济源码：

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

客户端本地内容包目录 `pkg_local_` 下部署的模型、逻辑、纹理压缩包与部件 `.dds` 原图：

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

各个关键版本迭代留下的只读快照与备份文件夹：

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

**外挂魔改要靠外部 `.grp`/`.dxp.bin` 资产与模型内真实 `pylon`/`emitter` 节点配合 `wpcost` 和限重上限联调，照搬其他战机挂架走不通。**

CFA-44 和 X-02A 这套做法得从各自的真实模型节点出发，串起从模型到菜单的数据管线（照抄 J-16 挂架行不通）：

1. 用外部 `.grp/.dxp` 建模型；
2. 用 `model/fmFile` 把单位指向新模型；
3. 从模型里找真实挂点节点；
4. 为每个挂点建立独立 `WeaponSlot`；
5. 用 `ShowNodes` 控制外观；
6. 用 `emitter` 控制发射位置；
7. 用 `wpcost` 让自定义挂载识别组件和数量；
8. 用 `maxloadMassRightConsoles` 等字段解决重量限制；
9. 最后重新打 `aces`、更新 `manifest`，并在游戏内验证。

当前 CFA 已改为四个模型挂点，X-02A 已改为左 1 / 右 20，重量上限也已提高。剩余待办集中在游戏内挂点重叠、3/4 号位发射方向、脱架和穿模的实测。

