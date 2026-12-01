# WOP 模型资产接口 v1.0（`vehicle.asset` MVP）

> 管理器 1.4 / framework 1.2 / 客户端 2.61.0.11  
> 目标：作者提供**原生模型资产**，管理器 add-only 接入，不覆盖原版模型/unit。

---

## 1. 能力边界

支持：

- 新增原生 `.grp` 模型包；
- 新增 `.grpcache.bin`；
- 新增 `.dxp.bin` 纹理包 + cache；
- 合并 `dynModelDesc.bin` 模型描述增量；
- 更新 `grp_hdr.vromfs.bin` / `respacks.blk`；
- 新 unit 变体引用新模型；
- 删除时恢复索引、删除本模组资产。

不支持：

- GLB/FBX/OBJ 转换；
- 模型编辑/减面/材质修正；
- 自动生成挂点/碰撞/LOD；
- 解析模型几何语义；
- 覆盖原版 `.grp`/`.dxp`/unit。

---

## 2. `mod.json`

```json
{
  "specVersion": 1,
  "apiVersion": 1,
  "id": "challenger_mpt",
  "name": "Challenger MPT",
  "version": "1.0.0",
  "requires": {
    "clientVersion": "2.61.0.11",
    "framework": ">=1.2 <2.0"
  },
  "capabilities": ["vehicle.asset", "vehicle.native"],
  "assets": [
    {
      "source": "assets/model.grp",
      "cache": "assets/model.grpcache.bin",
      "target": "mod_challenger_mpt_model.grp",
      "kind": "model"
    },
    {
      "source": "assets/texture.dxp.bin",
      "cache": "assets/texture.dxp.bincache.bin",
      "target": "mod_challenger_mpt_texture.dxp.bin",
      "kind": "texture"
    }
  ],
  "descriptor": "assets/descriptor.bin",
  "vehicles": "vehicles.json"
}
```

规则：

- `target` 必须是 `mod_<mod_id>_` 开头的**文件名**，不能带目录；
- `model` 目标 `.grp`，cache `.grpcache.bin`；
- `texture` 目标 `.dxp.bin`，cache `.dxp.bincache.bin`；
- `descriptor` 是编译后的 FAT BLK 增量，不是 GLB；
- 所有源文件必须在包内。

---

## 3. `vehicles.json`

```json
[
  {
    "id": "mod_challenger_mpt_challenger",
    "base": "uk_challenger_2_bn",
    "displayName": "Challenger MPT",
    "silver": 0,
    "research": 0,
    "battleRating": 12.0,
    "rank": 8,
    "model": "mod_challenger_mpt_model",
    "nativeFile": "native/challenger_mpt.blk"
  }
]
```

- `model` 是逻辑模型 ID，必须等于某个 model 资产 target 去掉 `.grp`；
- 真正模型引用在 `nativeFile` 的 unit BLK 中；
- 管理器不会自动改作者的 unit BLK；
- 新 unit ID 必须是 `mod_<id>_*`，不覆盖原 unit。

---

## 4. 作者负责

- GLB → GRP2/DDSx/description 的转换；
- `.grp`、`.grpcache.bin`；
- `.dxp.bin`、`.dxp.bincache.bin`；
- descriptor 增量；
- 完整 unit BLK；
- 模型/材质/挂点/碰撞/LOD 正确性；
- 游戏内验证。

---

## 5. 管理器负责

安装：

1. 校验路径、命名空间、哈希、格式、冲突；
2. 备份当前模型索引；
3. 复制资产到：

```text
client/content/base/res/mod_<id>_*.grp
client/content/base/res/mod_<id>_*.dxp.bin
```

4. 加 `grp_hdr.vromfs.bin` 的 cache 条目；
5. 加 `respacks.blk` 的 `gameResPacks`/`ddsxTexPacks`；
6. 合并 `dynModelDesc.bin` 增量；
7. 新 unit 变体进入 aces；
8. 重建 aces；
9. 校验哈希。

删除：

1. 恢复 base `grp_hdr` / `dynModelDesc`；
2. 删除本模组资产；
3. 删除 unit 变体；
4. 重建 aces；
5. 校验 base 哈希。

---

## 6. 不覆盖保证

- 目标强制 `mod_<id>_*`；
- 原版 `.grp`/`.dxp` 不能作为 target；
- 同名不同哈希拒绝；
- 索引/描述是更新，不是覆盖原模型；
- 删除按安装清单，不扫描删除其他文件。

---

## 7. 测试夹具

```text
tests/asset_fixture
```

内容：

- 从现有 `aircrafts.grp` 复制的 model/cache；
- 从现有 `dynModelDesc` 复制一个条目，作为新 key 的 descriptor 增量；
- 新 unit 变体 `mod_asset_fixture_challenger`，base `uk_challenger_2_bn`。

实测：

- `validate` 通过；
- 安装后：
  - `content/base/res/mod_asset_fixture_model.grp` 存在；
  - `grp_hdr` 有 `mod_asset_fixture_model.grpcache.bin`；
  - `respacks` 有新增 pack；
  - `dynModelDesc` 有 `mod_asset_fixture_model`；
  - `aces` 有 `mod_asset_fixture_challenger.blk`；
- 删除后：
  - `grp_hdr` / `dynModelDesc` 回到测试前哈希；
  - 资产文件消失；
  - aces 回到 base `991386…`。

夹具不是可玩内容；它验证接口，不验证真实新模型外观。

---

## 8. 当前限制

- 真实新模型需要作者提供正确的 GRP2/cache/descriptor；
- 当前测试使用现有模型包复制，未验证全新模型符号的视觉；
- `dynModelDesc` 增量要求作者自己生成；
- 纹理只做基础 add-only，HQ 纹理路径/复杂材质仍需按客户端确认；
- 不转换 GLB；
- 不自动注入挂点/碰撞/损伤；
- 客户端升级后索引格式可能变化，需要重新验证。

---

## 9. 结论

`vehicle.asset` MVP 已经打通：

```text
作者原生资产
  → add-only 复制
  → grp_hdr/respacks/descriptor 更新
  → 新 unit 变体
  → aces 重建
  → 删除回滚
```

它不负责“把 GLB 变成游戏模型”，只负责**把作者已经转换好的模型安全地接入，不覆盖原版**。
