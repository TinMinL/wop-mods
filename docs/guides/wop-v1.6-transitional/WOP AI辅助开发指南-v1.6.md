# WOP AI 辅助模组开发指南 v1.6

> 面向：使用 AI 帮助制作 WOP 模组的开发者  
> 适用：WOP 0.9.5 / 客户端 2.61.0.11  
> 管理器：1.6.0 / Framework：1.2

---

## 1. AI 在项目里的角色

AI 适合做：

- 读现有 unit/weapon BLK，整理结构；
- 生成 `mod.json` / `vehicles.json` / `br.json` / `ammo.json`；
- 生成本地化 CSV；
- 生成 UI 面板 JSON；
- 写 AI hook 代码；
- 检查命名空间/冲突/字段；
- 分析 validate/install 日志；
- 生成测试清单和发布说明。

AI 不适合做：

- 直接把 GLB/FBX 转成原生 GRP；
- 凭空发明 unit ID、武器 ID、模板 ID；
- 猜挂点/弹道/装甲数值；
- 修改原版 aces/char/lang；
- 执行来源不明的脚本；
- 把“能 validate”当成“游戏内能运行”。

---

## 2. 给 AI 的最小上下文

每次让 AI 开发前，至少提供：

```text
项目：WOP 模组制作通用接口兼管理器 v1.6
客户端：2.61.0.11
管理器路径：D:\WTOL\modpack\111
游戏根目录：D:\GAME\WarThunderOffline
目标：新载具 / BR / 弹药 / 导弹 / 挂载 / 模型 / 本地化 / UI
现有包：...
相关原生 BLK：...
目标存档：...
```

如果 AI 能读文件，给它：

```text
mod.json
data/vehicles.json
相关 unit BLK
相关 wpcost/modifications
相关 weapon/preset BLK
data/unit-catalog.json
docs/WOP模组开发者指南-v1.6.md
```

如果 AI 不能读文件，让它先输出“需要哪些文件”，不要直接猜。

---

## 3. 推荐开发循环

```text
1. AI 读取上下文
2. AI 输出计划/所需材料
3. 人类提供原生文件/数值
4. AI 生成清单和 JSON
5. 人类运行 validate
6. AI 分析错误
7. 人类安装/启用
8. 游戏内测试
9. AI 根据日志修正
10. 打包/发布
```

不要让 AI 一次生成整个大包。

按接口拆：

```text
第一步：只做 mod.json
第二步：只做 vehicles/br/ammo 中的一个
第三步：validate
第四步：安装测试
第五步：再加挂载/模型/本地化
```

---

## 4. 提示词模板

### 4.1 新载具

```text
你是 WOP v1.6 模组开发助手。
目标：为客户端 2.61.0.11 制作一个新载具变体。
base：<unit>
新 id：mod_<mod_id>_<name>
已有原生 unit BLK：<path>
模型：<复用 base / 新 GRP>
FM：<复用 / 独立 path>
价格：silver=<>, research=<>, gold=<>
BR：arcade=<> realistic=<> simulator=<>
rank：<>

要求：
1. 先检查 base 是否存在；
2. 输出 mod.json 和 vehicles.json；
3. 不要发明 unit ID；
4. 说明 nativeFile/model/fm 的引用关系；
5. 给出 validate/install 命令和预期结果；
6. 不确定的数值先列为待确认。
```

### 4.2 BR 调整

```text
读取 data/unit-catalog.json 和目标 unit。
生成 br.json：
- 只改 arcade/realistic/simulator；
- BR 1.0–15.0；
- 说明参考的同 rank 载具；
- 输出 mod.json + br.json；
- 给出 validate 命令。
```

### 4.3 坦克弹药

```text
读取目标 unit 的 wpcost.modifications 和 modifications.blk。
选择一个真实存在的 template。
生成 ammo.json：
- 新 id 必须 mod_<mod_id>_ 开头；
- template 必须真实存在；
- tier/silver/gold/maxCount/ammoCount 合理；
- 输出 mod.json + ammo.json；
- 列出模板来源和风险。
```

### 4.4 导弹/武器

```text
读取一个同类导弹 BLK 作为模板。
目标：新增 weapons/<name>.blk，target 在 gamedata/weapons/mod_<id>/。
要求：
- 给出完整 BLK 修改点；
- 新增字符串加入 names；
- 如果用于挂载，给 weaponPresets/loadouts 示例；
- 说明质量/推力/制导/战斗部哪些值需要人类确认；
- 不验证弹道，只做结构检查。
```

### 4.5 空战挂载

```text
目标 unit：<unit>
原生 unit BLK：<path>
新 preset：<path>
新武器 BLK：<path>

输出：
- weaponPresets
- loadouts.units
- nativeFiles
- names
- 扁平 preset target
- 说明 unit BLK 中哪些挂点字段必须由作者确认
- 不自动注入挂点
```

### 4.6 本地化

```text
读取目标语言的 lang CSV 表头。
生成 loc/weapons.csv：
- 首列 ID 必须与游戏 key 一致；
- 分号分隔；
- 列数必须与表头一致；
- 只追加新 ID；
- 给出 mod.json localization 段；
- 说明如果游戏仍显示原始 key，应如何查 key。
```

### 4.7 UI

```text
生成 ui.slots / ui.images 声明。
要求：
- location 只能是 hangar.options/hangar.crew/settings.offline/mainmenu/battle.hud；
- kind 只能是 panel/button/overlay/tab；
- source 是包内 JSON；
- 图片 target 在 mod_<id>_ui/；
- 不替换 GUI 脚本；
- 说明当前只注册，不渲染。
```

### 4.8 AI hook

```text
目标事件点：bot.spawn
目标：修改 skill/accuracy/loadout
写 aiHooks 声明和 hook.py。
要求：
- 声明 mutates；
- 不修改其他写集；
- 失败不能影响原局；
- 给出最小测试方法；
- 不声称支持 per-tick。
```

### 4.9 调试

```text
这是 validate/install/verify 日志：
<粘贴日志>

请按以下顺序判断：
1. 包字段/路径/命名空间；
2. 依赖/冲突；
3. 资源重建；
4. 权限/游戏运行；
5. 存档引用；
6. 本地化 vromfs 结构（checked + extra）；
7. 模型/挂载数据。

不要直接建议覆盖原版文件。
给出最小修复步骤和验证命令。
```

---

## 5. AI 必须遵守的硬规则

### 5.1 不要发明 ID

AI 必须从：

```text
data/unit-catalog.json
现有 BLK
现有 wpcost/modifications
现有 lang CSV
```

中取 ID。

如果没有，要求人类提供。

### 5.2 不要覆盖 base

所有新 unit/weapon/model 必须：

```text
mod_<mod_id>_...
gamedata/weapons/mod_<id>/...
gamedata/flightmodels/weaponpresets/mod_<id>_...
```

### 5.3 不要改原版文件

禁止建议：

```text
覆盖 client/aces.vromfs.bin
覆盖 client/char.vromfs.bin
覆盖 client/lang.vromfs.bin
删除 lang-base
编辑 profile.sqlite3
```

### 5.4 不要把“validate 通过”当成“游戏可用”

AI 必须区分：

```text
结构校验通过
资源部署通过
游戏内功能验证
```

第三项只能由人类在游戏里确认。

### 5.5 本地化必须注意

- 使用 v1.6；
- 重建 lang 必须 checked；
- 必须保留 256 字节 extra；
- 不要在游戏运行时重建 lang；
- 0 字节 lang 不能用。

### 5.6 wpcost 边界

- 单 owner；
- 与 br/ammo 互斥；
- 只做字节级覆盖；
- 不做语义校验；
- 大包才考虑。

### 5.7 代码 hook 信任

AI 写的 hook 是可执行代码。

必须：

- 人类审查；
- 最小依赖；
- 失败隔离；
- 不访问网络；
- 不改存档。

---

## 6. AI 输出格式建议

让 AI 按这个结构交付：

```text
1. 目标
2. 假设
3. 需要人类提供的材料
4. 文件清单
5. 每个文件的内容/补丁
6. 数值说明
7. 冲突/风险
8. 测试命令
9. 预期结果
10. 未确认项
```

不要只给一段“大概这样”的说明。

---

## 7. 端到端示例

### 目标

做一个基于 `uk_challenger_2_bn` 的新坦克，BR 12.0，rank 8。

### 人类提供

```text
原生 unit BLK：native/tank.blk
base：uk_challenger_2_bn
新 id：mod_my_mod_tank
价格：silver=0 research=0 gold=0
BR：12.0
rank：8
```

### AI 输出

```json
{
  "specVersion": 1,
  "apiVersion": 1,
  "id": "my_mod",
  "name": "My Tank",
  "version": "1.0.0",
  "requires": {
    "clientVersion": "2.61.0.11",
    "framework": ">=1.2 <2.0"
  },
  "capabilities": ["vehicle.variant", "vehicle.native"],
  "vehicles": "data/vehicles.json"
}
```

```json
[
  {
    "id": "mod_my_mod_tank",
    "base": "uk_challenger_2_bn",
    "displayName": "My Tank",
    "silver": 0,
    "research": 0,
    "gold": 0,
    "battleRating": 12.0,
    "rank": 8,
    "nativeFile": "native/tank.blk"
  }
]
```

AI 还要给出：

```powershell
python wopmod.py --root D:\GAME\WarThunderOffline validate my_mod
python wopmod.py --root D:\GAME\WarThunderOffline install my_mod --disable
python wopmod.py --root D:\GAME\WarThunderOffline enable my_mod
python wopmod.py --root D:\GAME\WarThunderOffline verify
```

以及风险：

- unit BLK 未实际改；
- 模型复用 base；
- 游戏内未验证；
- 价格/BR 是占位值。

---

## 8. AI 常见错误

### 8.1 发明 unit ID

错误：

```json
"base": "uk_challenger_2"
```

实际 catalog 里可能是：

```text
uk_challenger_2_bn
```

必须查 catalog。

### 8.2 挂载 target 带子目录

错误：

```text
weaponpresets/mod_x/sub/preset.blk
```

必须是扁平：

```text
weaponpresets/mod_x_preset.blk
```

### 8.3 本地化 key 猜错

错误：

```text
units/my_tank
```

实际可能是：

```text
units/<native-key>
```

必须先查现有 CSV/BLK。

### 8.4 同时用 wpcost + br

v1.6 会拒绝。

### 8.5 忘记 names

新 BLK 里的新字符串没加入 `names`，游戏可能显示占位/崩溃。

### 8.6 把 0 字节备份当恢复源

AI 必须检查文件大小和哈希。

### 8.7 让用户强制删除载具包

必须遵守存档保护。

---

## 9. AI 测试清单

```text
[ ] 包目录结构正确
[ ] mod.json 字段合法
[ ] id/base/template 都来自真实 catalog/BLK
[ ] target 在命名空间
[ ] 没有覆盖原版
[ ] validate 通过
[ ] install --disable 通过
[ ] enable 通过
[ ] verify 通过
[ ] 游戏内功能确认
[ ] 停用后资源回 base
[ ] 删除后不破坏存档
[ ] 文档/数值/风险已写清
```

---

## 10. 安全与责任

- AI 生成的代码必须人类审查；
- 不要让 AI 自动执行未知脚本；
- 不要把游戏账号/Save/密钥发给不可信服务；
- 不要用 AI 生成“绕过保护/破坏存档”的步骤；
- 发布包必须由人类最终验收。

---

## 11. 相关文档

- `WOP项目实现总览-v1.6.md`
- `WOP管理器使用者指南-v1.6.md`
- `WOP模组开发者指南-v1.6.md`
- `WOP模组标准-v1.2.md`
- `WOP AI接口-v1.0.md`
- `WOP模型资产接口-v1.0.md`
- `WOP本地化接口-v1.0.md`
- `WOP UI槽位与资源接口-v1.0.md`
