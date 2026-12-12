# 排错 · 载具与 BLK

[按症状返回](README.md) · [工程索引](../../mods/README.md)

| 症状 / 报错关键字 | 一句话根因与修法 | 详情直达 |
| --- | --- | --- |
| **制导炸弹 10 秒失控 / `blk-tool` 类型报错** | `fr_250kg_aasm_250` 虽在 `bombguns/` 实为 `rocketGun`/`atgm`，需拉长 `timeToGain2/3`；`blk.types` 浮点叫 `Float`、`Float2` 不可变 | [adm141-tald/开发记录.md](../../mods/adm141-tald/开发记录.md) |
| **独立载具缺碰撞体 / 观瞄改装失效 / 爆反闪白** | 碰撞体常在 `aircraft_logic.grp`；改传感器必须同步写基础配置与研发改装两条路径；爆反闪白须进试驾转动镜头动态复测 | [su47-ace/开发记录-Su47.md](../../mods/su47-ace/开发记录-Su47.md) · [协作者阿末技术检索 §二](../guides/协作者阿末-GSEMS-贡献与技术检索.md) |

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
