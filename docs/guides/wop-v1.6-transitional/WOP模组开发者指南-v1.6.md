# WOP 模组开发者指南 v1.6

> 适用：WOP 0.9.5 / 客户端 2.61.0.11  
> 管理器：1.6.0  
> Framework：1.2  
> 面向：新载具、武器、导弹、挂载、BR、弹药、模型、本地化、UI、AI hook 作者

---

## 目录

1. 先理解模型
2. 包结构与最小清单
3. 校验、上限与命名空间
4. 新载具
5. 原生武器/导弹
6. 空战/直升机挂载
7. BR 调整
8. 坦克弹药
9. 全量 wpcost
10. 原生模型资产
11. 本地化
12. UI 槽位与资源
13. 运行时机制
14. AI hook
15. 解锁全部载具
16. 依赖与冲突
17. 测试流程
18. 打包与发布
19. 数值设计建议
20. 常见错误

---

## 1. 先理解模型

管理器不是“把文件覆盖进游戏”。

它做的是：

```text
作者声明
  → 校验
  → 复制到 Mod/<id>
  → prepare
  → 合并到 aces/char/lang/content/UI
  → 重建资源
  → 校验
```

作者必须提供：

- 声明文件：`mod.json` 及引用 JSON；
- 原生数据：unit BLK、武器 BLK、wpcost、GRP、DDSx、CSV 等。

管理器不负责：

- GLB/FBX 转换；
- 生成挂点/碰撞/LOD；
- 自动改 unit BLK；
- 自动猜 localization key；
- 执行安装脚本。

---

## 2. 包结构与最小清单

目录示例：

```text
my_mod/
  mod.json
  data/vehicles.json
  native/tank.blk
  native/mod_my_mod_fm.blk
  weapons/my_missile.blk
  presets/my_preset.blk
  char/wpcost.blk
  assets/model.grp
  assets/model.grpcache.bin
  assets/descriptor.bin
  loc/weapons.csv
  ui/panel.json
  ui/icon.png
```

最小 `mod.json`：

```json
{
  "specVersion": 1,
  "apiVersion": 1,
  "id": "my_mod",
  "name": "我的模组",
  "version": "1.0.0",
  "requires": {
    "clientVersion": "2.61.0.11",
    "framework": ">=1.2 <2.0"
  },
  "capabilities": []
}
```

规则：

- `id`：2–48 位小写字母/数字/下划线，首字母必须是字母；
- `version`：非空，≤40 字；
- ZIP 根目录必须直接有 `mod.json`；
- 路径必须相对，不能 `..`；
- 不接受 `.exe/.dll/.py` 安装脚本。

---

## 3. 校验、上限与命名空间

v1.6 上限：

```text
ZIP 解压总计          128 MiB
单 JSON                4 MiB
vehicles              256
nativeFiles           2048
weaponPresets         4096
loadouts.units        2048
native 合计            96 MiB
wpcost                64 MiB
```

命名空间：

```text
载具 id        mod_<mod_id>_...
武器 target    gamedata/weapons/mod_<id>/...
预设 target    gamedata/flightmodels/weaponpresets/mod_<id>_...
模型 target    mod_<id>_...
UI 图片        content/base/res/mod_<id>_ui/...
```

禁止：

- 覆盖 base unit；
- 写入其他模组命名空间；
- 绝对路径、反斜杠、盘符；
- 同名目标冲突。

---

## 4. 新载具

### 4.1 清单

```json
{
  "vehicles": "data/vehicles.json"
}
```

`data/vehicles.json`：

```json
[
  {
    "id": "mod_my_mod_tank",
    "base": "uk_challenger_2_bn",
    "displayName": "Challenger Test",
    "silver": 0,
    "research": 0,
    "gold": 0,
    "battleRating": 12.0,
    "rank": 8,
    "nativeFile": "native/tank.blk",
    "model": "mod_my_mod_model",
    "fm": "native/mod_my_mod_fm.blk"
  }
]
```

### 4.2 字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 必须 `mod_<mod_id>_` 开头 |
| `base` | 是 | 现有非分体载具 |
| `displayName` | 否 | 显示名 |
| `silver` | 否 | 银狮价格 0–100000000 |
| `research` | 否 | 研发点 0–100000000 |
| `gold` | 否 | 金鹰价格 0–100000000 |
| `battleRating` | 否 | 1.0–15.0 |
| `rank` | 否 | 1–9 |
| `nativeFile` | 否 | 完整 unit BLK |
| `model` | 否 | 模型资产 ID |
| `fm` | 否 | 飞行模型 BLK |

### 4.3 材料

新载具作者必须给：

1. 一个合法 base unit；
2. 完整 unit BLK（`nativeFile`）；
3. 如果要新模型：
   - `.grp`
   - `.grpcache.bin`
   - `dynModelDesc.bin` 增量；
4. 如果飞行模型独立：
   - FM BLK；
   - unit BLK 的 `fmFile` 指向 `fm/<filename>`；
5. 载具图标/本地化（可选）；
6. 价格/BR/rank 数值。

### 4.4 新 unit BLK 的最低要求

- 从 base unit 复制；
- 修改 `model`/`fmFile`/武器/挂点/字段；
- 保留合法结构；
- 不要留 base 内部路径；
- 新字符串加入 `names`（若需要）。

管理器不会自动改 unit BLK。

### 4.5 `fmFile`

推荐：

```json
"fm": "native/mod_my_mod_fm.blk"
```

unit BLK：

```text
fmFile: fm/mod_my_mod_fm.blk
```

部署后：

```text
gamedata/flightmodels/fm/mod_my_mod_fm.blk
```

---

## 5. 原生武器/导弹

```json
"capabilities": ["weapon.native"],
"nativeFiles": [
  {
    "source": "weapons/my_missile.blk",
    "target": "gamedata/weapons/mod_my_mod/my_missile.blk"
  }
]
```

要求：

- target 必须在 `gamedata/weapons/mod_<id>/`；
- 小写 `.blk`；
- 只新增，不覆盖；
- 武器 BLK 必须完整可用；
- 引用它的 preset/unit 必须正确。

如果武器名是新的：

```json
"names": ["mod_my_mod_my_missile"]
```

具体需要哪些字符串，取决于 BLK 内的 `nm`。

### 导弹数值要准备

- 质量；
- 推力/阻力；
- 最大速度；
- 制导时间；
- 引信/战斗部；
- 挂点/发射器兼容；
- 图标/名称；
- 如果是空战挂载，还要 preset/loadout。

管理器只复制，不验证弹道。

---

## 6. 空战/直升机挂载

### 6.1 清单

```json
"capabilities": ["air.loadout", "weapon.native"],
"weaponPresets": [
  {
    "source": "presets/my_preset.blk",
    "target": "gamedata/flightmodels/weaponpresets/mod_my_mod_my_preset.blk"
  }
],
"loadouts": {
  "units": {
    "j_10a": {
      "nativeFile": "native/j_10a_my_loadout.blk",
      "presets": ["mod_my_mod_my_preset"]
    }
  }
}
```

### 6.2 规则

- preset target 必须是扁平命名：

```text
gamedata/flightmodels/weaponpresets/mod_<id>_<name>.blk
```

- 每个 unit 给完整 unit BLK；
- `presets` 必须与已声明 preset 的 stem 对应；
- 管理器不自动注入挂点；
- 不校验挂点、发射器、弹道；
- 新字符串加入 `names`。

### 6.3 大包

大型 loadout 包：

- presets 可达 4096；
- loadouts 可达 2048；
- nativeFiles 可达 2048；
- native 合计 ≤96 MiB；
- 可能需要 `char.wpcost` 同步客户端菜单/图标数据。

### 6.4 为什么需要 wpcost

`air.loadout` 写 aces，但客户端挂载菜单、图标、质量、自定义挂载编辑器可能读：

```text
client/char.vromfs.bin
  config/wpcost.blk
```

如果只写 aces，可能出现：

- 菜单不显示；
- 图标/质量不对；
- 自定义编辑器不认。

---

## 7. BR 调整

```json
"capabilities": ["char.br"],
"br": "data/br.json"
```

`br.json`：

```json
{
  "units": {
    "us_m2a4": {
      "arcade": 1.0,
      "realistic": 1.3,
      "simulator": 1.7
    }
  }
}
```

规则：

- unit 必须在 catalog；
- BR 1.0–15.0；
- 没有写的模式保留 base；
- 同一 unit 不能被多个包同时覆盖；
- 会重建 char；
- 只改经济 rank，不改战斗匹配逻辑本身。

数值建议：

- 不要跨 rank 跳太大；
- 新载具 BR 参考同 rank 同类型；
- 三个模式分别给值，不要只给 arcade。

---

## 8. 坦克弹药

```json
"capabilities": ["char.ammo"],
"ammo": "data/ammo.json"
```

```json
{
  "units": {
    "us_m2a4": {
      "weapon": "cannon_37mm_m6",
      "ammo": [
        {
          "id": "mod_my_mod_ap_test",
          "template": "ap_m74_37mm",
          "tier": 1,
          "silver": 0,
          "gold": 0,
          "maxCount": 80,
          "ammoCount": 1,
          "group": "ap",
          "image": "ap",
          "reqModification": null
        }
      ]
    }
  }
}
```

字段：

| 字段 | 说明 |
|---|---|
| `id` | 必须以 `mod_<id>_` 开头 |
| `template` | 必须存在于 unit 的 wpcost.modifications 和 modifications.blk |
| `tier` | 0–9 |
| `silver/gold` | 价格 |
| `maxCount` | 最大携带 |
| `ammoCount` | 单次装填 |
| `group` | UI 分组 |
| `image` | 图标 key |
| `reqModification` | 可选前置改装 |

注意：

- 只支持坦克弹药菜单；
- 不是飞机挂载；
- 模板必须真实存在；
- 会追加 char nm；
- 删除恢复 base char。

数值建议：

- 先复制同口径同类型模板；
- 不要凭空给 0 质量/0 伤害；
- maxCount 不要超过游戏 UI 可接受范围；
- 新弹药 ID 必须唯一。

---

## 9. 全量 wpcost

```json
"capabilities": ["char.wpcost"],
"wpcost": "char/wpcost.blk"
```

用途：

- 挂载菜单/图标/质量；
- 自定义挂载编辑器；
- 大型 loadout 包；
- 客户端仍从 char 读取的数据。

规则：

- 单 owner；
- 与 `br`/`ammo` 互斥；
- 作者提供完整合法 wpcost；
- 管理器只做字节级覆盖；
- 不做语义校验；
- 删除/停用从 base char 重建。

建议：

- 先只改必须改的字段；
- 用 base wpcost 构建；
- 保留名称表/结构；
- 不要和 br/ammo 混用。

---

## 10. 原生模型资产

```json
"capabilities": ["vehicle.asset"],
"assets": [
  {
    "source": "assets/model.grp",
    "cache": "assets/model.grpcache.bin",
    "target": "mod_my_mod_model.grp",
    "kind": "model"
  }
],
"descriptor": "assets/descriptor.bin"
```

部署：

```text
content/base/res/mod_my_mod_model.grp
grp_hdr.vromfs.bin
respacks.blk
dynModelDesc.bin
```

要求：

- 作者提供原生 `.grp` + `.grpcache.bin`；
- 新 descriptor 增量；
- target 必须 `mod_<id>_`；
- 纹理 `.dxp.bin` + `.dxp.bincache.bin`；
- 不转换 GLB/FBX；
- 不生成挂点/碰撞/LOD。

unit BLK 的 `model` 必须指向资产 ID。

---

## 11. 本地化

```json
"capabilities": ["localization"],
"localization": [
  {
    "source": "loc/weapons.csv",
    "path": "lang/units_weaponry.csv"
  }
]
```

CSV：

```csv
"<ID|readonly|noverify>";"<English>";...;"<Chinese>";...
"weapons/my_missile";"My Missile";...;"我的导弹";...
```

规则：

- 分号分隔；
- 首列 ID；
- 只追加新 ID；
- 表头/列数必须与游戏一致；
- 重复 ID 拒绝；
- 删除恢复 base。

ID 常见形式：

```text
units/<unit>
weapons/<weapon>
modification/<...>
```

如果游戏仍显示原始 key，说明 localization key 不对。

---

## 12. UI 槽位与资源

```json
"capabilities": ["ui.slot", "ui.resource"],
"ui": {
  "slots": [
    {
      "id": "crew_panel",
      "title": "成员组面板",
      "location": "hangar.crew",
      "kind": "panel",
      "priority": 100,
      "source": "ui/panel.json"
    }
  ],
  "images": [
    {
      "source": "ui/icon.png",
      "target": "units/my_icon.png",
      "unit": "mod_my_tank"
    }
  ]
}
```

位置：

```text
hangar.options
hangar.crew
settings.offline
mainmenu
battle.hud
```

类型：

```text
panel / button / overlay / tab
```

当前：

- 注册 `ui-registry.json`；
- 图片 add-only；
- 不渲染；
- 不执行 action；
- 不替换 GUI 脚本。

---

## 13. 运行时机制

```json
"mechanics": "data/mechanics.json"
```

```json
{
  "fixedAirRooms": {"airRealistic": 6.7},
  "crewSlots": 20,
  "earlySettleOpt": true,
  "researchAutoBuy": true,
  "crewAutoElite": true
}
```

说明：

- `fixedAirRooms`：固定分房人数；
- `crewSlots`：成员组上限；
- `earlySettleOpt`：未部署提前退出清战斗；
- `researchAutoBuy`：service `research_and_buy`；
- `crewAutoElite`：分配/训练/资格后满技能+王牌；
- `autoFullMods`：新载具自动全改装；
- `battleAllies` / `battleEnemies`：队伍总人数，友方含玩家；
- `clearVehicleLineups`：清空编组/预设，显式 `run-actions`；
- `crateAllVehicles` / `crateVehiclePercent`：银狮箱奖池/概率；
- `freeCrewSlots`：免费扩到 20 个成员组槽位。

冲突：

- 同一机制键不能被多个启用包同时声明；
- 先看文档再组合。

---

## 14. AI hook

```json
"capabilities": ["ai.policy", "ai.hook"],
"aiPolicy": {
  "botCount": 20,
  "botDifficulty": "veteran",
  "accuracy": 0.7
},
"aiHooks": [
  {
    "id": "my_spawn",
    "point": "bot.spawn",
    "phase": "after",
    "priority": 100,
    "mutates": ["skill"],
    "module": "ai/hooks.py",
    "function": "handle"
  }
]
```

事件点：

```text
bot.plan
bot.spawn
ai.settings
bot.transition
ai.loadout
```

边界：

- 无 per-tick；
- 无目标选择；
- 代码 hook 是可信代码，不是沙箱；
- 写集冲突检查；
- 失败隔离。

---

## 15. 解锁全部载具

```json
"capabilities": ["mechanic.profile"],
"mechanics": "data/mechanics.json"
```

```json
{"unlockAllVehicles": true}
```

行为：

- 通过临时 service `grant_unit`；
- 不直接改 SQLite；
- v1.6 安全修复后，安装/启用不会自动执行，必须显式 `run-actions`；
- 会修改当前存档；
- 建议使用副本。

---

## 16. 依赖与冲突

依赖：

```json
"dependencies": ["core_pack"]
```

规则：

- 依赖必须已启用；
- 删除被依赖包会被拒绝；
- 循环依赖拒绝。

冲突：

- 文件 target；
- 载具 ID；
- BR unit；
- ammo ID；
- 机制键；
- wpcost owner；
- AI 写集。

---

## 17. 测试流程

```powershell
# 1. 校验
python wopmod.py --root D:\GAME\WarThunderOffline validate my_mod

# 2. 安装但不启用
python wopmod.py --root D:\GAME\WarThunderOffline install my_mod --disable

# 3. 启用
python wopmod.py --root D:\GAME\WarThunderOffline enable my_mod

# 4. 验证
python wopmod.py --root D:\GAME\WarThunderOffline verify

# 5. 游戏内检查
# 6. 停用/删除
python wopmod.py --root D:\GAME\WarThunderOffline disable my_mod
python wopmod.py --root D:\GAME\WarThunderOffline remove my_mod
```

测试清单：

- 包 validate；
- 安装/启用；
- 游戏内目标功能；
- 停用后资源回 base；
- 删除后 aces/char/lang 回 base；
- 存档引用保护；
- 无冲突。

---

## 18. 打包与发布

```powershell
python wopmod.py pack my_mod -o my_mod.zip
```

或直接压缩目录，注意：

- ZIP 根目录直接有 `mod.json`；
- 不包含临时/备份/测试存档；
- 版本号递增；
- README 说明依赖和已知限制。

发布前：

- 在干净存档测试；
- 记录目标客户端版本；
- 记录 framework 需求；
- 记录冲突项；
- 记录测试结果。

---

## 19. 数值设计建议

### 新载具

- 先确定 base；
- BR 参考同 rank 同类型；
- 价格不要离谱；
- rank 1–9；
- 研发/银狮/金鹰合理；
- 新 unit ID 唯一。

### 武器/导弹

- 先复制同类型模板；
- 改质量/推力/制导/战斗部；
- 保持挂点兼容；
- 新字符串进 names；
- 新武器 BLK 完整。

### 挂载

- 先做单挂点；
- 再做多挂点；
- 再做大包；
- 每个 unit 完整 BLK；
- preset 扁平命名；
- 大包考虑 wpcost。

### 弹药

- 模板必须存在；
- ID 唯一；
- maxCount/ammoCount 合理；
- group/image 与 UI 一致。

---

## 20. 常见错误

### 未知字段

管理器拒绝 v1 未实现字段。

解决：用当前文档的字段，不要用旧包字段。

### 目标不在命名空间

例如 nativeFile target 不是：

```text
gamedata/weapons/mod_<id>/
```

解决：改 target。

### 载具 id 不以 `mod_<id>_` 开头

解决：改 id。

### 预设目标带子目录

空战 preset 必须扁平：

```text
mod_<id>_<name>.blk
```

### wpcost 与 br/ammo 同时出现

v1.6 明确拒绝。

### 本地化 key 不对

游戏显示原始路径。

解决：查实际 key，改 CSV 首列。

### 删除载具包被阻止

存档引用。

解决：清编组/机组/出售，或重置存档。

---

## 21. 相关文档

- `WOP项目实现总览-v1.6.md`
- `WOP管理器使用者指南-v1.6.md`
- `WOP AI辅助开发指南-v1.6.md`
- `WOP模组标准-v1.2.md`
- `WOP AI接口-v1.0.md`
- `WOP模型资产接口-v1.0.md`
- `WOP本地化接口-v1.0.md`
- `WOP UI槽位与资源接口-v1.0.md`
