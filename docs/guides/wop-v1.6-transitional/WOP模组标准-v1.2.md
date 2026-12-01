# WOP 模组标准 v1.2（char / BR / 弹药 / 运行时机制）

> 适用：WOP 0.9.5 / 客户端 2.61.0.11  
> 前序：`docs/WOP模组标准-v1.md`、`docs/WOP模组标准-v1.1.md`  
> 状态：`char.br`、`char.ammo`、`char.wpcost`、`air.loadout`、`ui.slots`/`ui.images` 已实现；`mechanic.runtime` 已接入 `fixedAirRooms` / `crewSlots` / `earlySettleOpt` / `researchAutoBuy` / `crewAutoElite`。

---

## 1. 目标

v1.2 处理四类旧模组最常碰的东西：

| 类型 | 例子 | 方案 |
|---|---|---|
| char / BR | 改现有载具权重 | 固定 base char + wpcost overlay |
| char / 弹药 | 新增炮弹、价格、备弹 | 固定 base char + wpcost/modifications overlay |
| 原生武器 | 新弹道/穿深 | `nativeFiles` 武器 BLK + char 菜单 |
| 运行时机制 | 提前结算、固定分房、研发/成员组 | `mechanic.runtime` 扩展点 |

原则：

- 不直接改 `client/char.vromfs.bin`；
- 先从 `data/client-base/2.61.0.11/char.vromfs.bin` 固定 base；
- 每次应用都从 base 重建 char；
- 失败恢复 base；
- 不覆盖别人的 char 修改（只支持已声明的 BR/弹药字段）。

---

## 2. `char.br`

### 2.1 清单

```json
{
  "specVersion": 1,
  "apiVersion": 1,
  "id": "br_override_sample",
  "name": "BR 覆盖样例",
  "version": "1.2.0",
  "capabilities": ["char.br"],
  "br": "data/br.json"
}
```

### 2.2 `data/br.json`

```json
{
  "units": {
    "cn_ztz_99a": {
      "arcade": 12.3,
      "realistic": 12.3,
      "simulator": 12.3
    }
  }
}
```

规则：

- `units` 必须是对象，至少一项；
- key 必须是 `data/unit-catalog.json` 里已有的 unit；
- 每个模式值 1.0–15.0；
- 同一个 unit 只能有一个启用 owner；
- 管理器把它换算成 `wpcost` 的 `economicRankArcade/Historical/Simulation`：
  `int((br - 1) * 3 + 0.5)`。

### 2.3 构建链

```text
data/client-base/2.61.0.11/char.vromfs.bin   （首次使用时固定）
  → 解包 char
  → 读 config/wpcost.blk
  → 改 economicRank*
  → 重新序列化 wpcost（保留原 nm）
  → 重打包 char
  → 原子替换 client/char.vromfs.bin
  → 更新 data/client-build.json.charSHA256
```

删除最后一个 BR 模组时：

```text
→ 从 base char 重建
→ 恢复 client/char + charSHA256
```

### 2.4 已验证

- 0.9.5 的 char 可完整解包/重打包；
- `wpcost.blk` 是 SLIM_ZST，可解析并序列化；
- 99A 三个 `economicRank*` 从 35 改为 34；
- 启用后 char 哈希变化，删除后回到 base `b33b55…`；
- char 重建期间游戏关闭，失败恢复。

---

## 3. `char.ammo`（已实现接口）

目标：让作者声明“新增弹药”，由管理器从 base char 克隆模板、生成 wpcost/modifications 条目。  
**接口本身不制作炮弹模组，也不验证弹道是否真的可玩。**

### 3.1 清单

```json
{
  "capabilities": ["char.ammo", "weapon.native"],
  "ammo": "data/ammo.json",
  "nativeFiles": [
    {
      "source": "native/my_shell_weapon.blk",
      "target": "gamedata/weapons/mod_my_mod/my_shell_weapon.blk"
    }
  ]
}
```

### 3.2 `data/ammo.json`

```json
{
  "units": {
    "cn_ztz_99a": {
      "weapon": "125mm_type_99a_user_cannon",
      "ammo": [
        {
          "id": "mod_my_mod_shell",
          "template": "125mm_china_DTW_APDS_FS",
          "tier": 0,
          "silver": 0,
          "gold": 0,
          "maxCount": 117,
          "ammoCount": 1,
          "bulletsIconParam": 23,
          "group": "125mm_AP",
          "image": "!#ui/gameuiskin#tank_ammo.avif",
          "reqModification": null
        }
      ]
    }
  }
}
```

字段：

| 字段 | 规则 |
|---|---|
| `unit` | 必须是 `unit-catalog.json` 中已有载具 |
| `weapon` | 声明所挂武器，供作者/校验器追踪 |
| `id` | 必须以 `mod_<mod_id>_` 开头，全局唯一 |
| `template` | 必须同时存在于该 unit 的 `wpcost.modifications` 和 `modifications.blk.modifications` |
| `tier/silver/gold/maxCount/ammoCount/bulletsIconParam` | 整数，管理器写入对应字段 |
| `group/image` | 字符串，写入 modifications 定义 |
| `reqModification` | 可选；字符串保留改装前置，`null` 移除前置 |

### 3.3 构建器做什么

1. 从 base char 解包；
2. 读 `wpcost.blk` 和 `modifications.blk`；
3. 深拷贝模板条目；
4. 改新 id/经济/显示字段；
5. 把 `effects.additiveBulletMod` 指向新 id；
6. **把新名字追加到 char 的 `nm` 名称表**（保留旧 id）；
7. 重打包 char，原子替换并更新 `charSHA256`；
8. 删除时从 base char 重建。

### 3.4 未做/作者必须保证

- 武器 BLK 里必须有对应 `<id> { bullet { ... } }`；
- 弹药挂载/改装/武器预设必须匹配；
- 不同载具结构差异大，必须用模板，不能手搓；
- 管理器只做 char 菜单/经济/名字表，不在接口层验证弹道/穿深是否合理；
- 需要试车场实测。

### 3.5 测试夹具

`tests/ammo_fixture` 只用于校验/构建，不是可玩模组：

- unit `cn_ztz_99a`
- template `125mm_china_DTW_APDS_FS`
- new id `mod_ammo_fixture_shell`
- 构建后能在 wpcost/modifications 中找到新条目，`nm` 包含新名称。

---

## 3.5 `char.wpcost`（v1.5 高级接口）

目标：允许大型 loadout 包替换完整的 `config/wpcost.blk`，覆盖挂载菜单、图标、质量和自定义挂载编辑器数据。

```json
"capabilities": ["char.wpcost"],
"wpcost": "char/wpcost.blk"
```

规则：

- 作者提供完整、合法的 wpcost.blk；
- 同一时间只允许一个 enabled owner；
- v1.5 与 `char.br` / `char.ammo` 互斥；
- 管理器只做字节级覆盖，不解析语义；
- 删除/停用后从 base char 重建。

限制：

- 文件 ≤64 MiB；
- 需要完整 char 重建测试；
- 不提供 wpcost 差异预览。

---

## 4. `air.loadout`（空战 / 直升机挂载）

目标：让作者用标准字段交付空战/直升机挂载，而不是整包替换 `aces`。

### 4.1 清单

```json
{
  "capabilities": ["air.loadout", "weapon.native"],
  "weaponPresets": [
    {
      "source": "presets/pl15_slot8.blk",
      "target": "gamedata/flightmodels/weaponpresets/mod_my_mod_pl15_slot8.blk"
    }
  ],
  "loadouts": {
    "units": {
      "j_16": {
        "nativeFile": "native/j_16_pl15.blk",
        "presets": ["mod_my_mod_pl15_slot8"]
      }
    }
  },
  "nativeFiles": [
    {
      "source": "weapons/pl15.blk",
      "target": "gamedata/weapons/mod_my_mod/pl15.blk"
    }
  ]
}
```

### 4.2 字段规则

| 字段 | 规则 |
|---|---|
| `weaponPresets[].target` | 必须位于 `gamedata/flightmodels/weaponpresets/mod_<id>_`，小写 `.blk` |
| `loadouts.units.<unit>.nativeFile` | 现有飞机/直升机的完整单位 BLK；由作者加入 `WeaponPreset` 条目 |
| `loadouts.units.<unit>.presets` | 必须是本包 `weaponPresets` 的 target 文件名（不含 `.blk`） |
| `nativeFiles` | 导弹/武器 BLK，仍在 `gamedata/weapons/mod_<id>/` |
| unit | 必须是现有 `aviation` 或 `helicopters`；分体载具拒绝 |
| 冲突 | 同一 unit 的 `loadouts` 只能有一个 owner；preset 目标不能覆盖 |

### 4.3 两种用法

**A. 新飞机/直升机变体**：

- `vehicles` 的 `nativeFile` 为目标 unit BLK；
- 用 `weaponPresets` 加预设文件；
- 新 unit BLK 里引用这些预设。

**B. 现有飞机/直升机加挂载**：

- 用 `loadouts.units.<unit>.nativeFile` 交付改过的 unit BLK；
- 用 `weaponPresets` 交付预设文件；
- 用 `nativeFiles` 交付新导弹/武器 BLK；
- 管理器把 unit 文件覆盖到：

```text
gamedata/flightmodels/<unit>.blk
```

并重建 aces；删除时回滚。

### 4.4 边界

- 接口**不解析** unit BLK 的 `WeaponPreset` 语义，也不验证挂点/发射器；
- 作者必须保证 unit BLK 引用了正确的 preset/weapon；
- `airWeaponAdditions` / `j16BellyModel` 仍不支持；本接口走“完整 unit BLK + preset”而不是自动加挂点；
- 新模型/机腹模型属于 `vehicle.asset`，仍不在 1.2；
- 直升机与飞机共用 `gamedata/flightmodels` 路径。

### 4.5 测试夹具

`tests/air_loadout_fixture` 不是可玩模组：

- `j_16` unit；
- 一个 preset 目标；
- 一个假导弹 BLK；
- 一个假 unit BLK（仅验证路径/冲突/回滚，不要启用进游戏）。

---

## 5. `mechanic.runtime`（接口已建立，部分已接线）

### 5.1 目标

把旧包这些键从“覆盖 `service.py`”变成“注册运行时扩展”：

| key | 作用 | 状态 |
|---|---|---|
| `fixedAirRooms` | 固定空战/陆战分房权重 | ✅ `modes.make_match` 已接线 |
| `crewSlots` | 成员组上限 | ✅ `service.purchase_crew_slot` 已接线 |
| `earlySettleOpt` | 提前退出跳过结算清理 | ⏳ 已注册/校验，行为 hook 待接 |
| `researchAutoBuy` | 研发界面一键研发/购买 | ⏳ 已注册/校验，行为 hook 待接 |
| `crewAutoElite` | 编组/训练时满级 + 王牌 | ⏳ 已注册/校验，行为 hook 待接 |

### 5.2 机制声明

```json
"mechanics": {
  "fixedAirRooms": {
    "airArcade": 6.7,
    "airRealistic": 6.7,
    "groundArcade": 6.7,
    "groundRealistic": 6.7,
    "groundAirRealistic": 6.7
  },
  "crewSlots": 20,
  "earlySettleOpt": true,
  "researchAutoBuy": true,
  "crewAutoElite": true
}
```

规则：

- `fixedAirRooms` 是非空对象，键只能来自：
  `airArcade` / `airRealistic` / `groundArcade` / `groundRealistic` / `groundAirRealistic`；
  值 1.0–15.0。
- `crewSlots` 是 3–30 的整数。
- 其余三个是布尔值。
- 同一个机制键只能有一个启用 owner；冲突在安装前拒绝。
- `fixedAirRooms` 的房间窗口是 `[upper-3 step, upper]`；当前编组必须落在窗口内，否则 `make_match` 会明确报错，不会静默错配。

### 5.3 数据流

```text
Mod/.../mechanics.json
  → 管理器校验
  → work/mod-runtime/runtime-mechanics.json
  → backend/mod_runtime.py
  → modes.py / service.py 的显式 hook
```

`runtime-mechanics.json`：

```json
{
  "schemaVersion": 1,
  "clientVersion": "2.61.0.11",
  "mechanics": {
    "fixedAirRooms": { "airRealistic": 6.7 },
    "crewSlots": 20
  }
}
```

管理器在 `apply` 时写这个文件；没有启用运行时机制时写 `mechanics: {}`。

### 5.4 已接线 hook

`backend/mod_runtime.py`：

- `fixed_room(mode_id, selected, catalog)` → `{upper, lower, step}`；
- `crew_slot_limit(default)`；
- `crew_slot_cost(slots, index)`；
- `early_settle()` / `research_auto_buy()` / `crew_auto_elite()` 保留读取接口。

`backend/modes.py`：

- `make_match` 读取 `fixed_room`，覆盖 `minBattleRating` / `maxBattleRating` / `sessionEconomicRank` / matchmaking label；
- 当前编组不在固定房间时拒绝创建对局。

`backend/service.py`：

- `purchase_crew_slot` 使用 `crew_slot_limit`、`crew_slot_cost`。

### 5.5 尚未接线的行为

- `earlySettleOpt`：需要接 `begin_battle`/`record_battle`/退出清理路径；
- `researchAutoBuy`：需要接研发完成/购买流程；
- `crewAutoElite`：需要接 `assign_crews`/`train_crew_unit`/资格流程。

这些键现在**不会**静默生效；它们会写入运行时策略，但对应的 service 行为仍是原版。不要把它们当成已经完成的功能承诺。

### 5.6 测试夹具

`tests/runtime_mechanics` 只用于校验/写文件，不是可玩模组：

- `fixedAirRooms.airRealistic=6.7`
- `crewSlots=20`
- 三个布尔开关
- 管理器安装/删除后，`runtime-mechanics.json` 正确写入/清空；
- `modes.make_match` 在 6.7 房间夹具上返回 `position=fixed`；
- `crew_slot_limit(17)` 返回 20。

---

## 6. 管理器改动

### 已实现

- `char.br`、`char.ammo` 校验；
- `data/client-base/2.61.0.11/char.vromfs.bin` 固定；
- `wopmod_char.py`：BR/ammo build、nm 名称表追加、install/restore；
- char 纳入备份/回滚；
- `verify` 校验 `charSHA256`；
- 删除最后一个 char 覆盖时恢复 base char；
- `mechanic.runtime` 校验/冲突/写 `runtime-mechanics.json`；
- `fixedAirRooms`/`crewSlots` 已接后端 hook；
- `air.loadout` 校验/冲突/写 unit+preset+weapon overlay。

### 下一步

- `earlySettleOpt`/`researchAutoBuy`/`crewAutoElite` 行为 hook；
- GUI 显示 char/BR/ammo/runtime 状态；
- 后端框架补丁的分发方式（当前 manager 只写策略，backend 文件由游戏侧框架提供）。

---

## 7. 验收

BR：

- 安装/启用后 99A 权重显示为目标值；
- 删除后恢复原权重；
- char 哈希与 `client-build.charSHA256` 一致；
- 重启游戏不丢。

弹药：

- 机库弹药列表出现新弹；
- 可开火、穿深/后效符合预期；
- 删除后消失；
- 不破坏其他载具弹药。

空战/直升机挂载：

- 新 preset 出现在目标飞机/直升机的挂载菜单；
- 导弹可挂载、发射；
- 删除后恢复原 unit BLK/preset；
- 同一 unit 的第二个 loadout 包在安装前被拒绝。

运行时机制：

- 机制启用后只影响声明范围；
- 两个模组改同一 hook 时安装前拒绝；
- 停用后行为恢复原版。

---

## 8. AI 接口

`aiPolicy` / `aiHooks` 的完整契约、事件点、写集、模块 API 和安全边界见：

```text
docs/WOP AI接口-v1.0.md
```

当前只开放：

- `bot.plan`
- `bot.spawn`
- `ai.settings`

不开放 per-tick / 目标决策 / 直接文件覆盖 hook。
