# WOP 本地化接口 v1.0

> 管理器 1.4 / framework 1.2 / 客户端 2.61.0.11  
> 目标：作者提供 CSV 增量，管理器 add-only 追加到游戏语言包，不覆盖原行。

---

## 1. 文件位置

游戏语言包：

```text
client/lang.vromfs.bin
  lang/units.csv                载具名称
  lang/units_weaponry.csv       武器/导弹名称
  lang/units_modifications.csv  改装名称
```

管理器基线：

```text
work/mod-manager/lang-base/2.61.0.11/
  lang.vromfs.bin
  base.json
```

---

## 2. 清单

```json
{
  "capabilities": ["localization"],
  "localization": [
    {
      "source": "loc/units.csv",
      "path": "lang/units.csv"
    },
    {
      "source": "loc/weapons.csv",
      "path": "lang/units_weaponry.csv"
    }
  ]
}
```

规则：

- `path` 必须是 `lang/*.csv`；
- `source` 必须在包内；
- 只追加新 ID；
- 已存在的 ID 拒绝，不覆盖；
- 表头必须与游戏一致；
- 列数必须一致。

---

## 3. CSV 格式

与游戏原始 CSV 相同，分号分隔，首列是 ID。

`lang/units_weaponry.csv` 示例：

```csv
"<ID|readonly|noverify>";"<English>";...;"<Chinese>";...
"weapons/pl16";"PL-16";...;"霹雳-16";...
```

PL16 样例在：

```text
examples/pl16_j10a/loc/weapons.csv
```

作者可以：

- 带完整表头；
- 或只给数据行；
- 但列数必须与游戏表一致。

---

## 4. 管理器行为

安装：

1. 备份 base `lang.vromfs.bin`；
2. 解包；
3. 对每个 `localization` 项：
   - 读取 base CSV；
   - 校验表头；
   - 检查 ID 重复；
   - 追加行；
4. 重打包 `client/lang.vromfs.bin`；
5. 更新 `data/client-build.json.langSHA256`；
6. `verify` 校验语言包哈希。

删除：

1. 恢复 base `lang.vromfs.bin`；
2. 恢复/移除 `langSHA256`；
3. 清除 `lang-state.json`。

---

## 5. 不覆盖保证

- 不替换已有行；
- 不删除已有语言；
- 只追加新 ID；
- 删除按 base 恢复，不保留半套本地化；
- 失败回滚 base。

---

## 6. 实测

PL16 样例：

- 安装后 `lang/units_weaponry.csv` 增加：

```text
weapons/pl16
```

- 中文列：

```text
霹雳-16
```

- `client/lang.vromfs.bin` 哈希变化；
- `langSHA256` 更新；
- `verify` 通过；
- 删除后哈希恢复：

```text
3D99497FA428458352CE8769DF101C23C2F6EB5135BEC8AFD408A34B46F3592D
```

---

## 7. 当前限制

- 只支持 CSV 追加，不做键值覆盖；
- 不自动推断 localization key；
- 作者必须知道游戏使用的 ID：
  - 载具：`units/<unit>`
  - 武器：`weapons/<name>`
  - 改装：`modification/...`
- 不处理 `.pak` / Chromium locale；
- 不生成图标；
- 不做多语言自动翻译；
- 只支持当前客户端语言表结构。

---

## 8. 与 PL16

PL16 的 `weapons/pl16` 行用于把原始路径显示替换为：

```text
PL-16 / 霹雳-16
```

如果游戏仍显示 `weapons/pl16`，说明该武器实际使用的 localization key 与 `weapons/pl16` 不同，需要按实际 key 调整 CSV。
