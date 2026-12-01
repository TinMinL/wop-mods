# WOP AI 接口 v1.0

> 适用：管理器 1.4 / framework 1.2 / 客户端 2.61.0.11  
> 目标：让作者用声明式策略和命名 hook 调整 AI，而不覆盖 `bots.py` / `air_bots.py`。

---

## 1. 能力

```json
"capabilities": ["ai.policy", "ai.hook"]
```

- `ai.policy`：声明式数值/枚举；
- `ai.hook`：Python 模块，在命名事件点执行；
- 两者都通过管理器校验、冲突检查、快照分发。

---

## 2. `aiPolicy`

```json
"aiPolicy": {
  "botCount": 20,
  "botDifficulty": "veteran",
  "accuracy": 0.7
}
```

| key | 事件点 | 范围 |
|---|---|---|
| `botCount` | `bot.plan` | 0–63 |
| `botDifficulty` | `bot.plan` | rookie / normal / veteran / ace |
| `accuracy` | `ai.settings` | 0.0–1.0 |
| `calibration` | `ai.settings` | 0.0–1.0 |
| `countermeasureChance` | `ai.settings` | 0.0–1.0 |
| `level` | `ai.settings` | 0–2 |
| `radarRange` | `ai.settings` | 0–100000 |
| `infraredRange` | `ai.settings` | 0–100000 |
| `defenseRange` | `ai.settings` | 0–100000 |
| `lookAhead` | `ai.settings` | 0–100 |
| `fuelDifficulty` | `ai.settings` | 字符串 |

规则：

- 同一 key 只能一个启用 owner；
- `aiPolicy` 的 key 与 hook 的 `mutates` 不能重叠；
- 数值由 framework 在运行时再校验一次。

---

## 3. `aiHooks`

```json
"aiHooks": [
  {
    "id": "my_mod_spawn",
    "point": "bot.spawn",
    "phase": "after",
    "priority": 100,
    "mutates": ["skill"],
    "module": "ai/hooks.py",
    "function": "handle"
  }
]
```

### 3.1 事件点与写集

| point | 允许写入 |
|---|---|
| `bot.plan` | `botCount`, `botDifficulty` |
| `bot.spawn` | `unit`, `lineup`, `skill`, `trait`, `tactic`, `antiAir` |
| `ai.settings` | `level`, `accuracy`, `calibration`, `countermeasureChance`, `radarRange`, `infraredRange`, `defenseRange`, `lookAhead`, `fuelDifficulty` |
| `bot.transition` | `allow`, `chance` |
| `ai.loadout` | `candidates` |

`bot.transition`：

- `allow=false` 取消这次 AI 换机/支援决策；
- `chance` 0–100，覆盖“自愿换机/放弃”概率；
- 只影响 `propose_transition` 的最终候选，不改已有存档。

`ai.loadout`：

- `candidates` 是 AI 当前可用的挂载候选列表；
- 每个候选至少保留 `unit`、`weapon`、`aam`、`priority` 等原字段；
- 可以过滤、排序、限制 AI 使用新导弹；
- 空列表表示没有可用挂载。

当前只支持 `phase: "after"`。  
`priority` 0–1000，越小越先执行。  
`priority` 0–1000，越小越先执行。

### 3.2 模块契约

`ai/hooks.py`：

```python
def handle(ctx):
    skill = ctx.get("skill", 2)
    ctx.set("skill", min(4, int(skill) + 1))
```

`ctx`：

- `ctx.point`：事件点名；
- `ctx.values`：当前值（只读语义，写请用 `set`）；
- `ctx.get(key, default=None)`；
- `ctx.set(key, value)`：必须在 `mutates` 中声明；
- `ctx.log(message)`：写入 `work/mod-runtime/ai-runtime.log`；
- `ctx.match` / `ctx.catalog` / `ctx.profile`：只读上下文，可能为 `None`。

### 3.3 加载

管理器把启用包的 hook 快照写入：

```text
work/mod-runtime/ai-runtime.json
```

framework 在 **service 启动时** 读取；改 hook 后需要重启游戏，不支持热重载。

### 3.4 冲突

安装前拒绝：

- 同一 `point` 下 `mutates` 重叠；
- 两个包的 `aiPolicy` 同 key；
- policy key 与 hook `mutates` 重叠。

运行时：

- 每个 hook 独立 `try/except`；
- 失败写日志并跳过，不影响整场对局；
- `bot.spawn` 的 `unit/lineup` 会检查 catalog；
- `ai.settings` 的数值/枚举会再校验；
- 非法值保留原值。

---

## 4. 与 AI 代码的连接

framework 修改：

- `bots.plan`：应用 `bot.plan` 策略/hook，覆盖 `botCount` / `botDifficulty`；
- `bots.configure_bot`：在生成 bot 后应用 `bot.spawn`，可改 unit/lineup/skill/trait/tactic/antiAir；
- `air_bots.settings`：应用 `ai.settings`，可改 accuracy/calibration/雷达/红外/对抗/等级；
- `bots.propose_transition`：应用 `bot.transition`，可取消/调整换机概率；
- `bots._native_air_presets`：应用 `ai.loadout`，过滤/重排 AI 挂载候选。

没有开放：

- `bot.tick` 每帧行为；
- 直接改 `bots.py` / `air_bots.py` 文件；
- 直接写 profile/存档。

这些留给后续版本。

---

## 5. 安全

code hook 是**受信任的离线代码**：

- 只在 framework 管理的运行时路径加载；
- 管理器校验模块存在、声明写集；
- hook 不获得任意文件/网络 API，但 Python 本身不是沙箱；
- 发布包必须说明“包含 AI 代码，仅安装可信模组”；
- 不要从不可信来源安装带 `aiHooks` 的包。

如果只需要数量/精度/难度，优先用 `aiPolicy`，不要写代码。

---

## 6. 测试

夹具：

```text
tests/ai_hook_fixture
```

- `aiPolicy`: botCount=20、botDifficulty=veteran、accuracy=0.7；
- hooks: `bot.spawn` skill 2→3、`bot.transition` chance→20、`ai.loadout` 保留第一个候选；
- 管理器安装后生成 `ai-runtime.json`；
- `ai_runtime.apply` 实测：
  - plan → 20 / veteran；
  - settings → accuracy 0.7；
  - spawn → skill 3；
  - transition → chance 20；
  - loadout → 只保留第一个 candidate；
- 删除后快照为 `{policies:{}, hooks:[]}`。

---

## 7. 当前边界

- 支持 5 个点：`bot.plan` / `bot.spawn` / `ai.settings` / `bot.transition` / `ai.loadout`；
- 只支持 `after`；
- 没有 per-tick 行为 hook；
- 没有直接改 `bots.py` / `air_bots.py`；
- 没有 UI 状态显示；
- 代码 hook 不是安全沙箱；
- 需要重启游戏生效。

后续建议：

1. `bot.tick`：批处理、限时、确定性；
2. 目标选择/编队决策的细粒度 hook；
3. 管理器显示 AI 快照/错误日志；
4. 声明式策略扩展到更多 AI 参数。
