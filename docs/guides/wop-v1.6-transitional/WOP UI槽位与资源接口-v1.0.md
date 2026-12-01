# WOP UI 槽位与资源接口 v1.0

> 管理器 1.4 / framework 1.2 / 客户端 2.61.0.11  
> 目标：作者声明 UI 面板和图片资源，管理器做命名空间隔离、校验、注册和部署。  
> 重要：本版不替换游戏 GUI 脚本，也不执行模组脚本；真正的界面渲染需要客户端 UI 适配器。

---

## 1. 清单

```json
{
  "capabilities": ["ui.slot", "ui.resource"],
  "ui": {
    "slots": [
      {
        "id": "crew_panel",
        "title": "一键招募成员组",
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
        "unit": "mod_my_mod_tank"
      }
    ]
  }
}
```

---

## 2. `ui.slots`

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 小写，2–48 字符；完整 id 为 `<mod_id>.<id>` |
| `title` | 是 | 1–80 字 |
| `location` | 是 | `hangar.options` / `hangar.crew` / `settings.offline` / `mainmenu` / `battle.hud` |
| `kind` | 否 | `panel` / `button` / `overlay` / `tab`，默认 `panel` |
| `priority` | 否 | -1000–1000，默认 100 |
| `source` | 是 | 包内 `.json`，声明面板内容 |

`source` 示例：

```json
{
  "schemaVersion": 1,
  "title": "一键招募成员组",
  "fields": [
    {"key": "note", "label": "说明", "type": "text", "value": ""}
  ],
  "buttons": [
    {"text": "一键招募", "action": "recruit_all_crews"}
  ]
}
```

规则：

- 管理器只读取和登记 JSON；
- 不执行 `action`；
- 不替换 `scripts/*.nut`；
- 不覆盖原版 GUI；
- 同一模组内 id 唯一。

---

## 3. `ui.images`

| 字段 | 必填 | 说明 |
|---|---|---|
| `source` | 是 | 包内图片，支持 `.dds` / `.png` / `.jpg` / `.jpeg` |
| `target` | 是 | 命名空间内相对路径 |
| `unit` | 否 | 关联的载具 ID，仅登记，不自动生成图标规则 |

部署位置：

```text
client/content/base/res/mod_<mod_id>_ui/<target>
```

例如：

```text
client/content/base/res/mod_ui_fixture_ui/units/my_icon.png
```

规则：

- 不覆盖已存在文件；
- 删除模组时只删除本模组登记的文件；
- 不自动改 `respacks.blk` / `dynModelDesc.bin`，因为 UI 图片不是模型资产；
- 真实游戏 UI 是否能加载该路径，取决于客户端 UI 适配器。

---

## 4. 注册表

管理器写：

```text
work/mod-runtime/ui-registry.json
```

结构：

```json
{
  "schemaVersion": 1,
  "clientVersion": "2.61.0.11",
  "slots": [
    {
      "id": "ui_fixture.crew_panel",
      "mod": "ui_fixture",
      "title": "UI 夹具面板",
      "location": "hangar.crew",
      "kind": "panel",
      "priority": 100,
      "source": "work/mod-runtime/ui-slots/ui_fixture.crew_panel.json",
      "content": {}
    }
  ],
  "images": [
    {
      "id": "ui_fixture.units/my_icon.png",
      "mod": "ui_fixture",
      "unit": "mod_ui_fixture_tank",
      "path": "client/content/base/res/mod_ui_fixture_ui/units/my_icon.png"
    }
  ]
}
```

状态：

```text
work/mod-runtime/ui-state.json
```

删除/停用后：

- 删除登记的资源文件；
- 清空 registry；
- 删除 `ui-slots` 临时 JSON。

---

## 5. 当前边界

已实现：

- `ui.slots` / `ui.images` 校验；
- 槽位 id 命名空间；
- location/kind/priority；
- 资源 add-only；
- 注册表；
- 删除/停用清理。

未实现：

- 游戏内 UI 渲染；
- 替换 GUI `.nut` / `.tpl`；
- 自动注册 UI 资源包到客户端；
- 载具图标真实加载；
- 面板字段/按钮执行；
- 多语言 UI；
- UI 冲突的运行时仲裁。

因此当前接口是 **数据/资源层**，不是“装上就在游戏里出现按钮”。

---

## 6. 测试夹具

```text
tests/ui_fixture
```

验证：

- `ui.slots` 注册；
- `ui.images` 部署；
- registry 生成；
- 删除后资源消失；
- 不修改 aces/char/lang。

---

## 7. 后续

- 客户端 GUI 适配器读取 `ui-registry.json`；
- 用安全槽位渲染，而不是覆盖原脚本；
- `unitImages` 真实图标映射；
- UI 资源包索引；
- UI 面板按钮到 service action 的白名单绑定。
